"""N3: şagird B2C imtahan marketplace — region/axtarış/listing. Online imtahan deyil."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Area,
    BookletCatalogItem,
    BookletCourseEntitlement,
    Course,
    CourseExamListing,
    Exam,
    ExamSaleApplication,
    ExamSession,
    Region,
    Student,
)
from app.services.course_exam_listings import (
    catalog_is_sellable,
    list_grade_prices,
    resolve_listing_price,
)


async def _region_name(db: AsyncSession, region_id: int | None) -> str | None:
    if region_id is None:
        return None
    row = await db.get(Region, int(region_id))
    return row.name if row else None


async def _area_name(db: AsyncSession, area_id: int | None) -> str | None:
    if area_id is None:
        return None
    row = await db.get(Area, int(area_id))
    return row.name if row else None


def _active_listing_exists_subq():
    """Aktiv listing + entitlement + satıla bilən katalog."""
    return (
        select(CourseExamListing.course_id)
        .join(
            BookletCourseEntitlement,
            (BookletCourseEntitlement.course_id == CourseExamListing.course_id)
            & (BookletCourseEntitlement.catalog_item_id == CourseExamListing.catalog_item_id),
        )
        .join(
            BookletCatalogItem,
            BookletCatalogItem.id == CourseExamListing.catalog_item_id,
        )
        .where(
            CourseExamListing.is_active.is_(True),
            BookletCatalogItem.is_published.is_(True),
            BookletCatalogItem.object_key.isnot(None),
            BookletCatalogItem.object_key != "",
        )
        .distinct()
    )


async def list_marketplace_courses(
    db: AsyncSession,
    *,
    q: str | None,
    region_id: int | None,
    area_id: int | None,
) -> list[dict]:
    """Ad axtarışı ərazi filtrini keçir; default-da region (və area üstünlüyü)."""
    search = (q or "").strip()
    # Default: yalnız region seçilmiş olanda; axtarış ərazi filtrini keçir.
    if not search and region_id is None:
        return []
    subq = _active_listing_exists_subq()
    stmt = (
        select(Course)
        .where(
            Course.is_active.is_(True),
            Course.id.in_(subq),
        )
    )
    if search:
        stmt = stmt.where(Course.name.ilike(f"%{search}%")).order_by(Course.name.asc())
    else:
        # Yerləşməsiz kurslar default nəticəyə düşməsin
        stmt = stmt.where(
            Course.region_id.isnot(None),
            Course.region_id == int(region_id),
        )
        if area_id is not None:
            stmt = stmt.order_by(
                (Course.area_id == int(area_id)).desc(),
                Course.name.asc(),
            )
        else:
            stmt = stmt.order_by(Course.name.asc())

    courses = list((await db.scalars(stmt.limit(100))).all())
    out: list[dict] = []
    for c in courses:
        listing_count = await db.scalar(
            select(func.count())
            .select_from(CourseExamListing)
            .join(
                BookletCourseEntitlement,
                (BookletCourseEntitlement.course_id == CourseExamListing.course_id)
                & (BookletCourseEntitlement.catalog_item_id == CourseExamListing.catalog_item_id),
            )
            .join(
                BookletCatalogItem,
                BookletCatalogItem.id == CourseExamListing.catalog_item_id,
            )
            .where(
                CourseExamListing.course_id == int(c.id),
                CourseExamListing.is_active.is_(True),
                BookletCatalogItem.is_published.is_(True),
                BookletCatalogItem.object_key.isnot(None),
                BookletCatalogItem.object_key != "",
            )
        )
        out.append(
            {
                "course_id": int(c.id),
                "course_name": c.name,
                "address": c.address,
                "phone": c.phone,
                "region_id": c.region_id,
                "region_name": await _region_name(db, c.region_id),
                "area_id": c.area_id,
                "area_name": await _area_name(db, c.area_id),
                "active_listing_count": int(listing_count or 0),
            }
        )
    return out


async def get_marketplace_course(db: AsyncSession, course_id: int) -> dict:
    course = await db.get(Course, int(course_id))
    if course is None or not course.is_active:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    return {
        "course_id": int(course.id),
        "course_name": course.name,
        "address": course.address,
        "phone": course.phone,
        "region_id": course.region_id,
        "region_name": await _region_name(db, course.region_id),
        "area_id": course.area_id,
        "area_name": await _area_name(db, course.area_id),
    }


async def _student_app_status(
    db: AsyncSession, *, student_id: int, course_id: int, exam_id: int
) -> str | None:
    row = await db.scalar(
        select(ExamSaleApplication)
        .where(
            ExamSaleApplication.student_id == int(student_id),
            ExamSaleApplication.course_id == int(course_id),
            ExamSaleApplication.exam_id == int(exam_id),
            ExamSaleApplication.status.in_(("pending", "confirmed")),
        )
        .order_by(ExamSaleApplication.id.desc())
        .limit(1)
    )
    return row.status if row else None


async def list_marketplace_listings(
    db: AsyncSession,
    *,
    course_id: int,
    student: Student,
) -> list[dict]:
    course = await db.get(Course, int(course_id))
    if course is None or not course.is_active:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")

    rows = (
        await db.execute(
            select(CourseExamListing, BookletCatalogItem, ExamSession, Exam)
            .join(
                BookletCourseEntitlement,
                (BookletCourseEntitlement.course_id == CourseExamListing.course_id)
                & (BookletCourseEntitlement.catalog_item_id == CourseExamListing.catalog_item_id),
            )
            .join(
                BookletCatalogItem,
                BookletCatalogItem.id == CourseExamListing.catalog_item_id,
            )
            .outerjoin(ExamSession, ExamSession.id == CourseExamListing.session_id)
            .outerjoin(Exam, Exam.id == BookletCatalogItem.exam_id)
            .where(
                CourseExamListing.course_id == int(course_id),
                CourseExamListing.is_active.is_(True),
            )
            .order_by(CourseExamListing.id.desc())
        )
    ).all()

    out: list[dict] = []
    for listing, cat, session, exam in rows:
        if not catalog_is_sellable(cat):
            continue
        if exam is not None and not bool(exam.is_active):
            continue
        # Şagird yalnız öz sinfinə uyğun listing görür
        if int(cat.grade_level) != int(student.grade_level):
            continue
        grades = await list_grade_prices(db, int(listing.id))
        price, source = resolve_listing_price(
            float(listing.default_price_amount or 0), grades, int(student.grade_level)
        )
        status = await _student_app_status(
            db,
            student_id=int(student.id),
            course_id=int(course_id),
            exam_id=int(cat.exam_id),
        )
        out.append(
            {
                "listing_id": int(listing.id),
                "course_id": int(course.id),
                "course_name": course.name,
                "region_id": course.region_id,
                "region_name": await _region_name(db, course.region_id),
                "area_id": course.area_id,
                "area_name": await _area_name(db, course.area_id),
                "catalog_item_id": int(cat.id),
                "exam_id": int(cat.exam_id),
                "exam_title": (exam.title if exam else None) or cat.title,
                "session_id": int(listing.session_id),
                "session_title": session.title if session else None,
                "exam_type_slug": listing.exam_type_slug,
                "grade_level": int(cat.grade_level),
                "scheduled_at": exam.scheduled_at if exam else None,
                "venue": (exam.venue if exam else None) or course.address,
                "city": exam.city if exam else None,
                "price_amount": float(price),
                "currency": listing.currency or "AZN",
                "price_source": source,
                "application_status": status,
            }
        )
    return out


async def compare_listing_offers(
    db: AsyncSession,
    *,
    listing_id: int,
    student: Student,
) -> list[dict]:
    """Eyni imtahanı satan digər kursların qiymət müqayisəsi."""
    base = await db.get(CourseExamListing, int(listing_id))
    if base is None or not base.is_active:
        raise HTTPException(status_code=404, detail="Listing tapılmadı")
    cat = await db.get(BookletCatalogItem, int(base.catalog_item_id))
    if cat is None or not catalog_is_sellable(cat):
        raise HTTPException(status_code=404, detail="Listing satıla bilməz")
    if student.grade_level is None:
        raise HTTPException(status_code=400, detail="Şagirdin sinfi təyin edilməyib")
    if int(cat.grade_level) != int(student.grade_level):
        raise HTTPException(status_code=400, detail="İmtahan şagirdin sinfinə uyğun deyil")

    rows = (
        await db.execute(
            select(CourseExamListing, Course)
            .join(Course, Course.id == CourseExamListing.course_id)
            .join(
                BookletCourseEntitlement,
                (BookletCourseEntitlement.course_id == CourseExamListing.course_id)
                & (BookletCourseEntitlement.catalog_item_id == CourseExamListing.catalog_item_id),
            )
            .where(
                CourseExamListing.catalog_item_id == int(cat.id),
                CourseExamListing.is_active.is_(True),
                Course.is_active.is_(True),
            )
            .order_by(CourseExamListing.id.asc())
        )
    ).all()

    out: list[dict] = []
    for listing, course in rows:
        grades = await list_grade_prices(db, int(listing.id))
        price, source = resolve_listing_price(
            float(listing.default_price_amount or 0), grades, int(student.grade_level)
        )
        status = await _student_app_status(
            db,
            student_id=int(student.id),
            course_id=int(course.id),
            exam_id=int(cat.exam_id),
        )
        out.append(
            {
                "listing_id": int(listing.id),
                "course_id": int(course.id),
                "course_name": course.name,
                "region_id": course.region_id,
                "region_name": await _region_name(db, course.region_id),
                "area_id": course.area_id,
                "area_name": await _area_name(db, course.area_id),
                "exam_id": int(cat.exam_id),
                "price_amount": float(price),
                "currency": listing.currency or "AZN",
                "price_source": source,
                "application_status": status,
                "is_current": int(listing.id) == int(listing_id),
            }
        )
    out.sort(key=lambda x: (x["price_amount"], x["course_name"]))
    return out
