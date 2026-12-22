from app.services.ai_brain_topics import (
    TopicRow,
    assign_ranges,
    find_toc_pages,
    headings_digest,
    numbered_ratio,
    page_offset,
    parse_items,
)

TOC = "MÜNDƏRİCAT\nI bölmə. Ədədlər\nNatural ədədlər ........ 5\nCüt və tək ədədlər ..... 9\nSadə ədədlər ... 14\n"
TOC2 = "Kəsrlər ........ 20\nOnluq kəsrlər ..... 26\nFaiz ... 31\nTənliklər .... 37\n"


def _book(n=60):
    pages = {p: f"Mətn səhifəsi {p}\nBir neçə söz burada yazılıb\n{p - 2}" for p in range(1, n + 1)}
    pages[3] = TOC
    pages[4] = TOC2
    pages[7] = "Natural ədədlər\nƏdəd nədir?\n5"
    pages[11] = "Cüt və tək ədədlər\n9"
    return pages


def test_numbered_ratio():
    ratio, n = numbered_ratio(TOC)
    assert n == 3 and ratio > 0.5
    assert numbered_ratio("Sadə mətn\nheç bir nömrə yoxdur")[1] == 0


def test_find_toc_by_keyword_and_continuation():
    assert find_toc_pages(_book(), 60) == [3, 4]


def test_find_toc_russian_keyword_and_none():
    pages = {p: "Обычный текст страницы\nещё строка" for p in range(1, 40)}
    assert find_toc_pages(pages, 39) == []
    pages[38] = "Содержание\nДроби ...... 5\nУравнения ..... 12\nПроценты .... 20"
    assert find_toc_pages(pages, 39) == [38]


def test_parse_items_filters_garbage():
    rows = parse_items(
        {"items": [{"section": "I bölmə", "title": " Natural  ədədlər ", "page": "5"}, {"title": ""}, "x",
                   {"section": "null", "title": "Faiz", "page": None}]}
    )
    assert [(r.section, r.title, r.printed_page) for r in rows] == [("I bölmə", "Natural ədədlər", 5), (None, "Faiz", None)]


def test_page_offset_and_ranges():
    pages = _book()
    rows = [TopicRow("I", "Natural ədədlər", 5), TopicRow("I", "Cüt və tək ədədlər", 9), TopicRow("I", "Sadə ədədlər", 14),
            TopicRow("II", "Faiz", None)]
    off = page_offset(rows, pages, {3, 4})
    assert off == 2
    assign_ranges(rows, off, 60)
    assert [(r.start_page, r.end_page) for r in rows] == [(7, 10), (11, 15), (16, 60), (None, None)]


def test_headings_digest_skips_toc():
    d = headings_digest({1: "Başlıq bir\nikinci sətir", 2: TOC, 3: "12"}, {2})
    assert d == "p1: Başlıq bir | ikinci sətir"
