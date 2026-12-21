import pytest

from app.services.essay_ai_grading import essay_steps, snap_essay_points
from app.services.exam_score_rules import get_rule
from app.services.exam_score_rules.common import essay_scale_for
from app.services.exam_scoring_profiles import exam_updates_from_rule


@pytest.mark.parametrize(
    ("slug", "tedris", "riyaz"),
    [("monitorinq_iv", (16, 30), (40, 57)), ("monitorinq_vi", (24, 25), (74, 75))],
)
def test_monitorinq_written_steps(slug, tedris, riyaz):
    rule = get_rule(slug)
    gc = exam_updates_from_rule(rule)["grading_config"]
    assert all(essay_scale_for(gc, q) == 1 for q in tedris)
    assert all(essay_scale_for(gc, q) == 1 for q in riyaz)
    # raw_point: hər tapşırıq 1 bal, çəkiyə şkala təsir etmir
    assert all(s["formula_params"]["open_written_coeff"] == 1.0 for s in gc["subjects"])


def test_scale_steps():
    assert essay_steps(1) == (0.0, 1.0)
    assert essay_steps(2) == (0.0, 0.5, 1.0)
    assert snap_essay_points(0.4, 1.0, 1) == 0.0
    assert snap_essay_points(0.6, 1.0, 1) == 1.0
    assert snap_essay_points(0.6, 1.0, 2) == 0.5
