"""Tətbiqdəki «Yoxlama»: açar vaxtı, hesablama formatı, route-lar."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

from app.services.scan_scoring import score_exam
from app.services.student_self_check import _exam_over_at

T0 = datetime(2026, 12, 20, 10, 0)


def _exam(**kw):
    base = dict(
        scheduled_at=T0,
        ends_at=None,
        duration_minutes=None,
        grading_config={},
        grading_policy={},
        negative_marking=False,
        negative_ratio=0.0,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_opens_after_last_sitting_ends():
    exam = _exam(duration_minutes=120)
    assert _exam_over_at(exam, [T0 + timedelta(days=1)]) == T0 + timedelta(days=1, hours=2)


def test_default_three_hours_and_no_date():
    assert _exam_over_at(_exam(), []) == T0 + timedelta(hours=3)
    assert _exam_over_at(_exam(scheduled_at=None), []) is None


def test_scoring_with_reused_essay_score():
    keys = [
        SimpleNamespace(question_number=1, correct_answer="A", points=1.0),
        SimpleNamespace(question_number=2, correct_answer="B", points=1.0),
        SimpleNamespace(question_number=3, correct_answer="", points=2.0),
    ]
    score, max_score, br = score_exam(
        {"Q1": "A", "Q2": "C"},
        keys,
        _exam(),
        essay_grades={3: 1.5},
        essay_question_numbers={3},
        question_types={1: "mcq", 2: "mcq", 3: "essay"},
    )
    assert (score, max_score) == (2.5, 4.0)
    assert br["by_question"]["2"]["status"] == "wrong"


def test_single_alembic_head():
    from pathlib import Path

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    assert ScriptDirectory.from_config(cfg).get_heads() == ["20261222_0072"]


def test_routes_registered():
    from app.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    for p in ("", "/{exam_id}", "/{exam_id}/read", "/{exam_id}/check"):
        assert f"/api/student/self-check/exams{p}" in paths
