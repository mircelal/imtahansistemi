"""N3: şagird marketplace API — region, axtarış, listing, flag OFF."""

from __future__ import annotations

import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models.entities import UserRole
from app.routers import course_exam_sales as mod


def _settings(*, flag: bool = True):
    return SimpleNamespace(course_exam_b2c_sales_enabled=flag)


def test_flag_off_marketplace_404(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=False))
    with pytest.raises(Exception) as ei:
        # sync helper
        mod._require_flag()
    assert ei.value.status_code == 404


def test_marketplace_service_source_rules():
    from app.services import exam_sale_marketplace as m

    src = inspect.getsource(m.list_marketplace_courses)
    assert "region_id is None" in src
    assert "ilike" in src.lower() or "ilike" in src
    assert "region_id.isnot(None)" in src or "isnot(None)" in src
    lsrc = inspect.getsource(m.list_marketplace_listings)
    assert "resolve_listing_price" in lsrc
    assert "exam_is_b2c_sellable" in lsrc
    assert "b2c_sale_published" in inspect.getsource(m._active_listing_exists_subq)
    assert "grade_level" in lsrc


def test_http_marketplace_courses_uses_service(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=True))
    student = SimpleNamespace(id=7, grade_level=9, course_id=1)
    user = SimpleNamespace(id=70, role=UserRole.STUDENT, linked_student_id=7, full_name="A")

    async def _student(u, db):
        return student

    monkeypatch.setattr(mod, "_require_student", _student)
    monkeypatch.setattr(
        mod.market_svc,
        "list_marketplace_courses",
        AsyncMock(
            return_value=[
                {
                    "course_id": 5,
                    "course_name": "Kurs A",
                    "address": None,
                    "phone": None,
                    "region_id": 1,
                    "region_name": "Bakı",
                    "area_id": 2,
                    "area_name": "Nəsimi",
                    "active_listing_count": 1,
                }
            ]
        ),
    )

    app = FastAPI()
    app.include_router(mod.router)

    async def _user():
        return user

    async def _db():
        yield AsyncMock()

    from app.deps import get_current_user
    from app.database import get_db

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db] = _db
    client = TestClient(app)
    try:
        r = client.get("/api/course-exam-sales/marketplace/courses", params={"region_id": 1})
        assert r.status_code == 200
        assert r.json()[0]["course_name"] == "Kurs A"
        assert r.json()[0]["region_name"] == "Bakı"
    finally:
        app.dependency_overrides.clear()


def test_http_flag_off_returns_404(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=False))
    user = SimpleNamespace(id=70, role=UserRole.STUDENT, linked_student_id=7)

    app = FastAPI()
    app.include_router(mod.router)

    async def _user():
        return user

    async def _db():
        yield AsyncMock()

    from app.deps import get_current_user
    from app.database import get_db

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_db] = _db
    client = TestClient(app)
    try:
        r = client.get("/api/course-exam-sales/marketplace/courses", params={"region_id": 1})
        assert r.status_code == 404
    finally:
        app.dependency_overrides.clear()
