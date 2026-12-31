from datetime import datetime
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.student_course import students_of
from app.database import get_db
from app.deps import ensure_course_access, ensure_course_write, get_current_user, require_admin
from app.models.entities import (
    Course,
    CourseExamGrant,
    Exam,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.schemas.courses import CourseExamGrantOut, CourseExamGrantSet
from app.schemas.tickets import (
    AdmitTicketOut,
    ExamCoursePriceOut,
    ExamCoursePriceSet,
    ExamTicketCreate,
    ExamTicketOut,
    ExamTicketUpdate,
    FreeTicketAllowanceOut,
    FreeTicketAllowanceSet,
    InPersonTicketSaleCreate,
    KassaEnsureIn,
    KassaExamOut,
    CourseSaleOut,
    CourseSalesExamBreakdown,
    CourseSalesSummaryOut,
    KassaSaleCreate,
    SellingCourseOut,
    StudentFinLookupOut,
    TicketBulkOrderCreate,
    TicketBulkOrderOut,
    TicketOrderCoversRequest,
    TicketOrderCreate,
    TicketOrderOut,
)
from app.services.ticket_booklet_covers import generate_ticket_order_covers_pdf, load_cover_orders
from app.services.course_wallet import amount_to_cents, credit_ticket_sale, refund_ticket_sale
from app.services.datetime_utils import as_utc_naive
from app.services.ticket_helpers import (
    apply_sold_student_filters,
    confirmed_count_for_ticket,
    detect_foreign_language,
    enrich_ticket,
    enrich_tickets,
    ensure_platform_seat_quota,
    resolve_student_for_order,
    sale_grade_level,
    sale_language_section,
)
from app.services.exam_participation import (
    B2C_PAYMENT_METHOD,
    guard_student_exam_participation,
    lock_order_for_student_exam,
)
from app.services.ticket_pos import (
    create_in_person_order,
    ensure_course_ticket_for_exam,
    list_kassa_exams,
    list_selling_courses_for_ticket,
    lookup_student_by_fin,
    require_ticket_staff,
)
from app.services.session_courses import course_list_price, course_may_sell_exam
from app.services.ticket_split import apply_split_snapshot, assert_price_floor, snapshot_or_live

router = APIRouter(prefix="/api", tags=["tickets"])
public_router = APIRouter(prefix="/api/public", tags=["public-tickets"])


def _normalize_ticket_datetimes(data: dict) -> None:
    for key in ("starts_at", "ends_at", "event_starts_at"):
        if key in data:
            data[key] = as_utc_naive(data.get(key))
    for key in ("event_venue", "event_city"):
        if key in data and isinstance(data[key], str):
            data[key] = data[key].strip() or None


async def _ensure_ticket_exam_matches_course(
    db: AsyncSession, course_id: int, exam_id: int | None
) -> Exam | None:
    if exam_id is None:
        return None
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.course_id is None:
        if not exam.resale_enabled:
            raise HTTPException(
                status_code=400,
                detail="Bu ümumi imtahan üçün kurs bilet satışı aktiv deyil",
            )
        if not await course_may_sell_exam(db, exam, course_id):
            raise HTTPException(status_code=400, detail="Bu sessiya kursunuza satış üçün verilməyib")
        return exam
    if exam.course_id != course_id:
        raise HTTPException(status_code=400, detail="İmtahan seçilmiş kursa aid deyil")
    return exam


@public_router.get("/courses/{course_id}/tickets", response_model=list[ExamTicketOut])
async def public_list_tickets(course_id: int, exam_id: int | None = None, db: AsyncSession = Depends(get_db)):
    now = datetime.utcnow()
    q = select(ExamTicket).where(
        ExamTicket.course_id == course_id,
        ExamTicket.is_active.is_(True),
    )
    if exam_id is not None:
        q = q.where(ExamTicket.exam_id == exam_id)
    rows = (await db.scalars(q.order_by(ExamTicket.id.desc()))).all()
    filtered = []
    for t in rows:
        if t.starts_at and t.starts_at > now:
            continue
        if t.ends_at and t.ends_at < now:
            continue
        filtered.append(t)
    return await enrich_tickets(db, filtered)


@public_router.get("/tickets/{ticket_id}/selling-courses", response_model=list[SellingCourseOut])
async def public_selling_courses(ticket_id: int, db: AsyncSession = Depends(get_db)):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    return await list_selling_courses_for_ticket(db, ticket)


@router.get("/students/lookup", response_model=StudentFinLookupOut)
async def lookup_student_fin(
    fin: str = Query(..., min_length=1, max_length=16),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    return await lookup_student_by_fin(db, fin)


@router.get("/admin/free-ticket-allowances", response_model=list[FreeTicketAllowanceOut])
async def list_free_ticket_allowances(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.free_ticket_allowance import free_ticket_allowance

    courses = list((await db.scalars(select(Course).order_by(Course.name.asc(), Course.id.asc()))).all())
    return [await free_ticket_allowance(db, course) for course in courses]


@router.put("/admin/free-ticket-allowances", response_model=list[FreeTicketAllowanceOut])
async def set_free_ticket_allowances(
    payload: FreeTicketAllowanceSet,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    from app.services.free_ticket_allowance import free_ticket_allowance

    ids = list(dict.fromkeys(int(course_id) for course_id in payload.course_ids))
    courses = list((await db.scalars(select(Course).where(Course.id.in_(ids)))).all())
    if len(courses) != len(ids):
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    for course in courses:
        course.free_ticket_quota = int(payload.quota)
    await db.commit()
    return [await free_ticket_allowance(db, course) for course in courses]


@router.get("/courses/{course_id}/free-ticket-allowance", response_model=FreeTicketAllowanceOut)
async def get_course_free_ticket_allowance(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from app.services.free_ticket_allowance import free_ticket_allowance

    require_ticket_staff(user)
    course = await ensure_course_access(course_id, user, db)
    return await free_ticket_allowance(db, course)


@router.get("/courses/{course_id}/kassa/exams", response_model=list[KassaExamOut])
async def list_course_kassa_exams(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    return await list_kassa_exams(db, course_id)


@router.post("/courses/{course_id}/kassa/ensure", response_model=ExamTicketOut)
async def ensure_course_kassa_ticket(
    course_id: int,
    payload: KassaEnsureIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    await ensure_course_write(course_id, user, db)
    ticket = await ensure_course_ticket_for_exam(
        db,
        course_id=course_id,
        exam_id=payload.exam_id,
        price_amount=payload.price_amount,
        allow_below_floor=user.role == UserRole.ADMIN,
    )
    await db.commit()
    await db.refresh(ticket)
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    return await enrich_ticket(db, ticket, exam)


def _course_sales_query(
    course_id: int,
    date_from: datetime | None,
    date_to: datetime | None,
    status: TicketOrderStatus | None = None,
    exam_id: int | None = None,
    grade_level: int | None = None,
    language_section: str | None = None,
    exam_category: str | None = None,
    foreign_language: str | None = None,
    search: str | None = None,
):
    q = (
        select(TicketOrder, ExamTicket, Exam, Student, User)
        .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
        .outerjoin(Exam, Exam.id == ExamTicket.exam_id)
        .outerjoin(Student, Student.id == TicketOrder.student_id)
        .outerjoin(User, User.linked_student_id == Student.id)
        .where(
            ExamTicket.course_id == course_id,
        )
        .order_by(TicketOrder.id.desc())
    )
    if status is not None:
        q = q.where(TicketOrder.status == status)
    if date_from is not None:
        q = q.where(TicketOrder.created_at >= date_from)
    if date_to is not None:
        q = q.where(TicketOrder.created_at <= date_to)
    if exam_id is not None:
        q = q.where(ExamTicket.exam_id == exam_id)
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
                Exam.title.ilike(needle),
            )
        )
    return q


def _course_sale_row(order: TicketOrder, exam: Exam | None, student: Student | None, account: User | None) -> CourseSaleOut:
    return CourseSaleOut(
        id=order.id,
        student_id=order.student_id,
        buyer_name=order.buyer_name,
        fin_code=account.fin_code if account else None,
        grade_level=sale_grade_level(student, exam),
        language_section=order.language_section or sale_language_section(student, exam),
        exam_id=exam.id if exam else None,
        exam_title=exam.title if exam else None,
        exam_category=exam.exam_category if exam else None,
        foreign_language=order.foreign_language or detect_foreign_language(exam),
        sale_exam_type=order.sale_exam_type,
        sale_block=order.sale_block,
        sale_subblock=order.sale_subblock,
        status=order.status.value if hasattr(order.status, "value") else str(order.status),
        unit_price_amount=order.unit_price_amount,
        platform_amount=order.platform_amount,
        course_amount=order.course_amount,
        currency=order.currency,
        payment_method=order.payment_method,
        cashier_name=order.cashier_name,
        created_at=order.created_at,
    )


@router.get("/courses/{course_id}/sales", response_model=list[CourseSaleOut])
async def list_course_sales(
    course_id: int,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    exam_id: int | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    exam_category: str | None = Query(default=None, max_length=32),
    foreign_language: str | None = Query(default=None, pattern="^(ingilis|alman|fransiz|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    status: TicketOrderStatus | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.execute(
            _course_sales_query(
                course_id,
                date_from,
                date_to,
                status=status,
                exam_id=exam_id,
                grade_level=grade_level,
                language_section=language_section,
                exam_category=exam_category,
                foreign_language=foreign_language,
                search=search,
            )
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [_course_sale_row(order, exam, student, account) for order, _t, exam, student, account in rows]


async def _confirmed_sale_cards(
    db: AsyncSession,
    course_id: int,
    *,
    date_from: datetime | None,
    date_to: datetime | None,
    exam_id: int | None,
    grade_level: int | None,
    language_section: str | None,
    exam_category: str | None,
    foreign_language: str | None,
    search: str | None,
    status: TicketOrderStatus | None,
):
    from app.services.admit_card import card_from_joined, fill_card_details

    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    rows = (
        await db.execute(
            _course_sales_query(
                course_id,
                date_from,
                date_to,
                status=status,
                exam_id=exam_id,
                grade_level=grade_level,
                language_section=language_section,
                exam_category=exam_category,
                foreign_language=foreign_language,
                search=search,
            ).limit(5000)
        )
    ).all()
    return await fill_card_details(
        db, [card_from_joined(order, ticket, exam, student, course, account) for order, ticket, exam, student, account in rows]
    )


def _sale_export_params(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    exam_id: int | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    exam_category: str | None = Query(default=None, max_length=32),
    foreign_language: str | None = Query(default=None, pattern="^(ingilis|alman|fransiz|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    status: TicketOrderStatus | None = TicketOrderStatus.CONFIRMED,
):
    return {
        "date_from": date_from,
        "date_to": date_to,
        "exam_id": exam_id,
        "grade_level": grade_level,
        "language_section": language_section,
        "exam_category": exam_category,
        "foreign_language": foreign_language,
        "search": search,
        "status": status,
    }


@router.get("/courses/{course_id}/sales/export.xlsx")
async def course_sales_excel(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    params: dict = Depends(_sale_export_params),
):
    from app.services.exam_booklet_face import sales_excel

    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    cards = await _confirmed_sale_cards(db, course_id, **params)
    if not cards:
        raise HTTPException(status_code=404, detail="Bu filtrə uyğun bilet tapılmadı")
    return Response(
        content=sales_excel(cards),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bilet-alanlar.xlsx"'},
    )


@router.get("/courses/{course_id}/sales/covers.pdf")
async def course_sales_covers(
    course_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    params: dict = Depends(_sale_export_params),
    parts: str = Query(default="both", pattern="^(cover|sheet|both)$"),
):
    from app.services.ticket_answer_pack import render_ticket_packs_pdf

    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    cards = await _confirmed_sale_cards(db, course_id, **params)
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


@router.get("/courses/{course_id}/sales/{order_id}/cover.jpg")
async def course_sale_cover_jpg(
    course_id: int,
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from app.services.admit_card import load_admit_card
    from app.services.exam_booklet_face import load_cover_backgrounds, render_cover_jpeg

    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    try:
        card = await load_admit_card(db, order_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı") from exc
    if card.course_id != course_id:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    return Response(content=render_cover_jpeg(card, await load_cover_backgrounds(db, [card])), media_type="image/jpeg")


@router.get("/courses/{course_id}/sales/{order_id}/cover.pdf")
async def course_sale_cover_pdf(
    course_id: int,
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    parts: str = Query(default="both", pattern="^(cover|sheet|both)$"),
):
    from app.services.admit_card import load_admit_card
    from app.services.ticket_answer_pack import render_ticket_packs_pdf

    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    try:
        card = await load_admit_card(db, order_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı") from exc
    if card.course_id != course_id:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    try:
        pdf = await render_ticket_packs_pdf(db, [card], parts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    filename = {"cover": "kitabca-uzluyu.pdf", "sheet": "cavab-karti.pdf"}.get(parts, "kitabca-ve-cavab-karti.pdf")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/courses/{course_id}/sales/booklet-covers.pdf")
async def course_sales_booklet_covers(
    course_id: int,
    payload: TicketOrderCoversRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Seçilmiş satılmış biletlər üçün imtahan kitabçası üz qapağı (PDF)."""
    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    rows = await load_cover_orders(db, payload.order_ids)
    rows = [r for r in rows if r.course.id == course_id]
    if not rows:
        raise HTTPException(status_code=404, detail="Seçilmiş bilet tapılmadı")
    try:
        pdf = await generate_ticket_order_covers_pdf(
            db, rows=rows, variant=(payload.variant or "A").upper()[:8]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    fn = f"kurs-{course_id}-kitabca-uzluk-{len(rows)}.pdf"
    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.get("/courses/{course_id}/sales/summary", response_model=CourseSalesSummaryOut)
async def course_sales_summary(
    course_id: int,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    exam_id: int | None = None,
    grade_level: int | None = Query(default=None, ge=1, le=11),
    language_section: str | None = Query(default=None, pattern="^(az|rus)$"),
    search: str | None = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.execute(
            _course_sales_query(
                course_id,
                date_from,
                date_to,
                exam_id=exam_id,
                grade_level=grade_level,
                language_section=language_section,
                search=search,
            )
        )
    ).all()
    tickets_sold = 0
    revenue_total = 0.0
    platform_amount = 0.0
    course_amount = 0.0
    orders_count = 0
    by_exam: dict[str, CourseSalesExamBreakdown] = {}
    for order, _ticket, exam, _student, _account in rows:
        if order.status != TicketOrderStatus.CONFIRMED:
            continue
        orders_count += 1
        qty = order.quantity or 1
        tickets_sold += qty
        unit = float(order.unit_price_amount or 0)
        line = unit * qty
        revenue_total += line
        platform_amount += float(order.platform_amount or 0)
        course_amount += float(order.course_amount or 0)
        key = str(exam.id) if exam else "none"
        bucket = by_exam.get(key)
        if bucket is None:
            bucket = CourseSalesExamBreakdown(
                exam_id=exam.id if exam else None,
                exam_title=exam.title if exam else "İmtahansız",
            )
            by_exam[key] = bucket
        bucket.tickets += qty
        bucket.revenue = round(bucket.revenue + line, 2)
    return CourseSalesSummaryOut(
        tickets_sold=tickets_sold,
        revenue_total=round(revenue_total, 2),
        platform_amount=round(platform_amount, 2),
        course_amount=round(course_amount, 2),
        orders_count=orders_count,
        by_exam=sorted(by_exam.values(), key=lambda x: -x.revenue),
    )


@router.post("/courses/{course_id}/kassa/sell", response_model=TicketOrderOut)
async def sell_course_kassa_ticket(
    course_id: int,
    payload: KassaSaleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_ticket_staff(user)
    await ensure_course_write(course_id, user, db)
    if payload.complimentary and user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        raise HTTPException(status_code=403, detail="Ödənişsiz bileti administrator və ya menecer verə bilər")
    ticket = await ensure_course_ticket_for_exam(
        db,
        course_id=course_id,
        exam_id=payload.exam_id,
        price_amount=None if payload.complimentary else payload.price_amount,
        allow_below_floor=user.role == UserRole.ADMIN,
    )
    order = await create_in_person_order(
        db,
        ticket=ticket,
        fin_code=payload.fin_code,
        full_name=payload.full_name,
        buyer_phone=payload.buyer_phone,
        buyer_email=str(payload.buyer_email) if payload.buyer_email else None,
        student_number=payload.student_number,
        notes=payload.notes,
        cashier=user,
        grade_level=payload.grade_level,
        language_section=payload.language_section,
        foreign_language=payload.foreign_language,
        sale_exam_type=payload.sale_exam_type,
        sale_block=payload.sale_block,
        sale_subblock=payload.sale_subblock,
        complimentary=payload.complimentary,
    )
    await db.commit()
    await db.refresh(order)
    try:
        from app.services.notify import enqueue_ticket_confirmed

        enqueue_ticket_confirmed(order.id)
    except Exception:  # noqa: BLE001
        pass
    from app.services.admit_card import admit_page_url, admit_token

    out = TicketOrderOut.model_validate(order)
    out.admit_token = admit_token(order.id)
    out.admit_url = admit_page_url(order.id)
    return out


@router.get("/exams/{exam_id}/course-prices", response_model=list[ExamCoursePriceOut])
async def list_exam_course_prices(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Admin: platform imtahanı üçün bütün kursların bilet qiymətləri."""
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.course_id is not None:
        raise HTTPException(status_code=400, detail="Yalnız ümumi (platform) imtahanlar üçün")
    list_p = float(exam.list_price_amount or 0)
    currency = exam.list_price_currency or "AZN"
    courses = list(
        (await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.name.asc()))).all()
    )
    tickets = list(
        (
            await db.scalars(
                select(ExamTicket).where(ExamTicket.exam_id == exam_id).order_by(ExamTicket.id.desc())
            )
        ).all()
    )
    by_course: dict[int, ExamTicket] = {}
    for t in tickets:
        if t.course_id not in by_course:
            by_course[t.course_id] = t
    grants = list(
        (await db.scalars(select(CourseExamGrant).where(CourseExamGrant.exam_id == exam_id))).all()
    )
    grant_by_course = {g.course_id: g for g in grants}
    out: list[ExamCoursePriceOut] = []
    for c in courses:
        t = by_course.get(c.id)
        g = grant_by_course.get(c.id)
        out.append(
            ExamCoursePriceOut(
                course_id=c.id,
                course_name=c.name,
                ticket_id=t.id if t else None,
                price_amount=float(t.price_amount) if t else list_p,
                currency=(t.currency if t else currency) or "AZN",
                list_price_amount=list_p,
                is_active=bool(t.is_active) if t else False,
                has_ticket=t is not None,
                can_check=bool(g.can_check) if g else False,
                grant_id=g.id if g else None,
                grant_scan_price_cents=g.scan_price_cents if g else None,
            )
        )
    return out


@router.put("/exams/{exam_id}/course-prices", response_model=ExamCoursePriceOut)
async def set_exam_course_price(
    exam_id: int,
    payload: ExamCoursePriceSet,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Admin: kurs üçün bilet qiyməti və yoxlama icazəsi/tarif."""
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.course_id is not None:
        raise HTTPException(status_code=400, detail="Yalnız ümumi (platform) imtahanlar üçün")
    if not exam.resale_enabled:
        raise HTTPException(status_code=400, detail="Əvvəlcə bilet satışını açın (resale)")
    course = await db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    ticket = await ensure_course_ticket_for_exam(
        db,
        course_id=payload.course_id,
        exam_id=exam_id,
        price_amount=float(payload.price_amount),
        allow_below_floor=True,
    )
    if payload.is_active is not None:
        ticket.is_active = bool(payload.is_active)

    grant = await db.scalar(
        select(CourseExamGrant).where(
            CourseExamGrant.course_id == payload.course_id,
            CourseExamGrant.exam_id == exam_id,
        )
    )
    if payload.can_check is not None or payload.grant_scan_price_cents is not None or "can_check" in payload.model_fields_set:
        if grant is None:
            grant = CourseExamGrant(
                course_id=payload.course_id,
                exam_id=exam_id,
                can_check=bool(payload.can_check) if payload.can_check is not None else False,
                scan_price_cents=payload.grant_scan_price_cents,
            )
            db.add(grant)
        else:
            if payload.can_check is not None:
                grant.can_check = bool(payload.can_check)
            if "grant_scan_price_cents" in payload.model_fields_set:
                grant.scan_price_cents = payload.grant_scan_price_cents

    await db.commit()
    await db.refresh(ticket)
    if grant is not None:
        await db.refresh(grant)
    return ExamCoursePriceOut(
        course_id=course.id,
        course_name=course.name,
        ticket_id=ticket.id,
        price_amount=float(ticket.price_amount or 0),
        currency=ticket.currency or "AZN",
        list_price_amount=float(exam.list_price_amount or 0),
        is_active=bool(ticket.is_active),
        has_ticket=True,
        can_check=bool(grant.can_check) if grant else False,
        grant_id=grant.id if grant else None,
        grant_scan_price_cents=grant.scan_price_cents if grant else None,
    )


@router.get("/exams/{exam_id}/course-grants", response_model=list[CourseExamGrantOut])
async def list_exam_course_grants(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.course_id is not None:
        raise HTTPException(status_code=400, detail="Yalnız ümumi (platform) imtahanlar üçün")
    rows = (
        await db.scalars(select(CourseExamGrant).where(CourseExamGrant.exam_id == exam_id).order_by(CourseExamGrant.id.desc()))
    ).all()
    course_ids = {r.course_id for r in rows}
    names: dict[int, str] = {}
    if course_ids:
        for c in (await db.scalars(select(Course).where(Course.id.in_(course_ids)))).all():
            names[c.id] = c.name
    return [
        CourseExamGrantOut(
            id=r.id,
            course_id=r.course_id,
            course_name=names.get(r.course_id),
            exam_id=r.exam_id,
            exam_title=exam.title,
            can_check=bool(r.can_check),
            scan_price_cents=r.scan_price_cents,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.put("/exams/{exam_id}/course-grants", response_model=CourseExamGrantOut)
async def set_exam_course_grant(
    exam_id: int,
    payload: CourseExamGrantSet,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    exam = await db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.course_id is not None:
        raise HTTPException(status_code=400, detail="Yalnız ümumi (platform) imtahanlar üçün")
    course = await db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    grant = await db.scalar(
        select(CourseExamGrant).where(
            CourseExamGrant.course_id == payload.course_id,
            CourseExamGrant.exam_id == exam_id,
        )
    )
    if grant is None:
        grant = CourseExamGrant(
            course_id=payload.course_id,
            exam_id=exam_id,
            can_check=bool(payload.can_check),
            scan_price_cents=payload.scan_price_cents,
        )
        db.add(grant)
    else:
        grant.can_check = bool(payload.can_check)
        if "scan_price_cents" in payload.model_fields_set:
            grant.scan_price_cents = payload.scan_price_cents
    await db.commit()
    await db.refresh(grant)
    return CourseExamGrantOut(
        id=grant.id,
        course_id=grant.course_id,
        course_name=course.name,
        exam_id=grant.exam_id,
        exam_title=exam.title,
        can_check=bool(grant.can_check),
        scan_price_cents=grant.scan_price_cents,
        created_at=grant.created_at,
    )


@router.get("/courses/{course_id}/tickets", response_model=list[ExamTicketOut])
async def list_tickets(
    course_id: int,
    exam_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    q = select(ExamTicket).where(ExamTicket.course_id == course_id)
    if exam_id is not None:
        q = q.where(ExamTicket.exam_id == exam_id)
    rows = (await db.scalars(q.order_by(ExamTicket.id.desc()))).all()
    return await enrich_tickets(db, rows)


@router.post("/courses/{course_id}/tickets", response_model=ExamTicketOut)
async def create_ticket(
    course_id: int,
    payload: ExamTicketCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_write(course_id, user, db)
    data = payload.model_dump()
    exam_link = data.pop("exam_id", None)
    _normalize_ticket_datetimes(data)
    exam = await _ensure_ticket_exam_matches_course(db, course_id, exam_link)
    assert_price_floor(
        float(data.get("price_amount") or 0),
        exam,
        allow_below=user.role == UserRole.ADMIN,
        list_price=await course_list_price(db, exam, course_id),
    )
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, 0)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = ExamTicket(course_id=course_id, exam_id=exam_link, **data)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return await enrich_ticket(db, row, exam)


@router.put("/tickets/{ticket_id}", response_model=ExamTicketOut)
async def update_ticket(
    ticket_id: int,
    payload: ExamTicketUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ExamTicket, ticket_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(row.course_id, user, db)
    data = payload.model_dump(exclude_unset=True)
    _normalize_ticket_datetimes(data)
    exam: Exam | None = None
    if "exam_id" in data:
        exam = await _ensure_ticket_exam_matches_course(db, row.course_id, data["exam_id"])
    elif row.exam_id:
        exam = await db.get(Exam, row.exam_id)
    for k, v in data.items():
        setattr(row, k, v)
    price = float(row.price_amount or 0)
    if exam is None and row.exam_id:
        exam = await db.get(Exam, row.exam_id)
    assert_price_floor(
        price,
        exam,
        allow_below=user.role == UserRole.ADMIN,
        list_price=await course_list_price(db, exam, row.course_id),
    )
    await db.commit()
    await db.refresh(row)
    if row.exam_id and exam is None:
        exam = await db.get(Exam, row.exam_id)
    return await enrich_ticket(db, row, exam)


@router.delete("/tickets/{ticket_id}")
async def delete_ticket(
    ticket_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ExamTicket, ticket_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(row.course_id, user, db)
    await db.delete(row)
    await db.commit()
    return {"message": "Deleted"}


@router.post("/tickets/{ticket_id}/orders", response_model=TicketOrderOut)
async def create_order(
    ticket_id: int,
    payload: TicketOrderCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_access(ticket.course_id, user, db)
    if payload.student_id is not None:
        stu = await db.scalar(select(Student.id).where(Student.id == payload.student_id, students_of(ticket.course_id)))
        if stu is None:
            raise HTTPException(status_code=400, detail="Şagird bu kursdan bilet almayıb")
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Ticket satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Ticket satış müddəti bitib")
    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket_id)
        if used + payload.quantity > ticket.quota:
            raise HTTPException(status_code=400, detail="Kontingent kifayət etmir")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, payload.quantity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    await guard_student_exam_participation(
        db,
        student_id=payload.student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    order = TicketOrder(
        ticket_id=ticket_id,
        buyer_name=payload.buyer_name,
        buyer_email=str(payload.buyer_email),
        buyer_phone=payload.buyer_phone,
        quantity=payload.quantity,
        status=TicketOrderStatus.PENDING,
        notes=payload.notes,
        student_id=payload.student_id,
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return TicketOrderOut.model_validate(order)


@router.post("/tickets/{ticket_id}/orders/in-person", response_model=TicketOrderOut)
async def create_in_person_sale(
    ticket_id: int,
    payload: InPersonTicketSaleCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(ticket.course_id, user, db)
    order = await create_in_person_order(
        db,
        ticket=ticket,
        fin_code=payload.fin_code,
        full_name=payload.full_name,
        buyer_phone=payload.buyer_phone,
        buyer_email=str(payload.buyer_email) if payload.buyer_email else None,
        student_number=payload.student_number,
        notes=payload.notes,
        cashier=user,
        grade_level=payload.grade_level,
    )
    await db.commit()
    await db.refresh(order)
    try:
        from app.services.notify import enqueue_ticket_confirmed

        enqueue_ticket_confirmed(order.id)
    except Exception:  # noqa: BLE001
        pass
    return TicketOrderOut.model_validate(order)


@router.post("/tickets/{ticket_id}/orders/bulk", response_model=TicketBulkOrderOut)
async def create_bulk_orders(
    ticket_id: int,
    payload: TicketBulkOrderCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Xüsusi sifariş: seçilmiş kurs şagirdləri üçün bir-bir sifariş yaradır."""
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None or not ticket.is_active:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(ticket.course_id, user, db)
    now = datetime.utcnow()
    if ticket.starts_at and ticket.starts_at > now:
        raise HTTPException(status_code=400, detail="Ticket satışda deyil")
    if ticket.ends_at and ticket.ends_at < now:
        raise HTTPException(status_code=400, detail="Ticket satış müddəti bitib")

    ids = list(dict.fromkeys(int(x) for x in payload.student_ids))
    students = (
        await db.scalars(
            select(Student).where(students_of(ticket.course_id), Student.id.in_(ids))
        )
    ).all()
    by_id = {s.id: s for s in students}
    skipped: list[dict] = []
    for sid in ids:
        if sid not in by_id:
            skipped.append({"student_id": sid, "reason": "not_in_course"})

    qty = len(by_id)
    if qty < 1:
        raise HTTPException(status_code=400, detail="Seçilmiş şagird yoxdur")
    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket_id)
        # auto_confirm zamanı kontingent; pending üçün də eyni limit
        if used + qty > ticket.quota:
            raise HTTPException(status_code=400, detail="Kontingent kifayət etmir")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, qty)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    course = await db.get(Course, ticket.course_id)
    fallback_email = str(payload.buyer_email) if payload.buyer_email else f"kurs{ticket.course_id}@orders.local"
    order_ids: list[int] = []
    created_orders: list[TicketOrder] = []
    for st in sorted(by_id.values(), key=lambda s: int(s.id)):
        await guard_student_exam_participation(
            db,
            student_id=st.id,
            exam_id=ticket.exam_id,
            ticket_id=ticket.id,
        )
        order = TicketOrder(
            ticket_id=ticket_id,
            buyer_name=st.full_name,
            buyer_email=fallback_email,
            buyer_phone=st.student_number,
            quantity=1,
            status=TicketOrderStatus.PENDING,
            notes=payload.notes or f"Xüsusi sifariş · {course.name if course else ''}".strip(),
            student_id=st.id,
        )
        db.add(order)
        created_orders.append(order)
    await db.flush()
    for order in created_orders:
        order_ids.append(order.id)

    if payload.auto_confirm:
        exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
        for order in created_orders:
            order.status = TicketOrderStatus.CONFIRMED
            split = apply_split_snapshot(
                order, ticket, exam, list_price=await course_list_price(db, exam, ticket.course_id)
            )
            await credit_ticket_sale(
                db,
                course_id=ticket.course_id,
                order_id=order.id,
                amount_cents=amount_to_cents(split.course_amount),
                created_by=user.id,
                note=f"Xüsusi bilet: {ticket.title} · {order.buyer_name}",
            )

    await db.commit()
    if payload.auto_confirm:
        try:
            from app.services.notify import enqueue_ticket_confirmed

            for oid in order_ids:
                enqueue_ticket_confirmed(oid)
        except Exception:  # noqa: BLE001
            pass
    return TicketBulkOrderOut(created=len(order_ids), order_ids=order_ids, skipped=skipped)


@router.get("/tickets/{ticket_id}/orders", response_model=list[TicketOrderOut])
async def list_orders_for_ticket(
    ticket_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = await db.get(ExamTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_access(ticket.course_id, user, db)
    rows = (
        await db.scalars(
            select(TicketOrder)
            .where(
                TicketOrder.ticket_id == ticket_id,
                TicketOrder.payment_method != B2C_PAYMENT_METHOD,
            )
            .order_by(TicketOrder.id.desc())
        )
    ).all()
    return [TicketOrderOut.model_validate(r) for r in rows]


@router.post("/ticket-orders/{order_id}/confirm", response_model=TicketOrderOut)
async def confirm_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    preview = await db.get(TicketOrder, order_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="Order not found")
    ticket = await db.get(ExamTicket, preview.ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(ticket.course_id, user, db)
    if preview.payment_method == B2C_PAYMENT_METHOD:
        raise HTTPException(status_code=409, detail="B2C bilet kassa ekranından idarə olunmur")
    sid = preview.student_id
    if sid is None:
        sid = await resolve_student_for_order(
            db, ticket.course_id, preview.buyer_name, preview.buyer_phone
        )
    # advisory → order FOR UPDATE (ləğv/check-in ilə eyni sıra)
    order = await lock_order_for_student_exam(
        db,
        order_id=int(order_id),
        student_id=sid,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != TicketOrderStatus.PENDING:
        raise HTTPException(status_code=400, detail="Sifariş təsdiqlənə bilməz")
    if sid is not None:
        order.student_id = int(sid)
    await guard_student_exam_participation(
        db,
        student_id=order.student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
        ignore_order_id=order.id,
    )
    if ticket.quota is not None:
        used = await confirmed_count_for_ticket(db, ticket.id)
        if used + order.quantity > ticket.quota:
            raise HTTPException(status_code=400, detail="Kontingent kifayət etmir")
    exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
    if exam and exam.course_id is None and exam.seat_quota is not None:
        try:
            await ensure_platform_seat_quota(db, exam, order.quantity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    order.status = TicketOrderStatus.CONFIRMED
    split = apply_split_snapshot(
        order, ticket, exam, list_price=await course_list_price(db, exam, ticket.course_id)
    )
    await credit_ticket_sale(
        db,
        course_id=ticket.course_id,
        order_id=order.id,
        amount_cents=amount_to_cents(split.course_amount),
        created_by=user.id,
        note=f"Bilet: {ticket.title} × {order.quantity}",
    )
    await db.commit()
    await db.refresh(order)
    try:
        from app.services.notify import enqueue_ticket_confirmed

        enqueue_ticket_confirmed(order.id)
    except Exception:  # noqa: BLE001
        pass
    return TicketOrderOut.model_validate(order)


@router.post("/ticket-orders/{order_id}/cancel", response_model=TicketOrderOut)
async def cancel_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    preview = await db.get(TicketOrder, order_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="Order not found")
    ticket = await db.get(ExamTicket, preview.ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Ticket not found")
    await ensure_course_write(ticket.course_id, user, db)
    if preview.payment_method == B2C_PAYMENT_METHOD:
        raise HTTPException(
            status_code=409,
            detail="B2C bilet köhnə kassa ekranından ləğv edilə bilməz",
        )
    order = await lock_order_for_student_exam(
        db,
        order_id=int(order_id),
        student_id=preview.student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status == TicketOrderStatus.CANCELLED:
        raise HTTPException(status_code=400, detail="Artıq ləğv edilib")
    if order.checked_in_at is not None:
        raise HTTPException(status_code=409, detail="Check-in olmuş bilet ləğv edilə bilməz")
    if order.status == TicketOrderStatus.CONFIRMED:
        exam = await db.get(Exam, ticket.exam_id) if ticket.exam_id else None
        split = snapshot_or_live(order, ticket, exam)
        await refund_ticket_sale(
            db,
            course_id=ticket.course_id,
            order_id=order.id,
            amount_cents=amount_to_cents(split.course_amount),
            created_by=user.id,
            note=f"Ləğv: {ticket.title} × {order.quantity}",
        )
    order.status = TicketOrderStatus.CANCELLED
    await db.commit()
    await db.refresh(order)
    return TicketOrderOut.model_validate(order)


def _admit_out(card) -> AdmitTicketOut:
    return AdmitTicketOut(
        order_id=card.order_id,
        course_name=card.course_name,
        course_address=card.course_address,
        course_phone=card.course_phone,
        student_name=card.student_name,
        fin_code=card.fin_code,
        grade_label=card.grade_label,
        section_label=card.section_label,
        foreign_language_label=card.foreign_language_label,
        exam_type_label=card.exam_type_label,
        block_label=card.block_label,
        subblock_label=card.subblock_label,
        exam_title=card.exam_title,
        sitting=card.sitting,
        seat_label=getattr(card, "seat_label", None),
        checked_in=card.checked_in,
        status=card.status,
    )


async def _card_or_404(db: AsyncSession, token: str):
    from app.services.admit_card import load_admit_card, parse_admit_token

    try:
        order_id = parse_admit_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        return await load_admit_card(db, order_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@public_router.get("/admit/{token}", response_model=AdmitTicketOut)
async def public_admit_ticket(token: str, db: AsyncSession = Depends(get_db)):
    return _admit_out(await _card_or_404(db, token))


@public_router.get("/admit/{token}/card.jpg")
async def public_admit_jpeg(token: str, db: AsyncSession = Depends(get_db)):
    from app.services.admit_card import render_admit_jpeg

    card = await _card_or_404(db, token)
    return Response(
        content=render_admit_jpeg(card),
        media_type="image/jpeg",
        headers={"Content-Disposition": f'inline; filename="bilet-{card.order_id}.jpg"'},
    )


@public_router.get("/admit/{token}/card.pdf")
async def public_admit_pdf(token: str, db: AsyncSession = Depends(get_db)):
    from app.services.admit_card import render_admit_pdf

    card = await _card_or_404(db, token)
    return Response(
        content=render_admit_pdf(card),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="bilet-{card.order_id}.pdf"'},
    )


@public_router.post("/admit/{token}/check-in", response_model=AdmitTicketOut)
async def public_admit_check_in(
    token: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from datetime import datetime

    from app.services.admit_card import load_admit_card, parse_admit_token

    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        raise HTTPException(status_code=403, detail="Bileti yalnız qəbul işçisi təsdiqləyə bilər")
    try:
        order_id = parse_admit_token(token)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    preview = await db.get(TicketOrder, order_id)
    if preview is None:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    ticket = await db.get(ExamTicket, preview.ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    await ensure_course_access(ticket.course_id, user, db)
    order = await lock_order_for_student_exam(
        db,
        order_id=int(order_id),
        student_id=preview.student_id,
        exam_id=ticket.exam_id,
        ticket_id=ticket.id,
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Bilet tapılmadı")
    if order.status != TicketOrderStatus.CONFIRMED:
        raise HTTPException(status_code=409, detail="Bilet təsdiqlənmiş satış deyil. Giriş rədd edildi.")
    if order.checked_in_at is not None:
        raise HTTPException(status_code=409, detail="Bu bilet artıq bir dəfə təsdiqlənib. Təkrar göstəriş rədd edildi.")
    order.checked_in_at = datetime.utcnow()
    order.checked_in_by_id = user.id
    await db.commit()
    return _admit_out(await load_admit_card(db, order_id))
