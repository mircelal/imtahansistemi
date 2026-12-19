"""N1: listing, entitlement, qiymət, rol, B2C flag OFF."""

from __future__ import annotations

import asyncio
import inspect
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    CourseExamListing,
    CourseExamListingGradePrice,
    UserRole,
)
from app.services import course_exam_listings as svc


def _settings(**kw) -> Settings:
    base = dict(
        secret_key="n1-secret",
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
        course_exam_b2c_sales_enabled=False,
    )
    base.update(kw)
    return Settings(**base)


def _catalog(*, cid: int = 1, published: bool = True, key: str = "pdf/a.pdf") -> BookletCatalogItem:
    return BookletCatalogItem(
        id=cid,
        session_id=10,
        exam_id=100 + cid,
        exam_type_slug="buraxilis",
        grade_level=9,
        title=f"PDF {cid}",
        object_key=key,
        is_published=published,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )


def _ent(*, eid: int, course_id: int, catalog_item_id: int) -> BookletCourseEntitlement:
    return BookletCourseEntitlement(
        id=eid,
        course_id=course_id,
        catalog_item_id=catalog_item_id,
        order_id=eid,
        acquired_at=datetime.utcnow(),
    )


class SeqDb:
    def __init__(self):
        self.catalog: dict[int, BookletCatalogItem] = {}
        self.scalar_q: list = []
        self.added: list = []
        self.deleted: list = []

    async def get(self, model, pk):
        if model is BookletCatalogItem:
            return self.catalog.get(int(pk))
        return None

    async def scalar(self, _stmt):
        if not self.scalar_q:
            return None
        return self.scalar_q.pop(0)

    def add(self, row):
        if getattr(row, "id", None) is None:
            row.id = 50 + len(self.added)
        self.added.append(row)

    async def delete(self, row):
        self.deleted.append(row)

    async def flush(self):
        return None


def test_b2c_flag_defaults_off():
    s = _settings()
    assert s.course_exam_b2c_sales_enabled is False
    assert s.booklet_course_sales_enabled is False


def test_flag_off_api_404(monkeypatch):
    from app.routers import course_exam_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(course_exam_b2c_sales_enabled=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_flag_on_allows_require(monkeypatch):
    from app.routers import course_exam_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(course_exam_b2c_sales_enabled=True))
    mod._require_flag()


def test_migration_0055_upgrade_downgrade():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0055_course_exam_listings.py"
    src = path.read_text(encoding="utf-8")
    assert 'revision = "20261219_0055"' in src
    assert 'down_revision = "20261219_0054"' in src
    assert "course_exam_listings" in src
    assert "course_exam_listing_grade_prices" in src
    assert "uq_course_exam_listings_course_item" in src
    assert "def downgrade" in src
    assert 'drop_table("course_exam_listing_grade_prices")' in src
    assert 'drop_table("course_exam_listings")' in src
    assert "booklet_course_offers" not in src
    assert "ticket_orders" not in src


def test_models_unique_and_nullable_catalog_required():
    names = {c.name for c in CourseExamListing.__table__.constraints if getattr(c, "name", None)}
    assert "uq_course_exam_listings_course_item" in names
    assert CourseExamListing.__table__.c.catalog_item_id.nullable is False
    gnames = {c.name for c in CourseExamListingGradePrice.__table__.constraints if getattr(c, "name", None)}
    assert "uq_course_exam_listing_grade_prices_listing_grade" in gnames


def test_resolve_default_and_grade_override():
    amount, source = svc.resolve_listing_price(5, {9: 7}, 9)
    assert amount == 7
    assert source == "grade"
    amount, source = svc.resolve_listing_price(5, {9: 7}, 8)
    assert amount == 5
    assert source == "default"


def test_default_price_change_keeps_grade_override():
    grades = {9: 7.0}
    before, _ = svc.resolve_listing_price(5, grades, 9)
    after_default, _ = svc.resolve_listing_price(6, grades, 9)
    other, _ = svc.resolve_listing_price(6, grades, 8)
    assert before == 7
    assert after_default == 7
    assert other == 6


def test_entitled_course_can_list():
    db = SeqDb()
    db.catalog[1] = _catalog()
    db.scalar_q = [None, _ent(eid=1, course_id=5, catalog_item_id=1), None]

    async def run():
        row = await svc.create_listing(
            db,
            course_id=5,
            catalog_item_id=1,
            default_price_amount=5,
            currency="AZN",
            created_by_id=9,
        )
        assert row.course_id == 5
        assert row.catalog_item_id == 1
        assert row.session_id == 10
        assert row.exam_type_slug == "buraxilis"
        assert row.default_price_amount == 5

    asyncio.run(run())


def test_course_without_entitlement_cannot_list():
    db = SeqDb()
    db.catalog[1] = _catalog()
    db.scalar_q = [None, None]

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_listing(
                db,
                course_id=5,
                catalog_item_id=1,
                default_price_amount=5,
                currency="AZN",
                created_by_id=9,
            )
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_cannot_list_another_courses_exam():
    db = SeqDb()
    db.catalog[1] = _catalog()
    # other course has entitlement; this course does not
    db.scalar_q = [_ent(eid=2, course_id=8, catalog_item_id=1), None]

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_listing(
                db,
                course_id=5,
                catalog_item_id=1,
                default_price_amount=5,
                currency="AZN",
                created_by_id=9,
            )
        assert ei.value.status_code == 403
        assert "başqa kurs" in ei.value.detail

    asyncio.run(run())


def test_unpublished_pdf_cannot_be_listed():
    db = SeqDb()
    db.catalog[1] = _catalog(published=False)
    db.scalar_q = [None, _ent(eid=1, course_id=5, catalog_item_id=1)]

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_listing(
                db,
                course_id=5,
                catalog_item_id=1,
                default_price_amount=5,
                currency="AZN",
                created_by_id=9,
            )
        assert ei.value.status_code == 400

    asyncio.run(run())


def test_two_courses_can_list_same_exam_independently():
    async def one(course_id: int, price: float) -> CourseExamListing:
        db = SeqDb()
        db.catalog[1] = _catalog()
        db.scalar_q = [None, _ent(eid=course_id, course_id=course_id, catalog_item_id=1), None]
        return await svc.create_listing(
            db,
            course_id=course_id,
            catalog_item_id=1,
            default_price_amount=price,
            currency="AZN",
            created_by_id=1,
        )

    async def run():
        a = await one(5, 5)
        b = await one(8, 9)
        assert a.course_id != b.course_id
        assert a.default_price_amount == 5
        assert b.default_price_amount == 9

    asyncio.run(run())


def test_duplicate_listing_rejected():
    db = SeqDb()
    db.catalog[1] = _catalog()
    existing = CourseExamListing(
        id=3,
        course_id=5,
        catalog_item_id=1,
        session_id=10,
        exam_type_slug="buraxilis",
        default_price_amount=5,
        currency="AZN",
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.scalar_q = [None, _ent(eid=1, course_id=5, catalog_item_id=1), existing]

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_listing(
                db,
                course_id=5,
                catalog_item_id=1,
                default_price_amount=5,
                currency="AZN",
                created_by_id=9,
            )
        assert ei.value.status_code == 409

    asyncio.run(run())


def test_patch_default_does_not_touch_grade_rows():
    src = inspect.getsource(svc.patch_listing)
    assert "CourseExamListingGradePrice" not in src
    listing = SimpleNamespace(
        course_id=5,
        catalog_item_id=1,
        default_price_amount=5.0,
        currency="AZN",
        is_active=True,
        updated_at=None,
    )
    db = SeqDb()

    async def run():
        await svc.patch_listing(db, listing, default_price_amount=6)
        assert listing.default_price_amount == 6

    asyncio.run(run())


def test_staff_and_course_guards_on_all_endpoints():
    from app.routers import course_exam_sales as mod

    for name in (
        "list_eligible",
        "list_listings",
        "create_listing",
        "get_listing",
        "patch_listing",
        "upsert_grade_price",
        "delete_grade_price",
        "resolve_price",
    ):
        src = inspect.getsource(getattr(mod, name))
        assert "_require_flag" in src or "_staff_course_" in src
        assert "_staff_course_read" in src or "_staff_course_write" in src
    write_src = inspect.getsource(mod._staff_course_write)
    read_src = inspect.getsource(mod._staff_course_read)
    assert "ensure_course_write" in write_src
    assert "ensure_course_access" in read_src
    assert "_require_staff" in write_src
    role_src = inspect.getsource(mod._require_staff)
    staff_src = inspect.getsource(mod)
    assert "_STAFF" in role_src
    assert "UserRole.OPERATOR" in staff_src
    assert "UserRole.MANAGER" in staff_src
    assert "UserRole.ADMIN" in staff_src


def test_operator_and_manager_scoped_by_ensure_course_write():
    from app.deps import ensure_course_write

    src = inspect.getsource(ensure_course_write)
    assert "manager_id" in src
    assert "OPERATOR" in src
    assert "ADMIN" in src


def test_student_blocked_from_staff_api():
    from app.routers import course_exam_sales as mod

    student = SimpleNamespace(role=UserRole.STUDENT)
    with pytest.raises(HTTPException) as ei:
        mod._require_staff(student)
    assert ei.value.status_code == 403
    mod._require_staff(SimpleNamespace(role=UserRole.OPERATOR))
    mod._require_staff(SimpleNamespace(role=UserRole.MANAGER))
    mod._require_staff(SimpleNamespace(role=UserRole.ADMIN))


def test_b2b_router_untouched_by_n1_flag():
    from app.routers import booklet_sales as b2b

    src = inspect.getsource(b2b._require_flag)
    assert "booklet_course_sales_enabled" in src
    assert "course_exam_b2c_sales_enabled" not in src
