"""Kurs paneli dashboard məlumatı."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import students_of
from app.models.entities import (
    Course,
    CourseExamGrant,
    CourseOperator,
    Exam,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
)
from app.schemas.courses import (
    CourseDashboardExamBrief,
    CourseDashboardOut,
    CourseDashboardPlatformExam,
    CourseDashboardStats,
    CourseDashboardTicketBrief,
)
from app.services.course_menu import caps_from_menu, effective_operator_menu, normalize_menu_permissions
from app.services.session_courses import course_list_price, course_may_sell_exam
from app.services.ticket_helpers import enrich_tickets, exam_has_ended, platform_exam_confirmed_totals
from app.services.course_wallet import (
    course_revenue_stats,
    cents_to_amount,
    amount_to_cents,
    estimated_sheets_remaining,
    resolve_scan_price_cents_for_course,
)


def _platform_exam_row(
    pe: Exam,
    *,
    confirmed_total: int,
    course_ticket: ExamTicket | None,
    grant: CourseExamGrant | None,
    list_price_amount: float | None = None,
) -> CourseDashboardPlatformExam:
    seat_remaining = None
    if pe.seat_quota is not None:
        seat_remaining = max(0, pe.seat_quota - confirmed_total)
    return CourseDashboardPlatformExam(
        id=pe.id,
        title=pe.title,
        scheduled_at=pe.scheduled_at,
        venue=pe.venue,
        city=pe.city,
        delivery_mode=pe.delivery_mode,
        seat_quota=pe.seat_quota,
        seat_remaining=seat_remaining,
        has_course_ticket=course_ticket is not None,
        course_ticket_id=course_ticket.id if course_ticket else None,
        list_price_amount=float(
            list_price_amount if list_price_amount is not None else (pe.list_price_amount or 0)
        ),
        list_price_currency=pe.list_price_currency or "AZN",
        resale_enabled=bool(pe.resale_enabled),
        can_check=bool(grant.can_check) if grant else False,
        grant_scan_price_cents=grant.scan_price_cents if grant else None,
    )


async def _load_platform_exams_for_course(
    db: AsyncSession, course_id: int, *, open_only: bool
) -> list[CourseDashboardPlatformExam]:
    """Aktiv, bitməmiş platform imtahanları. open_only=True → yalnız satışa açıqlar."""
    now = datetime.utcnow()
    q = select(Exam).where(Exam.course_id.is_(None), Exam.is_active.is_(True))
    if open_only:
        q = q.where(Exam.resale_enabled.is_(True))
    rows = list(
        (
            await db.scalars(
                q.order_by(Exam.scheduled_at.asc().nullslast(), Exam.id.desc())
            )
        ).all()
    )
    live = [pe for pe in rows if not exam_has_ended(pe, now=now)]
    # Kassada satıla bilənlər əvvəl, sonra digər mövcudlar
    live.sort(key=lambda pe: (0 if pe.resale_enabled else 1, pe.scheduled_at is None, pe.scheduled_at or pe.id, -pe.id))

    course_tickets = (
        await db.scalars(select(ExamTicket).where(ExamTicket.course_id == course_id))
    ).all()
    by_exam = {t.exam_id: t for t in course_tickets if t.exam_id is not None}
    grants = (
        await db.scalars(select(CourseExamGrant).where(CourseExamGrant.course_id == course_id))
    ).all()
    grant_by_exam = {g.exam_id: g for g in grants}

    filtered: list[tuple[Exam, float]] = []
    for pe in live:
        list_p = await course_list_price(db, pe, course_id)
        if open_only:
            if not await course_may_sell_exam(db, pe, course_id):
                continue
            if list_p <= 0 and pe.id not in by_exam:
                continue
        else:
            if (
                (pe.title or "").strip().lower() == "cavab kartı"
                and list_p <= 0
                and pe.id not in by_exam
                and pe.id not in grant_by_exam
            ):
                continue
        filtered.append((pe, list_p))

    need_seats = [pe.id for pe, _lp in filtered if pe.seat_quota is not None]
    confirmed_map = await platform_exam_confirmed_totals(db, need_seats)
    return [
        _platform_exam_row(
            pe,
            confirmed_total=int(confirmed_map.get(pe.id, 0)),
            course_ticket=by_exam.get(pe.id),
            grant=grant_by_exam.get(pe.id),
            list_price_amount=list_p,
        )
        for pe, list_p in filtered
    ]


async def build_course_dashboard(
    db: AsyncSession, course: Course, *, operator_menu_permissions: list[str] | None = None
) -> CourseDashboardOut:
    cid = course.id
    students_count = int(
        await db.scalar(select(func.count()).select_from(Student).where(students_of(cid))) or 0
    )
    operators_count = int(
        await db.scalar(
            select(func.count()).select_from(CourseOperator).where(CourseOperator.course_id == cid)
        )
        or 0
    )
    exams_own = (
        await db.scalars(
            select(Exam).where(Exam.course_id == cid).order_by(Exam.scheduled_at.desc().nullslast(), Exam.id.desc())
        )
    ).all()
    exams_own_count = len(exams_own)

    tickets = (
        await db.scalars(select(ExamTicket).where(ExamTicket.course_id == cid).order_by(ExamTicket.id.desc()))
    ).all()
    tickets_active_count = sum(1 for t in tickets if t.is_active)
    ticket_ids = [t.id for t in tickets]

    orders_pending_count = 0
    orders_confirmed_today = 0
    if ticket_ids:
        orders_pending_count = int(
            await db.scalar(
                select(func.count())
                .select_from(TicketOrder)
                .where(
                    TicketOrder.ticket_id.in_(ticket_ids),
                    TicketOrder.status == TicketOrderStatus.PENDING,
                )
            )
            or 0
        )
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        orders_confirmed_today = int(
            await db.scalar(
                select(func.coalesce(func.sum(TicketOrder.quantity), 0)).where(
                    TicketOrder.ticket_id.in_(ticket_ids),
                    TicketOrder.status == TicketOrderStatus.CONFIRMED,
                    TicketOrder.created_at >= today_start,
                )
            )
            or 0
        )

    manager_name: str | None = None
    if course.manager_id:
        mgr = await db.get(User, course.manager_id)
        if mgr:
            manager_name = mgr.full_name

    # Xülasədə yalnız satışa açıqlar (Sat düyməsi); tam kataloq İmtahan tabındadır
    platform_open = await _load_platform_exams_for_course(db, cid, open_only=True)

    enriched = await enrich_tickets(db, tickets[:20])
    ticket_briefs = [
        CourseDashboardTicketBrief(
            id=t.id,
            title=t.title,
            exam_id=t.exam_id,
            exam_title=t.exam_title,
            exam_scope=t.exam_scope,
            price_amount=t.price_amount,
            currency=t.currency,
            quota=t.quota,
            confirmed_count=t.confirmed_count,
            remaining_quota=t.remaining_quota,
            sale_status=t.sale_status,
            is_active=t.is_active,
        )
        for t in enriched
    ]

    exam_briefs = [
        CourseDashboardExamBrief(
            id=e.id,
            title=e.title,
            scheduled_at=e.scheduled_at,
            venue=e.venue,
            city=e.city,
            delivery_mode=e.delivery_mode,
            question_count=e.question_count,
            is_active=e.is_active,
            list_price_amount=float(e.list_price_amount or 0),
            list_price_currency=e.list_price_currency or "AZN",
        )
        for e in exams_own[:20]
    ]

    rev = await course_revenue_stats(db, cid)
    price_cents = await resolve_scan_price_cents_for_course(db, course)
    balance_cents = amount_to_cents(float(rev["wallet_balance"]))

    eff_menu = (
        effective_operator_menu(getattr(course, "menu_permissions", None), operator_menu_permissions)
        if operator_menu_permissions is not None
        else normalize_menu_permissions(getattr(course, "menu_permissions", None))
    )
    eff_caps = caps_from_menu(eff_menu) if operator_menu_permissions is not None else None

    return CourseDashboardOut(
        course_id=course.id,
        course_name=course.name,
        course_description=course.description,
        has_logo=bool(course.logo_object_key),
        manager_id=course.manager_id,
        manager_name=manager_name,
        is_active=course.is_active,
        can_create_own_exams=(
            bool(getattr(course, "can_create_own_exams", True))
            and (eff_caps["can_create_own_exams"] if eff_caps else True)
        ),
        can_check_answers=(
            bool(getattr(course, "can_check_answers", True))
            and (eff_caps["can_check_answers"] if eff_caps else True)
        ),
        can_design_sheets=(
            bool(getattr(course, "can_design_sheets", True))
            and (eff_caps["can_design_sheets"] if eff_caps else True)
        ),
        menu_permissions=eff_menu,
        scan_price_cents=getattr(course, "scan_price_cents", None),
        booklet_mode=getattr(course, "booklet_mode", None) or "anonymous",
        booklet_unit_price=float(getattr(course, "booklet_unit_price", 0) or 0),
        address=getattr(course, "address", None),
        phone=getattr(course, "phone", None),
        email=getattr(course, "email", None),
        map_url=getattr(course, "map_url", None),
        region_id=getattr(course, "region_id", None),
        area_id=getattr(course, "area_id", None),
        stats=CourseDashboardStats(
            students_count=students_count,
            operators_count=operators_count,
            exams_own_count=exams_own_count,
            tickets_active_count=tickets_active_count,
            orders_pending_count=orders_pending_count,
            orders_confirmed_today=orders_confirmed_today,
            wallet_balance=rev["wallet_balance"],
            wallet_currency=rev["wallet_currency"],
            gross_turnover_total=rev.get("gross_turnover_total", 0),
            gross_turnover_today=rev.get("gross_turnover_today", 0),
            system_fee_total=rev.get("system_fee_total", 0),
            system_fee_today=rev.get("system_fee_today", 0),
            net_profit_total=rev.get("net_profit_total", 0),
            net_profit_today=rev.get("net_profit_today", 0),
            booklet_fee_total=rev.get("booklet_fee_total", 0),
            scan_fee_total=rev.get("scan_fee_total", 0),
            revenue_total=rev["revenue_total"],
            revenue_today=rev["revenue_today"],
            platform_owed_total=rev.get("platform_owed_total", 0),
            platform_owed_today=rev.get("platform_owed_today", 0),
            tickets_sold_total=rev["tickets_sold_total"],
            scan_price_per_sheet=cents_to_amount(price_cents),
            estimated_sheets_remaining=estimated_sheets_remaining(balance_cents, price_cents),
        ),
        exams_own=exam_briefs,
        exams_platform_open=platform_open,
        tickets=ticket_briefs,
    )


async def list_platform_exams_for_course(db: AsyncSession, course_id: int) -> list[CourseDashboardPlatformExam]:
    """Kursun gördüyü mövcud platform imtahanları (satış açıq + bağlı)."""
    return await _load_platform_exams_for_course(db, course_id, open_only=False)
