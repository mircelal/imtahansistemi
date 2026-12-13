"""Word (.docx) sual idxalı parser testləri."""

from __future__ import annotations

from io import BytesIO

from docx import Document

from app.services.question_docx_import import (
    parse_questions_from_docx,
    parse_questions_from_html,
    parsed_to_bank_options,
)


def _docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_parse_numbered_mcq():
    data = _docx_bytes(
        [
            "1. Azərbaycanın paytaxtı?",
            "A) Bakı",
            "B) Gəncə",
            "C) Sumqayıt",
            "D) Naxçıvan",
            "2) İkinci sual mətni",
            "A. bir",
            "B. iki",
            "C. üç",
            "D. dörd",
        ]
    )
    qs = parse_questions_from_docx(data)
    assert len(qs) == 2
    assert qs[0].order_index == 1
    assert "paytaxtı" in qs[0].stem
    assert len(qs[0].options) == 4
    assert qs[0].options[0].startswith("Bakı")
    opts = parsed_to_bank_options(qs[0])
    assert opts is not None
    assert len(opts["choices"]) == 4


def test_parse_essay_without_options():
    data = _docx_bytes(["1. Açıq sual — cavab yazın.", "2. Başqa açıq sual"])
    qs = parse_questions_from_docx(data)
    assert len(qs) == 2
    assert qs[0].qtype == "essay"
    assert not qs[0].options


def test_multiline_stem():
    data = _docx_bytes(
        [
            "1. Birinci sətir",
            "ikinci sətir davamı",
            "A) x",
            "B) y",
        ]
    )
    qs = parse_questions_from_docx(data)
    assert len(qs) == 1
    assert "Birinci sətir" in qs[0].stem
    assert "ikinci sətir" in qs[0].stem


def test_parse_questions_from_html_mcq_and_math():
    html = r"""
    <html><body>
      <p>1. Enerji düsturu \(E=mc^2\) nədir?</p>
      <p>A) Relativistik</p>
      <p>B) Nyuton</p>
      <p>C) Keplər</p>
      <p>D) Ohm</p>
      <p>2. Açıq sual — izah yazın.</p>
    </body></html>
    """
    qs = parse_questions_from_html(html)
    assert len(qs) == 2
    assert qs[0].stem_is_html
    assert "data-tex=" in qs[0].stem or "E=mc" in qs[0].stem
    assert len(qs[0].option_html) == 4
    opts = parsed_to_bank_options(qs[0])
    assert opts is not None
    assert len(opts["choices"]) == 4
    assert qs[1].qtype == "essay"


def test_parse_questions_from_html_keeps_img_src():
    html = """
    <p>1. Şəkilə baxın</p>
    <p><img src="/api/media/questions/demo.png" alt="q"></p>
    <p>A) bir</p>
    <p>B) iki</p>
    """
    qs = parse_questions_from_html(html)
    assert len(qs) == 1
    assert "/api/media/questions/demo.png" in qs[0].stem
