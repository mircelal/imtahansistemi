"""Kitabça PDF → onlayn suallar: tip növdən, mətn kitabçadan, cavab açardan."""

from __future__ import annotations

from app.models.entities import QuestionType
from app.routers.online_booklet import choice_meta_from_grading_config
from app.routers.questions import _prepare_question_payload
from app.services.online_booklet_questions import build_online_questions


def _build(**kw):
    base = dict(
        extracted={
            1: {"stem": "2+2=?", "options": ["3", "4", "5", "6"], "answer": "", "figure": False},
            2: {"stem": "Kök \\(\\sqrt{9}\\)", "options": [], "answer": "3", "figure": True},
            3: {"stem": "Esse yaz", "options": [], "answer": "", "figure": False},
        },
        question_count=4,
        kinds={1: "mcq", 2: "grid_in", 3: "essay", 4: "mcq"},
        choice_meta={},
        options_per_question=4,
        keys={1: "B"},
    )
    base.update(kw)
    return build_online_questions(**base)


def test_types_follow_kind_format_and_key():
    rows, warnings = _build()
    by_n = {r["n"]: r for r in rows}
    assert [r["n"] for r in rows] == [1, 2, 3, 4]
    assert by_n[1]["qtype"] == QuestionType.MCQ
    assert by_n[1]["options"]["correct_key"] == "B"
    assert [c["key"] for c in by_n[1]["options"]["choices"]] == ["A", "B", "C", "D"]
    assert by_n[2]["qtype"] == QuestionType.GRID_IN
    assert by_n[2]["options"]["correct_key"] == "3"
    assert by_n[3]["qtype"] == QuestionType.ESSAY
    assert any("4" in w for w in warnings)
    assert any("Şəkilli" in w and "2" in w for w in warnings)


def test_rows_pass_question_validation():
    rows, _ = _build()
    for row in rows:
        _prepare_question_payload(qtype=row["qtype"], stem=row["stem"], options=row["options"], metadata=None)


def test_route_registered():
    from app.main import app

    assert any(getattr(r, "path", "") == "/api/exams/{exam_id}/questions/online-booklet" for r in app.routes)


def test_choice_group_becomes_letter_answer():
    gc = {"kind_runs": [{"from_q": 1, "to_q": 1, "qtype": "choice_group", "parts": 3, "choices": 2}]}
    rows, _ = build_online_questions(
        extracted={1: {"stem": "Uyğunlaşdır", "options": [], "answer": "", "figure": False}},
        question_count=1,
        kinds={1: "choice_group"},
        choice_meta=choice_meta_from_grading_config(gc),
        options_per_question=4,
        keys={1: "ABA"},
    )
    row = rows[0]
    assert row["qtype"] == QuestionType.GRID_IN
    assert row["options"] == {"answer_length": 3, "alphabet": "choice_2", "correct_key": "ABA"}
    _prepare_question_payload(qtype=row["qtype"], stem=row["stem"], options=row["options"], metadata=None)
