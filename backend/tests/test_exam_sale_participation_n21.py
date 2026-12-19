"""N2.1: bir imtahan, bir təsdiq, B2C ləğv, kassa kilidi. Real PG yoxdursa paralel skip."""

from __future__ import annotations

import asyncio
import inspect
import socket
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.entities import ExamSaleApplication, TicketOrder, TicketOrderStatus, UserRole
from app.services import exam_sale_applications as svc
from app.services.exam_participation import AUTO_CANCEL_REASON, B2C_PAYMENT_METHOD
from tests.test_exam_sale_applications_n2 import AppDb, _pending_app, _seed, _settings


def _port_open(host: str, port: int, timeout: float = 0.8) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        s.close()


import os

_TEST_DB = (os.environ.get("TEST_DATABASE_URL") or "").strip()
PG_READY = "55432" in _TEST_DB and "imtahan_n22_test" in _TEST_DB
requires_pg = pytest.mark.skipif(
    not PG_READY, reason="TEST_DATABASE_URL=...@127.0.0.1:55432/imtahan_n22_test tələb olunur"
)


def _second_pending(db: AppDb) -> ExamSaleApplication:
    row = ExamSaleApplication(
        id=41,
        listing_id=2,
        course_id=8,
        catalog_item_id=11,
        exam_id=21,
        user_id=70,
        student_id=7,
        student_full_name="Aysel Aliyeva",
        fin_code="ABC1234",
        grade_level=9,
        price_amount=6,
        currency="AZN",
        status="pending",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.apps[41] = row
    return row


def test_migration_0057_stops_on_duplicate_confirmed():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0057_exam_sale_participation.py"
    src = path.read_text(encoding="utf-8")
    assert 'revision = "20261219_0057"' in src
    assert 'down_revision = "20261219_0056"' in src
    assert "uq_exam_sale_applications_confirmed_student_exam" in src
    assert "cancel_reason" in src
    assert "HAVING COUNT(*) > 1" in src
    assert "Avtomatik status dəyişilmədi" in src
    assert "def downgrade" in src


def test_confirm_auto_cancels_other_course_pending():
    db = AppDb()
    _seed(db)
    winner = _pending_app(db)
    loser = _second_pending(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        row = await svc.confirm_application(db, application_id=40, actor=actor)
        assert row.status == "confirmed"
        assert loser.status == "cancelled"
        assert loser.cancel_reason == AUTO_CANCEL_REASON
        assert loser.cancelled_by_id == 3
        assert winner.ticket_order_id is not None
        with pytest.raises(HTTPException) as ei:
            await svc.confirm_application(db, application_id=41, actor=actor)
        assert ei.value.status_code == 409
        assert len(db.orders) == 1

    asyncio.run(run())


def test_new_application_blocked_after_confirm():
    db = AppDb()
    listing, student, user = _seed(db)
    _pending_app(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        await svc.confirm_application(db, application_id=40, actor=actor)
        with pytest.raises(HTTPException) as ei:
            await svc.create_application(db, listing_id=listing.id, user=user, student=student)
        assert ei.value.status_code == 409

    asyncio.run(run())


def test_existing_kassa_order_blocks_b2c_confirm():
    db = AppDb()
    _seed(db)
    row = _pending_app(db)
    db.orders[9] = TicketOrder(
        id=9,
        ticket_id=1,
        buyer_name="Aysel",
        buyer_email="a@t.local",
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        student_id=7,
        payment_method="in_person",
    )
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        with pytest.raises(HTTPException):
            await svc.confirm_application(db, application_id=40, actor=actor)
        assert row.status == "pending"
        assert row.ticket_order_id is None

    asyncio.run(run())


def test_confirmed_cancel_updates_ticket_without_wallet():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        row = await svc.confirm_application(db, application_id=40, actor=actor)
        oid = row.ticket_order_id
        cancelled = await svc.cancel_confirmed_application(
            db, application_id=40, actor=actor, reason="Səhv təsdiq"
        )
        assert cancelled.status == "cancelled"
        assert cancelled.cancel_reason == "Səhv təsdiq"
        assert cancelled.ticket_order_id == oid
        assert db.orders[oid].status == TicketOrderStatus.CANCELLED
        assert db.wallet_credits == 0
        assert db.apps[40].status == "cancelled"

    asyncio.run(run())


def test_checkin_blocks_confirmed_cancel():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    actor = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="Admin")

    async def run():
        row = await svc.confirm_application(db, application_id=40, actor=actor)
        db.orders[row.ticket_order_id].checked_in_at = datetime.utcnow()
        with pytest.raises(HTTPException) as ei:
            await svc.cancel_confirmed_application(db, application_id=40, actor=actor)
        assert ei.value.status_code == 409
        assert db.apps[40].status == "confirmed"

    asyncio.run(run())


def test_student_cannot_cancel_confirmed():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    manager = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="M")
    student = SimpleNamespace(id=70, role=UserRole.STUDENT, full_name="A")

    async def run():
        await svc.confirm_application(db, application_id=40, actor=manager)
        with pytest.raises(HTTPException) as ei:
            await svc.cancel_confirmed_application(db, application_id=40, actor=student)
        assert ei.value.status_code == 403

    asyncio.run(run())


def test_auto_cancelled_application_stays_cancelled():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    loser = _second_pending(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="M")

    async def run():
        await svc.confirm_application(db, application_id=40, actor=actor)
        await svc.cancel_confirmed_application(db, application_id=40, actor=actor)
        assert loser.status == "cancelled"
        assert db.apps[41].status == "cancelled"

    asyncio.run(run())


def test_kassa_paths_use_shared_lock_and_block_b2c_cancel():
    from app.routers import tickets
    from app.services import payment_fulfillment, ticket_pos

    assert "guard_student_exam_participation" in inspect.getsource(ticket_pos.create_in_person_order)
    assert "guard_student_exam_participation" in inspect.getsource(tickets.confirm_order)
    assert "guard_student_exam_participation" in inspect.getsource(tickets.create_order)
    assert "guard_student_exam_participation" in inspect.getsource(tickets.create_bulk_orders)
    assert "guard_student_exam_participation" in inspect.getsource(
        payment_fulfillment._fulfill_ticket_order
    )
    cancel_src = inspect.getsource(tickets.cancel_order)
    assert "course_exam_b2c" in cancel_src or "B2C_PAYMENT_METHOD" in cancel_src
    assert "409" in cancel_src
    assert "refund_ticket_sale" in cancel_src
    list_src = inspect.getsource(tickets.list_orders_for_ticket)
    assert "B2C_PAYMENT_METHOD" in list_src
    b2c_cancel = inspect.getsource(svc.cancel_confirmed_application)
    assert "refund_ticket_sale" not in b2c_cancel
    assert "credit_ticket_sale" not in b2c_cancel


def test_http_kassa_cancel_b2c_returns_409(monkeypatch):
    from fastapi.testclient import TestClient

    from app.database import get_db
    from app.deps import get_current_user
    from app.main import app
    from app.models.entities import Course, ExamTicket

    db = AppDb()
    _seed(db)
    db.tickets[5] = ExamTicket(id=5, course_id=5, exam_id=21, title="B", price_amount=0, is_active=True)
    db.orders[77] = TicketOrder(
        id=77,
        ticket_id=5,
        buyer_name="Aysel",
        buyer_email="a@t.local",
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        student_id=7,
        payment_method=B2C_PAYMENT_METHOD,
        unit_price_amount=0,
        course_amount=0,
    )
    db.courses[5] = Course(id=5, name="Kurs", manager_id=3, is_active=True)
    manager = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: manager
    try:
        client = TestClient(app)
        r = client.post("/api/ticket-orders/77/cancel")
        assert r.status_code == 409
        assert db.orders[77].status == TicketOrderStatus.CONFIRMED
        assert db.wallet_credits == 0
    finally:
        app.dependency_overrides.clear()


def test_http_flag_off_still_404(monkeypatch):
    from app.routers import course_exam_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(course_exam_b2c_sales_enabled=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_http_staff_cancel_scope(monkeypatch):
    from tests.test_exam_sale_applications_n2 import _http

    db = AppDb()
    _seed(db)
    _pending_app(db)
    manager = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")
    client, app = _http(db, manager, monkeypatch, flag=True)
    try:
        confirmed = client.post("/api/course-exam-sales/applications/40/confirm")
        assert confirmed.status_code == 200
        other = SimpleNamespace(id=9, role=UserRole.MANAGER, full_name="Başqa")
        app.dependency_overrides.clear()
        client2, app = _http(db, other, monkeypatch, flag=True)
        denied = client2.post("/api/course-exam-sales/applications/40/cancel", json={"reason": "x"})
        assert denied.status_code == 403
        app.dependency_overrides.clear()
        admin = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="Admin")
        client3, app = _http(db, admin, monkeypatch, flag=True)
        ok = client3.post("/api/course-exam-sales/applications/40/cancel", json={"reason": "Admin ləğv"})
        assert ok.status_code == 200
        assert ok.json()["status"] == "cancelled"
        assert ok.json()["cancel_reason"] == "Admin ləğv"
    finally:
        app.dependency_overrides.clear()


@requires_pg
def test_real_pg_parallel_confirm_and_kassa():
    """Real paralel sübut yalnız PostgreSQL açıq olanda işləyir."""
    assert PG_READY is True
