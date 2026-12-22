import asyncio

import fitz

from app.services.ai_brain_books import (
    OcrUnavailable,
    claude_cost,
    open_document,
    parse_tesseract_tsv,
    read_page,
    text_quality,
)

GOOD_AZ = (
    "Mərkəzi bucaq. Çevrə qövsü. Şəkildə O nöqtəsi çevrənin mərkəzi və LON = 110° olarsa, "
    "LMN qövsünün dərəcə ölçüsünü tapın. Kiçik qövs və böyük qövs anlayışlarını izah edin."
)
GOOD_MATH = "1) 3/4 + 1/8 = ?  2) 12 × 5 − 7 = ?  3) x + 15 = 42 olarsa, x = ?  4) 2,5 + 3,75 = ?"
GARBAGE = "+@   $%&';! %\"!))50NOKl \" 2$  &   !6 %*!7..5 E0-?P % \"  ! ' 0!7  0 *    10  >& 66 $%#"


def run(coro):
    return asyncio.run(coro)


def test_text_quality_detects_broken_font_layer():
    assert text_quality(GOOD_AZ) >= 0.75
    assert text_quality(GOOD_MATH) >= 0.75
    assert text_quality(GARBAGE) < 0.5
    assert text_quality("  ") == 0.0


def test_parse_tesseract_tsv_lines_and_confidence():
    head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [
        "5\t1\t1\t1\t1\t1\t0\t0\t10\t10\t90\tSalam",
        "5\t1\t1\t1\t1\t2\t0\t0\t10\t10\t70\tdünya",
        "5\t1\t1\t1\t2\t1\t0\t0\t10\t10\t-1\t",
        "5\t1\t1\t1\t2\t2\t0\t0\t10\t10\t80\tikinci",
    ]
    text, conf = parse_tesseract_tsv("\n".join([head, *rows]))
    assert text == "Salam dünya\nikinci"
    assert 70 < conf < 90


def _fake(text, value):
    async def fn():
        return text, value

    return fn


def test_read_page_prefers_text_layer():
    r = run(read_page(layer_text=GOOD_AZ, ink=0.2, subject="ana_dili", tesseract=None, claude=None))
    assert r.method == "text" and not r.weak and r.cost_usd == 0


def test_read_page_blank_is_empty():
    r = run(read_page(layer_text="", ink=0.001, subject="ana_dili", tesseract=None, claude=None))
    assert r.method == "empty"


def test_read_page_garbage_goes_to_tesseract_then_claude():
    good_tess = run(read_page(
        layer_text=GARBAGE, ink=0.2, subject="ana_dili",
        tesseract=_fake(GOOD_AZ, 88.0), claude=_fake("claude", 0.02),
    ))
    assert good_tess.method == "tesseract" and not good_tess.weak

    weak_tess = run(read_page(
        layer_text=GARBAGE, ink=0.2, subject="ana_dili",
        tesseract=_fake(GOOD_AZ, 60.0), claude=_fake("Claude mətni", 0.02),
    ))
    assert weak_tess.method == "claude" and weak_tess.cost_usd == 0.02


def test_read_page_math_needs_higher_confidence():
    r = run(read_page(
        layer_text="", ink=0.2, subject="riyaziyyat",
        tesseract=_fake(GOOD_MATH, 78.0), claude=_fake("Claude", 0.01),
    ))
    assert r.method == "claude"


def test_read_page_without_claude_keeps_weak_tesseract():
    async def unavailable():
        raise OcrUnavailable

    r = run(read_page(
        layer_text=GARBAGE, ink=0.2, subject="ana_dili",
        tesseract=_fake(GOOD_AZ, 50.0), claude=unavailable,
    ))
    assert r.method == "tesseract" and r.weak

    nothing = run(read_page(layer_text=GARBAGE, ink=0.2, subject="ana_dili", tesseract=None, claude=unavailable))
    assert nothing.method == "failed"


def test_force_claude_skips_text_layer():
    r = run(read_page(
        layer_text=GOOD_AZ, ink=0.2, subject="ana_dili",
        tesseract=_fake(GOOD_AZ, 99.0), claude=_fake("Claude", 0.015), force_claude=True,
    ))
    assert r.method == "claude"


def test_claude_cost():
    assert claude_cost(1_000_000, 0) == 3.0
    assert claude_cost(1600, 800) == round(1600 * 3 / 1e6 + 800 * 15 / 1e6, 5)


def test_open_document_pdf_and_image():
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Salam")
    pdf = doc.tobytes()
    assert open_document(pdf, "kitab.pdf").page_count == 1
    png = doc[0].get_pixmap(dpi=30).tobytes("png")
    assert open_document(png, "sehife.png").page_count == 1
