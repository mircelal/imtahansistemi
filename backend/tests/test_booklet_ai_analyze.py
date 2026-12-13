"""Kitabça analiz nəticəsinin imtahan sahələrinə yığılması."""

from app.services.booklet_ai_analyze import build_booklet_draft


def test_draft_covers_types_variants_and_keys():
    draft = build_booklet_draft(
        [
            {"n": 1, "qtype": "mcq", "choices": 5, "answer": "C", "subject": "AZ", "variant": "A"},
            {"n": 2, "qtype": "mcq", "choices": 5, "answer": "A", "subject": "AZ", "variant": "A"},
            {"n": 3, "qtype": "grid_in", "answer": "42", "subject": "RIY", "variant": "A"},
            {"n": 4, "qtype": "essay", "answer": "Qısa həll", "subject": "RIY", "variant": "A"},
            {"n": 1, "qtype": "mcq", "choices": 5, "answer": "B", "subject": "AZ", "variant": "B"},
            {"n": 2, "qtype": "mcq", "choices": 5, "answer": "D", "subject": "AZ", "variant": "B"},
            {"n": 3, "qtype": "grid_in", "answer": "7", "subject": "RIY", "variant": "B"},
            {"n": 4, "qtype": "essay", "answer": "Başqa həll", "subject": "RIY", "variant": "B"},
        ],
        [
            {"code": "AZ", "title": "Azərbaycan dili"},
            {"code": "RIY", "title": "Riyaziyyat"},
        ],
    )
    assert draft["question_count"] == 4
    assert draft["options_per_question"] == 5
    assert draft["variants"] == ["A", "B"]
    assert draft["answers_complete"] is True
    assert len(draft["answers"]) == 8
    assert draft["subjects"] == [
        {"code": "AZ", "title": "Azərbaycan dili", "from_q": 1, "to_q": 2},
        {"code": "RIY", "title": "Riyaziyyat", "from_q": 3, "to_q": 4},
    ]
    assert draft["kind_runs"][0]["qtype"] == "mcq"
    assert draft["kind_runs"][1]["qtype"] == "grid_in"
    assert draft["kind_runs"][2]["qtype"] == "essay"
    essay = next(row for row in draft["answers"] if row["variant"] == "A" and row["question_number"] == 4)
    assert essay["accepted_answers"] == ["Qısa həll"]


def test_incomplete_keys_are_not_saved():
    draft = build_booklet_draft(
        [
            {"n": 1, "qtype": "mcq", "answer": "A", "subject": "Fizika"},
            {"n": 2, "qtype": "mcq", "answer": "", "subject": "Fizika"},
        ]
    )
    assert draft["answers_complete"] is False
    assert draft["answers"] == []
    assert draft["question_count"] == 2
    assert any("tam deyil" in note for note in draft["warnings"])
