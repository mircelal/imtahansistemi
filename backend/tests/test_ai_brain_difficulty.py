from app.services.ai_brain_difficulty import (
    TOPIC_MAX_PAGES,
    book_summary,
    build_metrics,
    difficulty_score,
    parse_analysis,
    text_metrics,
    topic_text,
)

EASY = "Ana evə gəldi. Uşaq oynayır. Pişik yatır. Hava isti idi. " * 20
HARD = (
    "Müxtəlifməxrəcli kəsrlərin toplanması zamanı əvvəlcə ən kiçik ortaq bölünən müəyyənləşdirilməli, "
    "sonra isə hər bir kəsrin surəti və məxrəci müvafiq əlavə vuruğa vurulmalı və nəticə ixtisar edilməlidir. "
) * 20


def test_text_metrics():
    m = text_metrics(EASY)
    assert m["words"] == 200 and m["sentence_len"] == 2.5 and m["long_ratio"] == 0
    h = text_metrics(HARD)
    assert h["sentence_len"] > 20 and h["long_ratio"] > 0.1
    assert text_metrics("")["words"] == 0


def test_parse_analysis_clamps_and_skips():
    concepts, tasks = parse_analysis(
        {"concepts": ["Kəsr", " ", "Məxrəc"], "tasks": [{"bloom": 9, "steps": 0}, {"bloom": "2"}, {"bloom": "x"}, "y"]}
    )
    assert concepts == ["Kəsr", "Məxrəc"]
    assert tasks == [(6, 1), (2, 1)]


def test_score_orders_easy_below_hard():
    easy = difficulty_score(build_metrics(EASY, ["a"], [(1, 1), (1, 1), (2, 1)]))
    hard = difficulty_score(build_metrics(HARD, ["a"] * 12, [(4, 5), (5, 6), (3, 4)]))
    assert 0 <= easy < 25 < 60 < hard <= 100


def test_short_text_scored_by_text_only():
    short = HARD[: HARD.index("edilməlidir.") + 12]
    m = build_metrics(short, [], [])
    assert m["words"] < 40
    assert m["bloom_avg"] is None and m["steps_avg"] is None
    assert difficulty_score(m) > 60


def test_book_summary_weighted():
    a = build_metrics(EASY, ["a"], [(1, 1)])
    b = build_metrics(HARD, ["a"], [(4, 4), (5, 5)])
    s = book_summary([(10.0, a), (90.0, b)])
    assert s["topics"] == 2 and s["bloom"] == [1, 0, 0, 1, 1, 0]
    assert s["bloom_avg"] == round(10 / 3, 2)
    assert 10 < s["difficulty"] < 90


def test_topic_text_caps_pages():
    pages = {p: f"s{p}" for p in range(1, 100)}
    t = topic_text(pages, 5, 80)
    assert t.split("\n")[0] == "s5" and t.split("\n")[-1] == f"s{5 + TOPIC_MAX_PAGES - 1}"
    assert topic_text(pages, 7, None) == "s7"
