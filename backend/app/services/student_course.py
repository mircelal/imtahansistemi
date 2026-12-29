"""Şagird–kurs əlaqəsi yalnız təsdiqlənmiş biletlə yaranır. Student.course_id artıq istifadə olunmur."""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import HTTPException
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseOperator, ExamTicket, Student, TicketOrder, TicketOrderStatus, User, UserRole


def ticket_links(*cols):
    """Təsdiqlənmiş biletlər üzrə sorğu (TicketOrder + ExamTicket)."""
    return (
        select(*cols)
        .select_from(TicketOrder)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .where(TicketOrder.status == TicketOrderStatus.CONFIRMED, TicketOrder.student_id.is_not(None))
        .correlate_except(TicketOrder, ExamTicket)
    )


def _ids(course_ids: int | Iterable[int]) -> list[int]:
    return [int(course_ids)] if isinstance(course_ids, int) else [int(c) for c in course_ids]


def students_of(course_ids: int | Iterable[int]):
    """Bu kurs(lar)dan bilet almış şagirdlər."""
    return Student.id.in_(ticket_links(TicketOrder.student_id).where(ExamTicket.course_id.in_(_ids(course_ids))))


def result_of(course_ids: int | Iterable[int], student_col, exam_col):
    """Nəticə: şagird məhz bu imtahana bu kurs(lar)dan bilet alıb."""
    return exists(
        ticket_links(TicketOrder.id).where(
            ExamTicket.course_id.in_(_ids(course_ids)),
            TicketOrder.student_id == student_col,
            ExamTicket.exam_id == exam_col,
        )
    )


def latest_course_id(student_col, course_ids: int | Iterable[int] | None = None):
    q = ticket_links(ExamTicket.course_id).where(TicketOrder.student_id == student_col)
    if course_ids is not None:
        q = q.where(ExamTicket.course_id.in_(_ids(course_ids)))
    return (
        q
        .order_by(TicketOrder.id.desc())
        .limit(1)
        .scalar_subquery()
    )


async def courses_of_student(db: AsyncSession, student_id: int, exam_id: int | None = None) -> list[int]:
    q = ticket_links(ExamTicket.course_id).where(TicketOrder.student_id == student_id)
    if exam_id is not None:
        q = q.where(ExamTicket.exam_id == exam_id)
    return [int(c) for c in (await db.scalars(q.distinct())).all()]


async def staff_scope(db: AsyncSession, user: User, student_id: int, exam_id: int | None = None) -> list[int] | None:
    """None = admin (məhdudiyyət yoxdur); əks halda işçinin bu şagirdə bilet satmış kursları."""
    if user.role == UserRole.ADMIN:
        return None
    cids = await courses_of_student(db, student_id, exam_id)
    mine: list[int] = []
    if cids and user.role in (UserRole.MANAGER, UserRole.OPERATOR):
        q = select(Course.id).where(Course.id.in_(cids))
        if user.role == UserRole.MANAGER:
            q = q.where(Course.manager_id == user.id)
        else:
            q = q.where(Course.id.in_(select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)))
        mine = [int(c) for c in (await db.scalars(q)).all()]
    if not mine:
        raise HTTPException(status_code=403, detail="Forbidden")
    return mine


NO_ENROLL = "Şagird kursa yalnız bilet aldıqda bağlanır"


def require_account_admin(user: User) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Şagird hesabını yalnız administrator idarə edir")
