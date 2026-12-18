"""Kurs PDF kataloqu — Exam PDF ilə booklet_catalog_items sinxronu + offer köməkçiləri."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseOffer,
    BookletOrder,
    Exam,
)


def exam_type_slug_for(exam: Exam) -> str:
    return (exam.exam_category or "custom").strip().lower() or "custom"


def catalog_title_for(exam: Exam) -> str:
    title = (exam.title or "").strip()
    if title:
        return title[:255]
    slug = exam_type_slug_for(exam)
    grade = exam.grade_level
    if grade is not None:
        return f"{slug} · {grade}-ci sinif"[:255]
    return slug[:255]


async def get_catalog_by_exam_id(db: AsyncSession, exam_id: int) -> BookletCatalogItem | None:
    return await db.scalar(
        select(BookletCatalogItem).where(BookletCatalogItem.exam_id == exam_id)
    )


async def catalog_has_orders(db: AsyncSession, catalog_item_id: int) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(BookletOrder)
        .where(BookletOrder.catalog_item_id == catalog_item_id)
    )
    return int(n or 0) > 0


async def sync_catalog_from_exam(
    db: AsyncSession,
    exam: Exam,
    *,
    publish: bool = True,
) -> BookletCatalogItem | None:
    """
    PDF yüklənəndə / AI store-da: exam_id üzrə upsert.
    session_id və object_key yoxdursa sinxron atlanır (None).
    """
    key = (exam.external_booklet_object_key or "").strip()
    if not key:
        return None
    if exam.session_id is None:
        return None
    if exam.grade_level is None:
        # Sinif ierarxiyası tələb olunur — yenə də sinxron et, grade=0 sentinel yox; skip
        return None

    existing = await get_catalog_by_exam_id(db, int(exam.id))
    now = datetime.utcnow()
    if existing is None:
        row = BookletCatalogItem(
            session_id=int(exam.session_id),
            exam_id=int(exam.id),
            exam_type_slug=exam_type_slug_for(exam),
            grade_level=int(exam.grade_level),
            language_section=(exam.language_section or None),
            title=catalog_title_for(exam),
            object_key=key,
            is_published=bool(publish),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        await db.flush()
        return row

    existing.session_id = int(exam.session_id)
    existing.exam_type_slug = exam_type_slug_for(exam)
    existing.grade_level = int(exam.grade_level)
    existing.language_section = exam.language_section or None
    existing.title = catalog_title_for(exam)
    existing.object_key = key
    if publish:
        existing.is_published = True
    existing.updated_at = now
    await db.flush()
    return existing


async def unpublish_catalog_for_exam(db: AsyncSession, exam: Exam) -> BookletCatalogItem | None:
    """Exam PDF silinəndə: yayımdan çıxar, object_key təmizlə; sifariş varsa sətir saxlanır."""
    row = await get_catalog_by_exam_id(db, int(exam.id))
    if row is None:
        return None
    row.is_published = False
    row.object_key = ""
    row.updated_at = datetime.utcnow()
    # Aktiv təklifləri passiv et
    offers = (
        await db.execute(
            select(BookletCourseOffer).where(BookletCourseOffer.catalog_item_id == row.id)
        )
    ).scalars().all()
    for off in offers:
        off.is_active = False
        off.updated_at = datetime.utcnow()
    await db.flush()
    return row


async def archive_catalog_item(db: AsyncSession, catalog_item_id: int) -> BookletCatalogItem:
    """Yayımdan çıxarma / arxiv — fiziki silmə yox."""
    row = await db.get(BookletCatalogItem, catalog_item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")
    row.is_published = False
    row.updated_at = datetime.utcnow()
    offers = (
        await db.execute(
            select(BookletCourseOffer).where(BookletCourseOffer.catalog_item_id == row.id)
        )
    ).scalars().all()
    for off in offers:
        off.is_active = False
        off.updated_at = datetime.utcnow()
    await db.flush()
    return row


async def delete_catalog_item_if_allowed(db: AsyncSession, catalog_item_id: int) -> None:
    """Sifariş varsa 409; yoxdursa fiziki sil."""
    row = await db.get(BookletCatalogItem, catalog_item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")
    if await catalog_has_orders(db, catalog_item_id):
        raise HTTPException(
            status_code=409,
            detail="Sifarişi olan kataloq silinə bilməz — arxivləşdirin (unpublish)",
        )
    await db.delete(row)
    await db.flush()


async def upsert_course_offer(
    db: AsyncSession,
    *,
    catalog_item_id: int,
    course_id: int,
    price_amount: float,
    currency: str = "AZN",
    is_active: bool = True,
) -> BookletCourseOffer:
    item = await db.get(BookletCatalogItem, catalog_item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")
    if price_amount < 0:
        raise HTTPException(status_code=400, detail="Qiymət mənfi ola bilməz")

    existing = await db.scalar(
        select(BookletCourseOffer).where(
            BookletCourseOffer.catalog_item_id == catalog_item_id,
            BookletCourseOffer.course_id == course_id,
        )
    )
    now = datetime.utcnow()
    if existing is None:
        row = BookletCourseOffer(
            catalog_item_id=catalog_item_id,
            course_id=course_id,
            price_amount=float(price_amount),
            currency=(currency or "AZN")[:8],
            is_active=bool(is_active),
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        await db.flush()
        return row

    existing.price_amount = float(price_amount)
    existing.currency = (currency or "AZN")[:8]
    existing.is_active = bool(is_active)
    existing.updated_at = now
    await db.flush()
    return existing
