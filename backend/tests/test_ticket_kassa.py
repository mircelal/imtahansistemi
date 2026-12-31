"""Course kassa: auto-ticket, FIN confirm, price floor."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.models.entities import TicketOrderStatus
from app.schemas.tickets import KassaSaleCreate
from app.services.ticket_pos import (
    assert_exam_sellable_for_course,
    exam_has_ended,
    ensure_course_ticket_for_exam,
    list_kassa_exams,
)
from app.services.ticket_split import assert_price_floor


def test_exam_has_ended_uses_ends_at():
    now = datetime(2026, 8, 16, 12, 0, 0)
    live = SimpleNamespace(ends_at=now + timedelta(hours=2))
    ended = SimpleNamespace(ends_at=now - timedelta(minutes=1))
    open_ended = SimpleNamespace(ends_at=None)
    assert exam_has_ended(live, now=now) is False
    assert exam_has_ended(ended, now=now) is True
    assert exam_has_ended(open_ended, now=now) is False


def test_platform_exam_requires_resale_enabled():
    exam = SimpleNamespace(
        id=23,
        course_id=None,
        is_active=True,
        ends_at=None,
        resale_enabled=False,
    )
    with pytest.raises(HTTPException) as exc:
        assert_exam_sellable_for_course(exam, 1)
    assert exc.value.status_code == 400
    exam.resale_enabled = True
    assert assert_exam_sellable_for_course(exam, 1) is exam


def test_course_exam_must_belong_to_course():
    exam = SimpleNamespace(
        id=4,
        course_id=9,
        is_active=True,
        ends_at=None,
        resale_enabled=False,
    )
    with pytest.raises(HTTPException) as exc:
        assert_exam_sellable_for_course(exam, 1)
    assert exc.value.status_code == 400
    assert assert_exam_sellable_for_course(exam, 9) is exam


def test_kassa_sale_schema_keeps_fin_and_exam():
    p = KassaSaleCreate(
        exam_id=23,
        fin_code="569vnqt",
        full_name="Demo",
        grade_level=9,
        language_section="az",
        foreign_language="ingilis",
        sale_exam_type="buraxilis",
    )
    assert p.exam_id == 23
    assert p.fin_code == "569VNQT"


def test_ensure_creates_ticket_at_list_price_with_exam_window():
    exam = SimpleNamespace(
        id=23,
        course_id=None,
        is_active=True,
        ends_at=datetime.utcnow() + timedelta(days=30),
        resale_enabled=True,
        title="TEST imtahan",
        list_price_amount=15.0,
        list_price_currency="AZN",
        seat_quota=200,
    )
    captured: dict = {}
    db = AsyncMock()
    db.get = AsyncMock(return_value=exam)
    db.add = MagicMock(side_effect=lambda obj: captured.update(ticket=obj))
    db.flush = AsyncMock()

    class _Empty:
        def all(self):
            return []

    db.scalars = AsyncMock(return_value=_Empty())

    async def _run():
        ticket = await ensure_course_ticket_for_exam(db, course_id=1, exam_id=23)
        assert ticket.title == "TEST imtahan — bilet"
        assert ticket.price_amount == 15.0
        assert ticket.quota is None
        assert ticket.is_active is True
        assert ticket.course_id == 1
        assert ticket.exam_id == 23

    asyncio.run(_run())


def test_ensure_reuses_existing_ticket_and_rejects_price_floor():
    exam = SimpleNamespace(
        id=23,
        course_id=None,
        is_active=True,
        ends_at=None,
        resale_enabled=True,
        title="TEST",
        list_price_amount=20.0,
        list_price_currency="AZN",
        seat_quota=None,
    )
    existing = SimpleNamespace(
        id=9,
        course_id=1,
        exam_id=23,
        is_active=True,
        starts_at=None,
        ends_at=None,
        price_amount=25.0,
        currency="AZN",
        title="Demo Kurs bilet",
    )
    db = AsyncMock()
    db.get = AsyncMock(return_value=exam)
    db.flush = AsyncMock()

    class _One:
        def all(self):
            return [existing]

    db.scalars = AsyncMock(return_value=_One())

    async def _run():
        ticket = await ensure_course_ticket_for_exam(db, course_id=1, exam_id=23)
        assert ticket.id == 9
        assert ticket.price_amount == 25.0
        with pytest.raises(HTTPException) as exc:
            await ensure_course_ticket_for_exam(
                db, course_id=1, exam_id=23, price_amount=19.0
            )
        assert exc.value.status_code == 400
        reused = await ensure_course_ticket_for_exam(
            db, course_id=1, exam_id=23, price_amount=30.0
        )
        assert reused.price_amount == 30.0

    asyncio.run(_run())


def test_ensure_price_floor_on_create():
    exam = SimpleNamespace(
        id=23,
        course_id=None,
        is_active=True,
        ends_at=None,
        resale_enabled=True,
        title="TEST",
        list_price_amount=20.0,
        list_price_currency="AZN",
        seat_quota=None,
    )
    db = AsyncMock()
    db.get = AsyncMock(return_value=exam)

    class _Empty:
        def all(self):
            return []

    db.scalars = AsyncMock(return_value=_Empty())

    async def _run():
        with pytest.raises(HTTPException) as exc:
            await ensure_course_ticket_for_exam(
                db, course_id=1, exam_id=23, price_amount=10.0
            )
        assert exc.value.status_code == 400

    asyncio.run(_run())
    assert_price_floor(20.0, exam)


def test_kassa_sell_auto_ticket_then_fin_confirm():
    from app.routers.tickets import sell_course_kassa_ticket

    payload = KassaSaleCreate(
        exam_id=23,
        fin_code="569VNQT",
        grade_level=9,
        language_section="az",
        foreign_language="ingilis",
        sale_exam_type="buraxilis",
    )
    ticket = SimpleNamespace(id=9, exam_id=23, course_id=1)
    order = SimpleNamespace(
        id=101,
        ticket_id=9,
        buyer_name="Demo Şagird",
        buyer_email="demo@example.com",
        buyer_phone=None,
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        notes=None,
        student_id=7,
        payment_method="in_person",
        payment_intent_id=None,
        created_at=datetime.utcnow(),
        unit_price_amount=15.0,
        list_price_amount=15.0,
        platform_amount=15.0,
        course_amount=0.0,
        currency="AZN",
    )
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    user = SimpleNamespace(id=1, role="admin", full_name="Kassa")

    async def _run():
        with (
            patch("app.routers.tickets.require_ticket_staff"),
            patch("app.routers.tickets.ensure_course_write", new_callable=AsyncMock),
            patch(
                "app.routers.tickets.ensure_course_ticket_for_exam",
                new_callable=AsyncMock,
                return_value=ticket,
            ) as ensure,
            patch(
                "app.routers.tickets.create_in_person_order",
                new_callable=AsyncMock,
                return_value=order,
            ) as sell,
        ):
            out = await sell_course_kassa_ticket(
                course_id=1, payload=payload, db=db, user=user
            )
        ensure.assert_awaited_once()
        assert ensure.await_args.kwargs["exam_id"] == 23
        assert ensure.await_args.kwargs["course_id"] == 1
        sell.assert_awaited_once()
        assert sell.await_args.kwargs["fin_code"] == "569VNQT"
        assert sell.await_args.kwargs["ticket"] is ticket
        assert sell.await_args.kwargs["complimentary"] is False
        assert out.id == 101
        assert out.payment_method == "in_person"
        assert out.status == TicketOrderStatus.CONFIRMED

    asyncio.run(_run())


def test_kassa_complimentary_does_not_rewrite_ticket_price():
    from app.models.entities import UserRole
    from app.routers.tickets import sell_course_kassa_ticket

    payload = KassaSaleCreate(
        exam_id=23,
        fin_code="569VNQT",
        grade_level=9,
        language_section="az",
        foreign_language="ingilis",
        sale_exam_type="buraxilis",
        price_amount=0,
        complimentary=True,
    )
    ticket = SimpleNamespace(id=9, exam_id=23, course_id=1)
    order = SimpleNamespace(
        id=102,
        ticket_id=9,
        buyer_name="Demo Şagird",
        buyer_email="demo@example.com",
        buyer_phone=None,
        quantity=1,
        status=TicketOrderStatus.CONFIRMED,
        notes=None,
        student_id=7,
        payment_method="free",
        payment_intent_id=None,
        created_at=datetime.utcnow(),
        unit_price_amount=0.0,
        list_price_amount=15.0,
        platform_amount=15.0,
        course_amount=0.0,
        currency="AZN",
    )
    db = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    user = SimpleNamespace(id=1, role=UserRole.MANAGER, full_name="Menecer")

    async def _run():
        with (
            patch("app.routers.tickets.require_ticket_staff"),
            patch("app.routers.tickets.ensure_course_write", new_callable=AsyncMock),
            patch(
                "app.routers.tickets.ensure_course_ticket_for_exam",
                new_callable=AsyncMock,
                return_value=ticket,
            ) as ensure,
            patch(
                "app.routers.tickets.create_in_person_order",
                new_callable=AsyncMock,
                return_value=order,
            ) as sell,
        ):
            out = await sell_course_kassa_ticket(course_id=1, payload=payload, db=db, user=user)
        assert ensure.await_args.kwargs["price_amount"] is None
        assert sell.await_args.kwargs["complimentary"] is True
        assert out.payment_method == "free"
        assert out.unit_price_amount == 0.0
        assert out.platform_amount == 15.0

    asyncio.run(_run())


def test_kassa_complimentary_rejects_operator():
    from app.models.entities import UserRole
    from app.routers.tickets import sell_course_kassa_ticket

    payload = KassaSaleCreate(
        exam_id=23,
        fin_code="569VNQT",
        grade_level=9,
        language_section="az",
        foreign_language="ingilis",
        sale_exam_type="buraxilis",
        complimentary=True,
    )
    db = AsyncMock()
    user = SimpleNamespace(id=2, role=UserRole.OPERATOR, full_name="Operator")

    async def _run():
        with (
            patch("app.routers.tickets.require_ticket_staff"),
            patch("app.routers.tickets.ensure_course_write", new_callable=AsyncMock),
        ):
            with pytest.raises(HTTPException) as exc:
                await sell_course_kassa_ticket(course_id=1, payload=payload, db=db, user=user)
        assert exc.value.status_code == 403

    asyncio.run(_run())


def test_list_kassa_exams_skips_ended_and_closed_resale():
    now = datetime.utcnow()
    live = SimpleNamespace(
        id=23,
        title="TEST",
        scheduled_at=now + timedelta(days=1),
        ends_at=now + timedelta(days=2),
        city="Bakı",
        venue="Demo",
        course_id=None,
        resale_enabled=True,
        is_active=True,
        list_price_amount=15.0,
        list_price_currency="AZN",
        seat_quota=100,
    )
    ended = SimpleNamespace(
        id=99,
        title="Bitmiş",
        scheduled_at=now - timedelta(days=10),
        ends_at=now - timedelta(days=1),
        city=None,
        venue=None,
        course_id=None,
        resale_enabled=True,
        is_active=True,
        list_price_amount=10.0,
        list_price_currency="AZN",
        seat_quota=None,
    )
    closed = SimpleNamespace(
        id=88,
        title="Bağlı",
        scheduled_at=now,
        ends_at=None,
        city=None,
        venue=None,
        course_id=None,
        resale_enabled=False,
        is_active=True,
        list_price_amount=10.0,
        list_price_currency="AZN",
        seat_quota=None,
    )
    own_free = SimpleNamespace(
        id=3,
        title="Daxili",
        scheduled_at=now,
        ends_at=None,
        city=None,
        venue=None,
        course_id=1,
        resale_enabled=False,
        is_active=True,
        list_price_amount=0.0,
        list_price_currency="AZN",
        seat_quota=None,
    )
    ticket = SimpleNamespace(
        id=9,
        course_id=1,
        exam_id=23,
        is_active=True,
        price_amount=15.0,
        currency="AZN",
        quota=None,
    )

    calls = {"n": 0}

    class _Scalars:
        def __init__(self, rows):
            self._rows = rows

        def all(self):
            return self._rows

    async def _scalars(stmt):  # noqa: ARG001
        calls["n"] += 1
        if calls["n"] == 1:
            return _Scalars([live])
        if calls["n"] == 2:
            return _Scalars([own_free])
        return _Scalars([ticket])

    db = AsyncMock()
    db.scalars = AsyncMock(side_effect=_scalars)

    async def _run():
        with patch(
            "app.services.ticket_pos.platform_exam_confirmed_totals",
            new_callable=AsyncMock,
            return_value={23: 12},
        ):
            rows = await list_kassa_exams(db, 1)
        assert [r.exam_id for r in rows] == [23]
        assert rows[0].ticket_id == 9
        assert rows[0].list_price_amount == 15.0
        assert rows[0].retail_price_amount == 15.0
        assert rows[0].remaining_quota == 88
        assert rows[0].can_sell is True
        assert ended.id not in {r.exam_id for r in rows}
        assert closed.id not in {r.exam_id for r in rows}

    asyncio.run(_run())
