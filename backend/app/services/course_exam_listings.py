"""N1: listing + sinif qiymətləri. B2B booklet axınına toxunmur."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    CourseExamListing,
    CourseExamListingGradePrice,
    ExamSession,
)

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
    if cat is None:
        return False
    if not bool(cat.is_published):
        return False
    if not (cat.object_key or "").strip():
        return False
    return True


async def assert_course_can_list_catalog(
    db: AsyncSession, *, course_id: int, catalog_item_id: int
) -> tuple[BookletCourseEntitlement, BookletCatalogItem]:
    """Yalnız bu kursun etibarlı entitlement-i olan PDF listing edilə bilər."""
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
        await assert_course_can_list_catalog(
            db, course_id=int(listing.course_id), catalog_item_id=int(listing.catalog_item_id)
        )
        return True
    except HTTPException:
        return False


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


async def create_listing(
    db: AsyncSession,
    *,
    course_id: int,
    catalog_item_id: int,
    default_price_amount: float,
    currency: str,
    created_by_id: int | None,
    is_active: bool = True,
) -> CourseExamListing:
    _ent, cat = await assert_course_can_list_catalog(
        db, course_id=course_id, catalog_item_id=catalog_item_id
    )
    existing = await get_listing_for_course_item(
        db, course_id=course_id, catalog_item_id=catalog_item_id
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="Bu imtahan artıq satışa çıxarılıb")
    now = datetime.utcnow()
    row = CourseExamListing(
        course_id=int(course_id),
        catalog_item_id=int(catalog_item_id),
        session_id=int(cat.session_id),
        exam_type_slug=str(cat.exam_type_slug),
        default_price_amount=_assert_price(default_price_amount),
        currency=(currency or "AZN")[:8],
        is_active=bool(is_active),
        created_by_id=created_by_id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.flush()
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
        await assert_course_can_list_catalog(
            db,
            course_id=int(listing.course_id),
            catalog_item_id=int(listing.catalog_item_id),
        )
    if default_price_amount is not None:
        listing.default_price_amount = _assert_price(default_price_amount)
        # Fərdi sinif qiymətləri dəyişmir.
    if currency is not None:
        listing.currency = currency[:8]
    if is_active is not None:
        listing.is_active = bool(is_active)
    listing.updated_at = datetime.utcnow()
    await db.flush()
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


async def list_eligible_catalog(
    db: AsyncSession,
    course_id: int,
    *,
    session_id: int | None = None,
    exam_type_slug: str | None = None,
) -> list[dict]:
    q = (
        select(BookletCourseEntitlement, BookletCatalogItem, ExamSession, CourseExamListing)
        .join(
            BookletCatalogItem,
            BookletCatalogItem.id == BookletCourseEntitlement.catalog_item_id,
        )
        .outerjoin(ExamSession, ExamSession.id == BookletCatalogItem.session_id)
        .outerjoin(
            CourseExamListing,
            (CourseExamListing.course_id == BookletCourseEntitlement.course_id)
            & (CourseExamListing.catalog_item_id == BookletCourseEntitlement.catalog_item_id),
        )
        .where(BookletCourseEntitlement.course_id == int(course_id))
        .order_by(
            BookletCatalogItem.session_id,
            BookletCatalogItem.exam_type_slug,
            BookletCatalogItem.grade_level,
            BookletCatalogItem.id,
        )
    )
    if session_id is not None:
        q = q.where(BookletCatalogItem.session_id == int(session_id))
    if exam_type_slug:
        q = q.where(BookletCatalogItem.exam_type_slug == exam_type_slug)
    out: list[dict] = []
    for ent, cat, sess, listing in (await db.execute(q)).all():
        if not catalog_is_sellable(cat):
            continue
        out.append(
            {
                "catalog_item_id": int(cat.id),
                "entitlement_id": int(ent.id),
                "session_id": int(cat.session_id),
                "session_title": sess.title if sess is not None else None,
                "exam_id": int(cat.exam_id),
                "exam_type_slug": cat.exam_type_slug,
                "grade_level": int(cat.grade_level),
                "language_section": cat.language_section,
                "title": cat.title,
                "listing_id": int(listing.id) if listing is not None else None,
                "listed": listing is not None,
            }
        )
    return out
