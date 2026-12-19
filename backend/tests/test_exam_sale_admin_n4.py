"""N4: admin B2C monitorinq — icazə, flag, mənbə ayrılığı."""

from __future__ import annotations

import inspect
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models.entities import UserRole
from app.routers import admin_course_exam_sales as mod
from app.services import exam_sale_admin_monitor as mon


def _settings(*, flag: bool = True):
    return SimpleNamespace(course_exam_b2c_sales_enabled=flag)


def test_flag_default_off():
    from app.config import Settings

    assert Settings().course_exam_b2c_sales_enabled is False


def test_flag_off_admin_stats_404(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=False))
    with pytest.raises(Exception) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_monitor_source_is_b2c_not_revenue():
    src = inspect.getsource(mon.admin_b2c_stats)
    assert "SOURCE" in src or "course_exam_b2c" in src
    assert "wallet" not in src.lower()
    assert "platform_amount" not in src
    asrc = inspect.getsource(mon.admin_list_applications)
    assert "include_fin" in asrc
    assert "confirmed_by" in asrc or "confirmed_by_id" in asrc
    assert "area_id" in asrc
    lsrc = inspect.getsource(mon.admin_list_listings)
    assert "area_id" in lsrc
    assert "exam_type_slug" in lsrc
    assert "grade_level" in lsrc


def test_ticket_orders_exclude_b2c():
    from app.routers import admin_ticket_orders as tmod

    src = inspect.getsource(tmod._order_query)
    assert "course_exam_b2c" in src


def test_admin_stats_http_ok(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=True))
    monkeypatch.setattr(
        mod.mon,
        "admin_b2c_stats",
        AsyncMock(
            return_value={
                "active_listings": 2,
                "selling_courses": 1,
                "applications_total": 5,
                "confirmed_participants": 2,
                "pending_applications": 1,
                "rejected_applications": 1,
                "cancelled_applications": 1,
                "source": "course_exam_b2c",
            }
        ),
    )
    admin = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="Admin")
    app = FastAPI()
    app.include_router(mod.router)

    async def _user():
        return admin

    async def _db():
        yield AsyncMock()

    from app.deps import get_current_user, get_db, require_admin

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[require_admin] = _user
    # require_admin may wrap get_current_user — also override get_current_user
    app.dependency_overrides[get_current_user] = _user

    client = TestClient(app)
    res = client.get("/api/admin/course-exam-sales/stats")
    assert res.status_code == 200
    body = res.json()
    assert body["source"] == "course_exam_b2c"
    assert body["active_listings"] == 2
    assert body["confirmed_participants"] == 2
    assert "revenue" not in body
    assert "wallet" not in body


def test_non_admin_forbidden(monkeypatch):
    monkeypatch.setattr(mod, "get_settings", lambda: _settings(flag=True))
    from app.deps import require_admin

    def _deny():
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Forbidden")

    app = FastAPI()
    app.include_router(mod.router)

    async def _db():
        yield AsyncMock()

    from app.deps import get_db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[require_admin] = _deny

    client = TestClient(app)
    res = client.get("/api/admin/course-exam-sales/stats")
    assert res.status_code == 403
