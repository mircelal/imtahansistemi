"""Cavab açarı Excel şablon round-trip (DB-siz)."""

from app.services.answer_key_excel import (
    build_bulk_template,
    build_single_template,
    parse_bulk_workbook,
    parse_single_workbook,
)


def test_single_template_roundtrip():
    from io import BytesIO

    import pytest
    from fastapi import HTTPException
    from openpyxl import load_workbook

    raw = build_single_template(question_count=5, variant="A")
    # Boş Cavab — aydın xəta (boş şablonu birbaşa yükləməyin)
    with pytest.raises(HTTPException) as blank_exc:
        parse_single_workbook(raw)
    assert "Cavab sütunu boşdur" in str(blank_exc.value.detail)

    wb = load_workbook(BytesIO(raw))
    assert wb.sheetnames[0] == "Açar"
    ws = wb["Açar"]
    for row in range(2, 7):
        ws.cell(row, 3).value = "A"
    buf = BytesIO()
    wb.save(buf)
    rows = parse_single_workbook(buf.getvalue())
    assert len(rows) == 5
    assert rows[0]["question_number"] == 1
    assert rows[0]["variant"] == "A"
    assert rows[0]["correct_answer"] == "A"
    assert rows[-1]["question_number"] == 5


def test_multi_variant_template_points():
    raw = build_single_template(
        question_count=3,
        variants=["A", "B"],
        points_by_q={1: 1.0, 2: 1.0, 3: 2.0},
    )
    from io import BytesIO

    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(raw))
    ws = wb["Açar"]
    # 2 variants × 3 questions = 6 data rows (+ header)
    assert ws.max_row == 7
    assert float(ws.cell(4, 4).value) == 2.0  # A / q3
    assert float(ws.cell(7, 4).value) == 2.0  # B / q3


def test_bulk_template_has_sheet_and_table():
    raw = build_bulk_template([(5, "az", 3), (5, "rus", 2)])
    grouped = parse_bulk_workbook(raw)
    assert (5, "az") in grouped
    assert (5, "rus") in grouped
    assert len(grouped[(5, "az")]) == 3
    assert len(grouped[(5, "rus")]) == 2
