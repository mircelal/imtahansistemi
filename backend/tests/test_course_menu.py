from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.entities import UserRole
from app.services.course_menu import (
    caps_from_menu,
    effective_operator_menu,
    normalize_menu_permissions,
    staff_menu_course,
)


class _FakeDb:
    def __init__(self, courses, op_rows=None):
        self._courses = courses
        self._op_rows = op_rows if op_rows is not None else []

    async def scalars(self, _stmt):
        return SimpleNamespace(all=lambda: list(self._courses))

    async def execute(self, _stmt):
        return SimpleNamespace(all=lambda: list(self._op_rows))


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


def test_effective_operator_menu_rules():
    # None -> köhnə operator, kursun bütün açıq menyuları keçərli
    assert effective_operator_menu(["scan", "reports", "students"], None) == [
        "students",
        "scan",
        "reports",
    ]
    # Alt çoxluq seçilib + admin kursdan "reports"-u bağlasa operatorda da bağlanır
    assert effective_operator_menu(["students", "scan"], ["scan", "reports", "scoring"]) == ["scan"]
    # Boş siyahı -> hamısı bağlıdır
    assert effective_operator_menu(["students", "scan"], []) == []


def test_operator_staff_menu_course_enforces_operator_subset():
    op = SimpleNamespace(role=UserRole.OPERATOR, id=11)
    course = SimpleNamespace(id=5, menu_permissions=["students", "scan", "question_bank"])
    db = _FakeDb([], op_rows=[(course, ["students", "scan"])])
    assert _run(staff_menu_course(db, op, "scan")).id == 5
    with pytest.raises(HTTPException) as exc:
        _run(staff_menu_course(db, op, "question_bank"))
    assert exc.value.status_code == 403
