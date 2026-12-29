"""FIN POS, in-person confirm, selling-courses, price floor."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.models.entities import TicketOrderStatus, UserRole
from app.schemas.tickets import InPersonTicketSaleCreate
from app.security import hash_password
from app.services.ticket_pos import (
    build_lookup_out,
    require_ticket_staff,
    selling_course_out,
    ticket_on_sale,
)
from app.services.ticket_split import assert_price_floor, compute_split


def test_in_person_schema_normalizes_fin():
    p = InPersonTicketSaleCreate(fin_code="ab12cde", full_name="Ali Vəli")
    assert p.fin_code == "AB12CDE"


def test_in_person_schema_rejects_bad_fin():
    with pytest.raises(ValidationError):
        InPersonTicketSaleCreate(fin_code="SHORT")
    with pytest.raises(ValidationError):
        InPersonTicketSaleCreate(fin_code="AB12CD!")


def test_require_ticket_staff_allows_course_roles():
    for role in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        require_ticket_staff(SimpleNamespace(role=role))


def test_lookup_unauthorized_student_and_teacher():
    for role in (UserRole.STUDENT, UserRole.TEACHER):
        with pytest.raises(HTTPException) as exc:
            require_ticket_staff(SimpleNamespace(role=role))
        assert exc.value.status_code == 403


def test_lookup_found_and_not_found():
    missing = build_lookup_out("AB12CDE", None, None, None)
    assert missing.found is False
    assert missing.fin_code == "AB12CDE"
    assert missing.full_name is None

    account = SimpleNamespace(
        id=4,
        full_name="Aysel Quliyeva",
        phone="0501112233",
        email="aysel@example.com",
        linked_student_id=7,
    )
    student = SimpleNamespace(
        id=7,
        full_name="Aysel Quliyeva",
        student_number="123456",
        course_id=2,
        grade_level=11,
        language_section="az",
        foreign_language=None,
    )
    course = SimpleNamespace(id=2, name="Riyaziyyat kursu")
    found = build_lookup_out("AB12CDE", account, student, course)
    assert found.found is True
    assert found.student_id == 7
    assert found.full_name == "Aysel Quliyeva"
    assert found.course_name == "Riyaziyyat kursu"
    assert found.email == "aysel@example.com"


def test_lookup_hides_synthetic_email():
    account = SimpleNamespace(
        id=1,
        full_name="X",
        phone=None,
        email="ab12cde@fin.local",
        linked_student_id=None,
    )
    out = build_lookup_out("AB12CDE", account, None, None)
    assert out.found is True
    assert out.email is None


def test_ticket_on_sale_and_sold_out():
    now = datetime(2026, 8, 16, 12, 0, 0)
    active = SimpleNamespace(is_active=True, starts_at=None, ends_at=None, quota=10)
    assert ticket_on_sale(active, now=now, confirmed_count=3) is True
    assert ticket_on_sale(active, now=now, confirmed_count=10) is False
    ended = SimpleNamespace(
        is_active=True, starts_at=None, ends_at=now - timedelta(hours=1), quota=None
    )
    assert ticket_on_sale(ended, now=now, confirmed_count=0) is False


def test_selling_courses_list_shape():
    course = SimpleNamespace(
        id=3,
        name="Bakı kursu",
        address="Nizami 12",
        phone="0125554433",
        email="kurs@example.com",
        map_url="https://maps.example/x",
        is_active=True,
    )
    ticket = SimpleNamespace(
        id=9,
        title="DİM bilet",
        price_amount=40.0,
        currency="AZN",
        quota=20,
        course_id=3,
    )
    exam = SimpleNamespace(id=5, title="DİM buraxılış", list_price_amount=30.0)
    row = selling_course_out(course, ticket, exam, confirmed_count=4)
    assert row.course_id == 3
    assert row.address == "Nizami 12"
    assert row.remaining_quota == 16
    assert row.list_price_amount == 30.0
    assert row.phone == "0125554433"


def test_price_floor_still_holds():
    exam = SimpleNamespace(list_price_amount=20.0)
    with pytest.raises(HTTPException) as exc:
        assert_price_floor(19.99, exam)
    assert exc.value.status_code == 400
    assert_price_floor(20.0, exam)
    split = compute_split(SimpleNamespace(price_amount=50.0, currency="AZN"), exam, 1)
    assert split.platform_amount == 20.0
    assert split.course_amount == 30.0


def test_lookup_student_by_fin_found_not_found():
    from app.services.ticket_pos import lookup_student_by_fin

    async def _run():
        db = AsyncMock()
        db.scalar = AsyncMock(return_value=None)
        missing = await lookup_student_by_fin(db, "ab12cde")
        assert missing.found is False
        assert missing.fin_code == "AB12CDE"

        account = SimpleNamespace(
            id=2,
            full_name="Nigar",
            phone="055",
            email="n@example.com",
            linked_student_id=8,
        )
        student = SimpleNamespace(
            id=8,
            full_name="Nigar Əliyeva",
            student_number="654321",
            course_id=1,
            grade_level=10,
            language_section="az",
            foreign_language=None,
        )
        course = SimpleNamespace(name="Kurs A")
        db.scalar = AsyncMock(return_value=account)
        db.get = AsyncMock(side_effect=[student, course])
        found = await lookup_student_by_fin(db, "AB12CDE")
        assert found.found is True
        assert found.student_id == 8
        assert found.full_name == "Nigar Əliyeva"

        with pytest.raises(HTTPException) as exc:
            await lookup_student_by_fin(db, "bad")
        assert exc.value.status_code == 400

    asyncio.run(_run())


def test_in_person_confirm_by_fin_credits_course_share_only():
    from app.services.ticket_pos import create_in_person_order

    ticket = SimpleNamespace(
        id=5,
        course_id=2,
        exam_id=None,
        is_active=True,
        starts_at=None,
        ends_at=None,
        quota=None,
        price_amount=50.0,
        currency="AZN",
        title="Kurs bileti",
    )
    student = SimpleNamespace(id=11, full_name="Rəşad Məmmədov", student_number="111111")
    account = SimpleNamespace(
        id=20, email="rashad@example.com", phone="0500000000", full_name="Rəşad Məmmədov",
        role=UserRole.STUDENT, password_hash=hash_password("111111"),
    )
    cashier = SimpleNamespace(id=1, full_name="Kassa")
    captured: dict = {}

    async def _flush():
        captured["order"].id = 77

    db = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock(side_effect=_flush)
    db.get = AsyncMock(return_value=None)
    db.scalar = AsyncMock(return_value=None)
    db.scalars = AsyncMock(return_value=MagicMock(all=MagicMock(return_value=[])))
    db.execute = AsyncMock()
    db.get_bind = MagicMock(return_value=MagicMock(dialect=MagicMock(name="sqlite")))

    async def _run():
        with (
            patch("app.services.ticket_pos.confirmed_count_for_ticket", new_callable=AsyncMock, return_value=0),
            patch(
                "app.services.ticket_pos.ensure_student_for_fin_sale",
                new_callable=AsyncMock,
                return_value=(student, account),
            ),
            patch("app.services.ticket_pos._assert_no_duplicate_sale", new_callable=AsyncMock),
            patch("app.services.ticket_pos.credit_ticket_sale", new_callable=AsyncMock) as credit,
        ):
            def _add(obj):
                captured["order"] = obj

            db.add.side_effect = _add
            order = await create_in_person_order(
                db,
                ticket=ticket,
                fin_code="ab12cde",
                full_name=None,
                buyer_phone=None,
                buyer_email=None,
                student_number=None,
                notes=None,
                cashier=cashier,
            )
            assert order.status == TicketOrderStatus.CONFIRMED
            assert order.payment_method == "in_person"
            assert order.student_id == 11
            assert order.quantity == 1
            assert order.course_amount == 50.0
            assert order.platform_amount == 0.0
            credit.assert_awaited_once()
            kwargs = credit.await_args.kwargs
            assert kwargs["course_id"] == 2
            assert kwargs["amount_cents"] == 5000

    asyncio.run(_run())


def test_list_selling_courses_filters_inactive_and_sold_out():
    from app.services.ticket_pos import list_selling_courses_for_ticket

    now = datetime.utcnow()
    live = SimpleNamespace(
        id=1,
        course_id=10,
        exam_id=3,
        is_active=True,
        starts_at=None,
        ends_at=None,
        quota=5,
        price_amount=25.0,
        currency="AZN",
        title="A",
    )
    sold = SimpleNamespace(
        id=2,
        course_id=11,
        exam_id=3,
        is_active=True,
        starts_at=None,
        ends_at=None,
        quota=2,
        price_amount=30.0,
        currency="AZN",
        title="B",
    )
    course_ok = SimpleNamespace(
        id=10,
        name="Aktiv kurs",
        address="Ünvan 1",
        phone="012",
        email=None,
        map_url=None,
        is_active=True,
    )
    course_off = SimpleNamespace(id=11, name="Bağlı", is_active=False)
    exam = SimpleNamespace(id=3, title="İmtahan", list_price_amount=20.0)

    db = AsyncMock()
    db.get = AsyncMock(side_effect=[exam, course_ok, course_off])

    class _Scalars:
        def all(self):
            return [live, sold]

    db.scalars = AsyncMock(return_value=_Scalars())

    async def _counts(_db, tid):
        return 1 if tid == 1 else 2

    async def _run():
        with patch("app.services.ticket_pos.confirmed_count_for_ticket", side_effect=_counts):
            rows = await list_selling_courses_for_ticket(db, live)
        assert len(rows) == 1
        assert rows[0].course_id == 10
        assert rows[0].remaining_quota == 4
        assert rows[0].exam_title == "İmtahan"

    asyncio.run(_run())
    _ = now


def test_lookup_endpoint_unauthorized_roles():
    from app.routers.tickets import lookup_student_fin

    async def _run():
        db = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await lookup_student_fin(
                fin="AB12CDE",
                db=db,
                user=SimpleNamespace(id=9, role=UserRole.STUDENT, full_name="S"),
            )
        assert exc.value.status_code == 403
        db.scalar.assert_not_called()

        admin = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="A")
        db.scalar = AsyncMock(return_value=None)
        out = await lookup_student_fin(fin="AB12CDE", db=db, user=admin)
        assert out.found is False

    asyncio.run(_run())
