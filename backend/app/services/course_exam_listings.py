"""N1: listing + sinif qiymətləri. B2B PDF entitlement ayrıca qalır."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    Course,
    CourseExamListing,
    CourseExamListingGradePrice,
    Exam,
    ExamB2cSaleCourse,
    ExamSession,
)
from app.services.booklet_catalog import catalog_title_for, exam_type_slug_for
from app.services.session_courses import course_may_sell_exam

GRADE_MIN = 1
GRADE_MAX = 11


def resolve_listing_price(
    default_price_amount: float,
    grade_prices: dict[int, float] | list[CourseExamListingGradePrice],
    grade_level: int,
) -> tuple[float, str]:
    """Fərdi sinif qiyməti varsa onu, yoxdursa ümumi qiyməti qaytarır."""
    mapping: dict[int, float]
    if isinstance(grade_prices, dict):
        mapping = {int(k): float(v) for k, v in grade_prices.items()}
    else:
        mapping = {int(r.grade_level): float(r.price_amount) for r in grade_prices}
    g = int(grade_level)
    if g in mapping:
        return float(mapping[g]), "grade"
    return float(default_price_amount or 0), "default"


def _assert_grade(grade_level: int) -> int:
    g = int(grade_level)
    if g < GRADE_MIN or g > GRADE_MAX:
        raise HTTPException(status_code=400, detail="Sinif 1–11 aralığında olmalıdır")
    return g


def _assert_price(amount: float) -> float:
    val = float(amount)
    if val < 0:
        raise HTTPException(status_code=400, detail="Qiymət mənfi ola bilməz")
    return val


async def get_course_entitlement(
    db: AsyncSession, *, course_id: int, catalog_item_id: int
) -> BookletCourseEntitlement | None:
    return await db.scalar(
        select(BookletCourseEntitlement).where(
            BookletCourseEntitlement.course_id == int(course_id),
            BookletCourseEntitlement.catalog_item_id == int(catalog_item_id),
        )
    )


def catalog_is_sellable(cat: BookletCatalogItem | None) -> bool:
    """B2B PDF satışı: yalnız yayımlanmış PDF."""
    if cat is None:
        return False
    if not bool(cat.is_published):
        return False
    if not (cat.object_key or "").strip():
        return False
    return True


def exam_is_b2c_sellable(exam: Exam | None) -> bool:
    if exam is None or not bool(exam.is_active):
        return False
    if not bool(getattr(exam, "b2c_sale_published", False)):
        return False
    if exam.session_id is None or exam.grade_level is None:
        return False
    return True


async def catalog_for_exam(db: AsyncSession, exam_id: int) -> BookletCatalogItem | None:
    return await db.scalar(
        select(BookletCatalogItem).where(BookletCatalogItem.exam_id == int(exam_id))
    )


async def assert_exam_can_be_listed(db: AsyncSession, exam_id: int) -> Exam:
    exam = await db.get(Exam, int(exam_id))
    if not exam_is_b2c_sellable(exam):
        raise HTTPException(status_code=400, detail="İmtahan satışa yayımlanmayıb")
    return exam  # type: ignore[return-value]


async def exam_offered_to_course(db: AsyncSession, exam: Exam, course_id: int) -> bool:
    if not exam_is_b2c_sellable(exam):
        return False
    if not await course_may_sell_exam(db, exam, course_id):
        return False
    if bool(getattr(exam, "b2c_sale_all_courses", False)):
        return True
    row = await db.scalar(
        select(ExamB2cSaleCourse.exam_id).where(
            ExamB2cSaleCourse.exam_id == int(exam.id),
            ExamB2cSaleCourse.course_id == int(course_id),
        )
    )
    return row is not None


async def assert_course_offered_exam(db: AsyncSession, exam: Exam, course_id: int) -> None:
    if not await exam_offered_to_course(db, exam, course_id):
        raise HTTPException(status_code=400, detail="Bu imtahan bu kursa yayımlanmayıb")


async def assert_listing_sellable(db: AsyncSession, listing: CourseExamListing) -> Exam:
    exam_id = getattr(listing, "exam_id", None)
    if exam_id is None and listing.catalog_item_id is not None:
        cat = await db.get(BookletCatalogItem, int(listing.catalog_item_id))
        exam_id = cat.exam_id if cat is not None else None
    if exam_id is None:
        raise HTTPException(status_code=400, detail="Listing imtahana bağlı deyil")
    exam = await assert_exam_can_be_listed(db, int(exam_id))
    await assert_course_offered_exam(db, exam, int(listing.course_id))
    return exam


async def assert_course_can_list_catalog(
    db: AsyncSession, *, course_id: int, catalog_item_id: int
) -> tuple[BookletCourseEntitlement, BookletCatalogItem]:
    """B2B PDF hüququ. B2C imtahan satışı bu yoxlamadan asılı deyil."""
    other = await db.scalar(
        select(BookletCourseEntitlement).where(
            BookletCourseEntitlement.catalog_item_id == int(catalog_item_id),
            BookletCourseEntitlement.course_id != int(course_id),
        )
    )
    ent = await get_course_entitlement(
        db, course_id=course_id, catalog_item_id=catalog_item_id
    )
    if ent is None:
        if other is not None:
            raise HTTPException(
                status_code=403,
                detail="Bu PDF başqa kursa aiddir və ya bu kursun hüququ yoxdur",
            )
        raise HTTPException(status_code=403, detail="Bu PDF üçün kurs hüququ yoxdur")
    cat = await db.get(BookletCatalogItem, int(catalog_item_id))
    if not catalog_is_sellable(cat):
        raise HTTPException(status_code=400, detail="PDF etibarsızdır və ya satışa bağlıdır")
    return ent, cat  # type: ignore[return-value]


async def listing_entitlement_valid(db: AsyncSession, listing: CourseExamListing) -> bool:
    try:
        await assert_listing_sellable(db, listing)
        return True
    except HTTPException:
        return False


async def get_listing_for_course_exam(
    db: AsyncSession, *, course_id: int, exam_id: int
) -> CourseExamListing | None:
    return await db.scalar(
        select(CourseExamListing).where(
            CourseExamListing.course_id == int(course_id),
            CourseExamListing.exam_id == int(exam_id),
        )
    )


async def get_listing_for_course_item(
    db: AsyncSession, *, course_id: int, catalog_item_id: int
) -> CourseExamListing | None:
    return await db.scalar(
        select(CourseExamListing).where(
            CourseExamListing.course_id == int(course_id),
            CourseExamListing.catalog_item_id == int(catalog_item_id),
        )
    )


async def list_grade_prices(
    db: AsyncSession, listing_id: int
) -> list[CourseExamListingGradePrice]:
    rows = (
        await db.scalars(
            select(CourseExamListingGradePrice)
            .where(CourseExamListingGradePrice.listing_id == int(listing_id))
            .order_by(CourseExamListingGradePrice.grade_level)
        )
    ).all()
    return list(rows)


async def _resolve_exam_for_create(
    db: AsyncSession, *, exam_id: int | None, catalog_item_id: int | None
) -> tuple[Exam, BookletCatalogItem | None]:
    cat = None
    if exam_id is None and catalog_item_id is not None:
        cat = await db.get(BookletCatalogItem, int(catalog_item_id))
        if cat is None:
            raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")
        exam_id = int(cat.exam_id)
    if exam_id is None:
        raise HTTPException(status_code=400, detail="exam_id lazımdır")
    exam = await assert_exam_can_be_listed(db, int(exam_id))
    if cat is None:
        cat = await catalog_for_exam(db, int(exam.id))
    return exam, cat


async def _sync_kassa_ticket_from_listing(
    db: AsyncSession, listing: CourseExamListing, exam: Exam | None
) -> None:
    """B2C qiyməti saxlananda kursun kassa biletini (ExamTicket) eyni qiymətlə sinxronlaşdırır."""
    from app.models.entities import ExamTicket

    if exam is None:
        exam = await db.get(Exam, int(listing.exam_id))
    if exam is None:
        return
    tickets = list(
        (
            await db.scalars(
                select(ExamTicket)
                .where(
                    ExamTicket.course_id == int(listing.course_id),
                    ExamTicket.exam_id == int(listing.exam_id),
                )
                .order_by(ExamTicket.is_active.desc(), ExamTicket.id.desc())
            )
        ).all()
    )
    ticket = tickets[0] if tickets else None
    price = round(max(0.0, float(listing.default_price_amount or 0)), 2)
    cur = (listing.currency or "AZN")[:8]
    if ticket is not None:
        ticket.price_amount = price
        ticket.currency = cur
        if listing.is_active:
            ticket.is_active = True
    elif listing.is_active:
        db.add(
            ExamTicket(
                course_id=int(listing.course_id),
                exam_id=int(listing.exam_id),
                title=f"{exam.title} — bilet",
                price_amount=price,
                currency=cur,
                quota=exam.seat_quota,
                is_active=True,
            )
        )
    await db.flush()


async def create_listing(
    db: AsyncSession,
    *,
    course_id: int,
    default_price_amount: float,
    currency: str,
    created_by_id: int | None,
    is_active: bool = True,
    exam_id: int | None = None,
    catalog_item_id: int | None = None,
) -> CourseExamListing:
    exam, cat = await _resolve_exam_for_create(
        db, exam_id=exam_id, catalog_item_id=catalog_item_id
    )
    await assert_course_offered_exam(db, exam, int(course_id))
    existing = await get_listing_for_course_exam(db, course_id=course_id, exam_id=int(exam.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Bu imtahan artıq satışa çıxarılıb")
    now = datetime.utcnow()
    row = CourseExamListing(
        course_id=int(course_id),
        exam_id=int(exam.id),
        catalog_item_id=int(cat.id) if cat is not None else None,
        session_id=int(exam.session_id),
        exam_type_slug=exam_type_slug_for(exam),
        default_price_amount=_assert_price(default_price_amount),
        currency=(currency or "AZN")[:8],
        is_active=bool(is_active),
        created_by_id=created_by_id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.flush()
    await _sync_kassa_ticket_from_listing(db, row, exam)
    return row


async def patch_listing(
    db: AsyncSession,
    listing: CourseExamListing,
    *,
    default_price_amount: float | None = None,
    currency: str | None = None,
    is_active: bool | None = None,
) -> CourseExamListing:
    if is_active is True:
        await assert_listing_sellable(db, listing)
    if default_price_amount is not None:
        listing.default_price_amount = _assert_price(default_price_amount)
    if currency is not None:
        listing.currency = currency[:8]
    if is_active is not None:
        listing.is_active = bool(is_active)
    listing.updated_at = datetime.utcnow()
    await db.flush()
    await _sync_kassa_ticket_from_listing(db, listing, None)
    return listing


async def upsert_grade_price(
    db: AsyncSession, listing: CourseExamListing, *, grade_level: int, price_amount: float
) -> CourseExamListingGradePrice:
    g = _assert_grade(grade_level)
    price = _assert_price(price_amount)
    row = await db.scalar(
        select(CourseExamListingGradePrice).where(
            CourseExamListingGradePrice.listing_id == int(listing.id),
            CourseExamListingGradePrice.grade_level == g,
        )
    )
    now = datetime.utcnow()
    if row is None:
        row = CourseExamListingGradePrice(
            listing_id=int(listing.id),
            grade_level=g,
            price_amount=price,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    else:
        row.price_amount = price
        row.updated_at = now
    listing.updated_at = now
    await db.flush()
    return row


async def delete_grade_price(
    db: AsyncSession, listing: CourseExamListing, *, grade_level: int
) -> None:
    g = _assert_grade(grade_level)
    row = await db.scalar(
        select(CourseExamListingGradePrice).where(
            CourseExamListingGradePrice.listing_id == int(listing.id),
            CourseExamListingGradePrice.grade_level == g,
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Sinif qiyməti tapılmadı")
    await db.delete(row)
    listing.updated_at = datetime.utcnow()
    await db.flush()


async def list_course_listings(
    db: AsyncSession,
    course_id: int,
    *,
    session_id: int | None = None,
    exam_type_slug: str | None = None,
) -> list[CourseExamListing]:
    q = (
        select(CourseExamListing)
        .where(CourseExamListing.course_id == int(course_id))
        .order_by(CourseExamListing.id.desc())
    )
    if session_id is not None:
        q = q.where(CourseExamListing.session_id == int(session_id))
    if exam_type_slug:
        q = q.where(CourseExamListing.exam_type_slug == exam_type_slug)
    return list((await db.scalars(q)).all())


async def list_eligible_exams(
    db: AsyncSession,
    course_id: int,
    *,
    session_id: int | None = None,
    exam_type_slug: str | None = None,
) -> list[dict]:
    q = (
        select(Exam, ExamSession, CourseExamListing)
        .outerjoin(ExamSession, ExamSession.id == Exam.session_id)
        .outerjoin(
            CourseExamListing,
            (CourseExamListing.course_id == int(course_id))
            & (CourseExamListing.exam_id == Exam.id),
        )
        .where(
            Exam.is_active.is_(True),
            Exam.b2c_sale_published.is_(True),
            Exam.session_id.isnot(None),
            Exam.grade_level.isnot(None),
            or_(
                Exam.b2c_sale_all_courses.is_(True),
                Exam.id.in_(
                    select(ExamB2cSaleCourse.exam_id).where(
                        ExamB2cSaleCourse.course_id == int(course_id)
                    )
                ),
            ),
        )
        .order_by(Exam.session_id, Exam.exam_category, Exam.grade_level, Exam.id)
    )
    if session_id is not None:
        q = q.where(Exam.session_id == int(session_id))
    from app.services.datetime_utils import as_utc_aware
    from app.services.ticket_event import course_tickets, ticket_sitting

    tickets = await course_tickets(db, course_id)
    out: list[dict] = []
    for exam, sess, listing in (await db.execute(q)).all():
        slug = exam_type_slug_for(exam)
        if exam_type_slug and slug != exam_type_slug:
            continue
        cat = await catalog_for_exam(db, int(exam.id))
        out.append(
            {
                "exam_id": int(exam.id),
                "catalog_item_id": int(cat.id) if cat is not None else None,
                "entitlement_id": None,
                "session_id": int(exam.session_id),
                "session_title": sess.title if sess is not None else None,
                "exam_type_slug": slug,
                "grade_level": int(exam.grade_level),
                "language_section": exam.language_section,
                "title": catalog_title_for(exam),
                "list_price_amount": float(exam.list_price_amount or 0),
                "list_price_currency": exam.list_price_currency or "AZN",
                "has_pdf": bool((exam.external_booklet_object_key or "").strip()),
                "listing_id": int(listing.id) if listing is not None else None,
                "listed": listing is not None,
                "starts_at": as_utc_aware(ticket_sitting(tickets.get(int(exam.id)), exam)[0]),
            }
        )
    return out


async def set_course_exam_time(db: AsyncSession, course_id: int, exam_id: int, starts_at: datetime) -> datetime:
    """Yalnız bu kursun bu imtahanı üçün başlama vaxtı; satış vəziyyəti dəyişmir."""
    from app.models.entities import ExamTicket
    from app.services.datetime_utils import PAST_GRACE, as_utc_aware, as_utc_naive, utc_now_naive
    from app.services.session_courses import course_list_price

    exam = await assert_exam_can_be_listed(db, exam_id)
    await assert_course_offered_exam(db, exam, int(course_id))
    at = as_utc_naive(starts_at)
    if at < utc_now_naive() - PAST_GRACE:
        raise HTTPException(status_code=400, detail="Başlama vaxtı keçmişdə ola bilməz")
    tickets = list(
        (
            await db.scalars(
                select(ExamTicket).where(ExamTicket.course_id == int(course_id), ExamTicket.exam_id == int(exam.id))
            )
        ).all()
    )
    if not tickets:
        listing = await get_listing_for_course_exam(db, course_id=course_id, exam_id=int(exam.id))
        ticket = ExamTicket(
            course_id=int(course_id),
            exam_id=int(exam.id),
            title=f"{exam.title} — bilet",
            price_amount=float(listing.default_price_amount or 0) if listing else await course_list_price(db, exam, course_id),
            currency=(listing.currency if listing else exam.list_price_currency) or "AZN",
            quota=exam.seat_quota,
            is_active=bool(listing and listing.is_active),
        )
        db.add(ticket)
        tickets = [ticket]
    for t in tickets:
        t.event_starts_at = at
    await db.flush()
    return as_utc_aware(at)


async def list_eligible_catalog(
    db: AsyncSession,
    course_id: int,
    *,
    session_id: int | None = None,
    exam_type_slug: str | None = None,
) -> list[dict]:
    return await list_eligible_exams(
        db, course_id, session_id=session_id, exam_type_slug=exam_type_slug
    )


async def set_exam_b2c_published(
    db: AsyncSession,
    exam_id: int,
    published: bool,
    *,
    all_courses: bool = False,
    course_ids: list[int] | None = None,
) -> Exam:
    exam = await db.get(Exam, int(exam_id))
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    if published:
        if exam.session_id is None or exam.grade_level is None:
            raise HTTPException(status_code=400, detail="Sessiya və sinif olmadan satışa yayımlamaq olmaz")
        if not bool(exam.is_active):
            raise HTTPException(status_code=400, detail="Deaktiv imtahan satışa yayımlana bilməz")
        chosen = sorted({int(course_id) for course_id in (course_ids or [])})
        if not all_courses and not chosen:
            raise HTTPException(status_code=400, detail="Ən azı bir kurs seçin")
        if chosen and not all_courses:
            found = set(
                (
                    await db.scalars(select(Course.id).where(Course.id.in_(chosen)))
                ).all()
            )
            missing = [course_id for course_id in chosen if course_id not in found]
            if missing:
                raise HTTPException(status_code=400, detail="Kurs tapılmadı")
        exam.b2c_sale_all_courses = bool(all_courses)
        await db.execute(delete(ExamB2cSaleCourse).where(ExamB2cSaleCourse.exam_id == int(exam.id)))
        if not all_courses:
            for course_id in chosen:
                db.add(ExamB2cSaleCourse(exam_id=int(exam.id), course_id=course_id))
    else:
        exam.b2c_sale_all_courses = False
        await db.execute(delete(ExamB2cSaleCourse).where(ExamB2cSaleCourse.exam_id == int(exam.id)))
    exam.b2c_sale_published = bool(published)
    await db.flush()
    return exam


async def list_admin_sale_exams(
    db: AsyncSession,
    *,
    session_id: int | None = None,
    exam_type_slug: str | None = None,
) -> list[dict]:
    q = select(Exam, ExamSession).outerjoin(ExamSession, ExamSession.id == Exam.session_id)
    if session_id is not None:
        q = q.where(Exam.session_id == int(session_id))
    q = q.order_by(Exam.session_id, Exam.grade_level, Exam.id)
    rows = (await db.execute(q)).all()
    exam_ids = [int(exam.id) for exam, _sess in rows]
    targets: dict[int, list[int]] = {exam_id: [] for exam_id in exam_ids}
    if exam_ids:
        for exam_id, course_id in (
            await db.execute(
                select(ExamB2cSaleCourse.exam_id, ExamB2cSaleCourse.course_id).where(
                    ExamB2cSaleCourse.exam_id.in_(exam_ids)
                )
            )
        ).all():
            targets[int(exam_id)].append(int(course_id))
    out: list[dict] = []
    for exam, sess in rows:
        slug = exam_type_slug_for(exam)
        if exam_type_slug and slug != exam_type_slug:
            continue
        out.append(
            {
                "exam_id": int(exam.id),
                "title": exam.title,
                "session_id": exam.session_id,
                "session_title": sess.title if sess is not None else None,
                "exam_type_slug": slug,
                "grade_level": exam.grade_level,
                "language_section": exam.language_section,
                "has_pdf": bool((exam.external_booklet_object_key or "").strip()),
                "b2c_sale_published": bool(exam.b2c_sale_published),
                "b2c_sale_all_courses": bool(exam.b2c_sale_all_courses),
                "course_ids": targets.get(int(exam.id), []),
                "is_active": bool(exam.is_active),
            }
        )
    return out
