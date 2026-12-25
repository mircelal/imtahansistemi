from collections import Counter

import pytest

from app.models.entities import AiBrainSetItem
from app.services.ai_brain_sets import (
    DEFAULT_SHARES,
    build_plan,
    lang_rule,
    bank_sources,
    card_sources,
    format_catalog,
    format_sections,
    judge,
    make_batches,
    norm_item_answer,
    parse_generated,
    split_counts,
)


def test_russian_subject_is_written_fully_in_russian():
    assert "tam rus dilində" in lang_rule("az", "rus_dili")
    assert "ingilis" in lang_rule("az", "ingilis")
    assert "Azərbaycan" in lang_rule("az", "ana_dili")


def test_fixed_format_keeps_edited_number_range():
    runs = [{"from_q": 1, "to_q": 81, "qtype": "mcq"}]
    secs = format_sections("buraxilis_9", [{"code": "xarici", "from_q": 1, "to_q": 26}, {"code": "az_dil", "from_q": 1, "to_q": 26}], runs)
    assert sum(len(s.numbers) for s in secs if s.code in ("xarici", "az_dil")) == 52
    assert {s.code for s in secs if s.from_q == 1 and s.to_q >= 1} >= {"xarici", "az_dil"}


def test_free_sections_keep_same_numbers_for_two_languages():
    secs = format_sections(
        "serbest",
        [
            {"code": "en", "title": "İngilis", "subject": "ingilis", "from_q": 1, "to_q": 30, "count": 30},
            {"code": "ru", "title": "Rus", "subject": "rus_dili", "from_q": 1, "to_q": 30, "count": 30},
            {"code": "az", "title": "Azərbaycan", "subject": "ana_dili", "from_q": 31, "to_q": 50, "count": 20},
        ],
    )
    assert [(s.code, s.from_q, s.to_q) for s in secs] == [("en", 1, 30), ("ru", 1, 30), ("az", 31, 50)]


def test_format_sections_follow_score_rules():
    iv = format_sections("monitorinq_iv")
    assert sum(len(s.numbers) for s in iv) == 60
    assert [(s.from_q, s.qtype) for s in iv if s.qtype != "mcq"] == [(16, "essay"), (30, "essay"), (40, "essay"), (57, "essay"), (58, "grid_in")]
    assert {s.subject for s in iv} == {"ana_dili", "riyaziyyat"}
    vi = format_sections("monitorinq_vi")
    assert sum(len(s.numbers) for s in vi) == 75
    assert all(s.subject == "tebiet" and s.multi for s in vi if 26 <= s.from_q <= 50)
    cat = format_catalog()
    assert [c["slug"] for c in cat] == ["buraxilis_9", "buraxilis_10_11", "blok", "monitorinq_iv", "monitorinq_vi", "serbest_1", "serbest_2", "serbest_3", "serbest_4"]
    assert all(c["available"] for c in cat)
    assert [c["free"] for c in cat] == [False] * 5 + [True] * 4
    assert [c["pick_subjects"] for c in cat[:3]] == [False, False, True]
    assert cat[1]["grades"] == [10, 11] and cat[0]["question_count"] == cat[1]["question_count"] == 81 and cat[2]["question_count"] == 90


def test_buraxilis_and_blok_sections():
    b9 = format_sections("buraxilis_9")
    assert sum(len(s.numbers) for s in b9) == 81
    q4 = next(s for s in b9 if s.from_q == 4)
    assert (q4.qtype, q4.parts, q4.letters, q4.subject) == ("choice_group", 4, 2, "ingilis")
    assert {s.subject for s in format_sections("buraxilis_10_11")} == {"ingilis", "ana_dili", "riyaziyyat"}
    custom = [{"code": "fenn_1", "subject": "fizika", "title": "Fizika"}, {"code": "fenn_2", "subject": "riyaziyyat"}]
    blok = format_sections("blok", custom)
    assert sum(len(s.numbers) for s in blok) == 90
    assert {s.subject for s in blok if s.code == "fenn_1"} == {"fizika"} and {s.subject for s in blok if s.code == "fenn_3"} == {None}
    q27 = next(s for s in blok if s.from_q == 27)
    assert (q27.qtype, q27.parts, q27.letters, q27.title) == ("choice_group", 3, 5, "Fizika")
    plan = build_plan(blok, {}, DEFAULT_SHARES, seed=1)
    assert plan[26]["options"] == {"parts": 3, "letters": 5}


def test_serbest_sections_and_limit():
    secs = format_sections("serbest", [{"code": "r", "subject": "riyaziyyat", "count": 30}, {"code": "t", "count": 0}, {"code": "a", "count": 20}])
    assert [(s.code, s.from_q, s.to_q) for s in secs] == [("r", 1, 30), ("a", 31, 50)]
    with pytest.raises(ValueError):
        format_sections("serbest", [{"code": "x", "count": 101}])


def test_kind_runs_build_structure():
    custom = [{"code": "r", "subject": "riyaziyyat", "count": 15}, {"code": "a", "subject": "ana_dili", "count": 5}]
    runs = [
        {"from_q": 1, "to_q": 3, "qtype": "mcq"},
        {"from_q": 4, "to_q": 4, "qtype": "choice_group", "parts": 4, "choices": 2},
        {"from_q": 5, "to_q": 12, "qtype": "mcq"},
        {"from_q": 13, "to_q": 15, "qtype": "grid_in", "rows": 1},
        {"from_q": 16, "to_q": 19, "qtype": "mcq"},
        {"from_q": 20, "to_q": 20, "qtype": "essay", "lines": 9},
    ]
    secs = format_sections("serbest_2", custom, runs)
    assert [(s.code, s.from_q, s.to_q, s.qtype) for s in secs] == [
        ("r", 1, 3, "mcq"), ("r", 4, 4, "choice_group"), ("r", 5, 12, "mcq"), ("r", 13, 15, "grid_in"), ("a", 16, 19, "mcq"), ("a", 20, 20, "essay")
    ]
    assert (secs[1].parts, secs[1].letters) == (4, 2)
    plan = build_plan(secs, {}, DEFAULT_SHARES, seed=1)
    assert [r["number"] for r in plan] == list(range(1, 21))
    assert plan[3]["options"] == {"parts": 4, "letters": 2} and plan[3]["origin"] == "ai"
    with pytest.raises(ValueError):
        format_sections("serbest_1", custom, runs[:-1])
    vi = format_sections("monitorinq_vi", None, [{"from_q": 1, "to_q": 75, "qtype": "mcq"}])
    assert [(s.from_q, s.to_q, s.multi) for s in vi] == [(1, 25, False), (26, 50, True), (51, 75, False)]


def test_choice_group_answers_and_bank():
    from app.services.ai_brain_set_outputs import bank_qtype, item_bank_options, item_stem_html

    assert norm_item_answer("choice_group", False, "a, b, a, a") == "ABAA"
    bands = [{"key": str(i), "text": f"Bənd {i}"} for i in range(1, 5)]
    assert judge("choice_group", False, bands, "ABAA", "ABAA") == ("draft", None)
    assert judge("choice_group", False, bands, "ABA", "ABA")[0] == "flagged"
    it = AiBrainSetItem(qtype="choice_group", multi=False, stem="Doğru (A) və ya yanlış (B)?", passage=None, image_url=None,
                        options={"choices": bands, "correct_key": "ABAA", "parts": 4, "letters": 2})
    assert bank_qtype(it).value == "grid_in"
    assert item_bank_options(it) == {"answer_length": 4, "alphabet": "choice_2", "correct_key": "ABAA"}
    assert "1) Bənd 1" in item_stem_html(it)


def test_split_counts():
    assert split_counts(10, [30, 50, 20]) == [3, 5, 2]
    assert split_counts(7, [1, 1, 1]) == [3, 2, 2]
    assert split_counts(5, [0, 0]) == [0, 0]


def test_plan_follows_topic_bloom_and_steps():
    topics = [
        (7, "Kəsrlər", 1, {"bloom": [0, 0, 12, 0, 0, 0], "steps_avg": 3, "sentence_len": 8.5, "concept_density": 12}),
        (8, "Bucaqlar", 1, {"bloom": [12, 0, 0, 0, 0, 0], "steps_avg": 1, "sentence_len": 6, "concept_density": 3}),
    ]
    secs = format_sections("serbest", [{"code": "r", "subject": "riyaziyyat", "count": 24}])
    plan = build_plan(secs, {"r": {"mix": [50, 0, 50], "topics": topics}}, {"bank": 0, "variant": 0}, seed=2)
    blooms = Counter((r.get("options") or {}).get("bloom_target") for r in plan)
    assert blooms[1] == 12 and blooms[3] == 12
    assert all((r.get("options") or {}).get("bloom_target") == (3 if r["topic_id"] == 7 else 1) for r in plan)
    easy = next(r for r in plan if r["topic_id"] == 7 and r["target"] == "easy")
    hard = next(r for r in plan if r["topic_id"] == 7 and r["target"] == "hard")
    assert easy["options"]["steps_target"] == 2 and hard["options"]["steps_target"] == 4
    assert easy["options"]["sentence_len"] == 8.5 and easy["options"]["concept_density"] == 12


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


def _done_items():
    from app.models.entities import AiBrainSet

    s = AiBrainSet(id=1, title="Sınaq", sector="az", grade_level=4, config={"subjects": [{"code": "r", "title": "Riyaziyyat"}]})
    common = dict(section="r", subject="riyaziyyat", target="easy", origin="ai", topic_title="Kəsrlər", source_page=12, bloom=2, steps=1, difficulty=12.5, image_url=None)
    items = [
        AiBrainSetItem(id=10, number=1, qtype="mcq", multi=False, group_no=None, passage=None, stem="2+2=?", status="approved", explanation="2+2=4",
                       options={"choices": [{"key": k, "text": t} for k, t in zip("ABCDE", "34567")], "correct_key": "B"}, **common),
        AiBrainSetItem(id=11, number=2, qtype="mcq", multi=True, group_no=1, passage="Bir gün…", stem="Doğru fikirlər?", status="draft", explanation=None,
                       options={"choices": [{"key": k, "text": k} for k in "ABCDE"], "correct_key": "AC"}, **common),
        AiBrainSetItem(id=12, number=3, qtype="grid_in", multi=False, group_no=None, passage=None, stem="5·8=?", status="flagged", explanation="40",
                       options={"choices": [], "correct_key": "40"}, **common),
        AiBrainSetItem(id=13, number=4, qtype="essay", multi=False, group_no=None, passage=None, stem="Yaz", status="rejected", explanation="1 bal",
                       options={"choices": [], "correct_key": None, "model_answer": "Nümunə"}, **common),
    ]
    return s, items


def test_outputs_docx_xlsx_roundtrip():
    import io

    import docx

    from app.services.ai_brain_set_outputs import build_docx, build_xlsx, item_bank_options, item_stem_html, output_items, parse_xlsx

    s, items = _done_items()
    assert [it.number for it in output_items(items)] == [1, 2, 3]
    assert [it.number for it in output_items(items, only_approved=True)] == [1]
    out = output_items(items)
    student = "\n".join(p.text for p in docx.Document(io.BytesIO(build_docx(s, out, {}, teacher=False))).paragraphs)
    teacher_doc = docx.Document(io.BytesIO(build_docx(s, out, {}, teacher=True)))
    teacher = "\n".join(p.text for p in teacher_doc.paragraphs)
    assert "2+2=?" in student and "Cavab: B" not in student and "Bir gün" in student
    assert "Cavab: B" in teacher and "İzah: 2+2=4" in teacher and "Kəsrlər, s. 12" in teacher
    key_cells = [c.text for row in teacher_doc.tables[0].rows for c in row.cells]
    assert "2. AC" in key_cells and "3. 40" in key_cells
    rows = parse_xlsx(build_xlsx(s, out))
    assert [r["id"] for r in rows] == [10, 11, 12]
    assert rows[0]["choices"]["B"] == "4" and rows[0]["answer"] == "B" and rows[2]["answer"] == "40"
    assert item_bank_options(out[1])["correct_key"] == "AC"
    assert item_bank_options(out[2]) == {"answer_length": 2, "alphabet": "digits", "correct_key": "40"}
    assert "passage" in item_stem_html(out[1])


def test_sample_analysis_measures_and_summarizes():
    from app.services.ai_brain_sample_analysis import measure, mix_for, summarize

    m = measure("2 + 2 neçədir?\nA) 3\nB) 4\nC) 5")
    assert m["chars"] > 10 and m["words"] >= 4 and m["symbols"] >= 3 and m["choices"] == 3
    rows = [
        {"number": 1, "kind": "mcq", "analysis": {"chars": 40, "words": 8, "symbols": 4, "difficulty": "easy", "reason": "bir addım", "distractor": 2, "features": ["formula"]}},
        {"number": 2, "kind": "mcq", "analysis": {"chars": 120, "words": 20, "symbols": 9, "difficulty": "hard", "reason": "dörd addım", "distractor": 4, "features": ["scheme"]}},
    ]
    s = summarize(rows)
    assert s["chars"] == 160 and s["difficulty"]["easy"] == 50 and s["difficulty"]["hard"] == 50
    assert s["features"]["scheme"] == 50 and s["hardest"]["number"] == 2 and s["avg_distractor"] == 3.0

    class Q:
        def __init__(self, number, difficulty):
            self.number = number
            self.analysis = {"difficulty": difficulty}

    assert mix_for([Q(1, "easy"), Q(2, "hard")], [1, 2]) == [50, 0, 50]


def test_sample_pdf_design_follows_uploaded_layout():
    from pathlib import Path

    from app.services.ai_brain_sample_design import header_for, sample_pdf_design
    from app.services.ai_brain_set_outputs import build_set_html

    grade1 = Path(r"C:\Users\Admin™\OneDrive\Desktop\nümunələr\1-ci sinif sinaq 2.pdf")
    grade4 = Path(r"C:\Users\Admin™\OneDrive\Downloads\4cu sinif monitorinq sınaq.cdr.pdf")
    if not grade1.is_file() or not grade4.is_file():
        return
    d1 = sample_pdf_design(grade1.read_bytes())
    d4 = sample_pdf_design(grade4.read_bytes())
    assert d1["columns"] == 2 and d4["columns"] == 1
    assert header_for(d1, "Azərbaycan dili").startswith("data:image/png")
    assert "riyaziyyat" in d1["headers"] and d1["footer"].startswith("data:image/png")
    s, items = _done_items()
    html = build_set_html(s, items, {}, kind="student", design=d1)
    assert 'class="sheet cols2"' in html and "2+2=?" in html and "— Qapalı" not in html


def test_set_html_kinds_and_plain_key():
    from app.services.ai_brain_set_outputs import build_set_html, output_items, plain_key

    s, items = _done_items()
    out = output_items(items)
    student = build_set_html(s, out, {}, kind="student")
    teacher = build_set_html(s, out, {}, kind="teacher")
    key = build_set_html(s, out, {}, kind="key")
    assert "2+2=?" in student and "Bir gün" in student and "Cavab:" in student and "Cavab: B" not in student
    assert "Cavab: B" in teacher and "Kəsrlər, s. 12" in teacher and 'class="key"' in teacher
    assert "<b>2.</b> AC" in key and "2+2=?" not in key
    assert plain_key("<p>Salam,&nbsp;  <b>Dünya</b></p>") == plain_key("salam, dünya")


def test_plan_order_topic_and_mixed():
    cfg = {"riyaz": {"mix": [40, 40, 20], "topics": [(1, "A", 1), (2, "B", 1)]}}
    secs = format_sections("monitorinq_iv")
    by_topic = [r for r in build_plan(secs, cfg, {}, seed=5, order="topic") if 41 <= r["number"] <= 56]
    keys = [(r["topic_id"], ["easy", "medium", "hard"].index(r["target"])) for r in by_topic]
    assert keys == sorted(keys) and {k[0] for k in keys} == {1, 2}
    mixed = [r["target"] for r in build_plan(secs, cfg, {}, seed=5, order="mixed") if 41 <= r["number"] <= 56]
    assert Counter(mixed) == Counter(r["target"] for r in by_topic) and mixed != sorted(mixed, key=["easy", "medium", "hard"].index)


def test_brain_block_asks_for_a_new_question():
    from app.models.entities import AiBrainMemory
    from app.services.ai_brain_sets import brain_block

    text = brain_block([AiBrainMemory(stem="2+2 neçədir?", answer="B", explanation="2+2=4", topic_title="Toplama", target="easy", sector="az", grade_level=4, qtype="mcq")])
    assert "köçürmə" in text and "2+2 neçədir?" in text and "Cavab: B" in text


def test_make_batches_groups_and_images():
    def it(n, **kw):
        base = dict(number=n, section="s", topic_id=1, qtype="mcq", multi=False, origin="ai", group_no=None, want_image=False)
        base.update(kw)
        return AiBrainSetItem(**base)

    items = [it(n) for n in range(1, 8)] + [it(8, want_image=True), it(9, group_no=1), it(10, group_no=1, qtype="essay")]
    items += [it(n, group_no=2) for n in range(11, 18)]
    batches = make_batches(items)
    sizes = sorted(len(b) for b in batches)
    assert sizes == [1, 2, 2, 2, 5, 5]
    assert [b[0].number for b in batches] == sorted(b[0].number for b in batches)
    passage_batches = [b for b in batches if b[0].group_no == 2]
    assert [len(b) for b in passage_batches] == [5, 2]
    split = make_batches([it(1, group_no=1), it(1, section="b", group_no=1)])
    assert len(split) == 2 and {b[0].section for b in split} == {"s", "b"}


def test_old_questions_respect_picked_tests():
    from app.models.entities import AiBrainSet
    from app.services.ai_brain_sets import _Ctx, _old_questions

    s = AiBrainSet(id=1, title="t", format="buraxilis_9", sector="az", grade_level=9,
                   config={"subjects": [{"code": "riy", "test_ids": [7, 8]}, {"code": "ana"}]})
    ctx = _Ctx(s)
    picked = str(_old_questions(ctx, AiBrainSetItem(section="riy", subject="riyaziyyat", qtype="mcq"), in_bank=True).compile())
    assert "ai_brain_tests.id IN" in picked and "bank_question_id IS NOT NULL" not in picked and "grade_level" not in picked
    auto = str(_old_questions(ctx, AiBrainSetItem(section="ana", subject="ana_dili", qtype="mcq"), in_bank=True).compile())
    assert "bank_question_id IS NOT NULL" in auto and "grade_level" in auto


def test_plan_images_per_subject_count():
    secs = format_sections("monitorinq_iv")
    codes = {s.code for s in secs}
    cfg = {c: {"images": 3 if s == "riyaziyyat" else 2} for c, s in {x.code: x.subject for x in secs}.items()}
    plan = build_plan(secs, cfg, {"bank": 0, "variant": 0, "image": 50}, seed=2)
    by = Counter(r["subject"] for r in plan if r["want_image"])
    assert by["riyaziyyat"] == 3 and by["ana_dili"] == 2 and len(codes) >= 2
    none = build_plan(secs, {c: {"images": 0} for c in codes}, {"image": 50}, seed=2)
    assert not any(r["want_image"] for r in none)


def test_card_queries_filter_source():
    from sqlalchemy import func
    from sqlalchemy.dialects import postgresql

    from app.models.entities import AiBrainTest, AiBrainTestQuestion
    from app.services.ai_brain_sets import book_questions, exam_questions, test_assets

    subj = func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject)
    exam = str(exam_questions("az", "blok", 9).with_only_columns(subj, func.count()).group_by(subj).compile(dialect=postgresql.dialect()))
    assert "JOIN ai_brain_tests" in exam and "ai_brain_tests.format" in exam and "ai_brain_tests.grade_level" in exam
    book = str(book_questions("az", None, 4, exclude_set=7).compile(dialect=postgresql.dialect()))
    assert "JOIN ai_brain_sets" in book and "ai_brain_sets.format" not in book and "bank_question_id IS NOT NULL" in book
    free = str(exam_questions("az", "serbest_1", 4).compile(dialect=postgresql.dialect()))
    assert "ai_brain_tests.format IS NULL" in free
    assets = str(test_assets("ru", 5, "ingilis", "passage").compile(dialect=postgresql.dialect()))
    assert "ai_brain_assets.test_id" in assets and "ai_brain_assets.subject" in assets


def test_parse_test_classes_subject_fallback():
    from app.services.ai_brain_test_assets import parse_test_classes

    raw = {"items": [{"n": 1, "category": "diagram", "subject": "riyaziyyat", "description": "Üçbucaq"}, {"n": 2, "category": "xyz", "subject": "kimya"}]}
    got = parse_test_classes(raw, 3, ["ana_dili", "riyaziyyat"])
    assert got[0] == ("diagram", "riyaziyyat", "Üçbucaq")
    assert got[1] == ("other", "ana_dili", "")
    assert got[2] == (None, "ana_dili", "")


def test_sample_layout_and_plan_follow_sample():
    import fitz

    from app.services.ai_brain_samples import sample_layout

    # PDF mətni kimi: sual, sonra nömrə; təlimat mətndən əvvəl.
    full = "Mətni oxuyun. 4-16-cı sualları cavablandırın.\n...\nMətni oxuyun.17-30-cu sualları cavablandırın."
    texts = {
        1: "Şəklə uyğun sözü seçin. A) dərzi B) dənizçi C) dülgər D) dəmirçi",
        4: "Palıd özünü nə üçün üstün hesab edirdi? A) a B) b C) c D) d",
        31: "Mərtəbə vahidi? A) a B) b C) c D) d",
        38: "Diaqramda məbləğ göstərilmişdir. A) a B) b C) c D) d",
    }
    kinds = {1: "mcq", 4: "mcq", 16: "essay", 25: "multi", 58: "grid_in"}
    lay = sample_layout(texts, full, kinds)
    assert lay["passages"] == [[4, 16], [17, 30]]
    assert lay["images"] == [1, 38]
    assert lay["choices"] == {"1": 4, "4": 4, "31": 4, "38": 4}
    assert lay["types"]["16"] == {"qtype": "essay"} and lay["types"]["25"] == {"qtype": "mcq", "multi": True}
    assert lay["types"]["58"] == {"qtype": "grid_in"} and "31" not in lay["types"]
    assert fitz is not None

    secs = format_sections("monitorinq_iv")
    cards = {"bank": {"counts": {s.code: 30 for s in secs}}, "variant": {"counts": {}}, "images": {"counts": {}}, "passages": {"per": {}}}
    plan = build_plan(secs, {}, DEFAULT_SHARES, seed=1, cards=cards, layout=lay)
    by_n = {r["number"]: r for r in plan}
    assert by_n[1]["want_image"] and by_n[1]["origin"] == "ai"
    assert by_n[4]["group_no"] is not None and by_n[4]["group_no"] == by_n[15]["group_no"]
    assert by_n[16]["group_no"] == by_n[4]["group_no"]
    assert by_n[17]["group_no"] != by_n[4]["group_no"] and by_n[30]["group_no"] == by_n[17]["group_no"]
    assert by_n[3]["group_no"] is None and by_n[31]["group_no"] is None
    assert by_n[31]["options"]["n_choices"] == 4
    assert by_n[38]["want_image"]


def test_ai_scope_uses_dim_model_and_grade():
    from app.services.ai_brain_sets import ai_scope

    assert ai_scope({"source": "ai", "dim_model": "monitorinq_4"}) == ("az", 4, "monitorinq_iv")
    assert ai_scope({"source": "ai", "grade_level": 11, "sector": "rus", "format": "blok"}) == ("ru", 11, "blok")
    assert ai_scope({"source": "ai"}) == (None, None, None)
    assert ai_scope({"source": "ai", "grade_level": 6}) == (None, 6, "monitorinq_vi")


def test_bank_pick_reads_ai_bank_question():
    from types import SimpleNamespace

    from app.models.entities import QuestionType
    from app.services.ai_brain_sets import BankPick

    row = SimpleNamespace(
        id=5, qtype=QuestionType.MCQ, stem="<p>2 + 2 neçədir?</p>", explanation_text="Toplama", subject_id=1,
        options={"choices": [{"key": "A", "html": "<p>3</p>"}, {"key": "B", "html": "<p>4</p>"}], "correct_key": "B"},
        metadata_json={"source": "ai", "difficulty_score": 20},
    )
    q = BankPick(row, "riyaziyyat")
    assert q.stem == "2 + 2 neçədir?" and q.options["choices"][1] == {"key": "B", "text": "4"}
    assert q.answer_1 == "B" and q.difficulty == 20 and q.bank


def test_plan_cards_counts_per_subject():
    secs = format_sections("monitorinq_iv")
    code_of = {s.subject: s.code for s in secs}
    riy, ana = code_of["riyaziyyat"], code_of["ana_dili"]
    cards = {
        "bank": {"counts": {riy: 2}},
        "variant": {"counts": {riy: 3, ana: 1}},
        "images": {"counts": {riy: 2}},
        "passages": {"per": {ana: {"texts": 2, "sentences": 8, "questions": 3}}},
    }
    plan = build_plan(secs, {}, DEFAULT_SHARES, seed=4, cards=cards)
    by = Counter((r["subject"], r["origin"]) for r in plan)
    assert by[("riyaziyyat", "bank")] == 2 and by[("riyaziyyat", "variant")] == 3
    assert by[("ana_dili", "variant")] == 1 and by[("ana_dili", "bank")] == 0
    assert sum(r["want_image"] for r in plan if r["subject"] == "riyaziyyat") == 2
    assert not any(r["want_image"] for r in plan if r["subject"] != "riyaziyyat")
    groups = Counter(r["group_no"] for r in plan if r["group_no"] is not None and r["qtype"] == "mcq")
    assert len(groups) == 2 and set(groups.values()) == {3}
    assert all(r["subject"] == "ana_dili" for r in plan if r["group_no"] is not None)


def test_plan_cards_keep_each_passage_size():
    secs = format_sections("monitorinq_iv")
    ana = next(s.code for s in secs if s.subject == "ana_dili")
    cards = {
        "bank": {"counts": {}},
        "variant": {"counts": {}},
        "images": {"counts": {}},
        "passages": {"per": {ana: {"texts": 2, "sentences": 5, "questions": 2, "items": [{"sentences": 5, "questions": 2}, {"sentences": 19, "questions": 10}]}}},
    }
    plan = build_plan(secs, {}, DEFAULT_SHARES, seed=4, cards=cards)
    groups = {}
    for r in plan:
        if r["group_no"] is not None and r["qtype"] == "mcq":
            groups.setdefault(r["group_no"], []).append(r)
    sizes = sorted(len(v) for v in groups.values())
    assert sizes == [2, 10]
    sentences = sorted(v[0]["options"]["passage_sentences"] for v in groups.values())
    assert sentences == [5, 19]


def test_card_sources_keep_several_picks():
    assert card_sources({"source": "book"}) == {"book"}
    assert card_sources({"source": "all"}) == {"book", "exam", "ai"}
    assert card_sources({"source": "book", "sources": ["book", "ai"]}) == {"book", "ai"}
    assert bank_sources({"source": "all"}) == {"book", "exam", "ai"}
    assert bank_sources({"source": "book", "sources": ["book", "exam"]}) == {"book", "exam"}


def test_plan_cards_split_picture_and_scheme():
    secs = format_sections("monitorinq_iv")
    riy = next(s.code for s in secs if s.subject == "riyaziyyat")
    cards = {"bank": {"counts": {}}, "variant": {"counts": {}}, "images": {"counts": {riy: 2}, "schemes": {riy: 1}}, "passages": {"per": {}}}
    plan = build_plan(secs, {}, DEFAULT_SHARES, seed=4, cards=cards)
    kinds = [r["options"]["image_kind"] for r in plan if r["section"] == riy and r["want_image"]]
    assert kinds.count("picture") == 2 and kinds.count("scheme") == 1
