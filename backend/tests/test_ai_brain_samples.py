import asyncio

from app.models.entities import AiBrainSample, AiBrainSampleQuestion
from app.services.ai_brain_samples import SampleRef, infer_subject, merge_pages, parse_page, pdf_sections, reading_passages, sample_layout, sample_parts, sections_from_reading, stitch_questions, too_similar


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


def test_reading_passages_counts_sentences_without_ai():
    short = (
        "7-8-ci sualları mətnə əsasən cavablandırın.\n"
        "Bir səhər Günəş meşəyə gülümsəyərək yeni günü salamladı. "
        "Yüngül külək ağacların qulağına şirin sözlər pıçıldadı. "
        "Çiçəklər başlarını qaldırıb Günəşə təşəkkür etdilər. "
        "Qoca palıd ağacı balaca fidanlara maraqlı hekayələr danışdı. "
        "Axşam düşəndə Ay meşəyə baxıb hamıya şirin yuxular arzuladı.\n"
        "11. Növbəti sual.\n"
    )
    long = (
        "Oxuyub-anlama\n"
        "Dənizin altında gizlənən meşələr\n"
        "Yer üzündə yalnız quruda deyil, dənizlərin altında da böyük meşələr vardır. "
        "Bu meşələr ağaclardan deyil, uzun və sıx yosunlardan ibarətdir. "
        "Onlara yosun meşələri deyilir. "
        "Belə meşələrə daha çox sərin və qidalı suların olduğu sahillərdə rast gəlinir. "
        "Bəzi yosunların uzunluğu otuz metrdən artıq ola bilir.\n"
        "21. Birinci sual.\n"
        "Azərbaycan dili\n"
        "22. İkinci sual.\n"
        "Riyaziyyat\n"
        "23. Başqa fənn.\n"
    )
    found = reading_passages(short + "\n" + long)
    assert found[0] == {"from_q": 7, "to_q": 8, "questions": 2, "sentences": 5}
    assert found[1]["from_q"] == 21 and found[1]["to_q"] == 22 and found[1]["sentences"] == 5


def test_restarted_subject_numbers_stay_separate():
    pages = [
        "Azərbaycan dili\n1. Birinci\n2. İkinci\n",
        "Riyaziyyat\n3. Üçüncü\n4. Dördüncü\n1. bənd deyil\n",
        "İngilis dili\n5. Five\n6. Six\nRus dili\n5. Пять\n6. Шесть\n",
    ]
    sections = pdf_sections(pages)
    assert [(s["subject"], s["numbers"]) for s in sections] == [
        ("ana_dili", [1, 2]),
        ("riyaziyyat", [3, 4]),
        ("ingilis", [5, 6]),
        ("rus_dili", [5, 6]),
    ]
    found = [
        (1, [{"n": 1, "kind": "mcq", "text": "az bir"}, {"n": 2, "kind": "mcq", "text": "az iki"}]),
        (2, [{"n": 3, "kind": "mcq", "text": "riyaz üç"}, {"n": 4, "kind": "mcq", "text": "riyaz dörd"}]),
        (3, [{"n": 5, "kind": "mcq", "text": "english five"}, {"n": 6, "kind": "mcq", "text": "english six"}, {"n": 5, "kind": "mcq", "text": "rus beş"}]),
    ]
    stitched = stitch_questions(found, pages)
    assert [q["number"] for q in stitched] == [1, 2, 3, 4, 5, 6, 7]
    assert stitched[-1]["src"] == 5 and stitched[-1]["text"] == "rus beş"


def test_subject_comes_from_question_text_without_heading():
    assert infer_subject("Hansı cümlədə səhv yazılmış söz var?") == "ana_dili"
    assert infer_subject("946275 ədədinin yüzlüklər mərtəbəsindəki rəqəm neçədir?") == "riyaziyyat"
    assert infer_subject("Choose the correct answer. My grandmother is fifty-eight.") == "ingilis"
    assert infer_subject("Что это? A) стакан B) чайник") == "rus_dili"
    found = [
        (1, [{"n": 1, "kind": "mcq", "text": "Hansı söz düzgün yazılıb?"}]),
        (2, [{"n": 2, "kind": "mcq", "text": "12 + 30 cəmi neçədir?"}]),
        (3, [{"n": 1, "kind": "mcq", "text": "Что это? A) стол B) стул"}]),
    ]
    stitched = stitch_questions(found, ["", "", ""], "az")
    assert [q["number"] for q in stitched] == [1, 2, 3]
    assert stitched[-1]["src"] == 1 and stitched[-1]["section"] == 2
    sections = sections_from_reading(
        [{"page": 1, "n": 1, "text": "Hansı söz düzgün yazılıb?"}, {"page": 2, "n": 2, "text": "12 + 30 cəmi neçədir?"}],
        "az",
    )
    assert [s["subject"] for s in sections] == ["ana_dili", "riyaziyyat"]


def test_suffix_word_is_not_a_picture_question():
    layout = sample_layout({6: "Hansı bənddəki şəkilçini sözə əlavə etdikdə dəyişiklik olur?", 51: "Şəkildəki əşya nədir?"})
    assert layout["images"] == [51]
