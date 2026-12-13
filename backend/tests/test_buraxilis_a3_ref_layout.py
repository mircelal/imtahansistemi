"""Buraxılış A3 istinad layout + essay zona aşkarlaması."""

from app.services.buraxilis_a3_ref_layout import (
    PROFILE_ID,
    buraxilis_a3_ref_open_blocks,
    buraxilis_a3_ref_template_config,
)
from app.services.scan_scoring import essay_question_numbers_for_scan
from app.services.sheet_format_profiles import essay_open_question_numbers


def test_buraxilis_open_blocks_cover_essay_numbers():
    blocks = buraxilis_a3_ref_open_blocks()
    nums = {int(b["question_number"]) for b in blocks}
    assert nums == {26, 45, 46, 55, 56, 78, 79, 80, 81}
    assert all(b["kind"] == "essay" for b in blocks)
    assert {b["page"] for b in blocks} == {1, 2}


def test_template_profile_and_essay_detection():
    cfg = buraxilis_a3_ref_template_config()
    assert cfg["sheet_format_profile"] == PROFILE_ID
    assert cfg["paper_size"] == "A3L"
    assert cfg["sheet_format"] == "a4_duplex"
    assert essay_open_question_numbers(cfg) == {26, 45, 46, 55, 56, 78, 79, 80, 81}
    # AKO: sual yoxdur — yalnız open_blocks
    assert essay_question_numbers_for_scan([], cfg) == {26, 45, 46, 55, 56, 78, 79, 80, 81}
