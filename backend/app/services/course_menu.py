"""Kurs heyətinə admin tərəfindən açılan menyu bölmələri."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseOperator, User, UserRole

MENU_KEYS: tuple[str, ...] = (
    "courses",
    "students",
    "ticket_sell",
    "answers",
    "scan",
    "reports",
    "ticket_check",
    "exam_structure",
    "question_booklets",
    "sales",
    "answer_sheet",
    "question_bank",
    "scoring",
    "essay_grading",
    "certificates",
)

_MENU_KEY_SET = frozenset(MENU_KEYS)


def normalize_menu_permissions(raw: object) -> list[str]:
    if not isinstance(raw, (list, tuple, set)):
        return []
    seen = {str(k) for k in raw if str(k) in _MENU_KEY_SET}
    return [k for k in MENU_KEYS if k in seen]


def caps_from_menu(menu_permissions: list[str]) -> dict[str, bool]:
    """Kurs hüquqları menyu icazələrindən gəlir — ayrıca açar yoxdur."""
    perms = set(menu_permissions)
    return {
        "can_create_own_exams": "answers" in perms,
        "can_check_answers": "scan" in perms,
        "can_design_sheets": "answer_sheet" in perms,
    }


def course_allows(course: object, key: str) -> bool:
    return key in normalize_menu_permissions(getattr(course, "menu_permissions", None))


def _staff_courses_stmt(user: User):
    stmt = select(Course).where(Course.is_active.is_(True))
    if user.role == UserRole.MANAGER:
        return stmt.where(Course.manager_id == user.id)
    if user.role == UserRole.OPERATOR:
        return stmt.join(CourseOperator, CourseOperator.course_id == Course.id).where(
            CourseOperator.operator_user_id == user.id
        )
    raise HTTPException(status_code=403, detail="Bu bölmə kurs heyəti üçündür")


async def staff_course_ids(db: AsyncSession, user: User) -> list[int]:
    return [int(c.id) for c in (await db.scalars(_staff_courses_stmt(user))).all()]


async def staff_menu_course(
    db: AsyncSession,
    user: User,
    keys: str | tuple[str, ...],
    course_id: int | None = None,
) -> Course | None:
    """Admin üçün None (platforma). Kurs heyəti üçün menyusu açıq aktiv kurs, yoxdursa 403."""
    if user.role == UserRole.ADMIN:
        return None
    wanted = (keys,) if isinstance(keys, str) else keys
    stmt = _staff_courses_stmt(user)
    if course_id is not None:
        stmt = stmt.where(Course.id == int(course_id))
    for course in (await db.scalars(stmt.order_by(Course.id.asc()))).all():
        if any(course_allows(course, k) for k in wanted):
            return course
    raise HTTPException(status_code=403, detail="Bu menyu kursunuz üçün açılmayıb")


def owner_clause(column, scope_course_id: int | None):
    return column.is_(None) if scope_course_id is None else column == scope_course_id
