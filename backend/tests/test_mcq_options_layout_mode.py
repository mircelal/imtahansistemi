from app.services.dim_sheet_layout import mcq_options_horizontal
from app.services.mcq_sections import prepare_mcq_grid_blocks


def test_horizontal_layout_ignored_when_sections_exist():
    cfg = {
        "mcq_options_layout": "horizontal",
        "mcq_sections": [{"title": "A", "from_q": 1, "to_q": 10, "columns_count": 2}],
    }
    assert mcq_options_horizontal(cfg) is False


def test_horizontal_layout_honored_without_sections():
    assert mcq_options_horizontal({"mcq_options_layout": "horizontal"}) is True
    assert mcq_options_horizontal({"mcq_options_layout": "vertical"}) is False
    assert mcq_options_horizontal({}) is False


def test_sections_blocks_same_for_vertical_and_legacy_horizontal():
    base = {
        "question_count": 30,
        "columns_count": 2,
        "options_per_question": 5,
        "mcq_auto_fit": True,
        "mcq_sections": [
            {"title": "A", "from_q": 1, "to_q": 15, "columns_count": 2},
            {"title": "B", "from_q": 16, "to_q": 30, "columns_count": 2},
        ],
    }
    v = prepare_mcq_grid_blocks(210, 297, {**base, "mcq_options_layout": "vertical"}, 60, 19)
    h = prepare_mcq_grid_blocks(210, 297, {**base, "mcq_options_layout": "horizontal"}, 60, 19)
    assert len(v[0]) == len(h[0])
    assert v[3] == h[3]  # eyni balon Ø
