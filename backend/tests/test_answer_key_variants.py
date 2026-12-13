"""Variantlı cavab açarı və skan seçimi."""

from app.models.entities import AnswerKey, Exam
from app.services.scan_reading_payload import (
    normalize_booklet_variant,
    resolve_scoring_variant,
    select_answer_keys_for_scan,
)


def _key(exam_id: int, qn: int, letter: str, variant: str = "A") -> AnswerKey:
    return AnswerKey(
        exam_id=exam_id,
        question_number=qn,
        correct_answer=letter,
        points=1.0,
        variant=variant,
    )


def test_normalize_booklet_variant():
    assert normalize_booklet_variant("a") == "A"
    assert normalize_booklet_variant(" B ") == "B"
    assert normalize_booklet_variant("") is None
    assert normalize_booklet_variant("C") == "C"
    assert normalize_booklet_variant("AB") is None  # qeyri-müəyyən


def test_resolve_scoring_variant_multi_requires_bubble():
    variant, err = resolve_scoring_variant(
        {},
        configured_variants=["A", "B", "C", "D"],
    )
    assert variant is None
    assert err and "variant" in err.lower()


def test_resolve_scoring_variant_single_defaults_a():
    variant, err = resolve_scoring_variant(
        {},
        configured_variants=["A"],
    )
    assert variant == "A"
    assert err is None


def test_resolve_scoring_variant_from_id_var():
    variant, err = resolve_scoring_variant(
        {"id_var": "B"},
        configured_variants=["A", "B", "C", "D"],
        available_key_variants={"A", "B", "C", "D"},
    )
    assert variant == "B"
    assert err is None


def test_select_answer_keys_different_per_variant():
    exam = Exam(
        id=1,
        title="t",
        question_count=2,
        options_per_question=4,
        columns_count=1,
        grading_config={"booklet_config": {"variants": ["A", "B"]}},
    )
    keys = [
        _key(1, 1, "C", "A"),
        _key(1, 2, "D", "A"),
        _key(1, 1, "A", "B"),
        _key(1, 2, "B", "B"),
    ]
    ka, va, ea = select_answer_keys_for_scan(exam, keys, {"id_var": "A"})
    assert ea is None and va == "A"
    assert [k.correct_answer for k in ka] == ["C", "D"]

    kb, vb, eb = select_answer_keys_for_scan(exam, keys, {"id_var": "B"})
    assert eb is None and vb == "B"
    assert [k.correct_answer for k in kb] == ["A", "B"]


def test_single_key_variant_without_booklet_config_does_not_require_bubble():
    """Açar yalnız A-dadır və booklet variantları yazılmayıb — boş kart balonu xəta deyil."""
    exam = Exam(
        id=244,
        title="Sınaq",
        question_count=70,
        options_per_question=4,
        columns_count=3,
        content_mode="answer_key_only",
        grading_config={},
    )
    keys = [_key(244, 1, "A", "A"), _key(244, 2, "A", "A")]
    selected, variant, err = select_answer_keys_for_scan(exam, keys, {"id_var": ""})
    assert err is None
    assert variant == "A"
    assert len(selected) == 2


def test_select_answer_keys_missing_variant_manual_review():
    exam = Exam(
        id=1,
        title="t",
        question_count=1,
        options_per_question=4,
        columns_count=1,
        grading_config={"booklet_config": {"variants": ["A", "B"]}},
    )
    keys = [_key(1, 1, "C", "A"), _key(1, 1, "A", "B")]
    _k, _v, err = select_answer_keys_for_scan(exam, keys, {})
    assert err is not None
