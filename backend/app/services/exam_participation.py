"""Şagird + imtahan üzrə vahid iştirak kilidi. B2C və kassa eyni sıranı istifadə edir.

Kilid ardıcıllığı (bütün uyğun axınlar):
1. PaymentIntent varsa — əvvəl intent FOR UPDATE (yalnız ödəniş axını).
2. Şagird + imtahan advisory lock.
3. B2C müraciət sətirləri id sırası ilə FOR UPDATE.
4. TicketOrder FOR UPDATE.
5. Sonra status dəyişiklikləri.
"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    ExamSaleApplication,
    ExamTicket,
    PaymentIntent,
    TicketOrder,
    TicketOrderStatus,
)

B2C_PAYMENT_METHOD = "course_exam_b2c"
AUTO_CANCEL_REASON = "Eyni imtahan üzrə başqa kurs müraciəti təsdiqləndi"
MANUAL_REVIEW_STATUS = "needs_manual_review"
_TICKET_LOCK_SPACE = 1_000_000_000


def _dialect_name(db: AsyncSession) -> str | None:
    try:
        bind = db.get_bind()
    except Exception:
        return None
    name = getattr(getattr(bind, "dialect", None), "name", None)
    return name if isinstance(name, str) else None


def participation_lock_keys(
    student_id: int, exam_id: int | None, *, ticket_id: int | None = None
) -> tuple[int, int]:
    """Advisory lock açarı: imtahan varsa exam_id, yoxdursa mənfi bilet fəzası."""
    if exam_id is not None:
        return int(student_id), int(exam_id)
    return int(student_id), -(_TICKET_LOCK_SPACE + abs(int(ticket_id or 0)))


async def acquire_student_exam_lock(
    db: AsyncSession,
    student_id: int | None,
    exam_id: int | None,
    *,
    ticket_id: int | None = None,
) -> None:
    """PostgreSQL transaction advisory lock. Digər dialektlərdə no-op."""
    if student_id is None:
        return
    if _dialect_name(db) != "postgresql":
        return
    k1, k2 = participation_lock_keys(int(student_id), exam_id, ticket_id=ticket_id)
    await db.execute(text("SELECT pg_advisory_xact_lock(:k1, :k2)"), {"k1": k1, "k2": k2})


async def lock_student_exam_applications(
    db: AsyncSession, *, student_id: int, exam_id: int
) -> list[ExamSaleApplication]:
    rows = (
        await db.scalars(
            select(ExamSaleApplication)
            .where(
                ExamSaleApplication.student_id == int(student_id),
                ExamSaleApplication.exam_id == int(exam_id),
            )
            .order_by(ExamSaleApplication.id)
            .with_for_update()
        )
    ).all()
    return list(rows)


async def lock_ticket_order(db: AsyncSession, order_id: int) -> TicketOrder | None:
    return await db.scalar(
        select(TicketOrder).where(TicketOrder.id == int(order_id)).with_for_update()
    )


async def lock_payment_intent(db: AsyncSession, intent_id: int) -> PaymentIntent | None:
    return await db.scalar(
        select(PaymentIntent).where(PaymentIntent.id == int(intent_id)).with_for_update()
    )


async def lock_order_for_student_exam(
    db: AsyncSession,
    *,
    order_id: int,
    student_id: int | None,
    exam_id: int | None,
    ticket_id: int | None = None,
) -> TicketOrder | None:
    """Advisory lock (şagird varsa), sonra sifariş FOR UPDATE."""
    await acquire_student_exam_lock(db, student_id, exam_id, ticket_id=ticket_id)
    return await lock_ticket_order(db, order_id)


async def find_active_exam_order(
    db: AsyncSession, *, student_id: int, exam_id: int | None, ticket_id: int | None = None
) -> int | None:
    statuses = (TicketOrderStatus.PENDING, TicketOrderStatus.CONFIRMED)
    if exam_id is not None:
        ticket_ids = (
            await db.scalars(select(ExamTicket.id).where(ExamTicket.exam_id == int(exam_id)))
        ).all()
        if not ticket_ids:
            return None
        return await db.scalar(
            select(TicketOrder.id).where(
                TicketOrder.ticket_id.in_(list(ticket_ids)),
                TicketOrder.student_id == int(student_id),
                TicketOrder.status.in_(statuses),
            )
        )
    if ticket_id is None:
        return None
    return await db.scalar(
        select(TicketOrder.id).where(
            TicketOrder.ticket_id == int(ticket_id),
            TicketOrder.student_id == int(student_id),
            TicketOrder.status.in_(statuses),
        )
    )


async def find_confirmed_application(
    db: AsyncSession, *, student_id: int, exam_id: int
) -> ExamSaleApplication | None:
    return await db.scalar(
        select(ExamSaleApplication).where(
            ExamSaleApplication.student_id == int(student_id),
            ExamSaleApplication.exam_id == int(exam_id),
            ExamSaleApplication.status == "confirmed",
        )
    )


async def guard_student_exam_participation(
    db: AsyncSession,
    *,
    student_id: int | None,
    exam_id: int | None,
    ticket_id: int | None = None,
    ignore_order_id: int | None = None,
) -> None:
    """Kilid + aktiv sifariş yoxlaması. Kassa və B2C eyni funksiyanı çağırır."""
    if student_id is None:
        return
    await acquire_student_exam_lock(db, int(student_id), exam_id, ticket_id=ticket_id)
    if exam_id is not None:
        confirmed = await find_confirmed_application(
            db, student_id=int(student_id), exam_id=int(exam_id)
        )
        if confirmed is not None and (
            ignore_order_id is None
            or confirmed.ticket_order_id is None
            or int(confirmed.ticket_order_id) != int(ignore_order_id)
        ):
            raise HTTPException(
                status_code=400,
                detail="Bu FIN üçün bu imtahana artıq bilet sifarişi var",
            )
    existing = await find_active_exam_order(
        db, student_id=int(student_id), exam_id=exam_id, ticket_id=ticket_id
    )
    if existing is not None and (ignore_order_id is None or int(existing) != int(ignore_order_id)):
        raise HTTPException(
            status_code=400,
            detail="Bu FIN üçün bu imtahana artıq bilet sifarişi var",
        )
