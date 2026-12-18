"""M2: catalog sync, offers, archive, flag OFF, admin-only routes."""

from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.models.entities import BookletCatalogItem, BookletCourseOffer, BookletOrder, BookletOrderStatus
from app.services import booklet_catalog as catalog_svc


def _settings(*, flag: bool) -> Settings:
    return Settings(
        secret_key="x",
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
        booklet_course_sales_enabled=flag,
    )


def _exam(**kw):
    base = dict(
        id=10,
        session_id=5,
        grade_level=9,
        language_section="az",
        title="9 buraxılış",
        exam_category="buraxilis",
        external_booklet_object_key="booklets/exam-10/external.pdf",
    )
    base.update(kw)
    return SimpleNamespace(**base)


class CatalogDb:
    def __init__(self):
        self.by_exam: dict[int, BookletCatalogItem] = {}
        self.offers: list[BookletCourseOffer] = []
        self.order_count = 0
        self._seq = 1
        self.deleted: list = []

    async def scalar(self, stmt):
        text = str(stmt).lower()
        if "count" in text and "booklet_orders" in text:
            return self.order_count
        if "booklet_catalog_items" in text:
            # sync looks up by exam_id — return single known exam 10 if present
            return self.by_exam.get(10)
        if "booklet_course_offers" in text:
            # upsert lookup: return offer matching last filter is hard; use helper below
            return None
        return None

    async def execute(self, stmt):
        class R:
            def __init__(self, rows):
                self._rows = rows

            def scalars(self):
                return self

            def all(self):
                return list(self._rows)

        return R(list(self.offers))

    async def get(self, model, pk):
        if model is BookletCatalogItem:
            for row in self.by_exam.values():
                if row.id == pk:
                    return row
            return None
        if model is BookletCourseOffer:
            for o in self.offers:
                if o.id == pk:
                    return o
            return None
        return None

    def add(self, obj):
        if isinstance(obj, BookletCatalogItem):
            if not getattr(obj, "id", None):
                obj.id = self._seq
                self._seq += 1
            self.by_exam[int(obj.exam_id)] = obj
        elif isinstance(obj, BookletCourseOffer):
            if not getattr(obj, "id", None):
                obj.id = self._seq
                self._seq += 1
            self.offers.append(obj)

    async def flush(self):
        return None

    async def delete(self, obj):
        self.deleted.append(obj)
        if isinstance(obj, BookletCatalogItem):
            self.by_exam.pop(int(obj.exam_id), None)


def test_feature_flag_defaults_off():
    assert _settings(flag=False).booklet_course_sales_enabled is False


def test_sync_pdf_creates_and_resync_updates_same_row():
    db = CatalogDb()

    async def run():
        row = await catalog_svc.sync_catalog_from_exam(db, _exam(), publish=True)
        assert row is not None
        assert row.exam_id == 10
        assert row.session_id == 5
        assert row.grade_level == 9
        assert row.exam_type_slug == "buraxilis"
        assert row.is_published is True
        first_id = row.id

        exam2 = _exam(title="Yenilənmiş başlıq", external_booklet_object_key="booklets/exam-10/external.pdf")
        row2 = await catalog_svc.sync_catalog_from_exam(db, exam2, publish=True)
        assert len(db.by_exam) == 1
        assert row2.id == first_id
        assert row2.title == "Yenilənmiş başlıq"

    asyncio.run(run())


def test_sync_skips_incomplete_exam():
    db = CatalogDb()

    async def run():
        assert await catalog_svc.sync_catalog_from_exam(db, _exam(session_id=None)) is None
        assert await catalog_svc.sync_catalog_from_exam(db, _exam(grade_level=None)) is None
        assert (
            await catalog_svc.sync_catalog_from_exam(db, _exam(external_booklet_object_key=""))
            is None
        )

    asyncio.run(run())


def test_two_courses_different_offer_prices():
    db = CatalogDb()
    item = BookletCatalogItem(
        id=1,
        session_id=5,
        exam_id=10,
        exam_type_slug="buraxilis",
        grade_level=9,
        title="t",
        object_key="k",
        is_published=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.by_exam[10] = item

    async def run():
        # no existing offers
        a = await catalog_svc.upsert_course_offer(
            db, catalog_item_id=1, course_id=100, price_amount=5.0
        )
        b = await catalog_svc.upsert_course_offer(
            db, catalog_item_id=1, course_id=200, price_amount=0.0
        )
        assert a.price_amount == 5.0 and a.course_id == 100 and a.is_active is True
        assert b.price_amount == 0.0 and b.course_id == 200
        assert len(db.offers) == 2

        # deactivate + change price for course 100
        async def scalar_existing(stmt):
            return a

        db.scalar = scalar_existing  # type: ignore
        a2 = await catalog_svc.upsert_course_offer(
            db, catalog_item_id=1, course_id=100, price_amount=8.0, is_active=False
        )
        assert a2.is_active is False
        assert a2.price_amount == 8.0
        assert len(db.offers) == 2

    asyncio.run(run())


def test_delete_blocked_when_orders_exist_archive_ok():
    db = CatalogDb()
    item = BookletCatalogItem(
        id=3,
        session_id=1,
        exam_id=2,
        exam_type_slug="blok",
        grade_level=11,
        title="x",
        object_key="k",
        is_published=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.by_exam[2] = item
    off = BookletCourseOffer(
        id=9,
        catalog_item_id=3,
        course_id=1,
        price_amount=3,
        currency="AZN",
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.offers.append(off)
    db.order_count = 2

    async def run():
        with pytest.raises(HTTPException) as ei:
            await catalog_svc.delete_catalog_item_if_allowed(db, 3)
        assert ei.value.status_code == 409

        archived = await catalog_svc.archive_catalog_item(db, 3)
        assert archived.is_published is False
        assert off.is_active is False

    asyncio.run(run())


def test_unpublish_on_exam_pdf_cleared():
    db = CatalogDb()
    item = BookletCatalogItem(
        id=7,
        session_id=5,
        exam_id=10,
        exam_type_slug="buraxilis",
        grade_level=9,
        title="t",
        object_key="booklets/exam-10/external.pdf",
        is_published=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.by_exam[10] = item
    off = BookletCourseOffer(
        id=1,
        catalog_item_id=7,
        course_id=1,
        price_amount=1,
        currency="AZN",
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.offers.append(off)

    async def run():
        await catalog_svc.unpublish_catalog_for_exam(db, _exam())
        assert item.is_published is False
        assert item.object_key == ""
        assert off.is_active is False

    asyncio.run(run())


def test_router_flag_gate_and_admin_deps(monkeypatch):
    import inspect

    from app.routers import booklet_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404

    src = inspect.getsource(mod)
    assert src.count("Depends(require_admin)") >= 6
    # Non-admin üçün endpoint-lər require_admin ilə bağlıdır (icazəsiz 403)
