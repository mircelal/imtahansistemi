"""Fənn sırası dəyişəndə nömrə, kitabça bölməsi və kart eyni xəritədə qalır."""

from app.services.exam_score_rules import get_rule
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.subject_order import (
    align_open_blocks_to_kinds,
    apply_kind_runs,
    apply_order_to_sheet_config,
    apply_subject_order,
    question_remap,
)


def _buraxilis_9():
    rule = get_rule("buraxilis_9")
    assert rule is not None
    return exam_updates_from_rule(rule)["grading_config"]


def test_same_order_is_untouched():
    gc = _buraxilis_9()
    out = apply_subject_order(gc, ["az_dil", "riyaz", "xarici"])
    assert out["question_blocks"] == gc["question_blocks"]
    assert "subject_order_custom" not in out


def test_reorder_keeps_subject_shape_and_booklet_kinds():
    gc = _buraxilis_9()
    out = apply_subject_order(gc, ["riyaz", "az_dil", "xarici"])
    blocks = out["question_blocks"]
    assert [(b["subject_code"], b["from_q"], b["to_q"]) for b in blocks] == [
        ("riyaz", 1, 25),
        ("az_dil", 26, 55),
        ("xarici", 56, 81),
    ]
    assert out["subject_order_custom"] is True
    sections = out["booklet_sections"]
    math_essay = [s for s in sections if s["subject_code"] == "riyaz" and s["qtype"] == "essay"]
    assert any(s["from_q"] == 15 and s["to_q"] == 16 for s in math_essay)
    assert any(s["from_q"] == 25 and s["to_q"] == 25 for s in math_essay)
    az_closed = [s for s in sections if s["subject_code"] == "az_dil" and s["qtype"] == "mcq"]
    assert any(s["from_q"] == 26 and s["to_q"] == 28 for s in az_closed)
    az_parts = [s for s in sections if s["subject_code"] == "az_dil" and s["qtype"] == "choice_group"]
    assert any(s["from_q"] == 29 and s["to_q"] == 29 for s in az_parts)
    covered = []
    for sec in sections:
        covered.extend(range(sec["from_q"], sec["to_q"] + 1))
    assert sorted(covered) == list(range(1, 82))
    priorities = {s["code"]: s["priority"] for s in out["subjects"]}
    assert priorities["riyaz"] == 1
    assert priorities["az_dil"] == 2


def test_question_remap_roundtrip():
    gc = _buraxilis_9()
    moved = apply_subject_order(gc, ["riyaz", "az_dil", "xarici"])
    forward = question_remap(gc["question_blocks"], moved["question_blocks"])
    back = question_remap(moved["question_blocks"], gc["question_blocks"])
    assert forward[31] == 1
    assert forward[1] == 26
    assert back[forward[45]] == 45


def test_sheet_sections_follow_new_order():
    gc = _buraxilis_9()
    moved = apply_subject_order(gc, ["riyaz", "az_dil", "xarici"])
    cfg = apply_order_to_sheet_config(
        {
            "question_count": 81,
            "columns_count": 2,
            "open_blocks": [{"kind": "grid_in", "question_number": 12, "x_mm": 20, "y_mm": 80}],
            "mcq_sections": [{"title": "Köhnə", "from_q": 1, "to_q": 81}],
        },
        moved,
    )
    assert cfg["open_blocks"][0]["question_number"] == 37
    assert cfg["open_blocks"][0]["origin_question_number"] == 12
    again = apply_order_to_sheet_config(cfg, moved)
    assert again["open_blocks"][0]["question_number"] == 37
    titles = [s["title"] for s in cfg["mcq_sections"]]
    assert titles[0].startswith("Riyaziyyat")
    assert any(s["from_q"] == 1 for s in cfg["mcq_sections"])
    assert all(not (s["from_q"] <= 37 <= s["to_q"]) for s in cfg["mcq_sections"])


def test_kind_run_changes_booklet_type_and_sheet_zone():
    gc = _buraxilis_9()
    runs = []
    for sec in gc["booklet_sections"]:
        runs.append({"from_q": sec["from_q"], "to_q": sec["to_q"], "qtype": sec["qtype"]})
    # 12-ci sual kod idi — yazılı olsun
    for run in runs:
        if run["from_q"] <= 12 <= run["to_q"] and run["qtype"] == "grid_in":
            run["qtype"] = "essay"
    out = apply_kind_runs(gc, runs)
    hit = [s for s in out["booklet_sections"] if s["from_q"] <= 12 <= s["to_q"]]
    assert hit and hit[0]["qtype"] == "essay"
    assert "yazılı" in hit[0]["title"]
    covered = []
    for sec in out["booklet_sections"]:
        covered.extend(range(sec["from_q"], sec["to_q"] + 1))
    assert sorted(covered) == list(range(1, 82))
    sheet = align_open_blocks_to_kinds(
        {"open_blocks": [{"kind": "grid_in", "question_number": 12, "x_mm": 10, "y_mm": 20}]},
        out,
    )
    assert sheet["open_blocks"][0]["kind"] == "essay"
    assert sheet["open_blocks"][0]["x_mm"] == 10


def test_kind_runs_reject_a_gap():
    gc = _buraxilis_9()
    try:
        apply_kind_runs(gc, [{"from_q": 1, "to_q": 10, "qtype": "mcq"}])
    except ValueError as exc:
        assert "Çatışmayan" in str(exc)
    else:
        raise AssertionError("gap should fail")
