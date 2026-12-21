import copy
from types import SimpleNamespace

from app.services.exam_rule_sync import refreshed_grading_config
from app.services.exam_score_rules import get_rule
from app.services.exam_scoring_profiles import exam_updates_from_rule


def _exam(gc, qc=81):
    return SimpleNamespace(grading_config=gc, grading_policy={}, question_count=qc)


def _old_grade_9():
    gc = exam_updates_from_rule(get_rule("buraxilis_9"))["grading_config"]
    old = copy.deepcopy(gc)
    old["question_blocks"] = [
        {"subject_code": "az_dil", "from_q": 1, "to_q": 30},
        {"subject_code": "riyaz", "from_q": 31, "to_q": 55},
        {"subject_code": "xarici", "from_q": 56, "to_q": 81},
    ]
    for run in old["kind_runs"]:
        run.pop("partial", None)
        run.pop("scale", None)
    old["teacher_note"] = "saxlanmalıdır"
    for s in old["subjects"]:
        if s["code"] == "az_dil":
            s["title"] = "Tədris dili (Rus)"
    return gc, old


def test_old_exam_gets_current_rule_and_keeps_other_keys():
    gc, old = _old_grade_9()
    fresh = refreshed_grading_config(_exam(old))
    assert fresh is not None
    assert fresh["question_blocks"] == gc["question_blocks"]
    assert fresh["kind_runs"] == gc["kind_runs"]
    assert fresh["teacher_note"] == "saxlanmalıdır"
    assert {s["code"]: s["title"] for s in fresh["subjects"]}["az_dil"] == "Tədris dili (Rus)"
    assert refreshed_grading_config(_exam(fresh)) is None


def test_up_to_date_custom_or_resized_exam_is_untouched():
    gc, old = _old_grade_9()
    assert refreshed_grading_config(_exam(gc)) is None
    assert refreshed_grading_config(_exam({**old, "subject_order_custom": True})) is None
    all_mcq = [{"from_q": 1, "to_q": 81, "qtype": "mcq"}]
    assert refreshed_grading_config(_exam({**old, "question_kinds_custom": True, "kind_runs": all_mcq})) is None
    assert refreshed_grading_config(_exam(old, qc=85)) is None
    assert refreshed_grading_config(_exam({"subjects": []})) is None
