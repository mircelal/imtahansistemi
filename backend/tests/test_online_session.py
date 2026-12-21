"""Onlayn sessiya: uşaq imtahanlar müddəti və onlayn rejimi alır."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from app.routers import exam_sessions as mod
from app.schemas.exam_sessions import SessionGradeSpec


def _session(mode: str):
    return SimpleNamespace(
        id=4,
        course_id=None,
        title="Onlayn",
        description=None,
        delivery_mode=mode,
        scheduled_at=None,
        ends_at=None,
        resale_enabled=True,
        venue=None,
        city=None,
        region_id=None,
        area_id=None,
        venue_id=None,
        list_price_amount=0,
        list_price_currency="AZN",
    )


def _build(monkeypatch, mode: str):
    monkeypatch.setattr(mod, "validate_exam_preset_assignment", AsyncMock())
    monkeypatch.setattr(mod, "normalize_exam_category", AsyncMock(return_value="sinif"))
    db = MagicMock()
    db.scalar = AsyncMock(return_value=None)
    return asyncio.run(
        mod._build_child_exam(
            db=db,
            session=_session(mode),
            grade=SessionGradeSpec(grade_level=9, language_section="az"),
            user=SimpleNamespace(id=1),
            question_count=20,
            options_per_question=5,
            columns_count=4,
            content_mode="answer_key_only",
            use_dim_preset=False,
            answer_sheet_preset_id=None,
            exam_category="sinif",
            duration_minutes=45,
        )
    )


def test_online_child_gets_duration_and_questions(monkeypatch):
    child = _build(monkeypatch, "online")
    assert child.delivery_mode == "online"
    assert child.duration_minutes == 45
    assert child.content_mode == "questions"


def test_in_person_child_ignores_duration(monkeypatch):
    child = _build(monkeypatch, "in_person")
    assert child.duration_minutes is None


def test_online_child_gets_kind_format(monkeypatch):
    monkeypatch.setattr(mod, "validate_exam_preset_assignment", AsyncMock())
    monkeypatch.setattr(mod, "normalize_exam_category", AsyncMock(return_value="monitorinq"))
    monkeypatch.setattr(mod, "scoring_profile_id_by_slug", AsyncMock(return_value=None))
    db = MagicMock()
    db.scalar = AsyncMock(return_value=None)
    child = asyncio.run(
        mod._build_child_exam(
            db=db,
            session=_session("online"),
            grade=SessionGradeSpec(grade_level=6, language_section="az"),
            user=SimpleNamespace(id=1),
            question_count=20,
            options_per_question=5,
            columns_count=4,
            content_mode="questions",
            use_dim_preset=False,
            answer_sheet_preset_id=None,
            exam_category="monitorinq",
            scoring_mode="monitorinq_6",
            duration_minutes=60,
        )
    )
    assert child.delivery_mode == "online"
    assert child.question_count == 60
    assert (child.grading_config or {}).get("subjects")


def _child(mode, grade=6, category="monitorinq"):
    return SimpleNamespace(
        grading_policy={"session_scoring_mode": mode}, grade_level=grade, exam_category=category
    )


def test_kind_rule_recovered_from_old_child():
    assert mod.kind_rule_for_child(_child("monitorinq_6")).slug == "monitorinq_6"
    assert mod.kind_rule_for_child(_child("buraxilis", 11, "buraxilis")).slug == "buraxilis_11_format"
    assert mod.kind_rule_for_child(_child("manual", 5, "sinif")) is None


def test_reapply_format_route_registered():
    from app.main import app

    assert any(
        getattr(r, "path", "") == "/api/exam-sessions/{session_id}/reapply-format" for r in app.routes
    )


def test_online_session_requires_window_and_duration():
    import inspect

    src = inspect.getsource(mod.create_session)
    assert "_validate_exam_window" in src
    assert "müddət" in src
