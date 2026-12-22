from collections import Counter

import pytest

from app.models.entities import AiBrainSetItem
from app.services.ai_brain_sets import (
    DEFAULT_SHARES,
    build_plan,
    format_catalog,
    format_sections,
    judge,
    make_batches,
    norm_item_answer,
    parse_generated,
    split_counts,
)


def test_format_sections_follow_score_rules():
    iv = format_sections("monitorinq_iv")
    assert sum(len(s.numbers) for s in iv) == 60
    assert [(s.from_q, s.qtype) for s in iv if s.qtype != "mcq"] == [(16, "essay"), (30, "essay"), (40, "essay"), (57, "essay"), (58, "grid_in")]
    assert {s.subject for s in iv} == {"ana_dili", "riyaziyyat"}
    vi = format_sections("monitorinq_vi")
    assert sum(len(s.numbers) for s in vi) == 75
    assert all(s.subject == "tebiet" and s.multi for s in vi if 26 <= s.from_q <= 50)
    assert [c["slug"] for c in format_catalog()] == ["monitorinq_iv", "monitorinq_vi", "serbest"]


def test_serbest_sections_and_limit():
    secs = format_sections("serbest", [{"code": "r", "subject": "riyaziyyat", "count": 30}, {"code": "t", "count": 0}, {"code": "a", "count": 20}])
    assert [(s.code, s.from_q, s.to_q) for s in secs] == [("r", 1, 30), ("a", 31, 50)]
    with pytest.raises(ValueError):
        format_sections("serbest", [{"code": "x", "count": 101}])


def test_split_counts():
    assert split_counts(10, [30, 50, 20]) == [3, 5, 2]
    assert split_counts(7, [1, 1, 1]) == [3, 2, 2]
    assert split_counts(5, [0, 0]) == [0, 0]


def test_build_plan_targets_topics_origins():
    plan = build_plan(format_sections("monitorinq_iv"), {"riyaz": {"mix": [50, 50, 0], "topics": [(7, "Kəsrlər", 3), (8, "Bucaqlar", 1)]}}, DEFAULT_SHARES, seed=3)
    assert [r["number"] for r in plan] == list(range(1, 61))
    riyaz = [r for r in plan if r["section"] == "riyaz"]
    assert "hard" not in {r["target"] for r in riyaz}
    topics = Counter(r["topic_id"] for r in riyaz)
    assert set(topics) == {7, 8} and topics[7] > 2 * topics[8]
    assert all(r["origin"] == "ai" for r in plan if r["qtype"] == "essay")
    run = [r["target"] for r in plan if 41 <= r["number"] <= 56]
    assert run == sorted(run, key=["easy", "medium", "hard"].index)
    assert any(r["want_image"] for r in riyaz)
    groups = Counter(r["group_no"] for r in plan if r["group_no"])
    assert groups and all(c in (4, 5) for c in groups.values())
    assert all(r["origin"] == "ai" for r in plan if r["group_no"])


def test_plan_multi_slots_never_reuse_old_questions():
    plan = build_plan(format_sections("monitorinq_vi"), {}, {"bank": 50, "variant": 50}, seed=1)
    assert all(r["origin"] == "ai" for r in plan if r["multi"])


def test_norm_and_judge():
    assert norm_item_answer("mcq", True, "C, A") == "AC"
    assert norm_item_answer("mcq", False, "b) 12") == "B"
    assert norm_item_answer("grid_in", False, "Cavab: 45") == "45"
    four = [{"key": k, "text": k} for k in "ABCD"]
    assert judge("mcq", False, four, "A", "A") == ("draft", None)
    assert judge("mcq", False, four, "A", "B")[0] == "flagged"
    assert judge("mcq", False, four[:2], "A", "A") == ("flagged", "Variantlar natamamdır")
    assert judge("grid_in", False, [], "4.5", "4.5")[0] == "flagged"
    assert judge("essay", False, [], None, None) == ("draft", None)


def test_parse_generated():
    raw = {"passage": "Mətn", "items": [{"n": "3", "stem": "S", "choices": [{"key": "a", "text": "1"}, {"text": ""}], "answer": "A", "bloom": 9}, {"n": "x"}]}
    got, passage = parse_generated(raw)
    assert passage == "Mətn" and list(got) == [3]
    assert got[3]["choices"] == [{"key": "A", "text": "1"}] and got[3]["bloom"] == 6


def test_generate_and_check_flow(monkeypatch):
    import asyncio
    import json

    from app.models.entities import AiBrainSet
    from app.services import ai_brain_sets as m

    gen = {
        "passage": "Bir gün ...",
        "items": [
            {"n": 1, "stem": "2+2=?", "choices": [{"key": k, "text": t} for k, t in zip("ABCDE", "34567")], "answer": "B", "explanation": "2+2=4", "bloom": 1, "steps": 1},
            {"n": 2, "stem": "Doğru fikirlər?", "choices": [{"key": k, "text": k} for k in "ABCDE"], "answer": "A,C", "bloom": 3, "steps": 2},
            {"n": 3, "stem": "Mətn haqqında yaz", "answer": "Nümunə", "explanation": "1 bal: əsas fikir"},
        ],
    }
    check = {"answers": [{"n": 1, "answer": "B"}, {"n": 2, "answer": "AD"}]}
    calls = []

    async def fake_chat(db, messages, *, max_tokens):
        calls.append(messages)
        return json.dumps(gen if len(calls) == 1 else check), 0.01

    async def no_text(db, ctx, topic_id):
        return ""

    async def no_examples(db, ctx, it):
        return []

    monkeypatch.setattr(m, "claude_chat", fake_chat)
    monkeypatch.setattr(m, "_topic_text", no_text)
    monkeypatch.setattr(m, "_examples", no_examples)
    ctx = m._Ctx(AiBrainSet(sector="az", grade_level=4, config={}))
    base = dict(section="s", subject="ana_dili", target="easy", origin="ai", group_no=1, want_image=False, status="pending", topic_id=None, topic_title=None, passage=None)
    batch = [
        AiBrainSetItem(number=1, qtype="mcq", multi=False, **base),
        AiBrainSetItem(number=2, qtype="mcq", multi=True, **base),
        AiBrainSetItem(number=3, qtype="essay", multi=False, **base),
    ]
    cost = asyncio.run(m._generate(None, ctx, batch, None, None))
    cost += asyncio.run(m._check(None, ctx, batch, None))
    assert round(cost, 2) == 0.02
    assert "passage" in calls[0][0]["content"] and "[multi]" in calls[0][0]["content"] and "[essay]" in calls[0][0]["content"]
    assert "Bir gün" in calls[1][1]["content"]
    assert [b.status for b in batch] == ["draft", "flagged", "draft"]
    assert batch[1].answer_1 == "AC" and batch[1].answer_2 == "AD"
    assert batch[2].options["model_answer"] == "Nümunə" and batch[2].options["choices"] == []
    assert all(b.passage == "Bir gün ..." for b in batch)
    assert batch[0].difficulty == 0.0


def test_make_batches_groups_and_images():
    def it(n, **kw):
        base = dict(number=n, section="s", topic_id=1, qtype="mcq", multi=False, origin="ai", group_no=None, want_image=False)
        base.update(kw)
        return AiBrainSetItem(**base)

    items = [it(n) for n in range(1, 8)] + [it(8, want_image=True), it(9, group_no=1), it(10, group_no=1, qtype="essay")]
    batches = make_batches(items)
    sizes = sorted(len(b) for b in batches)
    assert sizes == [1, 2, 2, 5]
    assert [b[0].number for b in batches] == sorted(b[0].number for b in batches)
