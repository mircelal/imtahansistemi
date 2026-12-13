"""A4 iki üzlü (ön + arxa) cavab kartı."""

from __future__ import annotations

import fitz

from app.services.dim_sheet_layout import answer_sheet_two_page_required, is_a4_duplex
from app.services.pdf_generator import generate_answer_sheet_pdf
from app.services.sheet_layout_spec import print_checklist


def test_is_a4_duplex():
    assert is_a4_duplex({"sheet_format": "a4_duplex"})
    assert is_a4_duplex({"sheet_format": "a4_two_sided"})
    assert not is_a4_duplex({"sheet_format": "standard"})
    assert not is_a4_duplex({"sheet_format": "a3_duplex_fold"})


def test_a4_duplex_forces_two_page_even_when_content_fits():
    cfg = {
        "sheet_format": "a4_duplex",
        "paper_size": "A4",
        "question_count": 10,
        "options_per_question": 5,
        "columns_count": 4,
        "single_page_layout": True,
        "title": "TEST",
    }
    assert answer_sheet_two_page_required(cfg, 210.0, 297.0) is True


def test_a4_duplex_pdf_has_two_pages():
    cfg = {
        "sheet_format": "a4_duplex",
        "paper_size": "A4",
        "question_count": 20,
        "options_per_question": 5,
        "columns_count": 4,
        "single_page_layout": False,
        "title": "CAVAB KARTI",
        "mcq_options_layout": "vertical",
        "mcq_auto_fit": True,
    }
    pdf_bytes, _uuid = generate_answer_sheet_pdf(cfg, exam_id=1)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        assert doc.page_count == 2
    finally:
        doc.close()


def test_print_checklist_duplex_hint():
    lines = print_checklist("A4", sheet_format="a4_duplex")
    assert any("Duplex" in x or "iki tərəfli" in x for x in lines)


def test_omr_duplex_auto_stitches_identity_when_flag_omitted():
    """İki səhifə + identity: omr_two_page_stitched yoxdursa OMR-də identity fieldBlocks olsun."""
    from app.services.pdf_generator import get_omr_template

    cfg = {
        "sheet_format": "a4_duplex",
        "paper_size": "A4",
        "question_count": 20,
        "options_per_question": 5,
        "columns_count": 4,
        "single_page_layout": False,
        "title": "CAVAB KARTI",
        "layout_mode": "freeform",
        "identity_section": True,
        "identity_fields": [
            {
                "kind": "digit_groups",
                "compact": True,
                "x_mm": 19.0,
                "y_mm": 40.0,
                "groups": [{"id": "student_code", "label": "Şagird kodu", "count": 6}],
            }
        ],
        "mcq_grid": {"top_mm": 100.0},
        # omr_two_page_stitched qəsdən göndərilmir
    }
    tpl = get_omr_template(cfg)
    assert tpl.get("two_page_pdf") is True
    assert tpl.get("omr_two_page_stitched") is True
    assert tpl.get("a4_duplex") is True
    fb = tpl.get("fieldBlocks") or {}
    # Identity digit_groups → student_code (və ya oxşar) + MCQ blokları
    assert any("student" in k.lower() or k.startswith("INT") or "code" in k.lower() for k in fb) or any(
        "student_code" in str(v).lower() for v in fb.values()
    )
    assert any(k.startswith("MCQ_") for k in fb)


def test_omr_duplex_explicit_false_skips_identity_blocks():
    from app.services.pdf_generator import get_omr_template

    cfg = {
        "sheet_format": "a4_duplex",
        "paper_size": "A4",
        "question_count": 20,
        "options_per_question": 5,
        "columns_count": 4,
        "identity_section": True,
        "identity_fields": [
            {
                "kind": "digit_groups",
                "x_mm": 19.0,
                "y_mm": 40.0,
                "groups": [{"id": "student_code", "label": "Kod", "count": 6}],
            }
        ],
        "omr_two_page_stitched": False,
    }
    tpl = get_omr_template(cfg)
    assert tpl.get("two_page_pdf") is True
    assert tpl.get("omr_two_page_stitched") is False
    fb = tpl.get("fieldBlocks") or {}
    assert any(k.startswith("MCQ_") for k in fb)
