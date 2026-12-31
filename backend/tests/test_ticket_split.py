"""Hibrid bilet payı — rəsmi qiymət platformaya, fərq kursa."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.ticket_split import apply_complimentary_snapshot, assert_price_floor, compute_split, exam_list_price


def test_exam_list_price_none():
    assert exam_list_price(None) == 0.0


def test_compute_split_hybrid():
    ticket = SimpleNamespace(price_amount=50.0, currency="AZN")
    exam = SimpleNamespace(list_price_amount=30.0)
    split = compute_split(ticket, exam, 2)
    assert split.unit_price == 50.0
    assert split.list_price == 30.0
    assert split.platform_amount == 60.0
    assert split.course_amount == 40.0
    assert split.line_total == 100.0


def test_compute_split_equal_prices_course_zero():
    ticket = SimpleNamespace(price_amount=30.0, currency="AZN")
    exam = SimpleNamespace(list_price_amount=30.0)
    split = compute_split(ticket, exam, 1)
    assert split.platform_amount == 30.0
    assert split.course_amount == 0.0


def test_compute_split_below_list_discount_from_platform():
    ticket = SimpleNamespace(price_amount=20.0, currency="AZN")
    exam = SimpleNamespace(list_price_amount=30.0)
    split = compute_split(ticket, exam, 2)
    assert split.platform_amount == 40.0
    assert split.course_amount == 0.0
    assert split.line_total == 40.0


def test_compute_split_no_exam_all_to_course():
    ticket = SimpleNamespace(price_amount=12.5, currency="AZN")
    split = compute_split(ticket, None, 2)
    assert split.platform_amount == 0.0
    assert split.course_amount == 25.0


def test_assert_price_floor_rejects_below_list():
    exam = SimpleNamespace(list_price_amount=20.0)
    with pytest.raises(HTTPException) as exc:
        assert_price_floor(19.99, exam)
    assert exc.value.status_code == 400


def test_assert_price_floor_admin_allow_below():
    exam = SimpleNamespace(list_price_amount=20.0)
    assert_price_floor(10.0, exam, allow_below=True)


def test_assert_price_floor_allows_equal_and_above():
    exam = SimpleNamespace(list_price_amount=20.0)
    assert_price_floor(20.0, exam)
    assert_price_floor(25.0, exam)
    assert_price_floor(10.0, None)


def test_complimentary_snapshot_student_zero_platform_keeps_list():
    ticket = SimpleNamespace(price_amount=45.0, currency="AZN")
    exam = SimpleNamespace(list_price_amount=30.0)
    order = SimpleNamespace(
        quantity=1,
        unit_price_amount=None,
        list_price_amount=None,
        platform_amount=None,
        course_amount=None,
        currency=None,
    )
    split = apply_complimentary_snapshot(order, ticket, exam, list_price=30.0)
    assert split.unit_price == 0.0
    assert split.line_total == 0.0
    assert split.platform_amount == 30.0
    assert split.course_amount == 0.0
    assert order.unit_price_amount == 0.0
    assert order.platform_amount == 30.0
    assert ticket.price_amount == 45.0
