"""Bəndli sual (choice_group): layout, OMR fieldBlocks, oxunuş birləşdirmə, cavab açarı, PDF."""
import pytest
from fastapi import HTTPException

from app.services.answer_key_validation import (
    open_kind_map_from_template_config,
    validate_answer_key_item,
)
from app.services.open_question_layout import (
    CHOICE_GROUP_BLANK,
    build_open_omr_field_blocks,
    choice_group_block_size_mm,
    compose_grid_in_from_detected,
    resolve_open_blocks,
)

CFG = {
    "open_blocks": [
        {"kind": "choice_group", "question_number": 4, "x_mm": 30, "y_mm": 100, "answer_length": 4, "choices": 2},
    ]
}


def test_resolve_choice_group_defaults_and_clamps():
    b = resolve_open_blocks({"open_blocks": [{"kind": "choice_group", "question_number": 4, "choices": 9, "answer_length": 99}]})[0]
    assert b["kind"] == "choice_group"
    assert b["choices"] == 5 and b["answer_length"] == 12
    assert b["bubble_values"] == list("ABCDE")
    d = resolve_open_blocks({"open_blocks": [{"kind": "choice_group", "question_number": 1}]})[0]
    assert d["answer_length"] == 4 and d["choices"] == 2 and d["bubble_values"] == ["A", "B"]


def test_choice_group_size():
    b = resolve_open_blocks(CFG)[0]
    w, h = choice_group_block_size_mm(b)
    # DİM nümunəsinin vektor ölçməsi: 4 bənd × 2 variant → 25.65 × 12.83 mm (hüceyrə 4.275)
    assert w == pytest.approx(25.65, abs=0.01)
    assert h == pytest.approx(12.825, abs=0.01)


def test_omr_field_blocks_one_vertical_column_per_part():
    fb, cols = build_open_omr_field_blocks(CFG)
    assert cols == ["q4_d1", "q4_d2", "q4_d3", "q4_d4"]
    assert len(fb) == 4
    first = fb["CHOICE_4_c0_0"]
    assert first["bubbleValues"] == ["A", "B"] and first["direction"] == "vertical"
    xs = [v["origin"][0] for v in fb.values()]
    assert xs == sorted(xs) and len(set(xs)) == 4
    # page filtri
    assert build_open_omr_field_blocks(CFG, page_filter=2)[0] == {}


def test_compose_keeps_position_of_blank_parts():
    det = {"q4_d1": "A", "q4_d2": "", "q4_d3": "B", "q4_d4": "AB"}
    out = compose_grid_in_from_detected(det, CFG)
    assert out["Q4"] == f"A{CHOICE_GROUP_BLANK}B{CHOICE_GROUP_BLANK}"
    out2 = compose_grid_in_from_detected({"q4_d1": "A", "q4_d2": "B", "q4_d3": "B", "q4_d4": "A"}, CFG)
    assert out2["Q4"] == "ABBA" == out2["q4"]


def test_answer_key_validation_for_choice_group():
    kinds = open_kind_map_from_template_config(CFG)
    assert kinds[4] == "choice_group@4x2"
    ok = validate_answer_key_item(
        question_number=4, correct_answer="abba", points=1, question=None, options_per_question=5, open_kind=kinds[4],
    )
    assert ok == "ABBA"
    # Müəllim «1, 3, 4» seçəndə kartda A B A A
    assert (
        validate_answer_key_item(
            question_number=4,
            correct_answer="ABAA",
            points=1,
            question=None,
            options_per_question=5,
            open_kind="choice_group@4x2",
        )
        == "ABAA"
    )
    # Blok kartı: 3 bənd × A–D
    assert (
        validate_answer_key_item(
            question_number=27,
            correct_answer="CAD",
            points=1,
            question=None,
            options_per_question=5,
            open_kind="choice_group@3x4",
        )
        == "CAD"
    )
    for bad in ("ABB", "ABBC", "ABBAA"):
        with pytest.raises(HTTPException):
            validate_answer_key_item(
                question_number=4, correct_answer=bad, points=1, question=None, options_per_question=5, open_kind=kinds[4],
            )


def test_pdf_has_no_default_hints_and_draws_choice_group():
    import fitz

    from app.services.pdf_generator import generate_answer_sheet_pdf
    from tests.test_layout_normalize import _dim_standard_template_cfg

    cfg = dict(_dim_standard_template_cfg(q_count=20))
    cfg["title"] = "CAVAB KARTI"
    cfg["open_blocks"] = [
        {"kind": "choice_group", "question_number": 4, "x_mm": 30, "y_mm": 200, "answer_length": 4, "choices": 2, "page": 1},
    ]
    cfg["print_inset_mm"] = 0
    pdf_bytes, _ = generate_answer_sheet_pdf(cfg, exam_id=1)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        text = "".join(doc.load_page(i).get_text() for i in range(doc.page_count))
    finally:
        doc.close()
    assert "DİQQƏT" not in text
    assert "qeyd edin" not in text
    # başlıq 1..4 və A/B balonları çəkilib
    assert all(s in text for s in ("1", "2", "3", "4", "A", "B"))

def test_pdf_geometry_matches_dim_sample():
    """Vektor ölçmə: nümunə kartda balon sol-üst (blokdan +8.83, +4.56), Ø 3.7, B sətri +4.275 aşağıda."""
    import fitz

    from app.services.pdf_generator import generate_answer_sheet_pdf
    from tests.test_layout_normalize import _dim_standard_template_cfg

    cfg = dict(_dim_standard_template_cfg(q_count=20))
    ox, oy = 120.0, 230.0
    cfg["open_blocks"] = [
        {"kind": "choice_group", "question_number": 4, "x_mm": ox, "y_mm": oy, "answer_length": 4, "choices": 2, "page": 1},
    ]
    cfg["print_inset_mm"] = 0
    pdf_bytes, _ = generate_answer_sheet_pdf(cfg, exam_id=1)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        mm = 72 / 25.4
        circles = []
        for d in doc.load_page(0).get_drawings():
            r = d["rect"]
            if ox * mm - 1 <= r.x0 and r.x1 <= (ox + 26) * mm + 1 and oy * mm - 1 <= r.y0 and r.y1 <= (oy + 13) * mm + 1:
                if abs(r.width - r.height) < 0.2 and abs(r.width / mm - 3.7) < 0.15:
                    circles.append((r.x0 / mm - ox, r.y0 / mm - oy))
    finally:
        doc.close()
    circles.sort()
    assert len(circles) == 8
    assert circles[0][0] == pytest.approx(8.8375, abs=0.1)
    assert circles[0][1] == pytest.approx(4.5625, abs=0.1)
    assert circles[1][1] - circles[0][1] == pytest.approx(4.275, abs=0.05)
    assert circles[2][0] - circles[0][0] == pytest.approx(4.275, abs=0.05)

def test_omr_origin_centres_on_pdf_bubbles():
    """OMR: balon mərkəzi = origin + bubbleDimensions/2 — PDF-dəki dairə mərkəzi ilə ≤0.03 mm uyğun."""
    import fitz

    from app.services.dim_sheet_layout import PX_PER_MM
    from app.services.pdf_generator import generate_answer_sheet_pdf, get_omr_template
    from tests.test_layout_normalize import _dim_standard_template_cfg

    cfg = dict(_dim_standard_template_cfg(q_count=20))
    ox, oy = 120.0, 230.0
    cfg["open_blocks"] = [
        {"kind": "choice_group", "question_number": 4, "x_mm": ox, "y_mm": oy, "answer_length": 4, "choices": 3, "page": 1},
    ]
    cfg["print_inset_mm"] = 0
    pdf_bytes, _ = generate_answer_sheet_pdf(cfg, exam_id=1)
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    mm = 72 / 25.4
    try:
        centers = []
        for d in doc.load_page(0).get_drawings():
            r = d["rect"]
            if (
                ox * mm - 1 <= r.x0 <= (ox + 27) * mm
                and oy * mm - 1 <= r.y0 <= (oy + 18) * mm
                and abs(r.width / mm - 3.7) < 0.15
                and abs(r.height / mm - 3.7) < 0.15
            ):
                centers.append(((r.x0 + r.x1) / 2 / mm, (r.y0 + r.y1) / 2 / mm))
    finally:
        doc.close()
    assert len(centers) == 12
    tpl = get_omr_template(cfg)
    half = tpl["bubbleDimensions"][0] / 2.0
    fbs = sorted((k, v) for k, v in tpl["fieldBlocks"].items() if k.startswith("CHOICE_4"))
    assert len(fbs) == 4
    for (_, fb), col in zip(fbs, range(4)):
        for choice in range(3):
            cx = (fb["origin"][0] + half) / PX_PER_MM
            cy = (fb["origin"][1] + half + choice * fb["bubblesGap"]) / PX_PER_MM
            near = min(centers, key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy) ** 2)
            assert abs(near[0] - cx) < 0.03 and abs(near[1] - cy) < 0.03
