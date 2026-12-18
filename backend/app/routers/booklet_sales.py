"""Kurs PDF kitabça satışı — admin catalog/offers (feature flag ilə)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import BookletCatalogItem, BookletCourseOffer, Course, User
from app.schemas.booklet_sales import (
    BookletCatalogItemOut,
    BookletCatalogPublishPatch,
    BookletCourseOfferOut,
    BookletCourseOfferPatch,
    BookletCourseOfferUpsert,
)
from app.services import booklet_catalog as catalog_svc

router = APIRouter(prefix="/api/booklets", tags=["booklets"])


def _require_flag() -> None:
    if not get_settings().booklet_course_sales_enabled:
        raise HTTPException(status_code=404, detail="Kitabça satış modulu aktiv deyil")


@router.get("/catalog", response_model=list[BookletCatalogItemOut])
async def list_catalog(
    session_id: int | None = Query(None),
    published_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    q = select(BookletCatalogItem).order_by(
        BookletCatalogItem.session_id, BookletCatalogItem.grade_level, BookletCatalogItem.id
    )
    if session_id is not None:
        q = q.where(BookletCatalogItem.session_id == session_id)
    if published_only:
        q = q.where(BookletCatalogItem.is_published.is_(True))
    rows = (await db.execute(q)).scalars().all()
    return [BookletCatalogItemOut.model_validate(r) for r in rows]


@router.patch("/catalog/{catalog_item_id}", response_model=BookletCatalogItemOut)
async def patch_catalog_publish(
    catalog_item_id: int,
    body: BookletCatalogPublishPatch,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    row = await db.get(BookletCatalogItem, catalog_item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")
    if body.is_published and not (row.object_key or "").strip():
        raise HTTPException(status_code=400, detail="PDF olmadan yayımlamaq olmaz")
    row.is_published = bool(body.is_published)
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return BookletCatalogItemOut.model_validate(row)


@router.post("/catalog/{catalog_item_id}/archive", response_model=BookletCatalogItemOut)
async def archive_catalog(
    catalog_item_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    row = await catalog_svc.archive_catalog_item(db, catalog_item_id)
    await db.commit()
    await db.refresh(row)
    return BookletCatalogItemOut.model_validate(row)


@router.delete("/catalog/{catalog_item_id}")
async def delete_catalog(
    catalog_item_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    await catalog_svc.delete_catalog_item_if_allowed(db, catalog_item_id)
    await db.commit()
    return {"ok": True}


@router.get("/offers", response_model=list[BookletCourseOfferOut])
async def list_offers(
    course_id: int | None = Query(None),
    catalog_item_id: int | None = Query(None),
    active_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    q = select(BookletCourseOffer).order_by(BookletCourseOffer.id.desc())
    if course_id is not None:
        q = q.where(BookletCourseOffer.course_id == course_id)
    if catalog_item_id is not None:
        q = q.where(BookletCourseOffer.catalog_item_id == catalog_item_id)
    if active_only:
        q = q.where(BookletCourseOffer.is_active.is_(True))
    rows = (await db.execute(q)).scalars().all()
    return [BookletCourseOfferOut.model_validate(r) for r in rows]


@router.put("/offers", response_model=BookletCourseOfferOut)
async def upsert_offer(
    body: BookletCourseOfferUpsert,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    course = await db.get(Course, body.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Kurs tapılmadı")
    row = await catalog_svc.upsert_course_offer(
        db,
        catalog_item_id=body.catalog_item_id,
        course_id=body.course_id,
        price_amount=body.price_amount,
        currency=body.currency,
        is_active=body.is_active,
    )
    await db.commit()
    await db.refresh(row)
    return BookletCourseOfferOut.model_validate(row)


@router.patch("/offers/{offer_id}", response_model=BookletCourseOfferOut)
async def patch_offer(
    offer_id: int,
    body: BookletCourseOfferPatch,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    _require_flag()
    row = await db.get(BookletCourseOffer, offer_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Təklif tapılmadı")
    if body.price_amount is not None:
        row.price_amount = float(body.price_amount)
    if body.currency is not None:
        row.currency = body.currency[:8]
    if body.is_active is not None:
        row.is_active = bool(body.is_active)
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return BookletCourseOfferOut.model_validate(row)
