"""N2: müraciət, təsdiq, bilet. Kassa/wallet kreditinə toxunmur."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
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
    assert_course_can_list_catalog,
    list_grade_prices,
    resolve_listing_price,
)
from app.services.ticket_helpers import (
    confirmed_count_for_ticket,
    ensure_platform_seat_quota,
    exam_has_ended,
)
from app.services.ticket_pos import (
    _assert_no_duplicate_sale,
    find_course_exam_ticket,
    ticket_on_sale,
)

B2C_PAYMENT_METHOD = "course_exam_b2c"
ACTIVE_STATUSES = (
    ExamSaleApplicationStatus.PENDING.value,
    ExamSaleApplicationStatus.CONFIRMED.value,
)


def application_out_dict(row: ExamSaleApplication, *, include_fin: bool) -> dict:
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
        "ticket_id": row.ticket_id,
        "ticket_order_id": row.ticket_order_id,
        "confirmed_at": row.confirmed_at,
        "confirmed_by_id": row.confirmed_by_id,
        "rejected_at": row.rejected_at,
        "rejected_by_id": row.rejected_by_id,
        "cancelled_at": row.cancelled_at,
        "cancelled_by_id": row.cancelled_by_id,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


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
    _ent, cat = await assert_course_can_list_catalog(
        db, course_id=int(listing.course_id), catalog_item_id=int(listing.catalog_item_id)
    )
    if int(cat.id) != int(listing.catalog_item_id):
        raise HTTPException(status_code=400, detail="Listing kataloq elementi uyğun deyil")
    exam = await db.get(Exam, int(cat.exam_id))
    if exam is None:
        raise HTTPException(status_code=400, detail="İmtahan tapılmadı")
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")
    if int(student.grade_level) != int(cat.grade_level):
        raise HTTPException(status_code=400, detail="İmtahan şagirdin sinfinə uyğun deyil")
    existing = await _active_application(
        db,
        student_id=int(student.id),
        course_id=int(listing.course_id),
        exam_id=int(cat.exam_id),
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
        catalog_item_id=int(listing.catalog_item_id),
        exam_id=int(cat.exam_id),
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
    await _assert_no_duplicate_sale(db, ticket=ticket, student_id=int(student.id))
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
        created_at=now,
        language_section=student.language_section,
        foreign_language=student.foreign_language,
        sale_exam_type=None,
        unit_price_amount=0.0,
        list_price_amount=0.0,
        platform_amount=0.0,
        course_amount=0.0,
        currency=application.currency or "AZN",
        idempotency_key=f"course_exam_b2c:{application.id}",
    )
    db.add(order)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Bu müraciət üçün bilet artıq yaradılıb") from exc
    application.ticket_id = int(ticket.id)
    application.ticket_order_id = int(order.id)
    return order


async def confirm_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
) -> ExamSaleApplication:
    row = await lock_application(db, application_id)
    if row.status == ExamSaleApplicationStatus.CONFIRMED.value and row.ticket_order_id:
        return row
    if row.status != ExamSaleApplicationStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız pending müraciət təsdiqlənə bilər")
    listing = await db.get(CourseExamListing, int(row.listing_id))
    if listing is None or not listing.is_active:
        raise HTTPException(status_code=400, detail="Listing aktiv deyil")
    if int(listing.catalog_item_id) != int(row.catalog_item_id) or int(listing.course_id) != int(
        row.course_id
    ):
        raise HTTPException(status_code=400, detail="Listing müraciətlə uyğun deyil")
    cat = await db.get(BookletCatalogItem, int(row.catalog_item_id))
    if cat is None or int(cat.exam_id) != int(row.exam_id):
        raise HTTPException(status_code=400, detail="Listing imtahanla uyğun deyil")
    await assert_course_can_list_catalog(
        db, course_id=int(row.course_id), catalog_item_id=int(row.catalog_item_id)
    )
    await issue_b2c_ticket_order(db, application=row, actor=actor)
    now = datetime.utcnow()
    row.status = ExamSaleApplicationStatus.CONFIRMED.value
    row.confirmed_at = now
    row.confirmed_by_id = int(actor.id)
    row.updated_at = now
    await db.flush()
    return row


async def reject_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
    reason: str | None = None,
) -> ExamSaleApplication:
    row = await lock_application(db, application_id)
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


async def cancel_pending_application(
    db: AsyncSession,
    *,
    application_id: int,
    actor: User,
) -> ExamSaleApplication:
    row = await lock_application(db, application_id)
    if row.status == ExamSaleApplicationStatus.CONFIRMED.value:
        raise HTTPException(
            status_code=409,
            detail="Təsdiqlənmiş müraciətin ləğvi ayrıca təsdiq tələb edir",
        )
    if row.status != ExamSaleApplicationStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız pending müraciət ləğv edilə bilər")
    now = datetime.utcnow()
    row.status = ExamSaleApplicationStatus.CANCELLED.value
    row.cancelled_at = now
    row.cancelled_by_id = int(actor.id)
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
