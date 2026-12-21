from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models.entities import AnswerKey
from app.services.answer_key_validation import validate_answer_key_item
from app.services.exam_rule_sync import refreshed_grading_config, refreshed_options
from app.services.exam_score_rules import get_rule
from app.services.exam_score_rules.common import essay_scale_for, multi_select_questions
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.scan_scoring import score_exam
from app.services.subject_order import apply_kind_runs


def _gc():
    return exam_updates_from_rule(get_rule("monitorinq_vi"))["grading_config"]


def _strip(runs):
    return [{k: v for k, v in r.items() if k not in ("multi", "scale", "partial")} for r in runs]


def test_tebiet_range_is_multi_select():
    assert multi_select_questions(_gc()) == set(range(26, 51))
    assert multi_select_questions(exam_updates_from_rule(get_rule("monitorinq_iv"))["grading_config"]) == set()


def test_multi_key_validation():
    kw = dict(question_number=30, points=1.0, question=None, options_per_question=5)
    assert validate_answer_key_item(correct_answer="ca", open_kind="mcq_multi", **kw) == "AC"
    assert validate_answer_key_item(correct_answer="B", open_kind="mcq_multi", **kw) == "B"
    with pytest.raises(HTTPException):
        validate_answer_key_item(correct_answer="AF", open_kind="mcq_multi", **kw)
    with pytest.raises(HTTPException):
        validate_answer_key_item(correct_answer="AC", open_kind=None, **kw)


def test_scan_scores_multi_select_all_or_nothing():
    gc = _gc()
    exam = SimpleNamespace(
        id=1, negative_marking=False, negative_ratio=0.0, grading_config=gc, grading_policy={},
        exam_category="monitorinq", grade_level=6,
    )
    kinds = {}
    for run in gc["kind_runs"]:
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            kinds[n] = run["qtype"]
    essays = {n for n, k in kinds.items() if k == "essay"}
    special = {30: "CA", 31: "BD", 32: "A", 33: "ABCD"}
    keys, detected = [], {}
    for n, kind in kinds.items():
        if kind == "essay":
            continue
        keys.append(
            AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer=special.get(n, "A"), points=1.0)
        )
        detected[f"Q{n}"] = "A"
    detected.update({"Q30": "MULTI", "Q30_marks": "AC", "Q31": "MULTI", "Q31_marks": "BD"})
    detected.update({"Q33": "", "Q33_marks": "ABCD"})
    kw = dict(
        essay_grades={n: 1.0 for n in essays}, essay_question_numbers=essays,
        essay_max_points={n: 1.0 for n in essays}, question_types=kinds,
    )
    score, mx, _ = score_exam(detected, keys, exam, **kw)
    assert score == pytest.approx(mx)

    detected.update({"Q30": "A", "Q31_marks": "BCD", "Q32": "MULTI", "Q32_marks": "AB"})
    score2, _, _ = score_exam(detected, keys, exam, **kw)
    assert score2 == pytest.approx(mx - 3)


def test_form_save_keeps_flags_and_auto_sync():
    gc = _gc()
    saved = apply_kind_runs(gc, _strip(gc["kind_runs"]))
    assert multi_select_questions(saved) == set(range(26, 51))
    assert essay_scale_for(saved, 72) == 1
    assert not saved.get("question_kinds_custom")

    broken = dict(gc, kind_runs=_strip(gc["kind_runs"]), question_kinds_custom=True)
    exam = SimpleNamespace(grading_config=broken, question_count=75, grading_policy={})
    fresh = refreshed_grading_config(exam)
    assert fresh is not None and multi_select_questions(fresh) == set(range(26, 51))
    assert not fresh.get("question_kinds_custom")


def test_sync_keeps_old_numbering_for_used_exam():
    import asyncio

    from app.models.entities import AnswerSheetTemplate
    from app.services.exam_rule_sync import _kinds_locked

    class _Db:
        def __init__(self, used):
            self.used = used

        async def scalar(self, stmt):
            return 1 if stmt.column_descriptions[0]["entity"] in self.used else None

    gc = _gc()
    moved = [dict(r) for r in gc["kind_runs"]]
    moved[0] = dict(moved[0], to_q=13)
    moved[1] = dict(moved[1], from_q=14, to_q=14)
    moved[2] = dict(moved[2], from_q=15)
    exam = SimpleNamespace(id=1, grading_config=dict(gc, kind_runs=moved))
    assert asyncio.run(_kinds_locked(_Db({AnswerSheetTemplate}), exam, gc))
    assert not asyncio.run(_kinds_locked(_Db(set()), exam, gc))
    exam.grading_config = dict(gc, kind_runs=_strip(gc["kind_runs"]))
    assert not asyncio.run(_kinds_locked(_Db({AnswerKey}), exam, gc))


def test_manual_correction_replaces_omr_marks():
    from app.services.scan_scoring import merge_corrected_mcqs

    base = {"Q30": "MULTI", "Q30_marks": "ABC", "Q31": "A"}
    out = merge_corrected_mcqs(base, {"Q30": "AC"})
    assert out["Q30"] == "AC" and "Q30_marks" not in out
    assert "Q30_marks" not in merge_corrected_mcqs(base, {"Q30": ""})


def test_online_payload_marks_multi_questions():
    from app.models.entities import Question, QuestionType
    from app.services.online_exam import public_question_payload

    q = Question(id=7, exam_id=1, order_index=30, qtype=QuestionType.MCQ, stem="?", options=None, points=1.0)
    assert public_question_payload(q, multi_q=multi_select_questions(_gc()))["multi"] is True
    q.order_index = 10
    assert public_question_payload(q, multi_q=multi_select_questions(_gc()))["multi"] is False


def test_old_exam_gets_five_options():
    gc = _gc()
    assert refreshed_options(SimpleNamespace(grading_config=gc, question_count=75, options_per_question=4)) == 5
    assert refreshed_options(SimpleNamespace(grading_config=gc, question_count=75, options_per_question=5)) is None
    assert refreshed_options(SimpleNamespace(grading_config=gc, question_count=80, options_per_question=4)) is None
    kw = dict(question_number=10, points=1.0, question=None, open_kind=None)
    assert validate_answer_key_item(correct_answer="E", options_per_question=5, **kw) == "E"
