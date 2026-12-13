"""Esse/grid_in sual nömrələri MCQ bölmələrinə düşməməlidir."""

from app.services.mcq_sections import (
    enrich_mcq_sections_from_grading,
    exclude_open_questions_from_mcq_sections,
    resolve_mcq_sections,
)


def test_exclude_essay_from_mcq_sections():
    cfg = {
        "question_count": 11,
        "columns_count": 2,
        "open_blocks": [
            {"kind": "essay", "question_number": 11, "x_mm": 19, "y_mm": 200, "box_w_mm": 60, "box_h_mm": 40}
        ],
        "mcq_sections": [
            {"title": "Bio", "from_q": 1, "to_q": 10},
            {"title": "Bio", "from_q": 11, "to_q": 11},
        ],
    }
    out = exclude_open_questions_from_mcq_sections(cfg)
    secs = resolve_mcq_sections(out)
    assert secs == [{"title": "Bio", "from_q": 1, "to_q": 10, "columns_count": 2}]
    assert out["question_count"] == 10


def test_enrich_grading_skips_open_qs():
    cfg = {
        "question_count": 11,
        "columns_count": 2,
        "open_blocks": [{"kind": "essay", "question_number": 11, "x_mm": 1, "y_mm": 1, "box_w_mm": 40, "box_h_mm": 30}],
    }
    grading = {
        "subjects": [{"code": "BIO", "name": "Biologiya"}],
        "question_blocks": [
            {"subject_code": "BIO", "from_q": 1, "to_q": 10},
            {"subject_code": "BIO", "from_q": 11, "to_q": 11},
        ],
    }
    out = enrich_mcq_sections_from_grading(cfg, grading)
    secs = resolve_mcq_sections(out)
    assert len(secs) == 1
    assert secs[0]["from_q"] == 1 and secs[0]["to_q"] == 10
