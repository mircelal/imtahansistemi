"""Satış növündən gələn kurs hüquqları: yoxlama, PDF kitabça və skan qiyməti.

Administratorun menyu icazələri həmişə üstündür — satış növü bağlı menyunu açmır.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import or_, select

from app.models.entities import (
    Course,
    CourseExamGrant,
    CourseOperator,
    Exam,
    ExamSession,
    ExamSessionCourse,
    ExamTicket,
    User,
    UserRole,
)
from app.services.course_menu import effective_operator_menu

SALE_MODES = ("ticket", "pdf_and_scan", "scan_only")
CHECK_BLOCKED_KEY = "_course_check_blocked"


@dataclass(frozen=True)
class SaleAccess:
    mode: str
    explicit: bool  # satış növü «Satış»da açıq seçilib
    scan_cents: int | None
    check_blocked: bool = False

    @property
    def pdf_allowed(self) -> bool:
        return self.mode == "pdf_and_scan" or not self.explicit

    @property
    def ticket_required(self) -> bool:
        return self.mode == "ticket"


def _num(v: Any) -> float:
    try:
        return max(0.0, float(v or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _cents(v: float) -> int:
    return max(0, round(v * 100))


def infer_course_mode(per_ticket: float | None, per_scan: float | None) -> str:
    if per_ticket is None and per_scan is None:
        return "session_default"
    t, s = float(per_ticket or 0.0), float(per_scan or 0.0)
    if t > 0 and s > 0:
        return "pdf_and_scan"
    if s > 0 and t <= 0:
        return "scan_only"
    if t > 0 and s <= 0:
        return "ticket"
    if per_scan is not None and per_ticket is None:
        return "scan_only"
    if per_ticket is not None and per_scan is None:
        return "ticket"
    return "pdf_and_scan"


def _matrix(session: Any) -> dict:
    cm = getattr(session, "capacity_matrix", None)
    return cm if isinstance(cm, dict) else {}


def blocked_course_ids(session: Any) -> set[int]:
    raw = _matrix(session).get(CHECK_BLOCKED_KEY)
    out: set[int] = set()
    for v in raw if isinstance(raw, list) else []:
        try:
            out.add(int(v))
        except (TypeError, ValueError):
            continue
    return out


def write_blocked_course_ids(session: ExamSession, ids: set[int]) -> None:
    cm = dict(_matrix(session))
    if ids:
        cm[CHECK_BLOCKED_KEY] = sorted(int(i) for i in ids)
    else:
        cm.pop(CHECK_BLOCKED_KEY, None)
    session.capacity_matrix = cm


def compute_sale_access(session: Any, rows: list[Any], course_id: int) -> SaleAccess | None:
    """Kursun bu sessiyadakı satış növü; satışa açılmayıbsa None."""
    if session is None or getattr(session, "course_id", None) is not None:
        return None
    row = next((r for r in rows if int(r.course_id) == int(course_id)), None)
    if rows and row is None:
        return None
    cm = _matrix(session)
    plan = cm.get("_sales_fee_plan") if isinstance(cm.get("_sales_fee_plan"), dict) else None
    plan_mode = str((plan or {}).get("mode") or "ticket")
    if plan_mode not in SALE_MODES:
        plan_mode = "ticket"
    plan_scan = _num((plan or {}).get("per_scan_amount"))
    if plan_mode == "pdf_and_scan" and plan_scan <= 0:
        plan_scan = _num((plan or {}).get("per_ticket_amount"))
    if row is None and plan is None and not getattr(session, "resale_enabled", False):
        return None

    mode, explicit, scan = plan_mode, plan is not None, plan_scan
    if row is not None:
        stored = cm.get("_course_sale_modes")
        own = stored.get(str(int(course_id))) if isinstance(stored, dict) else None
        pt, ps = row.per_ticket_amount, row.per_scan_amount
        if own not in SALE_MODES:
            own = infer_course_mode(pt, ps)
        if own in SALE_MODES:
            mode, explicit = own, True
            if ps is not None:
                scan = _num(ps)
            elif _num(pt) > 0:
                scan = _num(pt)
    blocked = int(course_id) in blocked_course_ids(session)
    if mode == "ticket":
        return SaleAccess(mode, explicit, 0, blocked)
    return SaleAccess(mode, explicit, _cents(scan), blocked)


def _is_session_exam(exam: Any) -> bool:
    return (
        exam is not None
        and getattr(exam, "course_id", None) is None
        and getattr(exam, "session_id", None) is not None
    )


def _rows_q(session_id: int):
    return select(ExamSessionCourse).where(ExamSessionCourse.session_id == int(session_id))


async def sale_access(db, exam: Any, course_id: int) -> SaleAccess | None:
    if not _is_session_exam(exam):
        return None
    session = await db.get(ExamSession, int(exam.session_id))
    rows = list((await db.scalars(_rows_q(exam.session_id))).all())
    return compute_sale_access(session, rows, course_id)


def sale_access_sync(db, exam: Any, course_id: int) -> SaleAccess | None:
    if not _is_session_exam(exam):
        return None
    session = db.get(ExamSession, int(exam.session_id))
    rows = list(db.scalars(_rows_q(exam.session_id)).all())
    return compute_sale_access(session, rows, course_id)


async def sale_access_map(db, exams: list[Exam], course_id: int) -> dict[int, SaleAccess]:
    sids = {int(e.session_id) for e in exams if _is_session_exam(e)}
    if not sids:
        return {}
    sessions = {int(s.id): s for s in (await db.scalars(select(ExamSession).where(ExamSession.id.in_(sids)))).all()}
    rows: dict[int, list] = {}
    for r in (await db.scalars(select(ExamSessionCourse).where(ExamSessionCourse.session_id.in_(sids)))).all():
        rows.setdefault(int(r.session_id), []).append(r)
    out: dict[int, SaleAccess] = {}
    for e in exams:
        if _is_session_exam(e):
            acc = compute_sale_access(sessions.get(int(e.session_id)), rows.get(int(e.session_id), []), course_id)
            if acc is not None:
                out[int(e.id)] = acc
    return out


def check_allowed(exam: Any, acc: SaleAccess | None, grant: Any) -> bool:
    if acc is not None and acc.check_blocked:
        return False
    if grant is not None and grant.can_check:
        return True
    if acc is None or not getattr(exam, "is_active", True):
        return False
    return (getattr(exam, "delivery_mode", None) or "in_person").lower() != "online"


def _grant_q(exam_id: int, course_id: int):
    return select(CourseExamGrant).where(CourseExamGrant.exam_id == exam_id, CourseExamGrant.course_id == course_id)


async def course_can_check(db, exam: Any, course_id: int) -> bool:
    acc = await sale_access(db, exam, course_id)
    grant = await db.scalar(_grant_q(int(exam.id), int(course_id)))
    return check_allowed(exam, acc, grant)


def course_can_check_sync(db, exam: Any, course_id: int) -> bool:
    acc = sale_access_sync(db, exam, course_id)
    grant = db.scalar(_grant_q(int(exam.id), int(course_id)))
    return check_allowed(exam, acc, grant)


def _staff_q(user: User):
    if user.role == UserRole.MANAGER:
        return select(Course).where(Course.manager_id == user.id).order_by(Course.id)
    if user.role == UserRole.OPERATOR:
        return (
            select(Course, CourseOperator.menu_permissions)
            .join(CourseOperator, CourseOperator.course_id == Course.id)
            .where(CourseOperator.operator_user_id == user.id)
            .order_by(Course.id)
        )
    return None


def _menu(course: Course, op_perms: Any = None) -> list[str]:
    return effective_operator_menu(course.menu_permissions, op_perms)


async def staff_menus(db, user: User) -> dict[int, list[str]]:
    """Kurs heyəti: kurs id → administratorun açdığı menyular."""
    q = _staff_q(user)
    if q is None:
        return {}
    if user.role == UserRole.MANAGER:
        return {int(c.id): _menu(c) for c in (await db.scalars(q)).all()}
    return {int(c.id): _menu(c, p) for c, p in (await db.execute(q)).all()}


def staff_menus_sync(db, user: User) -> dict[int, list[str]]:
    q = _staff_q(user)
    if q is None:
        return {}
    if user.role == UserRole.MANAGER:
        return {int(c.id): _menu(c) for c in db.scalars(q).all()}
    return {int(c.id): _menu(c, p) for c, p in db.execute(q).all()}


async def check_course_ids(db, user: User, exam: Any) -> list[int]:
    """Bu ümumi imtahanı yoxlaya bilən kurslar: skan menyusu açıq + satış/icazə."""
    menus = await staff_menus(db, user)
    return [cid for cid, m in menus.items() if "scan" in m and await course_can_check(db, exam, cid)]


def check_course_ids_sync(db, user: User, exam: Any) -> list[int]:
    menus = staff_menus_sync(db, user)
    return [cid for cid, m in menus.items() if "scan" in m and course_can_check_sync(db, exam, cid)]


def staff_user_ids_q(course_ids: list[int]):
    """Bu kursların menecer və operatorları."""
    ids = list(course_ids) or [-1]
    return select(User.id).where(
        User.role.in_((UserRole.MANAGER, UserRole.OPERATOR)),
        or_(
            User.id.in_(select(Course.manager_id).where(Course.id.in_(ids))),
            User.id.in_(select(CourseOperator.operator_user_id).where(CourseOperator.course_id.in_(ids))),
        )
    )


def ticket_holders_q(exam_id: int, course_id: int):
    from app.models.entities import TicketOrder
    from app.services.student_course import ticket_links

    return ticket_links(TicketOrder.student_id).where(
        ExamTicket.exam_id == int(exam_id), ExamTicket.course_id == int(course_id)
    )
