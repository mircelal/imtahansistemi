"""M3: booklet orders — free/wallet/grant, idempotent confirm, cancel, refund."""

from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    BookletCourseOffer,
    BookletOrder,
    BookletOrderStatus,
    BookletPaymentMethod,
    CourseWallet,
    UserRole,
    WalletTransaction,
    WalletTransactionType,
)
from app.services import booklet_orders as svc
from app.services.course_wallet import amount_to_cents


def _actor(role: str = "manager", uid: int = 1) -> SimpleNamespace:
    return SimpleNamespace(id=uid, role=UserRole(role) if not isinstance(role, UserRole) else role)


class OrderDb:
    """In-memory stand-in: locks are no-ops; wallet/order state is shared."""

    def __init__(self):
        self.orders: dict[int, BookletOrder] = {}
        self.ents: dict[tuple[int, int], BookletCourseEntitlement] = {}
        self.offers: dict[int, BookletCourseOffer] = {}
        self.catalog: dict[int, BookletCatalogItem] = {}
        self.wallets: dict[int, CourseWallet] = {}
        self.txs: list[WalletTransaction] = []
        self.audits: list = []
        self._seq = 1
        self.fail_debit = False
        self._added: list = []

    def seed_catalog(self, cid: int = 1, published: bool = True) -> BookletCatalogItem:
        row = BookletCatalogItem(
            id=cid,
            session_id=1,
            exam_id=10,
            exam_type_slug="buraxilis",
            grade_level=9,
            title="PDF",
            object_key="k",
            is_published=published,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        self.catalog[cid] = row
        return row

    def seed_offer(self, oid: int, course_id: int, price: float, catalog_id: int = 1) -> BookletCourseOffer:
        off = BookletCourseOffer(
            id=oid,
            catalog_item_id=catalog_id,
            course_id=course_id,
            price_amount=price,
            currency="AZN",
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        self.offers[oid] = off
        return off

    def seed_wallet(self, course_id: int, balance_cents: int) -> CourseWallet:
        w = CourseWallet(
            course_id=course_id,
            balance_cents=balance_cents,
            currency="AZN",
            updated_at=datetime.utcnow(),
        )
        self.wallets[course_id] = w
        return w

    async def get(self, model, pk):
        if model is BookletCourseOffer:
            return self.offers.get(pk)
        if model is BookletCatalogItem:
            return self.catalog.get(pk)
        if model is BookletOrder:
            return self.orders.get(pk)
        if model is CourseWallet:
            return self.wallets.get(pk)
        return None

    async def scalar(self, stmt):
        text = str(stmt).lower()
        # with_for_update order lock
        if "booklet_orders" in text and "id" in text:
            # return single order if only one, else by last id
            if len(self.orders) == 1:
                return next(iter(self.orders.values()))
            for o in self.orders.values():
                return o
            return None
        if "course_wallets" in text:
            if len(self.wallets) == 1:
                return next(iter(self.wallets.values()))
            for w in self.wallets.values():
                return w
            return None
        if "booklet_course_entitlements" in text:
            if not self.ents:
                return None
            return next(iter(self.ents.values()))
        if "wallet_transactions" in text and "count" in text:
            # count matching — approximate by scanning txs
            return len(self.txs)
        return None

    def add(self, obj):
        self._added.append(obj)
        if isinstance(obj, BookletOrder):
            if not obj.id:
                obj.id = self._seq
                self._seq += 1
            self.orders[obj.id] = obj
        elif isinstance(obj, BookletCourseEntitlement):
            if not obj.id:
                obj.id = self._seq
                self._seq += 1
            self.ents[(obj.course_id, obj.catalog_item_id)] = obj
        elif isinstance(obj, WalletTransaction):
            if self.fail_debit and obj.tx_type == WalletTransactionType.BOOKLET_DEBIT.value:
                raise RuntimeError("wallet debit failed")
            if not obj.id:
                obj.id = self._seq
                self._seq += 1
            self.txs.append(obj)
        elif isinstance(obj, CourseWallet):
            self.wallets[obj.course_id] = obj

    async def flush(self):
        for obj in list(self._added):
            if isinstance(obj, BookletOrder) and obj.id not in self.orders:
                if not obj.id:
                    obj.id = self._seq
                    self._seq += 1
                self.orders[obj.id] = obj
            if isinstance(obj, BookletCourseEntitlement):
                if not obj.id:
                    obj.id = self._seq
                    self._seq += 1
                self.ents[(obj.course_id, obj.catalog_item_id)] = obj
        self._added.clear()

    async def delete(self, obj):
        if isinstance(obj, BookletCourseEntitlement):
            self.ents.pop((obj.course_id, obj.catalog_item_id), None)


@pytest.fixture(autouse=True)
def _patch_audit(monkeypatch):
    async def fake_audit(db, **kwargs):
        db.audits.append(kwargs)
        return SimpleNamespace(id=1)

    monkeypatch.setattr(svc, "write_audit", fake_audit)
    monkeypatch.setattr(svc, "ensure_course_wallet", AsyncMock(side_effect=lambda db, cid, currency="AZN": _ensure(db, cid)))


async def _ensure(db: OrderDb, course_id: int):
    if course_id not in db.wallets:
        db.seed_wallet(course_id, 0)
    return db.wallets[course_id]


def test_zero_azn_order_confirm():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=0.0)
    db.seed_wallet(50, 0)

    async def run():
        # fix scalar lookups
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                key = (50, 1)
                return db.ents.get(key)
            if "booklet_orders" in t:
                return db.orders.get(1) or (next(iter(db.orders.values())) if db.orders else None)
            if "course_wallets" in t:
                return db.wallets.get(50)
            if "count" in t:
                typ = WalletTransactionType.BOOKLET_DEBIT.value
                return sum(1 for x in db.txs if x.tx_type == typ and x.ref_id in db.orders)
            return None

        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        assert order.unit_price_amount == 0.0
        assert order.status == BookletOrderStatus.PENDING.value
        o2, ent = await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert o2.status == BookletOrderStatus.CONFIRMED.value
        assert o2.payment_method == BookletPaymentMethod.FREE.value
        assert ent.catalog_item_id == 1
        assert len(db.txs) == 0
        assert any(a["action"] == "booklet_order.confirm" for a in db.audits)

    asyncio.run(run())


def test_wallet_sufficient_and_insufficient():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=5.0)
    db.seed_wallet(50, amount_to_cents(5.0))

    async def scalar_factory():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()), None)
            if "course_wallets" in t:
                return db.wallets[50]
            if "count" in t:
                return sum(
                    1
                    for x in db.txs
                    if x.tx_type == WalletTransactionType.BOOKLET_DEBIT.value
                    and x.ref_id == next(iter(db.orders)).id
                )
            return None

        return scalar

    async def run_ok():
        db.scalar = await scalar_factory()  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        o, _ = await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert o.payment_method == BookletPaymentMethod.WALLET.value
        assert db.wallets[50].balance_cents == 0
        assert len(db.txs) == 1

    asyncio.run(run_ok())

    db2 = OrderDb()
    db2.seed_catalog(1)
    db2.seed_offer(1, course_id=50, price=5.0)
    db2.seed_wallet(50, amount_to_cents(1.0))

    async def run_fail():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return None
            if "booklet_orders" in t:
                return next(iter(db2.orders.values()), None)
            if "course_wallets" in t:
                return db2.wallets[50]
            if "count" in t:
                return 0
            return None

        db2.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db2, course_id=50, offer_id=1, actor=_actor())
        with pytest.raises(HTTPException) as ei:
            await svc.confirm_booklet_order(db2, order_id=order.id, actor=_actor())
        assert ei.value.status_code == 402
        assert order.status == BookletOrderStatus.PENDING.value
        assert db2.wallets[50].balance_cents == amount_to_cents(1.0)

    asyncio.run(run_fail())


def test_repeat_confirm_idempotent():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=0.0)
    db.seed_wallet(50, 0)

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()))
            if "count" in t:
                return 0
            if "course_wallets" in t:
                return db.wallets[50]
            return None

        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        bal_txs = len(db.txs)
        o2, ent2 = await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert o2.status == BookletOrderStatus.CONFIRMED.value
        assert len(db.txs) == bal_txs
        assert len(db.ents) == 1
        assert ent2.id == db.ents[(50, 1)].id

    asyncio.run(run())


def test_duplicate_entitlement_blocks_second_purchase():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=2.0)
    db.seed_wallet(50, 10000)
    db.ents[(50, 1)] = BookletCourseEntitlement(
        id=99, course_id=50, catalog_item_id=1, order_id=1, acquired_at=datetime.utcnow()
    )

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            return None

        db.scalar = scalar  # type: ignore
        with pytest.raises(HTTPException) as ei:
            await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        assert ei.value.status_code == 409

    asyncio.run(run())


def test_cancel_pending_and_confirm_cancelled_fails():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=0.0)

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()))
            return None

        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        await svc.cancel_booklet_order(db, order_id=order.id, actor=_actor())
        assert order.status == BookletOrderStatus.CANCELLED.value
        with pytest.raises(HTTPException) as ei:
            await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert ei.value.status_code == 409

    asyncio.run(run())


def test_admin_grant_and_audit():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_wallet(50, 0)

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()), None)
            if "count" in t:
                return 0
            if "course_wallets" in t:
                return db.wallets[50]
            return None

        db.scalar = scalar  # type: ignore
        order, ent = await svc.admin_grant_booklet(
            db, course_id=50, catalog_item_id=1, actor=_actor("admin")
        )
        assert order.payment_method == BookletPaymentMethod.ADMIN_GRANT.value
        assert order.status == BookletOrderStatus.CONFIRMED.value
        assert ent.course_id == 50
        assert any(a["action"] == "booklet_order.confirm" for a in db.audits)
        assert any(a["action"] == "booklet_order.admin_grant_create" for a in db.audits)

    asyncio.run(run())


def test_wallet_debit_failure_rolls_back_confirm_state():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=3.0)
    db.seed_wallet(50, amount_to_cents(10.0))
    db.fail_debit = True

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return None
            if "booklet_orders" in t:
                return next(iter(db.orders.values()), None)
            if "course_wallets" in t:
                return db.wallets[50]
            if "count" in t:
                return 0
            return None

        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        with pytest.raises(RuntimeError):
            await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        # service failed mid-way after balance check — in real DB caller rollbacks;
        # here order may be mutated only after debit succeeds, so still pending
        assert order.status == BookletOrderStatus.PENDING.value
        assert len(db.ents) == 0

    asyncio.run(run())


def test_cross_course_offer_rejected():
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=1.0)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_booklet_order(db, course_id=99, offer_id=1, actor=_actor())
        assert ei.value.status_code == 400

    asyncio.run(run())


def test_refund_idempotent_wallet(monkeypatch):
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=4.0)
    db.seed_wallet(50, amount_to_cents(4.0))

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()))
            if "course_wallets" in t:
                return db.wallets[50]
            return None

        async def tx_exists(db_, *, course_id, order_id, tx_type):
            return any(
                x.course_id == course_id and x.ref_id == order_id and x.tx_type == tx_type
                for x in db.txs
            )

        monkeypatch.setattr(svc, "_wallet_tx_exists", tx_exists)
        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert db.wallets[50].balance_cents == 0
        await svc.refund_booklet_order_wallet(db, order_id=order.id, actor=_actor("admin"))
        assert db.wallets[50].balance_cents == amount_to_cents(4.0)
        assert (50, 1) not in db.ents
        await svc.refund_booklet_order_wallet(db, order_id=order.id, actor=_actor("admin"))
        refunds = [t for t in db.txs if t.tx_type == WalletTransactionType.BOOKLET_REFUND.value]
        assert len(refunds) == 1
        assert db.wallets[50].balance_cents == amount_to_cents(4.0)

    asyncio.run(run())

def test_parallel_confirm_second_sees_confirmed(monkeypatch):
    """Simulates second confirm after first locked+confirmed (idempotent path)."""
    db = OrderDb()
    db.seed_catalog(1)
    db.seed_offer(1, course_id=50, price=0.0)
    db.seed_wallet(50, 0)

    async def run():
        async def scalar(stmt):
            t = str(stmt).lower()
            if "booklet_course_entitlements" in t:
                return db.ents.get((50, 1))
            if "booklet_orders" in t:
                return next(iter(db.orders.values()))
            if "count" in t:
                return 0
            return None

        db.scalar = scalar  # type: ignore
        order = await svc.create_booklet_order(db, course_id=50, offer_id=1, actor=_actor())
        await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        # parallel second
        o2, e2 = await svc.confirm_booklet_order(db, order_id=order.id, actor=_actor())
        assert o2.status == BookletOrderStatus.CONFIRMED.value
        assert len(db.ents) == 1

    asyncio.run(run())
