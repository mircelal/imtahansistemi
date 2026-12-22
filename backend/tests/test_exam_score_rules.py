"""Kart quruluşlu bal qaydaları: əhatə, sinif seçimi, tam bal."""

from __future__ import annotations

from types import SimpleNamespace

from app.models.entities import AnswerKey
from app.services.exam_score_rules import all_rules, get_rule, resolve_score_rule
from app.services.exam_scoring_profiles import apply_scoring_profile_to_grading_config, builtin_profile_by_slug
from app.services.grading_config import validate_grading_config
from app.services.scan_scoring import score_exam


def _perfect_score(slug: str) -> tuple[float, float]:
    rule = get_rule(slug)
    assert rule is not None
    fc = rule.formula_config()
    gc = apply_scoring_profile_to_grading_config(fc, {}, replace_blocks=True)
    validate_grading_config(gc, rule.question_count)
    exam = SimpleNamespace(
        id=1,
        negative_marking=False,
        negative_ratio=0.0,
        grading_config=gc,
        grading_policy={},
    )
    keys: list[AnswerKey] = []
    detected: dict[str, str] = {}
    essay_grades: dict[int, float] = {}
    for sec in gc["booklet_sections"]:
        kind = sec["qtype"]
        for n in range(int(sec["from_q"]), int(sec["to_q"]) + 1):
            if kind == "essay":
                keys.append(AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer="", points=1.0))
                essay_grades[n] = 1.0
            elif kind == "grid_in":
                keys.append(AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer="42", points=1.0))
                detected[f"Q{n}"] = "42"
            else:
                keys.append(AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer="A", points=1.0))
                detected[f"Q{n}"] = "A"
    return score_exam(
        detected,
        keys,
        exam,
        essay_grades=essay_grades,
        essay_max_points={n: 1.0 for n in essay_grades},
    )[:2]


def test_rules_cover_every_question_and_match_cards():
    slugs = {r.slug for r in all_rules()}
    assert slugs == {
        "buraxilis_9",
        "buraxilis_10",
        "buraxilis_11_format",
        "monitorinq_iv",
        "monitorinq_vi",
        "monitorinq_4",
        "monitorinq_6",
        "blok",
        "serbest_1",
        "serbest_2",
        "serbest_3",
        "serbest_4",
    }
    nine = get_rule("buraxilis_9")
    assert nine is not None
    kinds = {n: sec["qtype"] for sec in nine.sections for n in range(sec["from_q"], sec["to_q"] + 1)}
    assert kinds[1] == "mcq"
    assert kinds[4] == "choice_group"
    assert kinds[12] == "grid_in"
    assert kinds[26] == "essay"
    assert kinds[78] == "essay"
    assert nine.kind_counts("az_dil") == (26, 0, 4)

    card_11 = get_rule("buraxilis_11_format")
    assert card_11 is not None
    k11 = {n: sec["qtype"] for sec in card_11.sections for n in range(sec["from_q"], sec["to_q"] + 1)}
    assert k11[4] == "choice_group"
    assert k11[21] == "choice_group"
    assert k11[25] == "choice_group"
    assert k11[26] == "essay"
    assert k11[70] == "grid_in"
    assert k11[75] == "essay"
    assert k11[1] == "mcq"
    # DİM qəbul I: tədris dili 20 qapalı + 10 yazılı, riyaziyyat 13 + 5 kod + 7 yazılı
    assert card_11.kind_counts("az_dil") == (20, 0, 10)
    assert card_11.kind_counts("riyaz") == (13, 5, 7)
    assert card_11.kind_counts("xarici") == (25, 0, 1)
    # 10 və 11 eyni kart nömrələrini bölüşür
    ten = get_rule("buraxilis_10")
    assert ten is not None
    assert [(s["from_q"], s["to_q"], s["qtype"]) for s in ten.sections] == [
        (s["from_q"], s["to_q"], s["qtype"]) for s in card_11.sections
    ]
    ten_prio = {s["code"]: s["priority"] for s in ten.formula_config()["subjects"]}
    assert ten_prio["az_dil"] == 1
    assert card_11.formula_config()["subjects"][0]["priority"] == 1
    assert card_11.formula_config()["subjects"][0]["code"] == "xarici"


def test_grade_resolution_and_lower_grades_stay_manual():
    assert resolve_score_rule(exam_category="buraxilis", grade_level=9).slug == "buraxilis_9"
    assert resolve_score_rule(exam_category="buraxilis", grade_level=10).slug == "buraxilis_10"
    assert resolve_score_rule(exam_category="buraxilis", grade_level=11).slug == "buraxilis_11_format"
    assert resolve_score_rule(exam_category="blok").slug == "blok"
    assert resolve_score_rule(scoring_mode="monitorinq_4", grade_level=4).slug == "monitorinq_4"
    assert resolve_score_rule(scoring_mode="monitorinq_6").slug == "monitorinq_6"
    assert resolve_score_rule(scoring_mode="buraxilis", grade_level=5) is None
    assert resolve_score_rule(exam_category="sinif", grade_level=6) is None
    assert resolve_score_rule(exam_category="buraxilis", grade_level=8) is None
    # 85 tapşırıqlıq qəbul I cədvəli kart qaydası deyil
    assert get_rule("buraxilis_11") is None
    legacy = builtin_profile_by_slug("buraxilis_11")
    assert legacy is not None
    assert legacy["formula_config"]["question_count"] == 85


def test_perfect_paper_hits_published_max():
    expected = {
        "buraxilis_9": 300.0,
        "buraxilis_10": 300.0,
        "buraxilis_11_format": 300.0,
        "monitorinq_iv": 60.0,
        "monitorinq_vi": 75.0,
        "monitorinq_4": 60.0,
        "monitorinq_6": 60.0,
        "blok": 300.0,
        "serbest_1": 100.0,
        "serbest_4": 100.0,
    }
    for slug, mx in expected.items():
        score, cap = _perfect_score(slug)
        assert abs(cap - mx) < 1.0, slug
        assert abs(score - mx) < 1.0, slug


def test_serbest_formats_use_100_card_and_are_not_synced():
    from app.services.exam_rule_sync import refreshed_grading_config
    from app.services.exam_scoring_profiles import exam_updates_from_rule
    from app.services.universal_stock_catalog import UNIVERSAL_CARDS

    for n in range(1, 5):
        rule = get_rule(f"serbest_{n}")
        assert rule is not None and rule.question_count == 100 and not rule.scoring_locked
        assert {s["qtype"] for s in rule.sections} == {"mcq"}
        assert rule.answer_card in {name for cap, name, _ in UNIVERSAL_CARDS if cap == 100}
    gc = exam_updates_from_rule(get_rule("serbest_2"))["grading_config"]
    custom = dict(gc, subjects=[{"code": "riyaz", "title": "Riyaziyyat", "from_q": 1, "to_q": 100}])
    exam = SimpleNamespace(grading_config=custom, question_count=100, grading_policy={})
    assert refreshed_grading_config(exam) is None


def test_block_layout_matches_card_not_qebul_22_5_3():
    rule = get_rule("blok")
    assert rule is not None
    kinds = {n: sec["qtype"] for sec in rule.sections for n in range(sec["from_q"], sec["to_q"] + 1)}
    assert kinds[22] == "mcq"
    assert kinds[23] == "grid_in"
    assert kinds[27] == "choice_group"
    assert kinds[28] == "essay"
    assert kinds[57] == "choice_group"
    assert kinds[87] == "choice_group"
    closed, coded, written = rule.kind_counts("fenn_1")
    assert (closed, coded, written) == (23, 4, 3)
    match_sec = next(s for s in rule.sections if s["from_q"] == 27)
    assert match_sec["parts"] == 3 and match_sec["choices"] == 5
