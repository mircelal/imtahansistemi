from types import SimpleNamespace

import pytest

from app.models.entities import AnswerKey
from app.services.essay_ai_grading import snap_essay_points
from app.services.exam_score_rules import get_rule
from app.services.exam_score_rules.common import dy_partial_questions, essay_scale_for
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.scan_scoring import score_exam


def _gc():
    return exam_updates_from_rule(get_rule("buraxilis_9"))["grading_config"]


def test_subject_units_match_dim_table():
    rule = get_rule("buraxilis_9")
    assert rule.kind_counts("xarici") == (23, 2, 1)
    assert rule.kind_counts("az_dil") == (26, 0, 4)
    assert rule.kind_counts("riyaz") == (15, 6, 4)
    p = {s["code"]: s["formula_params"] for s in rule.formula_config()["subjects"]}
    # Xarici: 100/30·(nesse + nd/y + nkod + nqapalı), esse 5 ballıq
    assert p["xarici"]["closed_coeff"] == pytest.approx(100 / 30)
    assert p["xarici"]["open_written_coeff"] == pytest.approx(500 / 30)
    assert p["az_dil"]["closed_coeff"] == pytest.approx(100 / 34)
    assert p["az_dil"]["open_written_coeff"] == pytest.approx(200 / 34)
    assert p["riyaz"]["closed_coeff"] == pytest.approx(100 / 29)
    assert p["riyaz"]["open_written_coeff"] == pytest.approx(200 / 29)


def test_essay_scale_and_dy_flags():
    gc = _gc()
    assert essay_scale_for(gc, 26) == 5
    assert essay_scale_for(gc, 45) is None
    assert dy_partial_questions(gc) == {4}
    assert snap_essay_points(0.55, 1.0, 5) == pytest.approx(0.6)
    assert snap_essay_points(0.55, 1.0) == pytest.approx(0.5)


def test_flags_follow_subject_reorder():
    from app.services.subject_order import apply_subject_order

    out = apply_subject_order(_gc(), ["riyaz", "az_dil", "xarici"])
    assert essay_scale_for(out, 81) == 5
    assert dy_partial_questions(out) == {59}


def test_score_exam_grade_9_partial_dy_and_essay_scale():
    gc = _gc()
    exam = SimpleNamespace(
        id=1, negative_marking=False, negative_ratio=0.0, grading_config=gc, grading_policy={},
        exam_category="buraxilis", grade_level=9,
    )
    kinds = {}
    for run in gc["kind_runs"]:
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            kinds[n] = run["qtype"]
    keys, detected = [], {}
    for n, kind in kinds.items():
        if kind == "essay":
            continue
        ca = "ABBA" if n == 4 else "A"
        keys.append(AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer=ca, points=1.0))
        detected[f"Q{n}"] = "ABBB" if n == 4 else "A"
    essays = {n for n, k in kinds.items() if k == "essay"}
    grades = {n: 1.0 for n in essays}
    grades[26] = 0.6
    score, mx, br = score_exam(
        detected, keys, exam,
        essay_grades=grades, essay_question_numbers=essays,
        essay_max_points={n: 1.0 for n in essays}, question_types=kinds,
    )
    # Xarici: (22 + 2 + 0.5 + 3)·100/30 = 91.7; tədris dili və riyaziyyat 100
    assert mx == pytest.approx(300.0)
    assert br["by_subject_relative"]["xarici"]["earned"] == pytest.approx(91.7)
    assert score == pytest.approx(291.7)

    detected["Q4"] = "ABAB"
    score2, _, _ = score_exam(
        detected, keys, exam,
        essay_grades=grades, essay_question_numbers=essays,
        essay_max_points={n: 1.0 for n in essays}, question_types=kinds,
    )
    assert score2 == pytest.approx(290.0)
