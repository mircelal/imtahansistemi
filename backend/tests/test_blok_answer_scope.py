"""BLOK cavab açarı qrup üzrə seçilir."""

from types import SimpleNamespace

from app.services.blok_answer_scope import (
    filter_keys_for_blok,
    normalize_block_scope,
    scope_from_pick,
)
from app.services.answer_key_excel import build_single_template, parse_single_workbook


def _key(qn: int, answer: str, scope: str) -> SimpleNamespace:
    return SimpleNamespace(question_number=qn, correct_answer=answer, block_scope=scope, points=1.0)


def test_scope_aliases():
    assert normalize_block_scope("rk") == "I-RK"
    assert normalize_block_scope("Rİ") == "I-RI"
    assert normalize_block_scope("2") == "II"
    assert normalize_block_scope("DT+TC") == "III-DT+TC"
    assert scope_from_pick("1", "İ") == "I-RI"
    assert scope_from_pick("3", "C") == "III-TC"
    assert scope_from_pick("4", "") == "IV"


def test_filter_uses_student_group():
    exam = SimpleNamespace(exam_category="blok", grade_level=8, grading_config={})
    keys = [_key(1, "A", "I-RK"), _key(1, "C", "II")]
    picked = filter_keys_for_blok(keys, exam, detected={"id_grp": "2"})
    assert [k.correct_answer for k in picked] == ["C"]


def test_blok_excel_keeps_scope():
    from io import BytesIO

    from openpyxl import load_workbook

    raw = build_single_template(question_count=2, variants=["A"], block_scopes=["I-RK", "II"])
    wb = load_workbook(BytesIO(raw))
    ws = wb["Açar"]
    assert ws.cell(1, 3).value == "Blok"
    for row in range(2, 6):
        ws.cell(row, 4).value = "B"
    buf = BytesIO()
    wb.save(buf)
    rows = parse_single_workbook(buf.getvalue())
    assert {r["block_scope"] for r in rows} == {"I-RK", "II"}
    assert len(rows) == 4
