from datetime import datetime
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import ticket_links
from app.database import get_db
from app.deps import require_admin
from app.models.entities import Course, Exam, ExamTicket, Student, TicketOrder, TicketOrderStatus, User
from app.schemas.tickets import (
    AdminCourseSalesOverviewItem,
    AdminExamCatalogItem,
    AdminTicketOrderOut,
    AdminTicketOrdersSummary,
    TicketOrderCoversRequest,
)
from app.services.ticket_booklet_covers import generate_ticket_order_covers_pdf, load_cover_orders
from app.services.ticket_helpers import (
    apply_sold_student_filters,
    detect_foreign_language,
    platform_exam_confirmed_total,
    sale_grade_level,
    sale_language_section,
)
from app.services.ticket_split import snapshot_or_live

router = APIRouter(prefix="/api/admin/ticket-orders", tags=["admin-ticket-orders"])


def _order_query(
    course_id: int | None,
    exam_id: int | None,
    status: TicketOrderStatus | None,
    date_from: datetime | None,
    date_to: datetime | None,
    grade_level: int | None = None,
    language_section: str | None = None,
    exam_category: str | None = None,
    foreign_language: str | None = None,
    search: str | None = None,
):
    q = (
        select(
            TicketOrder,
            ExamTicket,
            Exam,
            Course,
            Student,
            User,
        )
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .join(Course, Course.id == ExamTicket.course_id)
        .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
        .outerjoin(Student, Student.id == TicketOrder.student_id)
        .outerjoin(User, User.linked_student_id == Student.id)
        .order_by(TicketOrder.id.desc())
    )
    if course_id is not None:
        q = q.where(ExamTicket.course_id == course_id)
    if exam_id is not None:
        q = q.where(ExamTicket.exam_id == exam_id)
    if status is not None:
        q = q.where(TicketOrder.status == status)
    if date_from is not None:
        q = q.where(TicketOrder.created_at >= date_from)
    if date_to is not None:
        q = q.where(TicketOrder.created_at <= date_to)
    q = apply_sold_student_filters(
        q,
        grade_level=grade_level,
        language_section=language_section,
        exam_category=exam_category,
        foreign_language=foreign_language,
    )
    if search and search.strip():
        needle = f"%{search.strip()}%"
        q = q.where(
            or_(
                TicketOrder.buyer_name.ilike(needle),
                User.fin_code.ilike(needle),
                Course.name.ilike(needle),
                Exam.title.ilike(needle),
            )
        )
    return q


def _row_to_out(
    order: TicketOrder,
    ticket: ExamTicket,
    exam: Exam | None,
    course: Course,
    student: Student | None = None,
    account: User | None = None,
) -> AdminTicketOrderOut:
    split = snapshot_or_live(order, ticket, exam)
    return AdminTicketOrderOut(
        id=order.id,
        ticket_id=ticket.id,
        ticket_title=ticket.title,
        course_id=course.id,
        course_name=course.name,
        exam_id=exam.id if exam else None,
        exam_title=exam.title if exam else None,
        exam_scope="platform" if exam and exam.course_id is None else ("course" if exam else None),
        buyer_name=order.buyer_name,
        buyer_email=order.buyer_email,
        buyer_phone=order.buyer_phone,
        quantity=order.quantity,
        unit_price=split.unit_price,
        line_total=split.line_total,
        currency=split.currency,
        status=order.status,
        notes=order.notes,
        student_id=order.student_id,
        fin_code=account.fin_code if account else None,
        grade_level=sale_grade_level(student, exam),
        language_section=order.language_section or sale_language_section(student, exam),
        exam_category=exam.exam_category if exam else None,
        foreign_language=order.foreign_language or detect_foreign_language(exam),
        sale_exam_type=order.sale_exam_type,
        sale_block=order.sale_block,
        sale_subblock=order.sale_subblock,
        created_at=order.created_at,
        platform_amount=split.platform_amount,
        course_amount=split.course_amount,
        list_price=split.list_price,
    )


@router.get("/", response_model=list[AdminTicketOrderOut])
async def list_admin_ticket_orders(
    course_id: int | None = None,
    exam_id: int | None = None,
    status: TicketOrderStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    exam_category: str | None = Query(default=None, max_length=32),
    foreign_language: str | None = Query(default=None, pattern="^(ingilis|alman|fransiz|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    q = _order_query(
        course_id,
        exam_id,
        status,
        date_from,
        date_to,
        grade_level=grade_level,
        language_section=language_section,
        exam_category=exam_category,
        foreign_language=foreign_language,
        search=search,
    ).limit(limit).offset(offset)
    rows = (await db.execute(q)).all()
    return [_row_to_out(o, t, e, c, s, u) for o, t, e, c, s, u in rows]


async def _admin_cards(
    db: AsyncSession,
    *,
    course_id: int | None,
    exam_id: int | None,
    status: TicketOrderStatus | None,
    date_from: datetime | None,
    date_to: datetime | None,
    grade_level: int | None,
    language_section: str | None,
    exam_category: str | None,
    foreign_language: str | None,
    search: str | None,
):
    from app.services.admit_card import card_from_joined, fill_card_details

    rows = (
        await db.execute(
            _order_query(
                course_id,
                exam_id,
                status,
                date_from,
                date_to,
                grade_level=grade_level,
                language_section=language_section,
                exam_category=exam_category,
                foreign_language=foreign_language,
                search=search,
            ).limit(5000)
        )
    ).all()
    return await fill_card_details(
        db, [card_from_joined(order, ticket, exam, student, course, account) for order, ticket, exam, course, student, account in rows]
    )


@router.get("/export.xlsx")
async def admin_sales_excel(
    course_id: int | None = None,
    exam_id: int | None = None,
    status: TicketOrderStatus | None = TicketOrderStatus.CONFIRMED,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    exam_category: str | None = Query(default=None, max_length=32),
    foreign_language: str | None = Query(default=None, pattern="^(ingilis|alman|fransiz|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    from app.services.exam_booklet_face import sales_excel

    cards = await _admin_cards(
        db,
        course_id=course_id,
        exam_id=exam_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        grade_level=grade_level,
        language_section=language_section,
        exam_category=exam_category,
        foreign_language=foreign_language,
        search=search,
    )
    if not cards:
        raise HTTPException(status_code=404, detail="Bu filtrə uyğun bilet tapılmadı")
    return Response(
        content=sales_excel(cards),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bilet-alanlar.xlsx"'},
    )


@router.get("/covers.pdf")
async def admin_sales_covers(
    course_id: int | None = None,
    exam_id: int | None = None,
    status: TicketOrderStatus | None = TicketOrderStatus.CONFIRMED,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    exam_category: str | None = Query(default=None, max_length=32),
    foreign_language: str | None = Query(default=None, pattern="^(ingilis|alman|fransiz|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    parts: str = Query(default="both", pattern="^(cover|sheet|both)$"),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    from app.services.ticket_answer_pack import render_ticket_packs_pdf

    cards = await _admin_cards(
        db,
        course_id=course_id,
        exam_id=exam_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        grade_level=grade_level,
        language_section=language_section,
        exam_category=exam_category,
        foreign_language=foreign_language,
        search=search,
    )
    if not cards:
        raise HTTPException(status_code=404, detail="Bu filtrə uyğun bilet tapılmadı")
    try:
        pdf = await render_ticket_packs_pdf(db, cards, parts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    filename = {"cover": "kitabca-uzlukleri.pdf", "sheet": "cavab-kartlari.pdf"}.get(parts, "kitabca-ve-cavab-karti.pdf")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/booklet-covers.pdf")
async def admin_ticket_order_booklet_covers(
    payload: TicketOrderCoversRequest,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    """Seçilmiş biletlər üçün imtahan sual kitabçası üz qapağı (PDF)."""
    rows = await load_cover_orders(db, payload.order_ids)
    if not rows:
        raise HTTPException(status_code=404, detail="Seçilmiş bilet tapılmadı")
    try:
        pdf = await generate_ticket_order_covers_pdf(
            db, rows=rows, variant=(payload.variant or "A").upper()[:8]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    fn = f"bilet-kitabca-uzluk-{len(rows)}.pdf"
    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.get("/summary", response_model=AdminTicketOrdersSummary)
async def admin_ticket_orders_summary(
    course_id: int | None = None,
    exam_id: int | None = None,
    status: TicketOrderStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    q = _order_query(
        course_id,
        exam_id,
        status,
        date_from,
        date_to,
        grade_level=grade_level,
        language_section=language_section,
        search=search,
    )
    rows = (await db.execute(q)).all()
    total_orders = len(rows)
    total_tickets_sold = 0
    total_revenue = 0.0
    platform_revenue = 0.0
    course_revenue = 0.0
    by_course: dict[int, dict] = {}
    for order, ticket, exam, course, _student, _account in rows:
        if order.status != TicketOrderStatus.CONFIRMED:
            continue
        split = snapshot_or_live(order, ticket, exam)
        total_tickets_sold += order.quantity
        total_revenue += split.line_total
        platform_revenue += split.platform_amount
        course_revenue += split.course_amount
        bucket = by_course.setdefault(
            course.id,
            {
                "course_id": course.id,
                "course_name": course.name,
                "orders": 0,
                "tickets": 0,
                "revenue": 0.0,
                "platform_revenue": 0.0,
                "course_revenue": 0.0,
            },
        )
        bucket["orders"] += 1
        bucket["tickets"] += order.quantity
        bucket["revenue"] += split.line_total
        bucket["platform_revenue"] += split.platform_amount
        bucket["course_revenue"] += split.course_amount

    return AdminTicketOrdersSummary(
        total_orders=total_orders,
        total_tickets_sold=total_tickets_sold,
        total_revenue=round(total_revenue, 2),
        platform_revenue=round(platform_revenue, 2),
        course_revenue=round(course_revenue, 2),
        by_course=sorted(by_course.values(), key=lambda x: -x["revenue"]),
    )


@router.get("/catalog", response_model=list[AdminExamCatalogItem], include_in_schema=True)
async def admin_exam_catalog_alias(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    """Compat path — prefer GET /api/admin/exam-catalog."""
    return await _exam_catalog(db)


catalog_router = APIRouter(prefix="/api/admin", tags=["admin-ticket-orders"])


@catalog_router.get("/courses-sales-overview", response_model=list[AdminCourseSalesOverviewItem])
async def admin_courses_sales_overview(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    courses = (await db.scalars(select(Course).order_by(Course.name))).all()
    student_counts = {
        cid: int(cnt)
        for cid, cnt in (
            await db.execute(ticket_links(ExamTicket.course_id, func.count(TicketOrder.student_id.distinct())).group_by(ExamTicket.course_id))
        ).all()
    }
    q = (
        select(TicketOrder, ExamTicket, Exam, Course)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .join(Course, Course.id == ExamTicket.course_id)
        .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
        .where(
            TicketOrder.status == TicketOrderStatus.CONFIRMED,
        )
    )
    if date_from is not None:
        q = q.where(TicketOrder.created_at >= date_from)
    if date_to is not None:
        q = q.where(TicketOrder.created_at <= date_to)
    rows = (await db.execute(q)).all()
    buckets: dict[int, dict] = {}
    for order, ticket, exam, course in rows:
        split = snapshot_or_live(order, ticket, exam)
        b = buckets.setdefault(
            course.id,
            {
                "tickets": 0,
                "revenue": 0.0,
                "platform_amount": 0.0,
                "course_share": 0.0,
                "last_sale_at": None,
            },
        )
        b["tickets"] += order.quantity
        b["revenue"] += split.line_total
        b["platform_amount"] += split.platform_amount
        b["course_share"] += split.course_amount
        if b["last_sale_at"] is None or (order.created_at and order.created_at > b["last_sale_at"]):
            b["last_sale_at"] = order.created_at
    out: list[AdminCourseSalesOverviewItem] = []
    for course in courses:
        b = buckets.get(course.id, {})
        out.append(
            AdminCourseSalesOverviewItem(
                course_id=course.id,
                course_name=course.name,
                is_active=bool(course.is_active),
                students_count=student_counts.get(course.id, 0),
                tickets=int(b.get("tickets", 0)),
                revenue=round(float(b.get("revenue", 0)), 2),
                platform_amount=round(float(b.get("platform_amount", 0)), 2),
                course_share=round(float(b.get("course_share", 0)), 2),
                last_sale_at=b.get("last_sale_at"),
            )
        )
    out.sort(key=lambda x: (-x.tickets, x.course_name.lower()))
    return out


@catalog_router.get("/exam-catalog", response_model=list[AdminExamCatalogItem])
async def admin_exam_catalog(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    return await _exam_catalog(db)


async def _exam_catalog(db: AsyncSession) -> list[AdminExamCatalogItem]:
    exams = (
        await db.scalars(
            select(Exam).where(Exam.course_id.is_(None)).order_by(Exam.scheduled_at.desc().nulls_last(), Exam.id.desc())
        )
    ).all()
    out: list[AdminExamCatalogItem] = []
    for exam in exams:
        sold = await platform_exam_confirmed_total(db, exam.id)
        ticket_count = int(
            await db.scalar(select(func.count()).select_from(ExamTicket).where(ExamTicket.exam_id == exam.id)) or 0
        )
        out.append(
            AdminExamCatalogItem(
                exam_id=exam.id,
                title=exam.title,
                scheduled_at=exam.scheduled_at,
                city=exam.city,
                venue=exam.venue,
                list_price_amount=float(exam.list_price_amount or 0),
                list_price_currency=exam.list_price_currency or "AZN",
                resale_enabled=bool(exam.resale_enabled),
                seat_quota=exam.seat_quota,
                seats_sold=sold,
                ticket_count=ticket_count,
                is_active=bool(exam.is_active),
            )
        )
    return out
