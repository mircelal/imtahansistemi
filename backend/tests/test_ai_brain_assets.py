import fitz

from app.services.ai_brain_assets import (
    joined_pages,
    locate_passage,
    page_at,
    page_figures,
    parse_classes,
    parse_passages,
    topic_for_page,
)


def test_page_figures_keeps_drawing_drops_textbox():
    doc = fitz.open()
    page = doc.new_page(width=600, height=800)
    page.draw_rect(fitz.Rect(50, 50, 300, 300), color=(0, 0, 0), fill=(0.8, 0.9, 1))
    page.draw_circle(fitz.Point(175, 175), 60, color=(1, 0, 0))
    page.insert_text((60, 320), "Sekil 1. Daire", fontsize=10)
    box = fitz.Rect(320, 400, 560, 700)
    page.draw_rect(box, color=(0, 0, 0))
    assert page.insert_textbox(box, "metn qutusu " * 60, fontsize=11) >= 0
    figs = page_figures(page)
    assert len(figs) == 1
    assert figs[0].rect.x1 < 320
    assert "Daire" in figs[0].caption


def test_parse_classes_validates_and_orders():
    raw = {"items": [{"n": 2, "category": "Diagram", "description": "Ədəd oxu"}, {"n": 1, "category": "xyz"}, {"n": 9}]}
    assert parse_classes(raw, 3) == [("other", ""), ("diagram", "Ədəd oxu"), (None, "")]


def test_topic_for_page_prefers_narrowest():
    topics = [(1, 10, 40), (2, 12, 14), (3, None, None)]
    assert topic_for_page(topics, 13) == 2
    assert topic_for_page(topics, 20) == 1
    assert topic_for_page(topics, 5) is None


def test_locate_passage_exact_bounds():
    text = "Tapşırıq 1. Oxuyun.\nQarğa və tülkü. Bir gün qarğa pendir tapdı, ağaca qondu. Tülkü gəlib onu tərifləməyə başladı. Sonda pendir yerə düşdü.\nSuallar: 1) Kim?"
    span = locate_passage(text, "Qarğa və tülkü Bir gün", "Sonda pendir yerə düşdü.")
    assert span is not None
    body = text[span[0] : span[1]]
    assert body.startswith("Qarğa və tülkü")
    assert body.endswith("yerə düşdü")


def test_locate_passage_tolerates_wrong_tail_word():
    text = "Bir gün qarğa pendir tapdı və ağaca qondu sonra uçdu getdi"
    span = locate_passage(text, "bir gün qarğa pendir", "yanlış söz sonra uçdu getdi")
    assert span is not None and text[span[0] : span[1]].endswith("getdi")
    assert locate_passage(text, "heç belə söz yoxdur", "getdi") is None


def test_parse_passages_and_page_mapping():
    raw = {"passages": [{"title": "Nağıl", "genre": "Nağıl", "first": "a", "last": "b"}, {"title": "x"}, {"first": "c", "last": "d", "genre": "roman"}]}
    got = parse_passages(raw)
    assert [p["genre"] for p in got] == ["nağıl", "digər"]
    text, marks = joined_pages({3: "aaa", 4: "bbbb"}, 3, 4)
    assert text == "aaa\nbbbb"
    assert page_at(marks, 1) == 3 and page_at(marks, 5) == 4
