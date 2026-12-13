"""Kurs icazələri, platform imtahan qrantları və skan tarifi sırası."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseExamGrant, CourseOperator, Exam, User, UserRole


async def get_course_exam_grant(
    db: AsyncSession, *, course_id: int, exam_id: int
) -> CourseExamGrant | None:
    return await db.scalar(
        select(CourseExamGrant).where(
            CourseExamGrant.course_id == course_id,
            CourseExamGrant.exam_id == exam_id,
        )
    )


async def course_has_platform_check_grant(db: AsyncSession, course_id: int, exam_id: int) -> bool:
    grant = await get_course_exam_grant(db, course_id=course_id, exam_id=exam_id)
    return bool(grant and grant.can_check)


async def user_course_ids_for_staff(db: AsyncSession, user: User) -> list[int]:
    if user.role == UserRole.ADMIN:
        return []
    if user.role == UserRole.MANAGER:
        rows = (await db.scalars(select(Course.id).where(Course.manager_id == user.id))).all()
        return [int(x) for x in rows]
    if user.role == UserRole.OPERATOR:
        rows = (
            await db.scalars(
                select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
            )
        ).all()
        return [int(x) for x in rows]
    return []


async def resolve_billing_course_for_user_exam(
    db: AsyncSession, user: User, exam: Exam
) -> int | None:
    """
    Skan debiti üçün kurs.
    Öz imtahanı → exam.course_id.
    Platform + admin → None (pulsuz).
    Platform + kurs heyəti → qrantlı kurs (birincisi).
    """
    if exam.course_id is not None:
        return int(exam.course_id)
    if user.role == UserRole.ADMIN:
        return None
    course_ids = await user_course_ids_for_staff(db, user)
    if not course_ids:
        return None
    grants = (
        await db.scalars(
            select(CourseExamGrant).where(
                CourseExamGrant.exam_id == exam.id,
                CourseExamGrant.course_id.in_(course_ids),
                CourseExamGrant.can_check.is_(True),
            )
        )
    ).all()
    if not grants:
        return None
    return int(grants[0].course_id)


async def assert_course_can_check_exam(db: AsyncSession, user: User, exam: Exam) -> None:
    """Skan / yoxlama yazısı — admin həmişə; kurs üçün bayraq və ya qrant."""
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Skan icazəsi yoxdur")
    if exam.course_id is not None:
        course = await db.get(Course, exam.course_id)
        if course is None:
            raise HTTPException(status_code=404, detail="Kurs tapılmadı")
        if not bool(getattr(course, "can_check_answers", True)):
            raise HTTPException(
                status_code=403,
                detail="Bu kursun cavab yoxlaması icazəsi yoxdur — administratorla əlaqə saxlayın",
            )
        return
    # Platform exam
    course_ids = await user_course_ids_for_staff(db, user)
    if not course_ids:
        if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
            return
        raise HTTPException(status_code=403, detail="Bu imtahanı yoxlamaq icazəniz yoxdur")
    ok = await db.scalar(
        select(CourseExamGrant.id).where(
            CourseExamGrant.exam_id == exam.id,
            CourseExamGrant.course_id.in_(course_ids),
            CourseExamGrant.can_check.is_(True),
        )
    )
    if ok is None:
        if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
            return
        raise HTTPException(
            status_code=403,
            detail="Bu ümumi imtahan üçün kursa yoxlama icazəsi verilməyib",
        )


async def assert_course_can_design(db: AsyncSession, course_id: int, user: User) -> None:
    if user.role == UserRole.ADMIN:
        return
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    if not bool(getattr(course, "can_design_sheets", True)):
        raise HTTPException(
            status_code=403,
            detail="Bu kursun cavab kartı dizaynı icazəsi yoxdur — administrator hazır kart təyin edə bilər",
        )


async def user_may_access_platform_exam_for_check(
    db: AsyncSession, user: User, exam: Exam
) -> bool:
    """Platform imtahanına kurs heyəti qrantla oxuya bilər (məzmun yazısı yox)."""
    if exam.course_id is not None:
        return False
    if user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
        return True
    course_ids = await user_course_ids_for_staff(db, user)
    if not course_ids:
        return False
    ok = await db.scalar(
        select(CourseExamGrant.id).where(
            CourseExamGrant.exam_id == exam.id,
            CourseExamGrant.course_id.in_(course_ids),
            CourseExamGrant.can_check.is_(True),
        )
    )
    return ok is not None


def get_course_exam_grant_sync(db, *, course_id: int, exam_id: int) -> CourseExamGrant | None:
    return db.scalar(
        select(CourseExamGrant).where(
            CourseExamGrant.course_id == course_id,
            CourseExamGrant.exam_id == exam_id,
        )
    )


def resolve_billing_course_sync(db, exam: Exam, operator_id: int | None) -> int | None:
    """Worker: debit üçün kurs. Admin operator → platformda pulsuz."""
    if exam.course_id is not None:
        return int(exam.course_id)
    if operator_id is None:
        return None
    user = db.get(User, operator_id)
    if user is None or user.role == UserRole.ADMIN:
        return None
    course_ids: list[int] = []
    if user.role == UserRole.MANAGER:
        course_ids = list(db.scalars(select(Course.id).where(Course.manager_id == user.id)).all())
    elif user.role == UserRole.OPERATOR:
        course_ids = list(
            db.scalars(
                select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
            ).all()
        )
    if not course_ids:
        return None
    grant = db.scalar(
        select(CourseExamGrant).where(
            CourseExamGrant.exam_id == exam.id,
            CourseExamGrant.course_id.in_(course_ids),
            CourseExamGrant.can_check.is_(True),
        )
    )
    if grant is None:
        return None
    return int(grant.course_id)
