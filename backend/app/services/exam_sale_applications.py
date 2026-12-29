"""N2: müraciət, təsdiq, bilet — qiymət bölgüsü və kurs balansı sinxronlaşdırılır."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    CourseExamListing,
    Exam,
    ExamSaleApplication,
    ExamSaleApplicationStatus,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.services.course_exam_listings import (
    assert_listing_sellable,
    list_grade_prices,
    resolve_listing_price,
)
from app.services.course_wallet import amount_to_cents, credit_ticket_sale, refund_ticket_sale
from app.services.session_courses import course_list_price
from app.services.ticket_helpers import (
    confirmed_count_for_ticket,
    ensure_platform_seat_quota,
    exam_has_ended,
)
from app.services.exam_participation import (
    AUTO_CANCEL_REASON,
    B2C_PAYMENT_METHOD,
    acquire_student_exam_lock,
    find_active_exam_order,
    find_confirmed_application,
    guard_student_exam_participation,
    lock_student_exam_applications,
    lock_ticket_order,
)
from app.services.ticket_pos import find_course_exam_ticket, ticket_on_sale

ACTIVE_STATUSES = (
    ExamSaleApplicationStatus.PENDING.value,
    ExamSaleApplicationStatus.CONFIRMED.value,
)
_STAFF_CANCEL_ROLES = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def application_out_dict(
    row: ExamSaleApplication, *, include_fin: bool, checked_in_at=None
) -> dict:
    return {
        "id": row.id,
        "listing_id": row.listing_id,
        "course_id": row.course_id,
        "catalog_item_id": row.catalog_item_id,
        "exam_id": row.exam_id,
        "user_id": row.user_id,
        "student_id": row.student_id,
        "student_full_name": row.student_full_name,
        "fin_code": row.fin_code if include_fin else None,
        "grade_level": row.grade_level,
        "price_amount": float(row.price_amount or 0),
        "currency": row.currency,
        "status": row.status,
        "reject_reason": row.reject_reason,
        "cancel_reason": row.cancel_reason,
        "ticket_id": row.ticket_id,
        "ticket_order_id": row.ticket_order_id,
        "confirmed_at": row.confirmed_at,
        "confirmed_by_id": row.confirmed_by_id,
        "rejected_at": row.rejected_at,
        "rejected_by_id": row.rejected_by_id,
        "cancelled_at": row.cancelled_at,
        "cancelled_by_id": row.cancelled_by_id,
        "checked_in_at": checked_in_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


async def application_checked_in_at(db: AsyncSession, row: ExamSaleApplication):
    if not row.ticket_order_id:
        return None
    order = await db.get(TicketOrder, int(row.ticket_order_id))
    return order.checked_in_at if order is not None else None


async def _active_application(
    db: AsyncSession, *, student_id: int, course_id: int, exam_id: int
) -> ExamSaleApplication | None:
    return await db.scalar(
        select(ExamSaleApplication).where(
            ExamSaleApplication.student_id == int(student_id),
            ExamSaleApplication.course_id == int(course_id),
            ExamSaleApplication.exam_id == int(exam_id),
            ExamSaleApplication.status.in_(ACTIVE_STATUSES),
        )
    )


async def create_application(
    db: AsyncSession,
    *,
    listing_id: int,
    user: User,
    student: Student,
) -> ExamSaleApplication:
    if user.role != UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Müraciət yalnız şagird üçündür")
    listing = await db.get(CourseExamListing, int(listing_id))
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing tapılmadı")
    if not listing.is_active:
        raise HTTPException(status_code=400, detail="Listing deaktivdir")
    exam = await assert_listing_sellable(db, listing)
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")
    if int(student.grade_level) != int(exam.grade_level):
        raise HTTPException(status_code=400, detail="İmtahan şagirdin sinfinə uyğun deyil")
    await acquire_student_exam_lock(db, int(student.id), int(exam.id))
    await lock_student_exam_applications(db, student_id=int(student.id), exam_id=int(exam.id))
    if await find_confirmed_application(db, student_id=int(student.id), exam_id=int(exam.id)):
        raise HTTPException(
            status_code=409,
            detail="Bu imtahan üçün artıq təsdiqlənmiş müraciət var",
        )
    if await find_active_exam_order(db, student_id=int(student.id), exam_id=int(exam.id)):
        raise HTTPException(
            status_code=409,
            detail="Bu imtahan üçün artıq aktiv bilet var",
        )
    existing = await _active_application(
        db,
        student_id=int(student.id),
        course_id=int(listing.course_id),
        exam_id=int(exam.id),
    )
    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail="Bu kurs və imtahan üçün aktiv müraciət artıq var",
        )
    grades = await list_grade_prices(db, int(listing.id))
    price, _src = resolve_listing_price(
        float(listing.default_price_amount or 0), grades, int(student.grade_level)
    )
    now = datetime.utcnow()
    row = ExamSaleApplication(
        listing_id=int(listing.id),
        course_id=int(listing.course_id),
        catalog_item_id=int(listing.catalog_item_id) if listing.catalog_item_id else None,
        exam_id=int(exam.id),
        user_id=int(user.id),
        student_id=int(student.id),
        student_full_name=(student.full_name or user.full_name or "").strip() or "Şagird",
        fin_code=(user.fin_code or None),
        grade_level=int(student.grade_level),
        price_amount=float(price),
        currency=listing.currency or "AZN",
        status=ExamSaleApplicationStatus.PENDING.value,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail="Bu kurs və imtahan üçün aktiv müraciət artıq var",
        ) from exc
    return row


async def lock_application(db: AsyncSession, application_id: int) -> ExamSaleApplication:
    row = await db.scalar(
        select(ExamSaleApplication)
        .where(ExamSaleApplication.id == int(application_id))
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    return row


async def _ensure_b2c_ticket(
    db: AsyncSession, *, course_id: int, exam: Exam, price_amount: float, currency: str
) -> ExamTicket:
    """Mövcud kurs+imtahan biletini tapır; yoxdursa yaradır. Qiyməti dəyişmir, resale tələb etmir."""
    if not exam.is_active:
        raise HTTPException(status_code=400, detail="İmtahan aktiv deyil")
    if exam_has_ended(exam):
        raise HTTPException(status_code=400, detail="İmtahan bitib")
    ticket = await find_course_exam_ticket(db, course_id, int(exam.id))
    if ticket is not None:
        return ticket
    ticket = ExamTicket(
        course_id=int(course_id),
        exam_id=int(exam.id),
        title=f"{exam.title} — bilet",
        price_amount=float(price_amount or 0),
        currency=currency or "AZN",
        quota=exam.seat_quota if exam.course_id is None else exam.seat_quota,
        is_active=True,
    )
    db.add(ticket)
    await db.flush()
    return ticket


async def issue_b2c_ticket_order(
    db: AsyncSession,
    *,
    application: ExamSaleApplication,
    actor: User,
) -> TicketOrder:
    exam = await db.get(Exam, int(application.exam_id))
    if exam is None:
        raise HTTPException(status_code=400, detail="İmtahan tapılmadı")
    student = await db.get(Student, int(application.student_id))
    user = await db.get(User, int(application.user_id))
    if student is None or user is None:
        raise HTTPException(status_code=400, detail="Şagird tapılmadı")
    ticket = await _ensure_b2c_ticket(
        db,
        course_id=int(application.course_id),
        exam=exam,
        price_amount=float(application.price_amount or 0),
        currency=application.currency or "AZN",
    )
    now = datetime.utcnow()
    confirmed = await confirmed_count_for_ticket(db, int(ticket.id))
    if not ticket_on_sale(ticket, now=now, confirmed_count=confirmed):
        raise HTTPException(status_code=400, detail="Bilet satışda deyil və ya kontingent dolub")
    if exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, 1)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    await guard_student_exam_participation(
        db,
        student_id=int(student.id),
        exam_id=int(exam.id),
        ticket_id=int(ticket.id),
    )
    unit = round(max(0.0, float(application.price_amount or 0)), 2)
    list_p = round(max(0.0, float(await course_list_price(db, exam, int(application.course_id)) or 0)), 2)
    if list_p > 0:
        platform_amt = round(min(unit, list_p), 2)
        course_amt = round(max(0.0, unit - list_p), 2)
    else:
        platform_amt = 0.0
        course_amt = unit
    order = TicketOrder(
        ticket_id=int(ticket.id),
        buyer_name=application.student_full_name,
        buyer_email=str(user.email or f"student-{user.id}@exam-sale.local"),
        buyer_phone=user.phone,
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        notes=f"course_exam_b2c application #{application.id}",
        student_id=int(student.id),
        payment_method=B2C_PAYMENT_METHOD,
        cashier_name=actor.full_name,
        cashier_user_id=actor.id,
        created_at=now,
        language_section=exam.language_section or student.language_section,
        foreign_language=student.foreign_language,
        sale_exam_type=None,
        unit_price_amount=unit,
        list_price_amount=list_p,
        platform_amount=platform_amt,
        course_amount=course_amt,
        currency=application.currency or "AZN",
        idempotency_key=f"course_exam_b2c:{application.id}",
    )
    db.add(order)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Bu müraciət üçün bilet artıq yaradılıb") from exc
    await credit_ticket_sale(
        db,
        course_id=int(application.course_id),
        order_id=int(order.id),
        amount_cents=amount_to_cents(course_amt),
        created_by=int(actor.id),
        note=f"Şagird müraciəti #{application.id}: {exam.title}",
    )
    application.ticket_id = int(ticket.id)
    application.ticket_order_id = int(order.id)
    return order


async def confirm_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
) -> ExamSaleApplication:
    preview = await db.get(ExamSaleApplication, int(application_id))
    if preview is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    await acquire_student_exam_lock(db, int(preview.student_id), int(preview.exam_id))
    locked = await lock_student_exam_applications(
        db, student_id=int(preview.student_id), exam_id=int(preview.exam_id)
    )
    row = next((item for item in locked if int(item.id) == int(application_id)), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    if row.status == ExamSaleApplicationStatus.CONFIRMED.value and row.ticket_order_id:
        return row
    if row.status != ExamSaleApplicationStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız pending müraciət təsdiqlənə bilər")
    other_confirmed = next(
        (
            item
            for item in locked
            if int(item.id) != int(row.id)
            and item.status == ExamSaleApplicationStatus.CONFIRMED.value
        ),
        None,
    )
    if other_confirmed is not None:
        raise HTTPException(
            status_code=409,
            detail="Bu imtahan üçün başqa kurs müraciəti artıq təsdiqlənib",
        )
    listing = await db.get(CourseExamListing, int(row.listing_id))
    if listing is None or not listing.is_active:
        raise HTTPException(status_code=400, detail="Listing aktiv deyil")
    if int(listing.course_id) != int(row.course_id) or int(listing.exam_id) != int(row.exam_id):
        raise HTTPException(status_code=400, detail="Listing müraciətlə uyğun deyil")
    await assert_listing_sellable(db, listing)
    await issue_b2c_ticket_order(db, application=row, actor=actor)
    now = datetime.utcnow()
    row.status = ExamSaleApplicationStatus.CONFIRMED.value
    row.confirmed_at = now
    row.confirmed_by_id = int(actor.id)
    row.updated_at = now
    for other in locked:
        if int(other.id) == int(row.id):
            continue
        if other.status != ExamSaleApplicationStatus.PENDING.value:
            continue
        other.status = ExamSaleApplicationStatus.CANCELLED.value
        other.cancelled_at = now
        other.cancelled_by_id = int(actor.id)
        other.cancel_reason = AUTO_CANCEL_REASON
        other.updated_at = now
    await db.flush()
    return row


async def reject_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
    reason: str | None = None,
) -> ExamSaleApplication:
    row = await _lock_application_in_exam(db, application_id)
    if row.status != ExamSaleApplicationStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız pending müraciət rədd edilə bilər")
    now = datetime.utcnow()
    row.status = ExamSaleApplicationStatus.REJECTED.value
    row.rejected_at = now
    row.rejected_by_id = int(actor.id)
    row.reject_reason = (reason or "").strip() or None
    row.updated_at = now
    await db.flush()
    return row


async def _lock_application_in_exam(db: AsyncSession, application_id: int) -> ExamSaleApplication:
    preview = await db.get(ExamSaleApplication, int(application_id))
    if preview is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    await acquire_student_exam_lock(db, int(preview.student_id), int(preview.exam_id))
    locked = await lock_student_exam_applications(
        db, student_id=int(preview.student_id), exam_id=int(preview.exam_id)
    )
    row = next((item for item in locked if int(item.id) == int(application_id)), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Müraciət tapılmadı")
    return row


async def cancel_pending_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
    reason: str | None = None,
) -> ExamSaleApplication:
    row = await _lock_application_in_exam(db, application_id)
    if row.status == ExamSaleApplicationStatus.CONFIRMED.value:
        raise HTTPException(
            status_code=409,
            detail="Təsdiqlənmiş müraciətin ləğvi ayrıca əməliyyatdır",
        )
    if row.status != ExamSaleApplicationStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız pending müraciət ləğv edilə bilər")
    now = datetime.utcnow()
    row.status = ExamSaleApplicationStatus.CANCELLED.value
    row.cancelled_at = now
    row.cancelled_by_id = int(actor.id)
    row.cancel_reason = (reason or "").strip() or None
    row.updated_at = now
    await db.flush()
    return row


async def cancel_confirmed_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
    reason: str | None = None,
) -> ExamSaleApplication:
    if actor.role not in _STAFF_CANCEL_ROLES:
        raise HTTPException(status_code=403, detail="Təsdiqlənmiş müraciəti şagird ləğv edə bilməz")
    row = await _lock_application_in_exam(db, application_id)
    if row.status != ExamSaleApplicationStatus.CONFIRMED.value:
        raise HTTPException(status_code=409, detail="Yalnız təsdiqlənmiş müraciət bu yolla ləğv edilə bilər")
    order = None
    if row.ticket_order_id:
        # Advisory artıq _lock_application_in_exam-də götürülüb; yalnız order kilidi.
        order = await lock_ticket_order(db, int(row.ticket_order_id))
    if order is not None and order.checked_in_at is not None:
        raise HTTPException(status_code=409, detail="Check-in olmuş bilet ləğv edilə bilməz")
    if order is not None and order.payment_method != B2C_PAYMENT_METHOD:
        raise HTTPException(status_code=409, detail="Bu müraciətin bileti B2C sifarişi deyil")
    now = datetime.utcnow()
    if order is not None and order.status != TicketOrderStatus.CANCELLED:
        order.status = TicketOrderStatus.CANCELLED
        await refund_ticket_sale(
            db,
            course_id=int(row.course_id),
            order_id=int(order.id),
            amount_cents=amount_to_cents(float(order.course_amount or 0)),
            created_by=int(actor.id),
            note=f"B2C müraciət ləğvi #{row.id}",
        )
    row.status = ExamSaleApplicationStatus.CANCELLED.value
    row.cancelled_at = now
    row.cancelled_by_id = int(actor.id)
    row.cancel_reason = (reason or "").strip() or None
    row.updated_at = now
    await db.flush()
    return row


async def list_course_applications(
    db: AsyncSession, course_id: int, *, status: str | None = None
) -> list[ExamSaleApplication]:
    q = (
        select(ExamSaleApplication)
        .where(ExamSaleApplication.course_id == int(course_id))
        .order_by(ExamSaleApplication.id.desc())
    )
    if status:
        q = q.where(ExamSaleApplication.status == status)
    return list((await db.scalars(q)).all())


async def list_student_applications(db: AsyncSession, user_id: int) -> list[ExamSaleApplication]:
    rows = (
        await db.scalars(
            select(ExamSaleApplication)
            .where(ExamSaleApplication.user_id == int(user_id))
            .order_by(ExamSaleApplication.id.desc())
        )
    ).all()
    return list(rows)


async def list_confirmed_participants(
    db: AsyncSession, course_id: int, *, exam_id: int | None = None
) -> list[ExamSaleApplication]:
    q = (
        select(ExamSaleApplication)
        .where(
            ExamSaleApplication.course_id == int(course_id),
            ExamSaleApplication.status == ExamSaleApplicationStatus.CONFIRMED.value,
        )
        .order_by(ExamSaleApplication.exam_id, ExamSaleApplication.id)
    )
    if exam_id is not None:
        q = q.where(ExamSaleApplication.exam_id == int(exam_id))
    return list((await db.scalars(q)).all())
