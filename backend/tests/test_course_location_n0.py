"""N0: kurs yerləşməsi (region/area), rol yoxlaması, B2C flag OFF."""

from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.models.entities import Area, Course, Region, UserRole
from app.schemas.courses import CourseOut, CourseUpdate
from app.services import course_location as loc


def _settings() -> Settings:
    return Settings(
        secret_key="x",
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
    )


def test_b2c_flag_defaults_off():
    s = _settings()
    assert s.course_exam_b2c_sales_enabled is False
    assert s.booklet_course_sales_enabled is False


def test_course_model_has_nullable_location():
    cols = Course.__table__.c
    assert "region_id" in cols
    assert "area_id" in cols
    assert cols.region_id.nullable is True
    assert cols.area_id.nullable is True


def test_migration_0054_upgrade_downgrade_no_backfill():
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0054_course_location.py"
    src = path.read_text(encoding="utf-8")
    assert 'revision = "20261219_0054"' in src
    assert 'down_revision = "20261219_0053"' in src
    assert "nullable=True" in src
    assert "UPDATE courses" not in src.upper()
    assert "def downgrade" in src
    assert 'drop_column("courses", "region_id")' in src
    assert 'drop_column("courses", "area_id")' in src


def test_course_out_includes_location_defaults():
    fields = CourseOut.model_fields
    assert "region_id" in fields
    assert "area_id" in fields
    u = CourseUpdate(region_id=1, area_id=2)
    assert u.model_dump(exclude_unset=True) == {"region_id": 1, "area_id": 2}


def test_operator_cannot_edit_location():
    op = SimpleNamespace(role=UserRole.OPERATOR)
    with pytest.raises(HTTPException) as ei:
        loc.assert_can_edit_course_location(op)
    assert ei.value.status_code == 403

    loc.assert_can_edit_course_location(SimpleNamespace(role=UserRole.ADMIN))
    loc.assert_can_edit_course_location(SimpleNamespace(role=UserRole.MANAGER))


def test_update_course_source_blocks_operator_location():
    from app.routers import courses as mod

    src = inspect.getsource(mod.update_course)
    assert "assert_can_edit_course_location" in src
    assert "LOCATION_FIELDS" in src
    assert "ensure_course_write" in src


def test_resolve_location_area_requires_region():
    db = AsyncMock()

    async def run():
        with pytest.raises(HTTPException) as ei:
            await loc.resolve_course_location(db, region_id=None, area_id=5)
        assert ei.value.status_code == 400

    asyncio.run(run())


def test_resolve_location_area_must_match_region():
    db = AsyncMock()
    region = Region(id=1, name="Bakı", slug="baki", sort_order=0, is_active=True)
    area = Area(id=9, region_id=2, name="Yasamal", slug="yasamal", sort_order=0, is_active=True)

    async def fake_get(model, pk):
        if model is Region and pk == 1:
            return region
        if model is Area and pk == 9:
            return area
        return None

    db.get = fake_get

    async def run():
        with pytest.raises(HTTPException) as ei:
            await loc.resolve_course_location(db, region_id=1, area_id=9)
        assert ei.value.status_code == 400
        assert "aid deyil" in ei.value.detail

    asyncio.run(run())


def test_resolve_location_ok_and_nulls():
    db = AsyncMock()
    region = Region(id=1, name="Bakı", slug="baki", sort_order=0, is_active=True)
    area = Area(id=3, region_id=1, name="Nəsimi", slug="nesimi", sort_order=0, is_active=True)

    async def fake_get(model, pk):
        if model is Region and pk == 1:
            return region
        if model is Area and pk == 3:
            return area
        return None

    db.get = fake_get

    async def run():
        assert await loc.resolve_course_location(db, region_id=None, area_id=None) == (None, None)
        assert await loc.resolve_course_location(db, region_id=1, area_id=None) == (1, None)
        assert await loc.resolve_course_location(db, region_id=1, area_id=3) == (1, 3)

    asyncio.run(run())


def test_apply_clears_area_when_region_cleared():
    db = AsyncMock()
    course = SimpleNamespace(region_id=1, area_id=3)
    data = {"region_id": None}

    async def run():
        await loc.apply_course_location(db, course, data)
        assert course.region_id is None
        assert course.area_id is None
        assert "region_id" not in data

    asyncio.run(run())


def test_manager_other_course_write_denied_by_ensure():
    from app.deps import ensure_course_write

    src = inspect.getsource(ensure_course_write)
    assert "manager_id" in src
    assert "MANAGER" in src
