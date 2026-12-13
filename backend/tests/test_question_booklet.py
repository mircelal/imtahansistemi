"""Sual kitabçası və HTML çevirmə testləri."""

from __future__ import annotations

import fitz
import pytest

from app.services.booklet_variants import (
    apply_variant_to_questions,
    remap_correct_key,
    shuffle_mcq_choices,
    shuffle_question_orders,
)
from app.services.html_to_text import html_to_plain_text, html_to_reportlab
from app.services.question_booklet_html import build_booklet_html
from app.services.question_booklet_pdf import (
    generate_booklet_cover_pdf,
    generate_full_question_booklet_pdf,
)
from app.services.question_booklet_render import chromium_available, generate_enterprise_booklet_pdf_sync


def test_html_to_plain_text_strips_tags():
    out = html_to_plain_text("<p>Salam <b>dünya</b></p>")
    assert "Salam" in out
    assert "<p>" not in out


def test_html_to_plain_text_keeps_table_cells_separated():
    # Reqressiya: xanalar bir-birinə yapışmamalıdır (məs. "AB12" deyil, "A | B").
    out = html_to_plain_text("<table><tr><td><p>A</p></td><td><p>B</p></td></tr></table>")
    assert out == "A | B"


def test_html_to_plain_text_keeps_list_items_separated():
    out = html_to_plain_text("<ul><li><p>Bir</p></li><li><p>İki</p></li></ul>")
    assert out == "• Bir\n• İki"


def test_html_to_reportlab_table_and_list_are_readable():
    # Reqressiya: ReportLab-a ötürülən markup-da cədvəl/siyahı elementləri arasında
    # <br/> ayırıcısı olmalıdır, əks halda mətnlər bir-birinə yapışır.
    table_out = html_to_reportlab("<table><tr><td><p>A</p></td><td><p>B</p></td></tr></table>")
    assert table_out == "A | B"
    list_out = html_to_reportlab("<ul><li><p>Bir</p></li><li><p>İki</p></li></ul>")
    assert list_out == "• Bir<br/>• İki"


def test_html_to_reportlab_escapes_special_characters():
    out = html_to_reportlab("<p>A &amp; B &lt; C</p>")
    assert "&amp;" in out
    assert "&lt;" in out


def test_booklet_cover_pdf_bytes():
    raw = generate_booklet_cover_pdf(
        exam_title="Test imtahanı",
        institution="Məktəb",
        exam_code="IMT-1",
        question_count=30,
    )
    assert raw[:4] == b"%PDF"


def test_booklet_fold_cover_a3_has_front_and_back():
    from reportlab.lib.pagesizes import A3, landscape

    from app.services.question_booklet_pdf import generate_booklet_fold_cover_a3_pdf

    raw = generate_booklet_fold_cover_a3_pdf(
        exam_title="11-ci sinif buraxılış",
        institution="Nümunə Kurs",
        exam_code="IMT-55",
        exam_id=55,
        variant="B",
        student_name="Test Şagird",
        fin_code="ABCD123",
        grade_level=11,
        language_section="az",
        course_address="Bakı, Nizami küç. 12",
        course_phone="+994501112233",
        scheduled_label="10.12.2026 10:00",
        venue="Əsas bina",
        city="Bakı",
        question_count=40,
    )
    assert raw[:4] == b"%PDF"
    with fitz.open(stream=raw, filetype="pdf") as doc:
        assert doc.page_count == 1
        page = doc[0]
        w, h = page.rect.width, page.rect.height
        expect_w, expect_h = landscape(A3)
        assert abs(w - expect_w) < 2
        assert abs(h - expect_h) < 2
        text = page.get_text()
    assert "ARXA ÜZ" in text
    assert "SUALLAR KİTABÇASI" in text
    assert "Bakı, Nizami küç. 12" in text
    assert "Test Şagird" in text
    assert "VARIANT" in text
    assert "qatlama" in text.lower()


def test_full_booklet_includes_questions_and_options():
    items = {
        1: {
            "order_index": 1,
            "stem": "<p>Sual mətni</p>",
            "qtype": "mcq",
            "options": {
                "choices": [
                    {"key": "A", "html": "Variant A"},
                    {"key": "B", "html": "Variant B"},
                ]
            },
        },
    }
    raw = generate_full_question_booklet_pdf(
        exam_title="Demo",
        question_count=1,
        options_per_question=4,
        db_questions_by_order=items,
        cover_institution="Test",
        exam_id=1,
        variant="B",
        organiser="Dövlət İmtahan Mərkəzi",
        include_instructions=True,
    )
    assert raw[:4] == b"%PDF"
    assert len(raw) > 3000


def test_booklet_cover_has_variant():
    raw = generate_booklet_cover_pdf(
        exam_title="DİM test",
        exam_code="IMT-99",
        exam_id=99,
        variant="C",
        organiser="DIM",
        question_count=50,
    )
    assert raw[:4] == b"%PDF"


def test_booklet_cover_info_box_does_not_overflow_with_many_rows():
    # Reqressiya: çox sətirli meta məlumat + qeydlər qutudan/kənardan kənara çıxmamalı,
    # yazılar ayırıcı xətlərə toxunmamalı, qeydlər kəsilməməlidir.
    raw = generate_booklet_cover_pdf(
        exam_title="Uzun məlumatlı imtahan",
        institution="Bakı şəhəri məktəb",
        exam_code="IMT-1",
        variant="A",
        organiser="Dövlət İmtahan Mərkəzi",
        sector="Ümumi təhsil",
        exam_series="2026-C",
        scheduled_label="15.08.2026 10:00",
        venue="Əsas bina",
        city="Bakı",
        question_count=30,
        duration_minutes=90,
        line1="Qeyd 1 — yalnız öz variantına uyğun kart",
        line2="Qeyd 2 — kitabçaya yazı yazmaq qadağandır",
    )
    assert raw[:4] == b"%PDF"
    with fitz.open(stream=raw, filetype="pdf") as doc:
        text = doc[0].get_text()
        page = doc[0]
        # Drawings: rectangle for meta box should exist
        drawings = page.get_drawings()
    assert "90 dəqiqə" in text
    assert "Qeyd 1" in text
    assert "Qeyd 2" in text
    assert "VARIANT" in text
    # Başlıqda təkrar "Variant A" olmamalı (yalnız böyük qutu + meta sətir)
    assert text.count("Variant A") <= 1
    assert len(drawings) >= 3


def test_booklet_cover_is_symmetric_side_margins():
    """Üz qapağı sol/sağ eyni margin istifadə edir (timing-track ofseti yox)."""
    from app.services.booklet_layout_spec import BOOKLET_COVER_SIDE_MM

    assert BOOKLET_COVER_SIDE_MM == 12.0
    raw = generate_booklet_cover_pdf(
        exam_title="Simmetriya testi",
        exam_code="IMT-S",
        variant="C",
        organiser="DIM",
        question_count=10,
    )
    with fitz.open(stream=raw, filetype="pdf") as doc:
        text = doc[0].get_text()
    assert "Simmetriya testi" in text
    assert "VARIANT" in text


def test_full_booklet_has_continuous_page_numbering():
    # Reqressiya: qapaq/təlimat/suallar ayrı-ayrı PDF-lər kimi generasiya olunub
    # birləşdirildiyi üçün səhifə nömrələri təkrarlanırdı (iki fərqli səhifədə "Səhifə 1").
    items = {i: {"order_index": i, "stem": f"<p>Sual {i}</p>", "qtype": "mcq", "options": None} for i in range(1, 13)}
    raw = generate_full_question_booklet_pdf(
        exam_title="Nömrələmə testi",
        question_count=len(items),
        options_per_question=4,
        db_questions_by_order=items,
        cover_institution="Test",
        exam_id=1,
        variant="A",
        include_instructions=True,
    )
    with fitz.open(stream=raw, filetype="pdf") as doc:
        page_labels = []
        for i in range(1, doc.page_count):  # 0-cü səhifə (qapaq) nömrələnmir
            page_labels.append(doc[i].get_text())
    numbered = [p for p in page_labels if "Səhifə " in p]
    assert len(numbered) == len(page_labels), "bütün qapaqdan sonrakı səhifələr nömrələnməlidir"
    seen = set()
    for p in page_labels:
        start = p.index("Səhifə ")
        label = p[start : start + 20].splitlines()[0]
        assert label not in seen, f"təkrarlanan səhifə nömrəsi: {label}"
        seen.add(label)


def test_variant_a_keeps_question_order():
    orders = [1, 2, 3, 4, 5]
    assert shuffle_question_orders(orders, exam_id=10, variant="A") == orders


def test_variant_shuffle_is_deterministic():
    orders = list(range(1, 11))
    a = shuffle_question_orders(orders, exam_id=42, variant="B")
    b = shuffle_question_orders(orders, exam_id=42, variant="B")
    c = shuffle_question_orders(orders, exam_id=42, variant="C")
    assert a == b
    assert a != orders
    assert a != c


def test_mcq_choice_shuffle_and_remap():
    choices = [
        {"key": "A", "html": "<p>bir</p>"},
        {"key": "B", "html": "<p>iki</p>"},
        {"key": "C", "html": "<p>üç</p>"},
        {"key": "D", "html": "<p>dörd</p>"},
    ]
    new1, map1 = shuffle_mcq_choices(choices, exam_id=7, variant="B", question_order=1)
    new2, map2 = shuffle_mcq_choices(choices, exam_id=7, variant="B", question_order=1)
    assert new1 == new2
    assert map1 == map2
    assert [c["key"] for c in new1] == ["A", "B", "C", "D"]
    orig_bodies = {c["key"]: c["html"] for c in choices}
    assert sorted(c["html"] for c in new1) == sorted(orig_bodies.values())
    remapped = remap_correct_key("B", map1)
    assert remapped in "ABCD"
    assert map1[remapped] == "B"
    assert new1[ord(remapped) - ord("A")]["html"] == orig_bodies["B"]


def test_apply_variant_to_questions_changes_order_for_b():
    qs = {
        i: {
            "order_index": i,
            "stem": f"<p>S{i}</p>",
            "qtype": "mcq",
            "options": {
                "choices": [
                    {"key": "A", "html": f"<p>{i}A</p>"},
                    {"key": "B", "html": f"<p>{i}B</p>"},
                    {"key": "C", "html": f"<p>{i}C</p>"},
                    {"key": "D", "html": f"<p>{i}D</p>"},
                ],
                "correct_key": "A",
            },
        }
        for i in range(1, 6)
    }
    items_a, _ = apply_variant_to_questions(qs, exam_id=1, variant="A")
    items_b, keys_b = apply_variant_to_questions(qs, exam_id=1, variant="B")
    assert [x["order_index"] for x in items_a] == [1, 2, 3, 4, 5]
    assert [x["order_index"] for x in items_b] != [1, 2, 3, 4, 5]
    assert len(keys_b) == 5


def test_booklet_html_includes_katex_and_math_span():
    items = {
        1: {
            "order_index": 1,
            "stem": '<p>Hesabla <span data-tex="a^2+b^2=c^2"></span></p>',
            "qtype": "mcq",
            "options": {
                "choices": [
                    {"key": "A", "html": "<p>bir</p>"},
                    {"key": "B", "html": "<p>iki</p>"},
                ]
            },
        }
    }
    html = build_booklet_html(
        exam_title="HTML preview",
        question_count=1,
        options_per_question=4,
        grading_config=None,
        db_questions_by_order=items,
        exam_id=1,
        variant="A",
        columns=2,
        include_cover=True,
        include_instructions=True,
    )
    assert "katex" in html.lower()
    assert 'data-tex="a^2+b^2=c^2"' in html
    assert "column-count" in html or "columns: 2" in html or "column-count:2" in html.replace(" ", "")


@pytest.mark.skipif(not chromium_available(), reason="Playwright Chromium yoxdur")
def test_chromium_booklet_pdf_smoke():
    items = {
        1: {
            "order_index": 1,
            "stem": '<p>Smoke <span data-tex="E=mc^2"></span></p>',
            "qtype": "mcq",
            "options": {
                "choices": [
                    {"key": "A", "html": "<p>A</p>"},
                    {"key": "B", "html": "<p>B</p>"},
                ]
            },
        }
    }
    raw = generate_enterprise_booklet_pdf_sync(
        exam_title="Chromium smoke",
        question_count=1,
        options_per_question=4,
        grading_config=None,
        db_questions_by_order=items,
        exam_id=99,
        variant="A",
        columns=1,
        include_cover=True,
        include_instructions=False,
    )
    assert raw[:4] == b"%PDF"
    assert len(raw) > 1000
