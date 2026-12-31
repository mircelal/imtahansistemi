"""Administratorun kursa verdiyi ödənişsiz bilet icazəsi."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, ExamTicket, TicketOrder, TicketOrderStatus, User, UserRole

FREE_PAYMENT_METHOD = "free"


async def course_free_tickets_used(db: AsyncSession, course_id: int) -> int:
    """Menecerin verdiyi təsdiqlənmiş ödənişsiz biletlər. Administratorun birbaşa verdiyi sayılmır."""
    used = await db.scalar(
        select(func.count())
        .select_from(TicketOrder)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .outerjoin(User, User.id == TicketOrder.cashier_user_id)
        .where(
            ExamTicket.course_id == course_id,
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
            TicketOrder.payment_method == FREE_PAYMENT_METHOD,
            or_(User.role == UserRole.MANAGER, TicketOrder.cashier_user_id.is_(None)),
        )
    )
    return int(used or 0)


async def free_ticket_allowance(db: AsyncSession, course: Course) -> dict:
    quota = max(0, int(course.free_ticket_quota or 0))
    used = await course_free_tickets_used(db, course.id)
    return {
        "course_id": course.id,
        "course_name": course.name,
        "quota": quota,
        "used": used,
        "remaining": max(0, quota - used),
    }


async def assert_manager_free_ticket_quota(db: AsyncSession, course_id: int, cashier: User) -> None:
    if cashier.role == UserRole.ADMIN:
        return
    course = await db.scalar(select(Course).where(Course.id == course_id).with_for_update())
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    allowance = await free_ticket_allowance(db, course)
    if allowance["quota"] <= 0:
        raise HTTPException(status_code=403, detail="Administrator bu kursa ödənişsiz bilet icazəsi verməyib")
    if allowance["remaining"] <= 0:
        raise HTTPException(status_code=400, detail="Bu kursun ödənişsiz bilet icazəsi bitib")
