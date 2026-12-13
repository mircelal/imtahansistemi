from app.services.answer_sheet_ai_design import _reflow_measured, normalize_sheet_design, review_sheet_layout


def test_normalize_a3_fold_names_and_subjects():
    out = normalize_sheet_design(
        {
            "summary": "11-ci sinif kartı",
            "template_config": {
                "paper_size": "A4",
                "sheet_format": "a3_duplex_fold",
                "question_count": 80,
                "options_per_question": 5,
                "columns_count": 4,
                "title": "11-ci sinif buraxılış",
                "mcq_sections": [
                    {"title": "Azərbaycan dili", "from_q": 1, "to_q": 30},
                    {"title": "Riyaziyyat", "from_q": 31, "to_q": 80},
                ],
                "identity_fields": [
                    {"kind": "vertical_letters", "id": "ad", "label": "ADINIZ", "columns": 7, "x_mm": 12, "y_mm": 24},
                    {"kind": "vertical_letters", "id": "sn", "label": "SOYADINIZ", "columns": 8, "x_mm": 48, "y_mm": 24},
                    {"kind": "digits", "id": "code", "label": "Şagird kodu", "count": 6, "x_mm": 12, "y_mm": 140},
                    {"kind": "mcq", "id": "var", "label": "Variant", "options": ["A", "B", "C", "D"], "x_mm": 70, "y_mm": 140},
                ],
                "open_blocks": [
                    {"kind": "essay", "question_number": 81, "max_lines": 12, "panel": 4},
                ],
            },
        }
    )
    cfg = out["template_config"]
    assert cfg["paper_size"] == "A3L"
    assert cfg["sheet_format"] == "a3_duplex_fold"
    assert cfg["question_count"] == 80
    assert cfg["fold_panels"]["1"]["question_from"] == 1
    assert cfg["fold_panels"]["4"]["question_to"] == 80
    assert cfg["fold_panels"]["1"]["identity_section"] is True
    assert [f["id"] for f in cfg["identity_fields"]] == ["ad", "sn", "code", "var"]
    assert cfg["identity_fields"][0]["x_mm"] == 12
    assert cfg["mcq_sections"][1]["title"] == "Riyaziyyat"
    assert cfg["open_blocks"][0]["kind"] == "essay"
    assert cfg["open_blocks"][0]["panel"] == 4
    assert cfg["mcq_grid"]["top_mm"] > 24
    assert out["summary"] == "11-ci sinif kartı"


def test_normalize_packs_overlapping_fields_and_clamps_options():
    out = normalize_sheet_design(
        {
            "template_config": {
                "paper_size": "LETTER",
                "sheet_format": "nope",
                "question_count": 900,
                "options_per_question": 9,
                "identity_fields": [
                    {"kind": "digits", "label": "Kod", "count": 20, "x_mm": 0, "y_mm": 0},
                    {"kind": "digits", "label": "Sinif", "count": 2, "x_mm": 0, "y_mm": 0},
                    {"kind": "unknown", "label": "Yox"},
                ],
            }
        }
    )
    cfg = out["template_config"]
    assert cfg["paper_size"] == "A4"
    assert cfg["sheet_format"] == "standard"
    assert cfg["question_count"] == 300
    assert cfg["options_per_question"] == 5
    assert cfg["mcq_sections"] == []
    assert cfg["open_blocks"] == []
    assert cfg["fold_panels"] is None
    assert len(cfg["identity_fields"]) == 2
    assert cfg["identity_fields"][0]["count"] == 12
    assert cfg["identity_fields"][0]["x_mm"] != cfg["identity_fields"][1]["x_mm"] or (
        cfg["identity_fields"][0]["y_mm"] != cfg["identity_fields"][1]["y_mm"]
    )
    assert any("Kağız" in w or "Format" in w or "səliqə" in w for w in out["warnings"])


def test_review_measures_overlap_and_reflow_separates():
    out = normalize_sheet_design(
        {
            "template_config": {
                "paper_size": "A4",
                "question_count": 10,
                "columns_count": 4,
                "identity_fields": [
                    {"kind": "vertical_letters", "id": "ad", "label": "ADINIZ", "columns": 8, "x_mm": 14, "y_mm": 24},
                    {"kind": "vertical_letters", "id": "sn", "label": "SOYADINIZ", "columns": 8, "x_mm": 22, "y_mm": 24},
                ],
            }
        }
    )
    review = review_sheet_layout(out["template_config"])
    assert any("üst-üstə" in item for item in review["issues"])
    assert review["boxes"][0]["w_mm"] > 20
    fixed = _reflow_measured(out["template_config"], review)
    again = review_sheet_layout(fixed)
    assert not any("üst-üstə" in item for item in again["issues"])
    assert fixed["identity_fields"][0]["x_mm"] != fixed["identity_fields"][1]["x_mm"]
