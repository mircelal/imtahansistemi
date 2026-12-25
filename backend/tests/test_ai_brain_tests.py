import io

import docx
import pytest

from app.models.entities import AiBrainTestQuestion, QuestionType
from app.services.ai_brain_tests import (
    CHUNK_CHARS,
    apply_solutions,
    as_sample_question,
    bank_options,
    chunk_texts,
    difficulty_level,
    docx_text,
    locate_question_pages,
    norm_answer,
    parse_split,
    question_difficulty,
    sample_question,
    stem_hash,
)
from app.services.bank_question_options import normalize_bank_options

TOPICS = {"T7": (7, "Ədədlər — Kəsrlər")}


def _q(qtype="mcq", choices=("A", "B", "C", "D"), has_image=False):
    opts = {"choices": [{"key": k, "text": f"v{k}"} for k in choices]} if qtype == "mcq" else {}
    return AiBrainTestQuestion(order_no=1, qtype=qtype, stem="2+2=?", options=opts, has_image=has_image, stem_hash="x")


@pytest.mark.parametrize(
    "qtype,raw,expected",
    [
        ("mcq", "B", "B"), ("mcq", "(c) 12", "C"), ("mcq", "F", None), ("tf", "Doğru", "T"), ("tf", "yanlış", "F"),
        ("tf", "False", "F"), ("grid_in", " 4 2 ", "42"), ("grid_in", "x = 3,5", "3.5"), ("grid_in", "yoxdur", None),
        ("essay", "mətn", None), ("mcq", None, None),
    ],
)
def test_norm_answer(qtype, raw, expected):
    assert norm_answer(qtype, raw) == expected


def test_stem_hash_ignores_case_spaces_punctuation():
    a = stem_hash("İki ədədin cəmi?", [{"key": "A", "text": "5"}])
    b = stem_hash("iki  ədədin cəmi", [{"key": "A", "text": "5."}])
    assert a == b and a != stem_hash("İki ədədin fərqi?", [{"key": "A", "text": "5"}])


def test_parse_split():
    items, tail = parse_split(
        {
            "questions": [
                {"qtype": "mcq", "stem": "  5 + 3 =  ?", "choices": [{"key": "a", "text": "8"}, {"key": "b", "text": "9"}]},
                {"qtype": "mcq", "stem": "Variantsız sual", "choices": []},
                {"qtype": "weird", "stem": "Doğrudurmu?", "choices": [{"text": "x"}, {"text": "y"}], "has_image": 1},
                {"stem": ""},
            ],
            "tail": "7. Yarımçıq",
        }
    )
    assert [(i["qtype"], i["stem"]) for i in items] == [("mcq", "5 + 3 = ?"), ("essay", "Variantsız sual"), ("mcq", "Doğrudurmu?")]
    assert items[0]["choices"][0] == {"key": "A", "text": "8"} and items[1]["choices"] == []
    assert items[2]["choices"][1]["key"] == "B" and items[2]["has_image"] is True
    assert tail == "7. Yarımçıq"


def test_multi_subject_split_and_fill():
    from app.services.ai_brain_tests import SPLIT_PROMPT, fill_subjects, split_prompt

    assert split_prompt(["riyaziyyat"]) == SPLIT_PROMPT
    assert "fizika|kimya" in split_prompt(["fizika", "kimya"])
    items, _ = parse_split({"questions": [
        {"stem": "a1 sual", "subject": None},
        {"stem": "b1 sual", "subject": "Kimya"},
        {"stem": "b2 sual"},
        {"stem": "c1 sual", "subject": "tarix"},
    ]})
    cur = fill_subjects(items, ["fizika", "kimya"])
    assert [i["subject"] for i in items] == ["fizika", "kimya", "kimya", "kimya"] and cur == "kimya"
    more, _ = parse_split({"questions": [{"stem": "d1 sual"}]})
    fill_subjects(more, ["fizika", "kimya"], cur)
    assert more[0]["subject"] == "kimya"


def test_chunk_texts():
    pages = ["a" * 4000, "b" * 4000, "c" * 4000, "d" * (CHUNK_CHARS * 2)]
    chunks = chunk_texts(pages)
    assert "".join(chunks).replace("\n", "") == "".join(pages)
    assert all(len(c) <= CHUNK_CHARS * 1.5 for c in chunks)


def test_apply_solutions_agree_sets_key_topic_difficulty():
    q = _q()
    apply_solutions(q, {"answer": "B", "explanation": "2+2=4", "bloom": 3, "steps": 2, "topic": "t7"}, {"answer": "b) 4"}, TOPICS)
    assert q.status == "draft" and q.options["correct_key"] == "B"
    assert (q.topic_id, q.bloom, q.steps, q.explanation) == (7, 3, 2, "2+2=4")
    assert q.difficulty == question_difficulty(3, 2)


def test_apply_solutions_disagree_flags():
    q = _q()
    apply_solutions(q, {"answer": "B"}, {"answer": "C"}, TOPICS)
    assert q.status == "flagged" and "B / C" in q.flag_reason and "correct_key" not in q.options
    q = _q(choices=("A", "B"))
    apply_solutions(q, {"answer": "D"}, {"answer": "D"}, TOPICS)
    assert q.status == "flagged"


def test_apply_solutions_essay_image_and_grid():
    q = _q("essay")
    apply_solutions(q, {"answer": "Nümunə"}, {}, TOPICS)
    assert q.status == "flagged" and q.answer_1 == "Nümunə"
    q = _q(has_image=True)
    apply_solutions(q, {"answer": "A"}, {"answer": "A"}, TOPICS)
    assert q.status == "flagged" and "şəkil" in q.flag_reason and q.options["correct_key"] == "A"
    q = _q("grid_in")
    apply_solutions(q, {"answer": "3,5"}, {"answer": "3.5"}, TOPICS)
    assert q.status == "flagged" and "tam ədəd" in q.flag_reason


def test_bank_options_valid_for_bank():
    q = _q()
    q.options["correct_key"] = "C"
    assert normalize_bank_options(QuestionType.MCQ, bank_options(q))["correct_key"] == "C"
    g = _q("grid_in")
    g.options = {"correct_key": "42"}
    assert normalize_bank_options(QuestionType.GRID_IN, bank_options(g))["correct_key"] == "42"
    t = _q("tf")
    t.options = {"correct_key": "F"}
    assert normalize_bank_options(QuestionType.TF, bank_options(t)) == {"correct_key": "F"}


def test_difficulty_level():
    assert [difficulty_level(s) for s in (None, 10, 40, 80)] == ["medium", "easy", "medium", "hard"]


def test_sample_question_keeps_ready_text():
    got = sample_question("12. 5 + 3 neçədir?\nA) 7\nB) 8\nC) 9", "mcq")
    assert got["qtype"] == "mcq" and got["stem"] == "5 + 3 neçədir?"
    assert [c["key"] for c in got["choices"]] == ["A", "B", "C"]
    low = sample_question("5 + 3 neçədir?\na) 7\nb) 8", "mcq")
    assert low["qtype"] == "mcq" and [c["key"] for c in low["choices"]] == ["A", "B"]
    assert sample_question("Şəkildəki fiqurun sahəsini yazın.", "grid_in")["has_image"]


def test_old_question_becomes_sample_text_and_page():
    text, kind = as_sample_question(3, "5 + 3 neçədir?", {"choices": [{"key": "A", "text": "7"}, {"key": "B", "text": "8"}]}, "mcq")
    assert kind == "mcq" and text.startswith("3. 5 + 3") and "B) 8" in text
    assert locate_question_pages("5 + 3 neçədir?", ["başlıq", "3. 5 + 3 neçədir?\nA) 7"]) == [2]


def test_docx_text():
    d = docx.Document()
    d.add_paragraph("1. 5 + 3 = ?")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "A) 8", "B) 9"
    buf = io.BytesIO()
    d.save(buf)
    assert docx_text(buf.getvalue()) == "1. 5 + 3 = ?\nA) 8 | B) 9"
