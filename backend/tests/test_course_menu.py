from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.entities import UserRole
from app.services.course_menu import caps_from_menu, normalize_menu_permissions, staff_menu_course


class _FakeDb:
    def __init__(self, courses):
        self._courses = courses

    async def scalars(self, _stmt):
        return SimpleNamespace(all=lambda: list(self._courses))


def _run(coro):
    return asyncio.run(coro)


def test_normalize_drops_unknown_and_keeps_order():
    assert normalize_menu_permissions(["scoring", "x", "scan", "scan", "ai_questions"]) == ["scan", "scoring"]
    assert normalize_menu_permissions(None) == []


def test_caps_follow_menu():
    assert caps_from_menu(["scan", "answer_sheet"]) == {
        "can_create_own_exams": False,
        "can_check_answers": True,
        "can_design_sheets": True,
    }
    assert not any(caps_from_menu([]).values())


def test_admin_is_platform_scope():
    admin = SimpleNamespace(role=UserRole.ADMIN, id=1)
    assert _run(staff_menu_course(_FakeDb([]), admin, "question_bank")) is None


def test_manager_gets_first_course_with_menu():
    mgr = SimpleNamespace(role=UserRole.MANAGER, id=7)
    closed = SimpleNamespace(id=3, menu_permissions=["scan"])
    opened = SimpleNamespace(id=5, menu_permissions=["question_bank"])
    db = _FakeDb([closed, opened])
    assert _run(staff_menu_course(db, mgr, "question_bank")).id == 5
    with pytest.raises(HTTPException) as exc:
        _run(staff_menu_course(db, mgr, "scoring"))
    assert exc.value.status_code == 403


def test_student_rejected():
    student = SimpleNamespace(role=UserRole.STUDENT, id=9)
    with pytest.raises(HTTPException):
        _run(staff_menu_course(_FakeDb([]), student, "scoring"))
