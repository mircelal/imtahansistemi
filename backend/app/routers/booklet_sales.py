"""Kurs PDF kitabça satışı — catalog/offers/orders + qorunan view/print (feature flag)."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import (
    ensure_course_access,
    ensure_course_manager_or_admin,
    get_current_user,
    get_optional_user,
    require_admin,
)
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    Course,
    User,
    UserRole,
)
from app.schemas.booklet_sales import (
    BookletAdminGrant,
    BookletCatalogItemOut,
    BookletCatalogPublishPatch,
    BookletConfirmResult,
    BookletCourseOfferOut,
    BookletCourseOfferPatch,
    BookletCourseOfferUpsert,
    BookletEntitlementMineOut,
    BookletEntitlementOut,
    BookletOrderConfirm,
    BookletOrderCreate,
    BookletOrderOut,
    BookletViewTokenOut,
)
from app.services import booklet_catalog as catalog_svc
from app.services import booklet_orders as order_svc
from app.services import booklet_view as view_svc

router = APIRouter(prefix="/api/booklets", tags=["booklets"])


def _require_flag() -> None:
    if not get_settings().booklet_course_sales_enabled:
        raise HTTPException(status_code=404, detail="Kitabça satış modulu aktiv deyil")


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _forbid_operator_writes(user: User) -> None:
    if user.role == UserRole.OPERATOR:
        raise HTTPException(status_code=403, detail="Operator bu əməliyyatı edə bilməz")


async def _offer_out(db: AsyncSession, row: BookletCourseOffer) -> BookletCourseOfferOut:
    cat = await db.get(BookletCatalogItem, int(row.catalog_item_id))
    return BookletCourseOfferOut.from_row(row, cat)


async def _order_for_manager_or_admin(
    db: AsyncSession, order_id: int, user: User
) -> BookletOrder:
    order = await db.get(BookletOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Sifariş tapılmadı")
    await ensure_course_manager_or_admin(int(order.course_id), user, db)
    return order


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
    return [BookletCatalogItemOut.from_row(r) for r in rows]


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
    return BookletCatalogItemOut.from_row(row)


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
    return BookletCatalogItemOut.from_row(row)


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
    return [await _offer_out(db, r) for r in rows]


@router.get("/offers/mine", response_model=list[BookletCourseOfferOut])
async def list_my_offers(
    course_id: int = Query(...),
    active_only: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Manager/admin — yalnız server tərəfində yoxlanmış kursun təklifləri. Operator 403."""
    _require_flag()
    _forbid_operator_writes(user)
    await ensure_course_manager_or_admin(course_id, user, db)
    q = (
        select(BookletCourseOffer)
        .where(BookletCourseOffer.course_id == course_id)
        .order_by(BookletCourseOffer.id.desc())
    )
    if active_only:
        q = q.where(BookletCourseOffer.is_active.is_(True))
    rows = (await db.execute(q)).scalars().all()
    return [await _offer_out(db, r) for r in rows]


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
    return await _offer_out(db, row)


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
    return await _offer_out(db, row)


@router.post("/orders", response_model=BookletOrderOut)
async def create_order(
    body: BookletOrderCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    _forbid_operator_writes(user)
    await ensure_course_manager_or_admin(body.course_id, user, db)
    order = await order_svc.create_booklet_order(
        db,
        course_id=body.course_id,
        offer_id=body.offer_id,
        actor=user,
        ip_address=_client_ip(request),
    )
    await db.commit()
    await db.refresh(order)
    return BookletOrderOut.model_validate(order)


@router.post("/orders/{order_id}/confirm", response_model=BookletConfirmResult)
async def confirm_order(
    order_id: int,
    request: Request,
    body: BookletOrderConfirm | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    _forbid_operator_writes(user)
    await _order_for_manager_or_admin(db, order_id, user)
    method = body.payment_method if body else None
    try:
        order, ent = await order_svc.confirm_booklet_order(
            db,
            order_id=order_id,
            actor=user,
            payment_method=method,
            ip_address=_client_ip(request),
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(order)
    await db.refresh(ent)
    return BookletConfirmResult(
        order=BookletOrderOut.model_validate(order),
        entitlement=BookletEntitlementOut.model_validate(ent),
    )


@router.post("/orders/{order_id}/cancel", response_model=BookletOrderOut)
async def cancel_order(
    order_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    _forbid_operator_writes(user)
    await _order_for_manager_or_admin(db, order_id, user)
    order = await order_svc.cancel_booklet_order(
        db, order_id=order_id, actor=user, ip_address=_client_ip(request)
    )
    await db.commit()
    await db.refresh(order)
    return BookletOrderOut.model_validate(order)


@router.post("/orders/admin-grant", response_model=BookletConfirmResult)
async def admin_grant(
    body: BookletAdminGrant,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    _require_flag()
    try:
        order, ent = await order_svc.admin_grant_booklet(
            db,
            course_id=body.course_id,
            catalog_item_id=body.catalog_item_id,
            actor=user,
            ip_address=_client_ip(request),
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(order)
    await db.refresh(ent)
    return BookletConfirmResult(
        order=BookletOrderOut.model_validate(order),
        entitlement=BookletEntitlementOut.model_validate(ent),
    )


@router.post("/orders/{order_id}/refund", response_model=BookletOrderOut)
async def refund_order(
    order_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    _require_flag()
    try:
        order = await order_svc.refund_booklet_order_wallet(
            db, order_id=order_id, actor=user, ip_address=_client_ip(request)
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    await db.refresh(order)
    return BookletOrderOut.model_validate(order)


@router.get("/entitlements/mine", response_model=list[BookletEntitlementMineOut])
async def list_my_entitlements(
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Kursun əldə etdiyi PDF-lər — manager/operator/admin (course access). object_key yoxdur."""
    _require_flag()
    await ensure_course_access(course_id, user, db)
    rows = (
        await db.execute(
            select(BookletCourseEntitlement, BookletCatalogItem)
            .outerjoin(
                BookletCatalogItem,
                BookletCatalogItem.id == BookletCourseEntitlement.catalog_item_id,
            )
            .where(BookletCourseEntitlement.course_id == course_id)
            .order_by(BookletCourseEntitlement.acquired_at.desc())
        )
    ).all()
    out: list[BookletEntitlementMineOut] = []
    for ent, cat in rows:
        out.append(
            BookletEntitlementMineOut(
                id=ent.id,
                course_id=ent.course_id,
                catalog_item_id=ent.catalog_item_id,
                order_id=ent.order_id,
                acquired_at=ent.acquired_at,
                title=cat.title if cat else None,
                grade_level=cat.grade_level if cat else None,
                exam_type_slug=cat.exam_type_slug if cat else None,
                language_section=cat.language_section if cat else None,
            )
        )
    return out


@router.post("/entitlements/{entitlement_id}/view-token", response_model=BookletViewTokenOut)
async def issue_entitlement_view_token(
    entitlement_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    try:
        token, expires_in, ent = await view_svc.issue_view_token_for_user(
            db,
            entitlement_id=entitlement_id,
            actor=user,
            ip_address=_client_ip(request),
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    return BookletViewTokenOut(
        token=token, expires_in_seconds=expires_in, entitlement_id=int(ent.id)
    )


@router.get("/entitlements/{entitlement_id}/view")
async def view_entitlement_pdf(
    entitlement_id: int,
    request: Request,
    token: str | None = Query(None),
    disposition: str | None = Query(None),
    download: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """Yalnız inline baxış/çap. Attachment/download → 403. object_key client-ə getmir."""
    _require_flag()
    view_svc.reject_download_attempt(disposition=disposition, download=download)
    actor = await view_svc.resolve_view_actor(
        db, entitlement_id=entitlement_id, user=user, token=token
    )
    try:
        data = await view_svc.build_view_pdf_bytes(
            db,
            entitlement_id=entitlement_id,
            actor=actor,
            ip_address=_client_ip(request),
        )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    fn = f"kitabca-{entitlement_id}.pdf"
    return StreamingResponse(
        BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{fn}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/entitlements/{entitlement_id}/download")
async def download_entitlement_pdf_forbidden(
    entitlement_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Menecer/operator üçün attachment endpoint yoxdur."""
    _require_flag()
    raise HTTPException(status_code=403, detail="PDF yükləmə icazəsi yoxdur")


@router.get("/orders", response_model=list[BookletOrderOut])
async def list_orders(
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _require_flag()
    _forbid_operator_writes(user)
    await ensure_course_manager_or_admin(course_id, user, db)
    rows = (
        await db.execute(
            select(BookletOrder)
            .where(BookletOrder.course_id == course_id)
            .order_by(BookletOrder.id.desc())
        )
    ).scalars().all()
    return [BookletOrderOut.model_validate(r) for r in rows]
