"""DİM exam preset — differential points and essay scales."""

from app.services.dim_exam_preset import (
    apply_dim_answer_key_points,
    apply_dim_exam_fields,
    default_answer_key_points_map,
    dim_essay_points_for_question,
    dim_mcq_points_for_question,
)


def test_dim_mcq_points():
    assert dim_mcq_points_for_question(1) == 1.0
    assert dim_mcq_points_for_question(20) == 1.0
    assert dim_mcq_points_for_question(21) == 2.0
    assert dim_mcq_points_for_question(30) == 2.0
    assert dim_mcq_points_for_question(31) is None


def test_dim_essay_points():
    assert dim_essay_points_for_question(31) == 5.0
    assert dim_essay_points_for_question(38) == 5.0
    assert dim_essay_points_for_question(39) == 10.0
    assert dim_essay_points_for_question(40) == 10.0
    assert dim_essay_points_for_question(30) is None


def test_apply_dim_answer_key_points_dicts():
    keys = [{"question_number": n, "points": 1.0} for n in range(1, 31)]
    n = apply_dim_answer_key_points(keys)
    assert n > 0
    assert keys[0]["points"] == 1.0
    assert keys[20]["points"] == 2.0


def test_apply_dim_essay_on_keys():
    keys = [{"question_number": 35, "points": 1.0}, {"question_number": 40, "points": 1.0}]
    apply_dim_answer_key_points(keys, essay_question_numbers={35, 40})
    assert keys[0]["points"] == 5.0
    assert keys[1]["points"] == 10.0


def test_apply_dim_exam_fields():
    dim = apply_dim_exam_fields(force_question_count=True)
    assert dim["options_per_question"] == 4
    assert dim["negative_marking"] is False
    assert dim["question_count"] == 30
    assert dim["grading_policy"]["dim_preset"] is True


def test_default_answer_key_map():
    m = default_answer_key_points_map(40, essay_question_numbers={31, 39})
    assert m[1] == 1.0
    assert m[25] == 2.0
    assert m[31] == 5.0
    assert m[39] == 10.0


def test_points_map_from_grading_policy():
    from app.services.dim_exam_preset import (
        apply_policy_answer_key_points,
        build_dim_grading_policy,
        points_map_from_grading_policy,
    )

    assert points_map_from_grading_policy({}, 30) is None
    gp = build_dim_grading_policy()
    m = points_map_from_grading_policy(gp, 30)
    assert m is not None
    assert m[1] == 1.0
    assert m[21] == 2.0
    keys = [{"question_number": n, "points": 1.0} for n in range(1, 31)]
    assert apply_policy_answer_key_points(keys, m) > 0
    assert keys[20]["points"] == 2.0


def test_excel_template_uses_points_map():
    import pytest
    from fastapi import HTTPException

    from app.services.answer_key_excel import build_single_template, parse_single_workbook
    from app.services.dim_exam_preset import default_answer_key_points_map

    pts = default_answer_key_points_map(30)
    raw = build_single_template(question_count=30, variants=["A"], points_by_q=pts)
    # Boş şablon birbaşa yüklənə bilməz (cavab sütunu doldurulmalıdır)
    with pytest.raises(HTTPException):
        parse_single_workbook(raw)
    # Fill answers in memory via openpyxl-less check: points embedded
    from openpyxl import load_workbook
    from io import BytesIO

    wb = load_workbook(BytesIO(raw), data_only=True)
    ws = wb["Açar"]
    # row 2 = q1, col D = Xal
    assert float(ws.cell(2, 4).value) == 1.0
    assert float(ws.cell(22, 4).value) == 2.0  # q21
