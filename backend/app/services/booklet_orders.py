"""Kurs PDF sifarişi — create/confirm/cancel/grant (wallet + free), idempotent."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    BookletOrderStatus,
    BookletPaymentMethod,
    CourseWallet,
    User,
    UserRole,
    WalletTransaction,
    WalletTransactionType,
)
from app.services.audit import write_audit
from app.services.course_wallet import amount_to_cents, cents_to_amount, ensure_course_wallet


REF_TYPE = "booklet_order"


async def _get_entitlement(
    db: AsyncSession, *, course_id: int, catalog_item_id: int
) -> BookletCourseEntitlement | None:
    return await db.scalar(
        select(BookletCourseEntitlement).where(
            BookletCourseEntitlement.course_id == course_id,
            BookletCourseEntitlement.catalog_item_id == catalog_item_id,
        )
    )


async def _wallet_tx_exists(
    db: AsyncSession, *, course_id: int, order_id: int, tx_type: str
) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == REF_TYPE,
            WalletTransaction.ref_id == order_id,
            WalletTransaction.tx_type == tx_type,
        )
    )
    return int(n or 0) > 0


async def _lock_wallet(db: AsyncSession, course_id: int) -> CourseWallet:
    row = await db.scalar(
        select(CourseWallet).where(CourseWallet.course_id == course_id).with_for_update()
    )
    if row is None:
        await ensure_course_wallet(db, course_id)
        row = await db.scalar(
            select(CourseWallet).where(CourseWallet.course_id == course_id).with_for_update()
        )
    if row is None:
        raise HTTPException(status_code=500, detail="Kurs balansı yaradılmadı")
    return row


async def _lock_order(db: AsyncSession, order_id: int) -> BookletOrder:
    row = await db.scalar(
        select(BookletOrder).where(BookletOrder.id == order_id).with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Sifariş tapılmadı")
    return row


async def create_booklet_order(
    db: AsyncSession,
    *,
    course_id: int,
    offer_id: int,
    actor: User,
    ip_address: str | None = None,
) -> BookletOrder:
    offer = await db.get(BookletCourseOffer, offer_id)
    if offer is None or not offer.is_active:
        raise HTTPException(status_code=404, detail="Aktiv təklif tapılmadı")
    if int(offer.course_id) != int(course_id):
        raise HTTPException(status_code=400, detail="Təklif bu kursa aid deyil")

    item = await db.get(BookletCatalogItem, offer.catalog_item_id)
    if item is None or not item.is_published:
        raise HTTPException(status_code=400, detail="Kataloq PDF yayımlanmayıb")

    existing_ent = await _get_entitlement(
        db, course_id=course_id, catalog_item_id=int(offer.catalog_item_id)
    )
    if existing_ent is not None:
        raise HTTPException(
            status_code=409,
            detail="Bu PDF artıq kurs tərəfindən əldə edilib — təkrar ödəniş yoxdur",
        )

    # Snapshot qiymət offer-dən
    price = float(offer.price_amount or 0.0)
    if price < 0:
        raise HTTPException(status_code=400, detail="Qiymət mənfi ola bilməz")

    order = BookletOrder(
        course_id=course_id,
        catalog_item_id=int(offer.catalog_item_id),
        offer_id=int(offer.id),
        unit_price_amount=price,
        currency=(offer.currency or "AZN")[:8],
        status=BookletOrderStatus.PENDING.value,
        payment_method=None,
        payment_intent_id=None,
        created_by_id=actor.id,
        confirmed_at=None,
        created_at=datetime.utcnow(),
    )
    db.add(order)
    await db.flush()
    await write_audit(
        db,
        action="booklet_order.create",
        actor_user_id=actor.id,
        resource_type="booklet_order",
        resource_id=order.id,
        ip_address=ip_address,
        meta={
            "course_id": course_id,
            "catalog_item_id": order.catalog_item_id,
            "unit_price_amount": price,
        },
    )
    return order


async def confirm_booklet_order(
    db: AsyncSession,
    *,
    order_id: int,
    actor: User,
    payment_method: str | None = None,
    ip_address: str | None = None,
) -> tuple[BookletOrder, BookletCourseEntitlement]:
    """
    Vahid transaction gözləntisi (caller commit edir):
    order lock → idempotent → wallet lock/debit → entitlement → audit.
    """
    order = await _lock_order(db, order_id)

    if order.status == BookletOrderStatus.CANCELLED.value:
        raise HTTPException(status_code=409, detail="Ləğv edilmiş sifariş təsdiqlənə bilməz")

    if order.status == BookletOrderStatus.CONFIRMED.value:
        ent = await _get_entitlement(
            db, course_id=int(order.course_id), catalog_item_id=int(order.catalog_item_id)
        )
        if ent is None:
            # nadir: confirmed amma entitlement yox — bərpa et (debit yox)
            ent = BookletCourseEntitlement(
                course_id=int(order.course_id),
                catalog_item_id=int(order.catalog_item_id),
                order_id=int(order.id),
                acquired_at=order.confirmed_at or datetime.utcnow(),
            )
            db.add(ent)
            await db.flush()
        return order, ent

    if order.status != BookletOrderStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Sifariş təsdiq üçün uyğun deyil")

    # Artıq entitlement varsa — ödənişsiz bağla (təkrar satış yox)
    existing_ent = await _get_entitlement(
        db, course_id=int(order.course_id), catalog_item_id=int(order.catalog_item_id)
    )
    if existing_ent is not None:
        order.status = BookletOrderStatus.CANCELLED.value
        order.payment_method = BookletPaymentMethod.FREE.value
        await write_audit(
            db,
            action="booklet_order.cancel_duplicate_entitlement",
            actor_user_id=actor.id,
            resource_type="booklet_order",
            resource_id=order.id,
            ip_address=ip_address,
            meta={"existing_entitlement_id": existing_ent.id},
        )
        raise HTTPException(
            status_code=409,
            detail="Bu PDF artıq əldə edilib — sifariş ləğv olundu, ödəniş alınmadı",
        )

    price = float(order.unit_price_amount or 0.0)
    cents = amount_to_cents(price)
    method = (payment_method or "").strip().lower() or None

    if method == BookletPaymentMethod.ADMIN_GRANT.value:
        if actor.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="Admin grant yalnız administrator üçündür")
    elif cents <= 0:
        method = BookletPaymentMethod.FREE.value
    else:
        method = BookletPaymentMethod.WALLET.value

    if method == BookletPaymentMethod.WALLET.value:
        if await _wallet_tx_exists(
            db,
            course_id=int(order.course_id),
            order_id=int(order.id),
            tx_type=WalletTransactionType.BOOKLET_DEBIT.value,
        ):
            # debit artıq var — yalnız entitlement tamamla
            pass
        else:
            wallet = await _lock_wallet(db, int(order.course_id))
            balance = int(wallet.balance_cents or 0)
            if balance < cents:
                raise HTTPException(
                    status_code=402,
                    detail={
                        "code": "INSUFFICIENT_WALLET_BALANCE",
                        "message": (
                            f"Balans kifayət etmir — {cents_to_amount(cents):.2f} AZN lazımdır, "
                            f"mövcud {cents_to_amount(balance):.2f} AZN"
                        ),
                        "needed_cents": cents,
                        "balance_cents": balance,
                        "course_id": int(order.course_id),
                    },
                )
            new_balance = balance - cents
            if new_balance < 0:
                raise HTTPException(status_code=500, detail="Mənfi balans qadağandır")
            # Əvvəl tx qeydi — uğursuzdursa balans dəyişmir (caller rollback)
            db.add(
                WalletTransaction(
                    course_id=int(order.course_id),
                    amount_cents=-cents,
                    tx_type=WalletTransactionType.BOOKLET_DEBIT.value,
                    ref_type=REF_TYPE,
                    ref_id=int(order.id),
                    created_by=actor.id,
                    note=f"PDF kitabça sifarişi #{order.id}",
                    created_at=datetime.utcnow(),
                )
            )
            wallet.balance_cents = new_balance
            wallet.updated_at = datetime.utcnow()
    elif method in (
        BookletPaymentMethod.FREE.value,
        BookletPaymentMethod.ADMIN_GRANT.value,
    ):
        pass
    else:
        raise HTTPException(status_code=400, detail="Naməlum ödəniş üsulu")

    now = datetime.utcnow()
    order.status = BookletOrderStatus.CONFIRMED.value
    order.payment_method = method
    order.confirmed_at = now

    ent = BookletCourseEntitlement(
        course_id=int(order.course_id),
        catalog_item_id=int(order.catalog_item_id),
        order_id=int(order.id),
        acquired_at=now,
    )
    db.add(ent)
    await db.flush()

    await write_audit(
        db,
        action="booklet_order.confirm",
        actor_user_id=actor.id,
        resource_type="booklet_order",
        resource_id=order.id,
        ip_address=ip_address,
        meta={
            "course_id": order.course_id,
            "catalog_item_id": order.catalog_item_id,
            "payment_method": method,
            "unit_price_amount": price,
            "entitlement_id": ent.id,
        },
    )
    return order, ent


async def cancel_booklet_order(
    db: AsyncSession,
    *,
    order_id: int,
    actor: User,
    ip_address: str | None = None,
) -> BookletOrder:
    order = await _lock_order(db, order_id)
    if order.status == BookletOrderStatus.CANCELLED.value:
        return order
    if order.status != BookletOrderStatus.PENDING.value:
        raise HTTPException(status_code=409, detail="Yalnız gözləyən sifariş ləğv edilə bilər")
    order.status = BookletOrderStatus.CANCELLED.value
    await write_audit(
        db,
        action="booklet_order.cancel",
        actor_user_id=actor.id,
        resource_type="booklet_order",
        resource_id=order.id,
        ip_address=ip_address,
        meta={"course_id": order.course_id},
    )
    return order


async def admin_grant_booklet(
    db: AsyncSession,
    *,
    course_id: int,
    catalog_item_id: int,
    actor: User,
    ip_address: str | None = None,
) -> tuple[BookletOrder, BookletCourseEntitlement]:
    """Admin: ödənişsiz hüquq — order(confirmed, admin_grant) + entitlement."""
    if actor.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")

    item = await db.get(BookletCatalogItem, catalog_item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kataloq elementi tapılmadı")

    existing = await _get_entitlement(db, course_id=course_id, catalog_item_id=catalog_item_id)
    if existing is not None:
        order = await db.get(BookletOrder, existing.order_id)
        if order is None:
            raise HTTPException(status_code=409, detail="Entitlement mövcuddur")
        return order, existing

    order = BookletOrder(
        course_id=course_id,
        catalog_item_id=catalog_item_id,
        offer_id=None,
        unit_price_amount=0.0,
        currency="AZN",
        status=BookletOrderStatus.PENDING.value,
        payment_method=None,
        created_by_id=actor.id,
        created_at=datetime.utcnow(),
    )
    db.add(order)
    await db.flush()
    await write_audit(
        db,
        action="booklet_order.admin_grant_create",
        actor_user_id=actor.id,
        resource_type="booklet_order",
        resource_id=order.id,
        ip_address=ip_address,
        meta={"course_id": course_id, "catalog_item_id": catalog_item_id},
    )
    return await confirm_booklet_order(
        db,
        order_id=int(order.id),
        actor=actor,
        payment_method=BookletPaymentMethod.ADMIN_GRANT.value,
        ip_address=ip_address,
    )


async def refund_booklet_order_wallet(
    db: AsyncSession,
    *,
    order_id: int,
    actor: User,
    revoke_entitlement: bool = True,
    ip_address: str | None = None,
) -> BookletOrder:
    """
    Real refund: confirmed + wallet debit olan sifariş.
    Idempotent booklet_refund; mənfi balans yox.
    """
    if actor.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Refund yalnız administrator")

    order = await _lock_order(db, order_id)
    already_refunded = await _wallet_tx_exists(
        db,
        course_id=int(order.course_id),
        order_id=int(order.id),
        tx_type=WalletTransactionType.BOOKLET_REFUND.value,
    )
    if already_refunded:
        return order

    if order.status != BookletOrderStatus.CONFIRMED.value:
        raise HTTPException(status_code=409, detail="Yalnız təsdiqlənmiş sifariş refund edilə bilər")
    if order.payment_method != BookletPaymentMethod.WALLET.value:
        raise HTTPException(status_code=409, detail="Yalnız wallet ödənişli sifariş refund olunur")

    cents = amount_to_cents(float(order.unit_price_amount or 0))
    if cents <= 0:
        raise HTTPException(status_code=400, detail="Refund məbləği yoxdur")

    if not await _wallet_tx_exists(
        db,
        course_id=int(order.course_id),
        order_id=int(order.id),
        tx_type=WalletTransactionType.BOOKLET_DEBIT.value,
    ):
        raise HTTPException(status_code=409, detail="Debit tapılmadı — refund yox")

    wallet = await _lock_wallet(db, int(order.course_id))
    wallet.balance_cents = int(wallet.balance_cents or 0) + cents
    wallet.updated_at = datetime.utcnow()
    db.add(
        WalletTransaction(
            course_id=int(order.course_id),
            amount_cents=cents,
            tx_type=WalletTransactionType.BOOKLET_REFUND.value,
            ref_type=REF_TYPE,
            ref_id=int(order.id),
            created_by=actor.id,
            note=f"PDF kitabça refund #{order.id}",
            created_at=datetime.utcnow(),
        )
    )

    if revoke_entitlement:
        ent = await _get_entitlement(
            db, course_id=int(order.course_id), catalog_item_id=int(order.catalog_item_id)
        )
        if ent is not None and int(ent.order_id) == int(order.id):
            await db.delete(ent)

    order.status = BookletOrderStatus.CANCELLED.value
    await write_audit(
        db,
        action="booklet_order.refund",
        actor_user_id=actor.id,
        resource_type="booklet_order",
        resource_id=order.id,
        ip_address=ip_address,
        meta={"course_id": order.course_id, "refund_cents": cents},
    )
    return order
