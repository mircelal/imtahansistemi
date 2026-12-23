import asyncio

from app.models.entities import AiBrainSample, AiBrainSampleQuestion
from app.services.ai_brain_samples import SampleRef, merge_pages, parse_page, sample_parts, too_similar


def test_parse_and_merge_keep_numbers_and_pages():
    p1 = parse_page({"questions": [
        {"n": 3, "kind": "mcq", "text": "3-cü sual A) 1 B) 2"},
        {"n": "4", "kind": "choice_group", "text": "Uyğunluğu müəyyən edin: 1. ..."},
        {"n": None, "text": "Təlimat"},
        {"n": 5, "kind": "weird", "text": "Esse başlanğıcı"},
    ]})
    assert [q["n"] for q in p1] == [3, 4, 5]
    assert p1[2]["kind"] == "other"
    p2 = parse_page({"questions": [{"n": 5, "kind": "essay", "text": "davamı"}, {"n": 6, "kind": "mcq", "text": "6-cı sual"}]})
    merged = merge_pages([(1, p1), (2, p2)])
    assert merged[5] == {"kind": "essay", "text": "Esse başlanğıcı\ndavamı", "pages": [1, 2]}
    assert merged[4]["pages"] == [1]


def test_too_similar():
    a = "Kvadratın tərəfi 6 sm-dir. Onun perimetrini və sahəsini tapın, cavabı xanaya yazın."
    assert too_similar(a, a.replace("6", "7"))
    assert not too_similar(a, "Dairənin radiusu 3 sm-dir. Uzunluğunu hesablayın və cavabı yazın, π=3 götürün.")
    assert not too_similar("qısa", "qısa")


def test_sample_parts_text_and_page_limit():
    sample = AiBrainSample(id=1, title="t", format="buraxilis_9", original_filename="a.pdf", object_key="k", status="ready", page_count=3)
    qs = {
        4: AiBrainSampleQuestion(number=4, kind="choice_group", text="Uyğunluq nümunəsi", pages=[1]),
        26: AiBrainSampleQuestion(number=26, kind="essay", text="Esse nümunəsi", pages=[2, 3]),
    }
    ref = SampleRef(sample, qs)
    ref.images = {1: b"p1", 2: b"p2", 3: b"p3"}
    text, images = asyncio.run(sample_parts(ref, [4, 26, 99]))
    assert "Nümunə #4" in text and "Nümunə #26 (səh 2, 3)" in text and "#99" not in text
    assert images == [b"p1", b"p2"]
    assert asyncio.run(sample_parts(None, [4])) == ("", [])
    assert asyncio.run(sample_parts(ref, [7])) == ("", [])
