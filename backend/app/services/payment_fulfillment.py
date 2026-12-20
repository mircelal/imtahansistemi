"""Ödəniş fulfillment — wallet top-up və bilet sifarişi (idempotent)."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Exam,
    ExamTicket,
    OnlineEnrollmentStatus,
    OnlineExamEnrollment,
    PaymentIntent,
    TicketOrder,
    TicketOrderStatus,
)
from app.services.course_wallet import amount_to_cents, credit_ticket_sale, credit_wallet_topup
from app.services.exam_participation import (
    MANUAL_REVIEW_STATUS,
    acquire_student_exam_lock,
    guard_student_exam_participation,
    lock_payment_intent,
    lock_ticket_order,
)
from app.services.ticket_helpers import (
    confirmed_count_for_ticket,
    ensure_platform_seat_quota,
    resolve_student_for_order,
)
from app.services.session_courses import course_list_price
from app.services.ticket_split import apply_split_snapshot


def mark_intent_needs_manual_review(intent: PaymentIntent, reason: str) -> None:
    """PSP pul tutub, bilet verilə bilməyəndə — avtomatik refund yoxdur."""
    now = datetime.utcnow()
    intent.status = MANUAL_REVIEW_STATUS
    if intent.paid_at is None:
        intent.paid_at = now
    intent.updated_at = now
    meta = dict(intent.meta or {})
    meta["manual_review_reason"] = (reason or "").strip() or "fulfillment_blocked"
    meta["manual_review_at"] = now.isoformat() + "Z"
    intent.meta = meta


async def fulfill_intent(
    db: AsyncSession,
    intent: PaymentIntent,
    *,
    created_by: int | None = None,
) -> PaymentIntent:
    """Mark intent paid and apply side-effects once.

    Kilid sırası: intent FOR UPDATE → şagird+imtahan advisory → order FOR UPDATE.
    """
    if intent.id is not None:
        locked = await lock_payment_intent(db, int(intent.id))
        if locked is None:
            raise ValueError("Intent tapılmadı")
        intent = locked

    if intent.status == "paid":
        return intent
    if intent.status == MANUAL_REVIEW_STATUS:
        return intent

    now = datetime.utcnow()

    if intent.purpose == "wallet_topup":
        if intent.course_id is None:
            raise ValueError("wallet_topup üçün course_id lazımdır")
        intent.status = "paid"
        intent.paid_at = now
        intent.updated_at = now
        await credit_wallet_topup(
            db,
            course_id=intent.course_id,
            payment_intent_id=intent.id,
            amount_cents=intent.amount_cents,
            created_by=created_by,
            note="Online balans artırımı",
        )
        return intent

    if intent.purpose == "ticket_order":
        return await _fulfill_ticket_order(db, intent, created_by=created_by, now=now)

    if intent.purpose == "online_exam":
        intent.status = "paid"
        intent.paid_at = now
        intent.updated_at = now
        meta = intent.meta or {}
        enr_id = meta.get("enrollment_id")
        enrollment = None
        if enr_id is not None:
            enrollment = await db.get(OnlineExamEnrollment, int(enr_id))
        if enrollment is None and intent.id:
            enrollment = await db.scalar(
                select(OnlineExamEnrollment).where(OnlineExamEnrollment.payment_intent_id == intent.id)
            )
        if enrollment is None:
            raise ValueError("Online imtahan qeydiyyatı tapılmadı")
        if enrollment.status != OnlineEnrollmentStatus.CONFIRMED:
            enrollment.status = OnlineEnrollmentStatus.CONFIRMED
            enrollment.confirmed_at = now
            enrollment.payment_intent_id = intent.id
        return intent

    raise ValueError(f"Naməlum purpose: {intent.purpose}")


async def _fulfill_ticket_order(
    db: AsyncSession,
    intent: PaymentIntent,
    *,
    created_by: int | None,
    now: datetime,
) -> PaymentIntent:
    order_id = intent.ticket_order_id
    if order_id is None:
        raise ValueError("ticket_order üçün ticket_order_id lazımdır")

    preview = await db.get(TicketOrder, int(order_id))
    if preview is None:
        raise ValueError("Sifariş tapılmadı")
    ticket = await db.get(ExamTicket, preview.ticket_id)
    if ticket is None:
        raise ValueError("Bilet tapılmadı")

    student_id = preview.student_id
    if student_id is None:
        meta_sid = (intent.meta or {}).get("student_id")
        if meta_sid is not None:
            try:
                student_id = int(meta_sid)
            except (TypeError, ValueError):
                student_id = None
    if student_id is None:
        student_id = await resolve_student_for_order(
            db, ticket.course_id, preview.buyer_name, preview.buyer_phone
        )

    # Şagird bilinirsə əvvəl advisory, sonra order; bilinmirsə yalnız order.
    await acquire_student_exam_lock(
        db, student_id, ticket.exam_id, ticket_id=ticket.id
    )
    order = await lock_ticket_order(db, int(order_id))
    if order is None:
        raise ValueError("Sifariş tapılmadı")

    if order.status == TicketOrderStatus.CONFIRMED:
        intent.status = "paid"
        intent.paid_at = intent.paid_at or now
        intent.updated_at = now
        return intent

    if order.status == TicketOrderStatus.CANCELLED:
        mark_intent_needs_manual_review(intent, "cancelled_order_not_reactivated")
        return intent

    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket.id)
        if used + order.quantity > ticket.quota:
            order.status = TicketOrderStatus.CANCELLED
            mark_intent_needs_manual_review(intent, "quota_exceeded")
            return intent

    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, order.quantity)
        except ValueError as exc:
            order.status = TicketOrderStatus.CANCELLED
            mark_intent_needs_manual_review(intent, str(exc))
            return intent

    if student_id is not None:
        order.student_id = int(student_id)

    try:
        await guard_student_exam_participation(
            db,
            student_id=order.student_id,
            exam_id=ticket.exam_id,
            ticket_id=ticket.id,
            ignore_order_id=order.id,
        )
    except HTTPException as exc:
        order.status = TicketOrderStatus.CANCELLED
        mark_intent_needs_manual_review(
            intent, str(getattr(exc, "detail", exc) or "duplicate_participation")
        )
        return intent

    order.status = TicketOrderStatus.CONFIRMED
    order.payment_method = intent.driver or order.payment_method or "online"
    intent.status = "paid"
    intent.paid_at = now
    intent.updated_at = now

    split = apply_split_snapshot(
        order, ticket, exam, list_price=await course_list_price(db, exam, ticket.course_id)
    )
    await credit_ticket_sale(
        db,
        course_id=ticket.course_id,
        order_id=order.id,
        amount_cents=amount_to_cents(split.course_amount),
        created_by=created_by,
        note=f"Online bilet: {ticket.title} × {order.quantity}",
    )
    try:
        from app.services.notify import enqueue_ticket_confirmed

        enqueue_ticket_confirmed(order.id)
    except Exception:  # noqa: BLE001
        pass
    return intent


async def mark_intent_failed(intent: PaymentIntent, status: str = "failed") -> None:
    if intent.status in {"paid", MANUAL_REVIEW_STATUS}:
        return
    intent.status = status
    intent.updated_at = datetime.utcnow()
