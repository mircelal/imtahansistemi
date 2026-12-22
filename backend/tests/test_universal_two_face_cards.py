from app.services.mcq_sections import mcq_sections_use_stacked
from app.services.universal_stock_catalog import (
    TWO_FACE_CARDS,
    UNIVERSAL_CARDS,
    two_face_card_config,
    universal_card_config,
)


def test_single_partial_section_uses_stacked_layout():
    cfg = {"question_count": 35, "mcq_sections": [{"title": "", "from_q": 1, "to_q": 30}], "mcq_section_titles": False}
    assert mcq_sections_use_stacked(cfg)
    full = {"question_count": 30, "mcq_sections": [{"title": "", "from_q": 1, "to_q": 30}], "mcq_section_titles": False}
    assert not mcq_sections_use_stacked(full)


def test_two_face_catalog_builds_and_numbers_do_not_overlap():
    for name, _desc, params in TWO_FACE_CARDS:
        cfg = two_face_card_config(**params)
        mcq = {q for s in cfg["mcq_sections"] for q in range(s["from_q"], s["to_q"] + 1)}
        opens = [b["question_number"] for b in cfg["open_blocks"]]
        assert not (mcq & set(opens)), name
        assert len(opens) == len(set(opens)), name
        assert mcq | set(opens) == set(range(1, cfg["question_count"] + 1)), name


def test_grade_10_11_card_has_uygunluq_and_decimal_grid():
    name, _desc, params = next(c for c in TWO_FACE_CARDS if "10–11" in c[0])
    cfg = two_face_card_config(**params)
    by_q = {b["question_number"]: b for b in cfg["open_blocks"]}
    for q in (4, 21, 25):
        assert by_q[q]["kind"] == "choice_group"
        assert by_q[q]["answer_length"] == 4
        assert by_q[q]["choices"] == 2
    for q in range(70, 75):
        assert by_q[q]["kind"] == "grid_in"
        assert by_q[q]["alphabet"] == "digits_dot"
    mcq = {q for s in cfg["mcq_sections"] for q in range(s["from_q"], s["to_q"] + 1)}
    assert 4 not in mcq and 21 not in mcq and 25 not in mcq


def test_blok_card_has_choice_group_3x5():
    name, _desc, params = next(c for c in TWO_FACE_CARDS if "Blok" in c[0])
    cfg = two_face_card_config(**params)
    by_q = {b["question_number"]: b for b in cfg["open_blocks"]}
    for q in (27, 57, 87):
        assert by_q[q]["kind"] == "choice_group"
        assert by_q[q]["answer_length"] == 3
        assert by_q[q]["choices"] == 5


def test_a3_cards_keep_content_off_the_fold():
    """A3 üfüqi kart ortadan qatlanır: heç bir element x=205–216 mm zolağını keçməməlidir."""
    for name, _desc, params in TWO_FACE_CARDS:
        if params["paper"] != "A3L":
            continue
        cfg = two_face_card_config(**params)
        strip = 4.3
        spans = [(s["left_mm"], s["left_mm"] + (s["to_q"] - s["from_q"] + 1) * strip) for s in cfg["mcq_sections"]]
        spans += [(b["x_mm"], b["x_mm"] + b["box_w_mm"]) for b in cfg["open_blocks"] if b["kind"] == "essay"]
        for f in cfg["identity_fields"]:
            spans.append((f["x_mm"], f["x_mm"] + 5.0))
        for x0, x1 in spans:
            assert x1 <= 205.5 or x0 >= 215.5, (name, x0, x1)


def test_universal_single_page_cards_cover_all_questions():
    for cap, name, _desc in UNIVERSAL_CARDS:
        cfg = universal_card_config(cap)
        covered = [q for s in cfg["mcq_sections"] for q in range(s["from_q"], s["to_q"] + 1)]
        assert covered == list(range(1, cap + 1)), name
        assert cfg["info_boxes"], name
        assert cfg["mcq_bubble_d_mm"] >= 3.3, name


def test_universal_card_rows_stay_beside_side_fields():
    from app.services.answer_sheet_stock import prepare_stock_template_config
    from app.services.layout_audit import audit_answer_sheet_layout, layout_publishability_issues

    for cap, name, _desc in UNIVERSAL_CARDS:
        raw = universal_card_config(cap)
        cfg = prepare_stock_template_config(raw, cap)
        assert [s["top_mm"] for s in cfg["mcq_sections"]] == [s["top_mm"] for s in raw["mcq_sections"]], name
        assert {f["id"] for f in cfg["identity_fields"]} >= {"ad", "sn", "fn", "sch", "student_code", "cl", "sec", "var"}
        assert not layout_publishability_issues(audit_answer_sheet_layout(cfg)), name


def test_trim_stock_config_shows_only_exam_questions():
    from app.services.answer_sheet_stock import trim_stock_config_for_exam

    cfg = universal_card_config(30)
    trimmed = trim_stock_config_for_exam(cfg, {q: "mcq" for q in range(1, 21)})
    assert trimmed is not None
    shown = [q for s in trimmed["mcq_sections"] for q in range(s["from_q"], s["to_q"] + 1)]
    assert shown == list(range(1, 21))
    assert trimmed["mcq_sections"][0]["left_mm"] == cfg["mcq_sections"][0]["left_mm"]
    # boşluqlu nömrələr bölünür, mövqe qorunur
    gap = trim_stock_config_for_exam(cfg, {1: "mcq", 2: "mcq", 5: "mcq"})
    assert [(s["from_q"], s["to_q"]) for s in gap["mcq_sections"]] == [(1, 2), (5, 5)]
    assert gap["mcq_sections"][1]["left_mm"] > gap["mcq_sections"][0]["left_mm"]
    assert trim_stock_config_for_exam(cfg, {}) is None


def test_adapt_stock_follows_custom_kind_runs():
    """İmtahanda 1 yazılı, 2–3 qapalı, 4 uyğunluq — çap da eyni olmalıdır (stok default deyil)."""
    from app.services.answer_sheet_stock import adapt_stock_config_to_exam, stock_kinds_match_exam
    from app.services.exam_score_rules.dim_buraxilis_9 import RULE

    stock = two_face_card_config(**next(c[2] for c in TWO_FACE_CARDS if "9-cu" in c[0]))
    assert stock_kinds_match_exam(stock, {"booklet_sections": list(RULE.sections)})
    custom = {
        "booklet_sections": [
            {"from_q": 1, "to_q": 1, "qtype": "essay", "title": "yazılı"},
            {"from_q": 2, "to_q": 3, "qtype": "mcq", "title": "qapalı"},
            {"from_q": 4, "to_q": 4, "qtype": "choice_group", "parts": 4, "choices": 2, "title": "uyğunluq"},
            {"from_q": 5, "to_q": 10, "qtype": "mcq", "title": "qapalı"},
        ],
        "kind_runs": [
            {"from_q": 1, "to_q": 1, "qtype": "essay"},
            {"from_q": 2, "to_q": 3, "qtype": "mcq"},
            {"from_q": 4, "to_q": 4, "qtype": "choice_group", "parts": 4, "choices": 2},
            {"from_q": 5, "to_q": 10, "qtype": "mcq"},
        ],
    }
    assert not stock_kinds_match_exam(stock, custom)
    adapted = adapt_stock_config_to_exam(stock, grading_config=custom, question_count=10)
    by_q = {b["question_number"]: b["kind"] for b in adapted["open_blocks"]}
    assert by_q[1] == "essay"
    assert by_q[4] == "choice_group"
    mcq = {q for s in adapted["mcq_sections"] for q in range(s["from_q"], s["to_q"] + 1)}
    assert 1 not in mcq and 4 not in mcq
    assert {2, 3, 5}.issubset(mcq)
    # MCQ blokları eyni left/top-da üst-üstə düşməməlidir
    tops = {(round(float(s.get("left_mm") or 0), 2), round(float(s.get("top_mm") or 0), 2)) for s in adapted["mcq_sections"]}
    assert len(tops) == len(adapted["mcq_sections"])
