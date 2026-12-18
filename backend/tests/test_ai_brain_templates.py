"""AI Beyni şablon/generasiya invariantları (DİM/ARTİ naxışı)."""

from __future__ import annotations

from app.schemas.ai_brain import BrainGenerateRequest, BrainGenerateSubjectSpec
from app.services.exam_score_rules import get_rule

# frontend/src/pages/Exams/aiBrainTemplates.ts ilə eyni cəmlər
BURAXILIS_9 = {
    "Tədris dili (Azərbaycan)": [("mcq", 27), ("grid_in", 2), ("essay", 1)],
    "Riyaziyyat": [("mcq", 22), ("essay", 3)],
    "Xarici dil": [("mcq", 15), ("grid_in", 6), ("essay", 5)],
}
BURAXILIS_10_11 = {
    "Tədris dili (Azərbaycan)": [("mcq", 29), ("essay", 1)],
    "Riyaziyyat": [("mcq", 16), ("essay", 9)],
    "Xarici dil": [("mcq", 13), ("grid_in", 5), ("essay", 8)],
}
BLOK_FENN = [("mcq", 23), ("grid_in", 4), ("essay", 3)]
ARTI_IV = {
    "Tədris dili": [("mcq", 28), ("essay", 2)],
    "Riyaziyyat": [("mcq", 25), ("grid_in", 3), ("essay", 2)],
}
ARTI_VI = {
    "Tədris dili": [("mcq", 23), ("essay", 2)],
    "Təbiət": [("mcq", 25)],
    "Riyaziyyat": [("mcq", 20), ("grid_in", 3), ("essay", 2)],
}


def _sum_blocks(subjects: dict[str, list[tuple[str, int]]]) -> int:
    return sum(c for blocks in subjects.values() for _, c in blocks)


def test_buraxilis_9_blocks_match_score_rule():
    rule = get_rule("buraxilis_9")
    assert rule is not None
    assert _sum_blocks(BURAXILIS_9) == rule.question_count == 81
    by_title = {s["title"]: s["to_q"] - s["from_q"] + 1 for s in rule.subjects_in}
    for title, blocks in BURAXILIS_9.items():
        assert sum(c for _, c in blocks) == by_title[title]


def test_buraxilis_10_11_blocks_sum_81():
    rule = get_rule("buraxilis_10")
    assert rule is not None
    assert _sum_blocks(BURAXILIS_10_11) == 81
    assert rule.question_count == 81


def test_blok_three_subjects_90():
    rule = get_rule("blok")
    assert rule is not None
    assert sum(c for _, c in BLOK_FENN) == 30
    assert 3 * 30 == rule.question_count == 90


def test_arti_iv_vi_totals():
    assert _sum_blocks(ARTI_IV) == 60
    assert _sum_blocks(ARTI_VI) == 75
    iv = get_rule("monitorinq_iv")
    vi = get_rule("monitorinq_vi")
    assert iv is not None and iv.question_count == 60
    assert vi is not None and vi.question_count == 75


def test_generate_request_accepts_per_subject_qtype():
    body = BrainGenerateRequest(
        exam_kind="buraxilis_9",
        grades=[9],
        subjects=[
            BrainGenerateSubjectSpec(subject_name="Riyaziyyat", count=22, qtype="mcq"),
            BrainGenerateSubjectSpec(subject_name="Riyaziyyat", count=3, qtype="essay"),
        ],
    )
    assert body.subjects[0].qtype == "mcq"
    assert body.subjects[1].qtype == "essay"
    assert body.subjects[1].count == 3
    # default request qtype qalır
    assert body.qtype == "mcq"


def test_generate_subject_qtype_optional():
    body = BrainGenerateRequest(
        exam_kind="serbest_1",
        subjects=[BrainGenerateSubjectSpec(subject_name="Ümumi", count=5)],
    )
    assert body.subjects[0].qtype is None
