import pytest

from app.services.essay_ai_grading import snap_essay_points
from app.services.exam_score_rules import get_rule


@pytest.mark.parametrize(
    ("points", "max_points", "expected"),
    [
        (0.7, 1.0, 2 / 3),
        (0.4, 1.0, 1 / 3),
        (0.45, 1.0, 1 / 2),
        (0.1, 1.0, 0.0),
        (1.4, 1.0, 1.0),
        (1.0, 2.0, 1.0),
        (0.5, 0.0, 0.0),
    ],
)
def test_snap_to_dim_steps(points, max_points, expected):
    assert snap_essay_points(points, max_points) == pytest.approx(expected)


def test_choice_group_is_coded_so_wrong_answers_do_not_penalize():
    from app.services.scan_scoring import classify_question_bucket

    assert classify_question_bucket("choice_group") == "open_coded"


def test_blok_subject_matches_dim_example():
    from app.services.scan_scoring import apply_weighted_linear

    params = get_rule("blok").formula_params_for("fenn_1")
    # 18 düzgün + 4 səhv qapalı, 3 kod, yazılı 1 + 1/2 + 0 → (17 + 3 + 3)·100/33 = 69.7
    nb = apply_weighted_linear(
        closed_earned=18,
        open_coded_earned=3,
        open_written_earned=1.5,
        wrong_closed_count=4,
        params=params,
    )
    assert nb == pytest.approx(69.7)


def test_blok_weights_follow_selected_group():
    from app.services.scan_scoring import blok_qebul_weights

    gc = get_rule("blok").formula_config()
    assert blok_qebul_weights(gc, 11) == {"fenn_1": 1.5, "fenn_2": 1.5, "fenn_3": 1.0}
    assert blok_qebul_weights(gc, 9) == {"fenn_1": 1.5, "fenn_2": 1.5, "fenn_3": 1.0}
    assert blok_qebul_weights({"subjects": gc["subjects"]}, 11) == {"fenn_1": 1.5, "fenn_2": 1.5, "fenn_3": 1.0}


def test_blok_weights_use_question_blocks_order():
    from app.services.scan_scoring import blok_qebul_weights

    gc = {
        "subjects": [{"code": "c"}, {"code": "a"}, {"code": "b"}],
        "question_blocks": [
            {"subject_code": "a", "from_q": 1, "to_q": 30},
            {"subject_code": "b", "from_q": 31, "to_q": 60},
            {"subject_code": "c", "from_q": 61, "to_q": 90},
        ],
    }
    assert blok_qebul_weights(gc, None) == {"a": 1.5, "b": 1.5, "c": 1.0}


def test_blok_guess_correction_divides_by_four():
    params = get_rule("blok").formula_params_for("fenn_1")
    assert params["guess_correction"] is True
    assert params["options_k"] == 4


def test_score_exam_blok_uses_group_weights_and_y_over_4():
    from types import SimpleNamespace

    from app.models.entities import AnswerKey
    from app.services.scan_scoring import score_exam

    from app.services.exam_scoring_profiles import exam_updates_from_rule

    rule = get_rule("blok")
    gc = exam_updates_from_rule(rule)["grading_config"]
    for s in gc["subjects"]:
        s["formula_params"] = {**s["formula_params"], "options_k": 5}
    exam = SimpleNamespace(
        id=1, negative_marking=False, negative_ratio=0.0, grading_config=gc, grading_policy={},
        exam_category="blok", grade_level=11,
    )
    kinds = {}
    for run in gc["kind_runs"]:
        for n in range(int(run["from_q"]), int(run["to_q"]) + 1):
            kinds[n] = run["qtype"]
    keys, detected = [], {}
    wrong = {1, 2, 3, 4}
    for n, kind in kinds.items():
        if kind == "essay":
            continue
        keys.append(AnswerKey(exam_id=1, question_id=None, question_number=n, correct_answer="A", points=1.0))
        detected[f"Q{n}"] = "B" if n in wrong else "A"
    essays = {n for n, k in kinds.items() if k == "essay"}
    score, mx, br = score_exam(
        detected, keys, exam,
        essay_grades={n: 1.0 for n in essays}, essay_question_numbers=essays,
        essay_max_points={n: 1.0 for n in essays}, question_types=kinds,
    )
    assert br["subject_titles"] == {"fenn_1": "Fənn I", "fenn_2": "Fənn II", "fenn_3": "Fənn III"}
    # Fənn I: (18 − 4/4 + 5 + 2·3)·100/33 = 84.8 → ·1.5; Fənn II 100·1.5; Fənn III 100·1
    assert mx == pytest.approx(400.0)
    assert score == pytest.approx(84.8 * 1.5 + 150 + 100)

    score_g, mx_g, br_g = score_exam(
        {**detected, "id_grp": "1", "id_alt": "K"}, keys, exam,
        essay_grades={n: 1.0 for n in essays}, essay_question_numbers=essays,
        essay_max_points={n: 1.0 for n in essays}, question_types=kinds,
    )
    assert mx_g == pytest.approx(400.0)
    assert score_g == pytest.approx(score)
    assert br_g["subject_titles"] == {"fenn_1": "Riyaziyyat", "fenn_2": "Fizika", "fenn_3": "Kimya"}


@pytest.mark.parametrize(
    ("group", "alt", "slug"),
    [
        ("I", "RK", "qebul_i"),
        ("I", "RI", "qebul_i_ri"),
        ("1", "informatika", "qebul_i_ri"),
        ("1", "K", "qebul_i"),
        ("1", "İ", "qebul_i_ri"),
        ("2", "", "qebul_ii"),
        ("III", "TC", "qebul_iii_tc"),
        ("3", "cografiya", "qebul_iii_tc"),
        ("3", "C", "qebul_iii_tc"),
        ("3", "S", "qebul_iii_dt"),
        ("III", "DT+TC", "qebul_iii_dt_tc"),
        ("4", "", "qebul_iv"),
        ("", "", None),
    ],
)
def test_qebul_slug_for_pick(group, alt, slug):
    from app.services.scan_scoring import qebul_slug_for_pick

    assert qebul_slug_for_pick(group, alt) == slug


def test_card_group_bubble_wins_over_exam_setting():
    from types import SimpleNamespace

    from app.services.exam_scoring_profiles import exam_updates_from_rule
    from app.services.scan_scoring import _subjects_meta, blok_pick_from_card, blok_subjects_meta

    gc = exam_updates_from_rule(get_rule("blok"))["grading_config"]
    exam = SimpleNamespace(grading_config=gc, exam_category="blok", grade_level=11)
    pick = blok_pick_from_card({"id_grp": "3", "id_alt": "C"})
    assert pick == {"group": "3", "altqrup": "C"}
    meta = blok_subjects_meta(exam, _subjects_meta(gc), pick)
    assert [meta[c]["weight"] for c in ("fenn_1", "fenn_2", "fenn_3")] == [1.5, 1.5, 1.0]
    assert all(meta[c]["formula_params"]["options_k"] == 4 for c in ("fenn_1", "fenn_2", "fenn_3"))
    assert blok_pick_from_card({"id_grp": ""}) is None


def test_non_blok_exam_is_untouched():
    from types import SimpleNamespace

    from app.services.scan_scoring import blok_subjects_meta

    meta = {"x": {"weight": 1.0, "formula_params": {"guess_correction": True, "options_k": 5}}}
    exam = SimpleNamespace(grading_config={}, exam_category="qebul", grade_level=11)
    assert blok_subjects_meta(exam, meta, {"group": "1"}) is meta
