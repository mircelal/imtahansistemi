import pytest

from app.services.answer_sheet_stock import open_meta_differs, prepare_stock_template_config
from app.services.exam_score_rules import get_rule
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.subject_order import align_open_blocks_to_kinds
from app.services.universal_stock_catalog import TWO_FACE_CARDS, two_face_card_config


def _positions(cfg):
    return {
        int(b["question_number"]): (b.get("page"), b.get("x_mm"), b.get("y_mm"), b.get("box_h_mm"))
        for b in cfg["open_blocks"]
    }


@pytest.mark.parametrize("slug", ["buraxilis_9", "buraxilis_11_format", "blok"])
def test_default_essay_lines_keep_stock_layout(slug):
    rule = get_rule(slug)
    gc = exam_updates_from_rule(rule)["grading_config"]
    runs = [dict(r, lines=9) if r["qtype"] == "essay" else dict(r) for r in gc["kind_runs"]]
    params = next(p for name, _, p in TWO_FACE_CARDS if name == rule.answer_card)
    cfg = prepare_stock_template_config(two_face_card_config(**params), rule.question_count)

    assert not open_meta_differs(cfg, runs)
    aligned = align_open_blocks_to_kinds(cfg, dict(gc, kind_runs=runs))
    assert _positions(aligned) == _positions(cfg)


def test_explicit_essay_lines_still_resize():
    rule = get_rule("buraxilis_9")
    gc = exam_updates_from_rule(rule)["grading_config"]
    runs = [dict(r, lines=6) if r["qtype"] == "essay" else dict(r) for r in gc["kind_runs"]]
    params = next(p for name, _, p in TWO_FACE_CARDS if name == rule.answer_card)
    cfg = prepare_stock_template_config(two_face_card_config(**params), rule.question_count)

    assert open_meta_differs(cfg, runs)
    aligned = align_open_blocks_to_kinds(cfg, dict(gc, kind_runs=runs))
    essays = [b for b in aligned["open_blocks"] if b["kind"] == "essay"]
    assert essays and all(b["max_lines"] == 6 for b in essays)
