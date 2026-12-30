"""Kurs icazələri, platform imtahan qrantları və skan tarifi sırası."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseExamGrant, CourseOperator, Exam, User, UserRole
from app.services.course_menu import effective_operator_menu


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
    from app.services.course_sale_access import check_course_ids

    ids = await check_course_ids(db, user, exam)
    return ids[0] if ids else None


async def _assert_operator_menu_allows(
    db: AsyncSession, *, course: Course, user: User, key: str, detail: str
) -> None:
    if user.role != UserRole.OPERATOR:
        return
    link = await db.scalar(
        select(CourseOperator).where(
            CourseOperator.course_id == course.id,
            CourseOperator.operator_user_id == user.id,
        )
    )
    if link is None or link.menu_permissions is None:
        return
    if key not in effective_operator_menu(course.menu_permissions, link.menu_permissions):
        raise HTTPException(status_code=403, detail=detail)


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
        await _assert_operator_menu_allows(
            db, course=course, user=user, key="scan", detail="Bu operator üçün skan icazəsi açılmayıb"
        )
        return
    # Platform exam
    course_ids = await user_course_ids_for_staff(db, user)
    if not course_ids:
        if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
            return
        raise HTTPException(status_code=403, detail="Bu imtahanı yoxlamaq icazəniz yoxdur")
    from app.services.course_sale_access import check_course_ids, staff_menus

    if await check_course_ids(db, user, exam):
        return
    if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
        return
    menus = await staff_menus(db, user)
    if not any("scan" in m for m in menus.values()):
        raise HTTPException(status_code=403, detail="Skan menyusu sizin üçün açılmayıb")
    raise HTTPException(
        status_code=403,
        detail="Bu imtahan kursa satışa açılmayıb və ya yoxlama icazəsi bağlıdır",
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
    await _assert_operator_menu_allows(
        db,
        course=course,
        user=user,
        key="answer_sheet",
        detail="Bu operator üçün cavab vərəqi icazəsi açılmayıb",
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
    from app.services.course_sale_access import check_course_ids

    return bool(await check_course_ids(db, user, exam))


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
    from app.services.course_sale_access import check_course_ids_sync, course_can_check_sync, staff_menus_sync

    ids = check_course_ids_sync(db, user, exam)
    if ids:
        return ids[0]
    # Menyu emal zamanı bağlansa da ödəniş həmin kursa yazılır.
    menus = staff_menus_sync(db, user)
    for cid in menus:
        if course_can_check_sync(db, exam, cid):
            return cid
    return next(iter(menus), None)
