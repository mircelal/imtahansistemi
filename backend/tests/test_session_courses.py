"""Sessiyanı sata bilən kurslar və onların fərdi tarifi."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.services import session_courses as sc
from app.services.ticket_split import compute_split


def _exam(**kw):
    base = dict(id=3, session_id=9, course_id=None, list_price_amount=10.0)
    base.update(kw)
    return SimpleNamespace(**base)


def _row(course_id, ticket=None, scan=None):
    return SimpleNamespace(course_id=course_id, per_ticket_amount=ticket, per_scan_amount=scan)


def _db(rows, exam=None):
    db = MagicMock()
    db.scalars = AsyncMock(return_value=SimpleNamespace(all=lambda: rows))
    db.get = AsyncMock(return_value=exam)
    return db


def _run(coro):
    return asyncio.run(coro)


def test_no_rows_everyone_sells_with_general_price():
    db = _db([])
    assert _run(sc.course_may_sell_exam(db, _exam(), 5)) is True
    assert _run(sc.course_list_price(db, _exam(), 5)) == 10.0


def test_selected_courses_only():
    db = _db([_row(5, ticket=7.5)])
    assert _run(sc.course_may_sell_exam(db, _exam(), 5)) is True
    assert _run(sc.course_may_sell_exam(db, _exam(), 6)) is False
    assert _run(sc.course_list_price(db, _exam(), 5)) == 7.5


def test_empty_amount_falls_back_to_general():
    db = _db([_row(5)])
    assert _run(sc.course_list_price(db, _exam(), 5)) == 10.0


def test_course_own_exam_and_standalone_ignored():
    db = _db([_row(5)])
    assert _run(sc.course_may_sell_exam(db, _exam(course_id=6), 6)) is True
    assert _run(sc.course_may_sell_exam(db, _exam(session_id=None), 6)) is True


def test_scan_override():
    exam = _exam()
    assert _run(sc.course_scan_price_cents(_db([_row(5, scan=0.35)], exam), 3, 5)) == 35
    # Biletə görə satışda skan pulsuzdur
    assert _run(sc.course_scan_price_cents(_db([_row(5)], exam), 3, 5)) == 0
    assert _run(sc.course_scan_price_cents(_db([], exam), 3, 5)) is None


def test_split_uses_course_price():
    ticket = SimpleNamespace(price_amount=12.0)
    split = compute_split(ticket, _exam(), 2, list_price=7.5)
    assert split.platform_amount == 15.0
    assert split.course_amount == 9.0
