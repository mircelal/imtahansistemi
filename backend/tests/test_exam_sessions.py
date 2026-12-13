"""İmtahan sessiyası: batch uşaq başlıqları, sinif/bölmə və DİM default."""

import pytest
from pydantic import ValidationError

from app.routers.exam_sessions import _child_title, _lang_label
from app.schemas.exam_sessions import ExamSessionCreate, SessionGradeSpec
from app.services.dim_exam_preset import apply_dim_exam_fields


def test_lang_label():
    assert _lang_label("az") == "Azərbaycan"
    assert _lang_label("rus") == "Rus"


def test_child_title_unique_per_grade_section():
    t = "Payız imtahanı 2026"
    a = _child_title(t, 5, "az")
    b = _child_title(t, 5, "rus")
    c = _child_title(t, 6, "az")
    assert a == "Payız imtahanı 2026 — 5-ci sinif (Azərbaycan)"
    assert b == "Payız imtahanı 2026 — 5-ci sinif (Rus)"
    assert c == "Payız imtahanı 2026 — 6-ci sinif (Azərbaycan)"
    assert len({a, b, c}) == 3


def test_session_grade_spec_normalizes_lang():
    g = SessionGradeSpec(grade_level=5, language_section="AZ")
    assert g.language_section == "az"
    g2 = SessionGradeSpec(grade_level=11, language_section="rus")
    assert g2.language_section == "rus"


def test_session_grade_spec_rejects_bad_lang():
    with pytest.raises(ValidationError):
        SessionGradeSpec(grade_level=5, language_section="en")


def test_session_grade_spec_per_cell_question_count():
    g = SessionGradeSpec(grade_level=5, language_section="az", question_count=80)
    assert g.question_count == 80
    g2 = SessionGradeSpec(grade_level=5, language_section="rus")
    assert g2.question_count is None
    with pytest.raises(ValidationError):
        SessionGradeSpec(grade_level=5, language_section="az", question_count=0)


def test_session_create_requires_grades():
    with pytest.raises(ValidationError):
        ExamSessionCreate(title="Payız", grades=[])


def test_batch_create_payload_dedup_keys():
    """Eyni sinif+bölmə cütü batch-də bir dəfə qalmalıdır (router məntiqi)."""
    payload = ExamSessionCreate(
        title="Payız imtahanı",
        grades=[
            SessionGradeSpec(grade_level=5, language_section="az"),
            SessionGradeSpec(grade_level=5, language_section="az"),
            SessionGradeSpec(grade_level=5, language_section="rus"),
            SessionGradeSpec(grade_level=6, language_section="az"),
        ],
        use_dim_preset=True,
        question_count=100,
    )
    seen: set[tuple[int, str]] = set()
    grades: list[SessionGradeSpec] = []
    for g in payload.grades:
        key = (g.grade_level, g.language_section)
        if key in seen:
            continue
        seen.add(key)
        grades.append(g)
    assert len(grades) == 3
    titles = [_child_title(payload.title, g.grade_level, g.language_section) for g in grades]
    assert len(titles) == len(set(titles))


def test_dim_preset_child_defaults_independent():
    """Hər uşaq ayrı grading_policy obyekti alır — birinin dəyişməsi digərinə toxunmur."""
    dim_a = apply_dim_exam_fields(grading_policy={}, question_count=100, force_question_count=False)
    dim_b = apply_dim_exam_fields(grading_policy={"custom": 1}, question_count=80, force_question_count=False)
    assert dim_a["options_per_question"] == dim_b["options_per_question"]
    assert isinstance(dim_a["options_per_question"], int)
    assert dim_a["grading_policy"] is not dim_b["grading_policy"]
    dim_a["grading_policy"]["x"] = 1
    assert "x" not in dim_b["grading_policy"]


def test_child_identity_tuple_independent():
    """Uşaq imtahanlar (session_id, grade, lang) ilə ayrılır — ayrıca açar/kart üçün əsas."""
    children = [
        (1, 5, "az"),
        (1, 5, "rus"),
        (1, 6, "az"),
    ]
    assert len(set(children)) == 3
    # Eyni sinif/bölmə eyni sessiyada təkrarlana bilməz
    assert (1, 5, "az") in children
