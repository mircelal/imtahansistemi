"""AI Beyni sual dəstləri: format strukturu → hər nömrə üçün plan → bank / variant / yeni AI sualı, izah və ikinci müstəqil həll."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import (
    AiBrainAsset,
    AiBrainBookPage,
    AiBrainBookTopic,
    AiBrainMemory,
    AiBrainSet,
    AiBrainSetItem,
    AiBrainTest,
    AiBrainTestQuestion,
    BankQuestion,
    BankSubject,
    Exam,
    Question,
    QuestionType,
)
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat
from app.services.ai_brain_samples import SampleRef, load_sample, sample_match, sample_parts, too_similar
from app.services.ai_brain_tests import EXTRA_SUBJECTS, SUBJECT_NAMES, USABLE_STATUSES, answered, difficulty_level, ensure_answered, norm_answer, question_difficulty
from app.services.ai_question_generate import _extract_json_object
from app.services.exam_score_rules import get_rule
from app.services.exam_score_rules.common import multi_select_letters
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

FREE_FORMATS = ("serbest_1", "serbest_2", "serbest_3", "serbest_4")
FIXED_FORMATS = ("buraxilis_9", "buraxilis_10_11", "blok", "monitorinq_iv", "monitorinq_vi")
FORMATS = (*FIXED_FORMATS, *FREE_FORMATS, "serbest")
FORMAT_NAMES = {"buraxilis_9": "9-buraxılış", "buraxilis_10_11": "10–11 buraxılış", "blok": "BLOK"}
FORMAT_GRADES = {"buraxilis_10_11": [10, 11]}
# 10 və 11-ci sinif kartlarında sual tipləri eynidir; fərq yalnız bal cədvəlindədir.
RULE_SLUGS = {"buraxilis_10_11": "buraxilis_10"}
PICK_SUBJECT_FORMATS = ("blok",)
SET_SUBJECT_NAMES = {**SUBJECT_NAMES, **EXTRA_SUBJECTS}
RUN_QTYPES = ("mcq", "choice_group", "grid_in", "essay", "tf")
LEVELS = ("easy", "medium", "hard")
GROUP_SIZE = 4
SERBEST_MAX = 100
RULE_SUBJECTS = {"tedris_dili": "ana_dili", "az_dil": "ana_dili", "riyaz": "riyaziyyat", "tebiet": "tebiet", "xarici": "ingilis"}
IMAGE_SUBJECTS = {"riyaziyyat", "tebiet"}
PASSAGE_SUBJECTS = {"ana_dili", "ingilis"}
DEFAULT_SHARES = {"bank": 20, "variant": 30, "image": 15, "passage": 40}


@dataclass
class Section:
    code: str
    title: str
    subject: str | None
    from_q: int
    to_q: int
    qtype: str
    multi: bool = False
    parts: int | None = None
    letters: int | None = None

    @property
    def numbers(self) -> list[int]:
        return list(range(self.from_q, self.to_q + 1))


def is_free(fmt: str) -> bool:
    return fmt == "serbest" or fmt in FREE_FORMATS


def format_sections(fmt: str, custom: list[dict] | None = None, runs: list[dict] | None = None) -> list[Section]:
    """Formatın nömrə aralıqları: fənn aralıqları × sual tipi aralıqları (cavab kartındakı «Sual tipi» siyahısı).

    Sərbəstdə fənlər və saylar istifadəçidən gəlir; `runs` verilməyibsə rəsmi tiplər (sərbəstdə hamısı qapalı) götürülür.
    """
    if is_free(fmt):
        spans, n = [], 1
        for s in custom or []:
            count = int(s.get("count") or 0)
            start, end = s.get("from_q"), s.get("to_q")
            if start and end:
                a, b = int(start), int(end)
                if b < a or b > SERBEST_MAX:
                    raise ValueError("Sual nömrəsi aralığı yanlışdır")
                count = b - a + 1
            else:
                if count <= 0:
                    continue
                a, b = n, n + count - 1
            if count <= 0:
                continue
            if b > SERBEST_MAX:
                raise ValueError(f"Sərbəst formatda sual nömrəsi ən çox {SERBEST_MAX} ola bilər")
            spans.append((str(s["code"]), str(s.get("title") or s["code"]), s.get("subject"), a, b))
            n = max(n, b + 1)
        if sum(b - a + 1 for _c, _t, _s, a, b in spans) > SERBEST_MAX * 2:
            raise ValueError(f"Sərbəst formatda ən çox {SERBEST_MAX * 2} sual yazıla bilər")
        base = [Section(c, t, sub, a, b, "mcq") for c, t, sub, a, b in spans]
    else:
        base = _rule_sections(fmt)
        picked = {str(s["code"]): s for s in custom or []}
        collapsed: list[Section] = []
        seen: set[str] = set()
        for sec in base:
            s = picked.get(sec.code)
            if fmt in PICK_SUBJECT_FORMATS and s and s.get("subject"):
                sec.subject = str(s["subject"])
                sec.title = str(s.get("title") or sec.title)
            if not s or not s.get("from_q") or not s.get("to_q"):
                collapsed.append(sec)
                continue
            if sec.code in seen:
                continue
            a, b = int(s["from_q"]), int(s["to_q"])
            if a < 1 or b < a:
                raise ValueError("Sual nömrəsi aralığı yanlışdır")
            seen.add(sec.code)
            collapsed.append(Section(sec.code, sec.title, sec.subject, a, b, "mcq", any(x.multi for x in base if x.code == sec.code)))
        base = collapsed
    if not runs:
        return base
    total = max((s.to_q for s in base), default=0)
    kind: dict[int, dict] = {}
    for r in runs:
        q = str(r.get("qtype") or "mcq")
        if q not in RUN_QTYPES:
            raise ValueError(f"Naməlum sual tipi: {q}")
        for num in range(int(r["from_q"]), int(r["to_q"]) + 1):
            kind[num] = r
    missing = [num for num in range(1, total + 1) if num not in kind]
    if missing:
        raise ValueError(f"Struktur natamamdır: {missing[0]}-ci sualın tipi seçilməyib")
    out: list[Section] = []
    for sec in base:
        for num in sec.numbers:
            r = kind[num]
            q = str(r.get("qtype") or "mcq")
            parts = max(1, min(12, int(r.get("parts") or 4))) if q == "choice_group" else None
            letters = max(2, min(5, int(r.get("choices") or 2))) if q == "choice_group" else None
            multi = bool(r["multi"]) if "multi" in r else (sec.multi and q == "mcq")
            prev = out[-1] if out else None
            if prev and prev.to_q == num - 1 and (prev.code, prev.qtype, prev.multi, prev.parts, prev.letters) == (sec.code, q, multi, parts, letters):
                prev.to_q = num
            else:
                out.append(Section(sec.code, sec.title, sec.subject, num, num, q, multi, parts, letters))
    return out


def _format_rule(fmt: str):
    rule = get_rule(RULE_SLUGS.get(fmt, fmt))
    if rule is None or fmt not in FIXED_FORMATS:
        raise ValueError(f"Naməlum format: {fmt}")
    return rule


def _rule_sections(fmt: str) -> list[Section]:
    rule = _format_rule(fmt)
    titles = {str(s["code"]): str(s["title"]) for s in rule.subjects_in}
    choice = {int(r["from_q"]): r for r in rule.kind_runs or [] if r.get("qtype") == "choice_group"}
    out = []
    for sec in rule.sections:
        run = choice.get(int(sec["from_q"])) if sec["qtype"] == "choice_group" else None
        out.append(
            Section(
                code=str(sec["subject_code"]),
                title=titles.get(str(sec["subject_code"]), str(sec["subject_code"])),
                subject=RULE_SUBJECTS.get(str(sec["subject_code"])),
                from_q=int(sec["from_q"]),
                to_q=int(sec["to_q"]),
                qtype=str(sec["qtype"]),
                multi=bool(sec.get("multi")),
                parts=int(run.get("parts") or 4) if run else (4 if sec["qtype"] == "choice_group" else None),
                letters=int(run.get("choices") or 2) if run else (2 if sec["qtype"] == "choice_group" else None),
            )
        )
    return out


def format_catalog() -> list[dict]:
    out = []
    for fmt in FORMATS:
        if fmt == "serbest":
            continue
        if fmt in FREE_FORMATS:
            name = "Sərbəst-" + fmt[-1]
            out.append({"slug": fmt, "name": name, "summary": "1–11-ci siniflər · Olimpiada / Bilgi Yarışı", "available": True, "free": True, "pick_subjects": False,
                        "grades": list(range(1, 12)), "question_count": SERBEST_MAX, "subjects": [], "sections": [], "runs": []})
            continue
        rule = _format_rule(fmt)
        secs = format_sections(fmt)
        subjects = []
        for s in rule.subjects_in:
            code = str(s["code"])
            subjects.append({"code": code, "title": str(s["title"]), "subject": RULE_SUBJECTS.get(code), "from_q": int(s["from_q"]), "to_q": int(s["to_q"])})
        out.append(
            {
                "slug": fmt,
                "name": FORMAT_NAMES.get(fmt, rule.name),
                "summary": f"{rule.question_count} sual · " + ("3 fənn × 30, fənləri özünüz seçirsiniz" if fmt in PICK_SUBJECT_FORMATS else " + ".join(s["title"] for s in subjects)),
                "available": True,
                "free": False,
                "pick_subjects": fmt in PICK_SUBJECT_FORMATS,
                "grades": FORMAT_GRADES.get(fmt, list(rule.grades)),
                "question_count": rule.question_count,
                "subjects": subjects,
                "sections": [{"code": s.code, "from_q": s.from_q, "to_q": s.to_q, "qtype": s.qtype, "multi": s.multi} for s in secs],
                "runs": [{k: v for k, v in r.items() if k in ("from_q", "to_q", "qtype", "parts", "choices", "lines", "rows")} for r in rule.kind_runs or []],
            }
        )
    return out


def split_counts(n: int, weights: list[float]) -> list[int]:
    """n-i çəkilərə görə tam ədədlərə bölür (ən böyük qalıq üsulu)."""
    total = sum(max(0.0, w) for w in weights)
    if n <= 0 or total <= 0:
        return [0] * len(weights)
    raw = [n * max(0.0, w) / total for w in weights]
    out = [int(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)[: n - sum(out)]:
        out[i] += 1
    return out


def _levels(n: int, mix: list[float]) -> list[str]:
    return [lvl for lvl, c in zip(LEVELS, split_counts(n, mix)) for _ in range(c)]


BLOOM_NAMES = ("xatırlama", "anlama", "tətbiq", "təhlil", "qiymətləndirmə", "yaratma")


def _topic_profile(topic: tuple) -> dict:
    return topic[3] if len(topic) > 3 and isinstance(topic[3], dict) else {}


def _stamp_book_profile(rows: list[dict], topics: list) -> None:
    """Sualın Bloom səviyyəsi mövzu tapşırıqlarının payından, addım və dil isə mövzu analizindən gəlir."""
    profiles = {t[0]: _topic_profile(t) for t in topics}
    weights = [0] * 6
    for prof in profiles.values():
        bloom = prof.get("bloom") or []
        for i in range(min(6, len(bloom))):
            weights[i] += int(bloom[i] or 0)
    pool: list[int] = []
    if sum(weights) > 0:
        pool = [i + 1 for i, c in enumerate(split_counts(len(rows), weights)) for _ in range(c)]
    left = {lv: pool.count(lv) for lv in range(1, 7)}
    for row in rows:
        prof = profiles.get(row.get("topic_id")) or {}
        bloom = None
        if pool:
            topic_bloom = prof.get("bloom") or []
            choices = [lv for lv in range(1, 7) if left[lv] > 0]
            if topic_bloom and any(topic_bloom):
                choices.sort(key=lambda lv: -(topic_bloom[lv - 1] if lv - 1 < len(topic_bloom) else 0))
            bloom = choices[0]
            left[bloom] -= 1
        avg = prof.get("steps_avg")
        steps = None
        if avg:
            base = max(1, round(float(avg)))
            steps = base - 1 if row["target"] == "easy" else base + 1 if row["target"] == "hard" else base
            steps = min(10, max(1, steps))
        if bloom is None and steps is None and prof.get("sentence_len") is None and prof.get("concept_density") is None:
            continue
        opts = dict(row.get("options") or {})
        if bloom is not None:
            opts["bloom_target"] = bloom
        if steps is not None:
            opts["steps_target"] = steps
        if prof.get("sentence_len") is not None:
            opts["sentence_len"] = prof["sentence_len"]
        if prof.get("concept_density") is not None:
            opts["concept_density"] = prof["concept_density"]
        row["options"] = opts


ORDERS = ("difficulty", "topic", "mixed")


def _reorder(rows: list[dict], topics: list, order: str, rng: random.Random) -> None:
    """Mətn qrupundan kənar sualların sırası: asandan çətinə, mövzuya görə (mövzu daxilində asandan çətinə) və ya qarışıq."""
    free = [r for r in rows if r["group_no"] is None]
    pairs = [(r["target"], r["topic_id"], r["topic_title"]) for r in free]
    if order == "mixed":
        rng.shuffle(pairs)
    elif order == "topic":
        rank = {t[0]: i for i, t in enumerate(topics)}
        pairs.sort(key=lambda p: (rank.get(p[1], len(rank)), LEVELS.index(p[0])))
    else:
        pairs.sort(key=lambda p: LEVELS.index(p[0]))
    for r, (target, tid, title) in zip(free, pairs):
        r["target"], r["topic_id"], r["topic_title"] = target, tid, title


def build_plan(
    sections: list[Section],
    subjects: dict[str, dict],
    shares: dict[str, int],
    seed: int = 0,
    order: str = "difficulty",
    cards: dict | None = None,
    layout: dict | None = None,
) -> list[dict]:
    """Hər nömrə üçün: hədəf çətinlik (sıra `order`-ə görə), mövzu, mənbə, şəkil/mətn qrupu.

    subjects[code] = {"mix": [asan, orta, çətin], "topics": [(id, başlıq, çəki)], "images": şəkilli sual sayı və ya None}.
    cards verilibsə (bank, variant, images, passages kartları) faizlər yerinə fənn üzrə saylar işlənir.
    """
    rng = random.Random(seed)
    items: list[dict] = []
    group_no = 0
    last_group: dict[str, int] = {}
    images_left: dict[str, int] = {}
    left: dict[tuple[str, str], int] = {}
    group_ids: dict[tuple, int] = {}
    lay_images = set((layout or {}).get("images") or [])
    lay_schemes = set((layout or {}).get("schemes") or [])
    lay_choices = {int(k): int(v) for k, v in ((layout or {}).get("choices") or {}).items()}

    def take(card: str, code: str, k: int) -> int:
        """Kartın bu fənn üçün qalan sayından k-ya qədər götürür."""
        c = (cards or {}).get("images" if card == "schemes" else card) or {}
        key = (card, code)
        if key not in left:
            raw = (c.get("per") or {}).get(code, {}).get("texts", 0) if card == "passages" else ((c.get("schemes") or {}).get(code, 0) if card == "schemes" else (c.get("counts") or {}).get(code, 0))
            left[key] = max(0, int(raw or 0))
        got = min(k, left[key])
        left[key] -= got
        return got

    for sec in sections:
        cfg = subjects.get(sec.code) or {}
        nums = sec.numbers
        n = len(nums)
        targets = _levels(n, cfg.get("mix") or [30, 50, 20])
        topics = cfg.get("topics") or []
        topic_seq = [t for t, c in zip(topics, split_counts(n, [t[2] for t in topics])) for _ in range(c)]
        rng.shuffle(topic_seq)
        rows = [
            {
                "number": num,
                "section": sec.code,
                "subject": sec.subject,
                "qtype": sec.qtype,
                "multi": sec.multi,
                "target": targets[i],
                "topic_id": topic_seq[i][0] if topic_seq else None,
                "topic_title": topic_seq[i][1] if topic_seq else None,
                "origin": "ai",
                "group_no": None,
                "want_image": False,
                "options": {"parts": sec.parts, "letters": sec.letters} if sec.qtype == "choice_group" else None,
            }
            for i, num in enumerate(nums)
        ]
        lay_pass = [p for p in (layout or {}).get("passages") or [] if any(p[0] <= num <= p[1] for num in nums)]
        if sec.qtype == "essay":
            for r in rows:
                hit = next((p for p in lay_pass if p[0] <= r["number"] <= p[1]), None)
                if hit is not None and ("p", hit[0]) in group_ids:
                    r["group_no"] = group_ids[("p", hit[0])]
            if not lay_pass and sec.subject in PASSAGE_SUBJECTS and sec.code in last_group:
                for r in rows:
                    r["group_no"] = last_group[sec.code]
            _reorder(rows, topics, order, rng)
            _stamp_book_profile(rows, topics)
            items.extend(rows)
            continue
        idx = list(range(n))
        size = GROUP_SIZE
        groups = 0
        if lay_pass:
            # Nümunədəki oxu mətni aralıqları: mətn suallardan əvvəl, nömrələr nümunədəki kimi.
            for a, b in lay_pass:
                members = [r for r in rows if a <= r["number"] <= b]
                if not members:
                    continue
                group_no += 1
                group_ids[("p", a)] = group_no
                for r in members:
                    r["group_no"] = group_no
                last_group[sec.code] = group_no
            idx = [i for i in idx if rows[i]["group_no"] is None]
            if cards is not None:
                raw_items = (((cards.get("passages") or {}).get("per") or {}).get(sec.code) or {}).get("items") or []
                gids = []
                for r in rows:
                    if r["group_no"] is not None and r["group_no"] not in gids:
                        gids.append(r["group_no"])
                for i, gid in enumerate(gids):
                    if i >= len(raw_items):
                        break
                    sent = int(raw_items[i].get("sentences") or 0)
                    if sent:
                        for r in rows:
                            if r["group_no"] == gid:
                                r["options"] = {**(r["options"] or {}), "passage_sentences": sent}
        sizes: list[int] = []
        sentence_for: list[int] = []
        if lay_pass:
            pass
        elif cards is not None:
            if sec.qtype == "mcq" and not sec.multi:
                per = ((cards.get("passages") or {}).get("per") or {}).get(sec.code) or {}
                raw_items = per.get("items") or []
                if raw_items:
                    already = ("passage-items", sec.code) in left
                    budget = take("passages", sec.code, len(raw_items)) if not already else 0
                    left[("passage-items", sec.code)] = 1
                    picked = raw_items[:budget]
                    wanted = [max(1, int(it.get("questions") or 4)) for it in picked]
                    sentences = [int(it.get("sentences") or per.get("sentences") or 8) for it in picked]
                else:
                    size = max(1, int(per.get("questions") or GROUP_SIZE))
                    wanted = [size] * take("passages", sec.code, n // size)
                    sentences = [int(per.get("sentences") or 8)] * len(wanted)
                room = n
                for qn, sn in zip(wanted, sentences):
                    if qn <= room:
                        sizes.append(qn)
                        sentence_for.append(sn)
                        room -= qn
                groups = len(sizes)
        elif sec.subject in PASSAGE_SUBJECTS and sec.qtype == "mcq" and not sec.multi:
            groups = min(n // GROUP_SIZE, round(n * shares.get("passage", 0) / 100 / GROUP_SIZE))
            sizes = [GROUP_SIZE] * groups
        if groups and not lay_pass:
            cursor = n
            for g, size in enumerate(sizes or [GROUP_SIZE] * groups):
                group_no += 1
                start = cursor - size
                for r in rows[start:cursor]:
                    r["group_no"] = group_no
                    if g < len(sentence_for):
                        r["options"] = {**(r["options"] or {}), "passage_sentences": sentence_for[g]}
                cursor = start
                last_group[sec.code] = group_no
            grouped = [r for r in rows if r["group_no"] is not None]
            free = [r for r in rows if r["group_no"] is None]
            mix = cfg.get("mix") or [30, 50, 20]
            for r, t in zip(free, _levels(len(free), mix)):
                r["target"] = t
            pool = _levels(len(grouped), mix)
            by_group: dict[int, list] = {}
            for r in grouped:
                by_group.setdefault(r["group_no"], []).append(r)
            for gi, members in enumerate(by_group.values()):
                for r, t in zip(members, pool[gi:: max(1, len(by_group))]):
                    r["target"] = t
            idx = [i for i in idx if rows[i]["group_no"] is None]
        if layout is None:
            _reorder(rows, topics, order, rng)
        modal = 0
        if lay_choices:
            vals = list(lay_choices.values())
            modal = max(set(vals), key=vals.count)
        for r in rows:
            if r["qtype"] == "mcq":
                n_ch = lay_choices.get(r["number"]) or modal
                if n_ch:
                    r["options"] = {**(r["options"] or {}), "n_choices": n_ch}
        # Şəkilli, mətn və yazılı nömrələr nümunənin quruluşuna görə AI ilə yazılır; bank/variant yalnız sərbəst nömrələrə düşür.
        fixed = {i for i in idx if rows[i]["number"] in lay_images}
        idx = [i for i in idx if i not in fixed]
        if not sec.multi and sec.qtype != "choice_group":
            rng.shuffle(idx)
            if cards is not None:
                k_bank = take("bank", sec.code, len(idx))
                k_var = take("variant", sec.code, len(idx) - k_bank)
            else:
                k_bank = round(len(idx) * shares.get("bank", 0) / 100)
                k_var = round(len(idx) * shares.get("variant", 0) / 100)
            for i in idx[:k_bank]:
                rows[i]["origin"] = "bank"
            for i in idx[k_bank : k_bank + k_var]:
                rows[i]["origin"] = "variant"
        ai_idx = [i for i in range(n) if rows[i]["origin"] == "ai" and rows[i]["group_no"] is None and i not in fixed]
        split = cards is not None and (cards.get("images") or {}).get("schemes") is not None
        if cards is not None:
            k = take("images", sec.code, len(ai_idx))
            k_scheme = take("schemes", sec.code, len(ai_idx) - k) if split else 0
        elif cfg.get("images") is not None:
            left = images_left.setdefault(sec.code, int(cfg["images"]))
            k = min(len(ai_idx), left)
            images_left[sec.code] = left - k
            k_scheme = 0
        else:
            k = round(len(ai_idx) * shares.get("image", 0) / 100) if sec.subject in IMAGE_SUBJECTS else 0
            k_scheme = 0
        picked = rng.sample(ai_idx, k + k_scheme) if k + k_scheme else []
        for i in picked[:k]:
            rows[i]["want_image"] = True
            if split:
                rows[i]["options"] = {**(rows[i]["options"] or {}), "image_kind": "picture"}
        for i in picked[k:]:
            rows[i]["want_image"] = True
            rows[i]["options"] = {**(rows[i]["options"] or {}), "image_kind": "scheme"}
        for i in fixed:
            rows[i]["want_image"] = True
            if rows[i]["number"] in lay_schemes:
                rows[i]["options"] = {**(rows[i]["options"] or {}), "image_kind": "scheme"}
            elif layout is not None:
                rows[i]["options"] = {**(rows[i]["options"] or {}), "image_kind": "picture"}
        _stamp_book_profile(rows, topics)
        items.extend(rows)
    return items


BATCH = 5
TOPIC_PAGES = 8
TOPIC_CHARS = 7000
EXAMPLES = 3
PICTURE_CATEGORIES = ("photo", "illustration")
SCHEME_CATEGORIES = ("diagram", "chart", "map", "table")
IMAGE_CATEGORIES = PICTURE_CATEGORIES + SCHEME_CATEGORIES

QTYPE_RULES = {
    "mcq": "qapalı sual: variant sayı sualın yanında yazılıbsa ona əməl et; yalnız biri doğru; answer — doğru hərf. İki ədəd soruşulursa variantlarda onları nöqtəli vergüllə ayır, çıxma işarəsi qoyma.",
    "multi": "bir neçə doğru fikir seçilən sual: dəqiq 5 variant (A–E), 2 və ya 3-ü doğru; stem doğru fikirləri seçməyi istəsin; "
    "answer — bütün doğru hərflər, məsələn AC.",
    "tf": "doğru/yanlış sualı; answer — T və ya F.",
    "grid_in": "variantsız kodlaşdırılan sual: cavab 0–999 arası tam ədəd; choices boş; answer — ədəd.",
    "essay": "açıq yazılı tapşırıq; choices boş; answer — qısa nümunə cavab; explanation — qiymətləndirmə meyarı (nə yazılarsa 1 bal).",
    "choice_group": "uyğunluq (bəndli) sual: stem-də ümumi tapşırıq və hər bənd üçün seçiləcək cavab hərflərinin mənası "
    "(məs. A — doğru, B — yanlış; və ya A–D sütunu); choices — bəndlər, key 1, 2, 3…, text — bəndin mətni; "
    "answer — hər bənd üçün bir hərf ardıcıl, məsələn ABAA. Bənd və hərf sayı sualın yanında yazılıb.",
}

GEN_PROMPT = """Sən {grade}-ci sinif {subject} üzrə təcrübəli test müəllifisən. {lang}
Sual tipləri (hər sualın yanında [tip] yazılıb):
{qrule}
Suallar verilən mövzu və sinif səviyyəsi çərçivəsində, dərslikdəki termin və üsullarla olsun; dərslik mətnini köçürmə.
Çətinlik: easy — 1 addım, xatırlama və ya anlama; medium — 2–3 addım, tətbiq; hard — 4 və daha çox addım, təhlil.
Sualın yanında Bloom səviyyəsi, həll addımı, cümlə uzunluğu və ya anlayış sıxlığı yazılıbsa, onlara əməl et.
Distraktorlar inandırıcı olsun: tipik şagird səhvlərindən çıxsın. Şərt birmənalı, yalnız bir düzgün cavab (çoxseçimlidə — göstərilən sayda).
Hər sual üçün şagirdə aydın olan addım-addım izah yaz (2–6 qısa addım, hesablamalarla).
Stem yalnız sualın özü olsun: oxu mətnini, təlimatı və şəkil təsvirini stemə köçürmə.
{extra}Yalnız JSON qaytar: {{{passage_field}"items":[{{"n":nömrə,"stem":"sualın mətni","choices":[{{"key":"A","text":"..."}}],"answer":"...","explanation":"...","bloom":1-6,"steps":1-10,"source_page":səhifə və ya null}}]}}
bloom: 1 xatırlama, 2 anlama, 3 tətbiq, 4 təhlil, 5 qiymətləndirmə, 6 yaratma. source_page — sualın əsaslandığı [səh N] nişanı."""

CHECK_PROMPT = """Sən {grade}-ci sinif {subject} üzrə ekspertsən. Hər sualı özün, müstəqil həll et.
Yalnız JSON qaytar: {{"answers":[{{"n":nömrə,"work":"qısa həll","answer":"qapalıda hərf (bir neçə doğru varsa hamısı, məsələn AC), uyğunluqda hər bənd üçün hərf (məsələn ABAA), T/F və ya ədəd"}}]}}"""


def lang_rule(sector: str, subject: str | None) -> str:
    base = "Sualları rus dilində yaz." if sector == "ru" else "Sualları Azərbaycan dilində (latın qrafikası) yaz."
    if subject == "ingilis":
        return "Sualların mətni ingilis dilində olsun (sinif səviyyəsinə uyğun sadə ingilis dili)."
    if subject == "rus_dili":
        return "Sualın şərti, variantları və oxu mətni tam rus dilində olsun. Azərbaycan dilində şərt yazma."
    return base


def norm_item_answer(item_qtype: str, multi: bool, raw) -> str | None:
    if item_qtype == "choice_group":
        return "".join(ch for ch in str(raw or "").upper() if ch in "ABCDE") or None
    if item_qtype == "mcq" and multi:
        letters = "".join(ch for ch in multi_select_letters(raw) if ch <= "E")
        return letters or None
    return norm_answer(item_qtype, raw)


def parse_generated(raw: dict) -> tuple[dict[int, dict], str | None]:
    out: dict[int, dict] = {}
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        try:
            n = int(it.get("n"))
        except (TypeError, ValueError):
            continue
        choices = [
            {"key": str(c.get("key") or chr(65 + i)).strip().upper().rstrip(").:")[:2], "text": str(c.get("text") or "").strip()}
            for i, c in enumerate(it.get("choices") or [])
            if isinstance(c, dict) and str(c.get("text") or "").strip()
        ][:12]
        out[n] = {
            "stem": str(it.get("stem") or "").strip(),
            "choices": choices,
            "answer": it.get("answer"),
            "explanation": str(it.get("explanation") or "").strip() or None,
            "bloom": _int(it.get("bloom"), 1, 6),
            "steps": _int(it.get("steps"), 1, 10),
            "source_page": _int(it.get("source_page"), 1, 2000),
        }
    passage = str(raw.get("passage") or "").strip() or None
    return out, passage


def _int(v, lo: int, hi: int) -> int | None:
    try:
        return min(hi, max(lo, int(v)))
    except (TypeError, ValueError):
        return None


def judge(item_qtype: str, multi: bool, choices: list[dict], a1, a2) -> tuple[str, str | None]:
    """(status, səbəb): iki həll üst-üstə düşürsə draft, əks halda flagged."""
    if item_qtype == "essay":
        return "draft", None
    if item_qtype == "mcq" and len(choices) < 4:
        return "flagged", "Variantlar natamamdır"
    if a1 is None:
        return "flagged", "Cavab tapılmadı"
    if item_qtype == "choice_group" and len(a1) != len(choices):
        return "flagged", "Cavab hərflərinin sayı bəndlərin sayına uyğun deyil"
    if item_qtype == "grid_in" and not a1.lstrip("-").isdigit():
        return "flagged", "Kod cavabı tam ədəd deyil"
    if a2 != a1:
        return "flagged", f"İki həll fərqlidir: {a1} / {a2 or '—'}"
    return "draft", None


def question_text(n: int, it: AiBrainSetItem) -> str:
    lines = [f"#{n}. {it.stem}"]
    for c in (it.options or {}).get("choices") or []:
        lines.append(f"{c['key']}) {c.get('text', '')}")
    return "\n".join(lines)


def choice_spec(it: AiBrainSetItem) -> tuple[int, int] | None:
    """Uyğunluq sualı üçün (bənd sayı, hər bənddə hərf sayı)."""
    if it.qtype != "choice_group":
        return None
    opts = it.options or {}
    return int(opts.get("parts") or 4), int(opts.get("letters") or 2)


def _qkey(it: AiBrainSetItem) -> str:
    return "multi" if it.qtype == "mcq" and it.multi else it.qtype


class _Ctx:
    """Bir dəstin emalı üçün keş: mövzu mətnləri, istifadə olunmuş mənbələr."""

    def __init__(self, s: AiBrainSet) -> None:
        self.set = s
        cfg = s.config or {}
        self.books = {str(x["code"]): [int(b) for b in x.get("book_ids") or []] for x in cfg.get("subjects") or []}
        self.tests = {str(x["code"]): [int(t) for t in x.get("test_ids") or []] for x in cfg.get("subjects") or []}
        self.cards: dict | None = cfg.get("cards")
        self.topic_text: dict[int, str] = {}
        self.used_q: set[int] = set()
        self.used_items: set[int] = set()
        self.used_bank: set[int] = set()
        self.used_assets: set[int] = set()
        self.sample: SampleRef | None = None


async def _topic_text(db: AsyncSession, ctx: _Ctx, topic_id: int | None) -> str:
    if topic_id is None:
        return ""
    if topic_id not in ctx.topic_text:
        t = await db.get(AiBrainBookTopic, topic_id)
        text = ""
        if t is not None and t.start_page:
            last = min(t.end_page or t.start_page, t.start_page + TOPIC_PAGES - 1)
            rows = (
                await db.execute(
                    select(AiBrainBookPage.page_no, AiBrainBookPage.content)
                    .where(AiBrainBookPage.book_id == t.book_id, AiBrainBookPage.page_no.between(t.start_page, last))
                    .order_by(AiBrainBookPage.page_no)
                )
            ).all()
            text = "\n".join(f"[səh {p}]\n{c or ''}" for p, c in rows)[:TOPIC_CHARS]
        ctx.topic_text[topic_id] = text
    return ctx.topic_text[topic_id]


def _old_questions(ctx: _Ctx, it: AiBrainSetItem, *, in_bank: bool):
    s = ctx.set
    picked = ctx.tests.get(it.section) or []
    stmt = (
        select(AiBrainTestQuestion)
        .join(AiBrainTest, AiBrainTest.id == AiBrainTestQuestion.test_id)
        .where(
            func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject) == it.subject,
            AiBrainTestQuestion.qtype == it.qtype,
            AiBrainTestQuestion.has_image.is_(False),
            AiBrainTestQuestion.status.in_(USABLE_STATUSES),
        )
    )
    if picked:
        # Seçilmiş PDF-lər: başqa sinif və ya imtahan növündən də ola bilər; banka yazılmamış «Hazır» suallar da götürülür.
        return _not_used(ctx, stmt.where(AiBrainTest.id.in_(picked)))
    stmt = stmt.where(AiBrainTest.sector == s.sector, AiBrainTest.grade_level == s.grade_level)
    if in_bank:
        stmt = stmt.where(AiBrainTestQuestion.bank_question_id.is_not(None))
    return _not_used(ctx, stmt)


def _not_used(ctx: _Ctx, stmt):
    if ctx.used_q:
        stmt = stmt.where(AiBrainTestQuestion.id.not_in(ctx.used_q))
    return stmt


CARD_SOURCES = ("all", "book", "exam", "ai")
AI_BANK_SOURCES = ("ai", "ai_compose", "dim_catalog")


class BankPick:
    """Sual bankındakı AI sualı — köhnə test sualı kimi oxunur (stem, options, answer_1…)."""

    def __init__(self, row: BankQuestion, subject: str) -> None:
        import html as _html

        plain = lambda t: " ".join(re.sub(r"<[^>]+>", " ", _html.unescape(str(t or ""))).split())  # noqa: E731
        meta = row.metadata_json or {}
        opts = row.options or {}
        self.id = row.id
        self.bank = True
        self.subject = subject
        self.qtype = "mcq" if row.qtype == QuestionType.MCQ else str(getattr(row.qtype, "value", row.qtype))
        self.stem = plain(row.stem)
        self.options = {
            "choices": [{"key": c.get("key"), "text": plain(c.get("html") or c.get("text"))} for c in opts.get("choices") or [] if isinstance(c, dict)],
            "correct_key": opts.get("correct_key"),
        }
        self.answer_1 = opts.get("correct_key")
        self.answer_2 = None
        self.explanation = row.explanation_text
        self.bloom, self.steps = meta.get("bloom"), meta.get("steps")
        self.difficulty = meta.get("difficulty_score")
        self.topic_id, self.topic_title = meta.get("topic_id"), meta.get("topic_title")


DIM_SCOPE = {
    "monitorinq_4": (4, "monitorinq_iv", "az"),
    "monitorinq_6": (6, "monitorinq_vi", "az"),
    "buraxilis_9_2026": (9, "buraxilis_9", "az"),
    "buraxilis_10_2026": (10, "buraxilis_10_11", "az"),
    "buraxilis_11_2026": (11, "buraxilis_10_11", "az"),
    "blok": (None, "blok", "az"),
}
GRADE_FORMAT = {4: "monitorinq_iv", 6: "monitorinq_vi", 9: "buraxilis_9"}


def sector_code(value) -> str | None:
    raw = str(value or "").strip().lower()
    if raw in ("az", "aze"):
        return "az"
    if raw in ("ru", "rus"):
        return "ru"
    return None


def exam_format(category, grade: int | None) -> str | None:
    cat = str(getattr(category, "value", category) or "")
    if cat == "blok":
        return "blok"
    if cat == "buraxilis" and grade == 9:
        return "buraxilis_9"
    if cat == "buraxilis" and grade in (10, 11):
        return "buraxilis_10_11"
    return GRADE_FORMAT.get(grade or 0)


def ai_scope(meta: dict, exam=None) -> tuple[str | None, int | None, str | None]:
    """AI sualının bölməsi, sinfi və imtahan növü: metadata, DİM modeli, sonra bağlı imtahan."""
    try:
        grade = int(meta["grade_level"]) if meta.get("grade_level") else None
    except (TypeError, ValueError):
        grade = None
    sector = sector_code(meta.get("sector") or meta.get("language_section"))
    fmt = str(meta.get("format") or meta.get("exam_format") or "") or None
    dim = DIM_SCOPE.get(str(meta.get("dim_model") or ""))
    if dim:
        grade = grade or dim[0]
        fmt = fmt or dim[1]
        sector = sector or dim[2]
    if exam is not None:
        grade = grade or exam.grade_level
        sector = sector or sector_code(exam.language_section)
        fmt = fmt or exam_format(exam.exam_category, grade)
    if not fmt:
        fmt = GRADE_FORMAT.get(grade or 0)
    return sector, grade, fmt


async def ai_bank_questions(db: AsyncSession, sector: str, grade: int | None, subject: str | None = None, fmt: str | None = None) -> list[BankPick]:
    """«AI» mənbəyi: sual bankında AI ilə yaradılmış suallar (köhnə test və dəst sualları ayrıca mənbələrdir)."""
    rows = (await db.scalars(select(BankQuestion).where(BankQuestion.qtype == QuestionType.MCQ).limit(5000))).all()
    subjects = (await db.scalars(select(BankSubject))).all()
    code_of = {s.id: (s.short_code or "") for s in subjects}
    picked: list[tuple[BankQuestion, str, dict]] = []
    for row in rows:
        meta = row.metadata_json or {}
        if meta.get("source") not in AI_BANK_SOURCES or not (row.options or {}).get("correct_key"):
            continue
        code = str(meta.get("subject") or meta.get("subject_code") or meta.get("subject_short_code") or code_of.get(row.subject_id or -1, ""))
        if not code or (subject and code != subject):
            continue
        picked.append((row, code, meta))
    linked: dict[int, list] = {}
    if picked:
        for bid, exam in (await db.execute(select(Question.bank_question_id, Exam).join(Exam, Exam.id == Question.exam_id).where(Question.bank_question_id.in_([r.id for r, _, _ in picked])))).all():
            linked.setdefault(int(bid), []).append(exam)
    out: list[BankPick] = []
    for row, code, meta in picked:
        exams = linked.get(row.id) or [None]
        scopes = {ai_scope(meta, exam) for exam in exams}
        if len(scopes) != 1:
            continue
        sec, grd, kind = scopes.pop()
        if sec != sector:
            continue
        if grade and grd != grade:
            continue
        if fmt and (fmt in FREE_FORMATS or fmt == "serbest"):
            if kind and kind not in FREE_FORMATS and kind != "serbest":
                continue
        elif fmt and kind != fmt:
            continue
        out.append(BankPick(row, code))
    return out


def format_clause(column, fmt: str | None):
    """Rəsmi format dəqiq uyğun gəlir; sərbəst format rəsmi növü olmayan sualları da götürür."""
    if not fmt:
        return None
    if fmt in FREE_FORMATS or fmt == "serbest":
        return or_(column == fmt, column.is_(None), column.in_(FREE_FORMATS), column == "serbest")
    return column == fmt


def exam_questions(sector: str, fmt: str | None, grade: int | None):
    """«İmtahan» mənbəyi: köhnə test PDF-lərindən çıxarılmış, istifadəyə yararlı şəkilsiz suallar."""
    stmt = (
        select(AiBrainTestQuestion)
        .join(AiBrainTest, AiBrainTest.id == AiBrainTestQuestion.test_id)
        .where(AiBrainTest.sector == sector, AiBrainTestQuestion.has_image.is_(False), AiBrainTestQuestion.status.in_(USABLE_STATUSES))
    )
    clause = format_clause(AiBrainTest.format, fmt)
    if clause is not None:
        stmt = stmt.where(clause)
    if grade:
        stmt = stmt.where(AiBrainTest.grade_level == grade)
    return stmt


def book_questions(sector: str, fmt: str | None, grade: int | None, exclude_set: int | None = None):
    """«Kitab» mənbəyi: dərsliklərdən AI ilə yaradılıb təsdiqlənmiş (və ya banka yazılmış) suallar."""
    stmt = (
        select(AiBrainSetItem)
        .join(AiBrainSet, AiBrainSet.id == AiBrainSetItem.set_id)
        .where(
            AiBrainSet.sector == sector,
            AiBrainSetItem.origin == "ai",
            AiBrainSetItem.asset_id.is_(None),
            AiBrainSetItem.group_no.is_(None),
            or_(AiBrainSetItem.status == "approved", AiBrainSetItem.bank_question_id.is_not(None)),
        )
    )
    clause = format_clause(AiBrainSet.format, fmt)
    if clause is not None:
        stmt = stmt.where(clause)
    if grade:
        stmt = stmt.where(AiBrainSet.grade_level == grade)
    if exclude_set:
        stmt = stmt.where(AiBrainSet.id != exclude_set)
    return stmt


async def _pick_card(db: AsyncSession, ctx: _Ctx, it: AiBrainSetItem, card: dict) -> AiBrainTestQuestion | AiBrainSetItem | None:
    s = ctx.set
    fmt, grade = card.get("format") or None, card.get("grade") or s.grade_level
    sources = bank_sources(card)
    rows: list = []
    if "exam" in sources:
        stmt = exam_questions(s.sector, fmt, grade).where(
            func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject) == it.subject, AiBrainTestQuestion.qtype == it.qtype
        )
        rows += (await db.scalars(_not_used(ctx, stmt).limit(200))).all()
    if "book" in sources:
        stmt = book_questions(s.sector, fmt, grade, s.id).where(
            AiBrainSetItem.subject == it.subject, AiBrainSetItem.qtype == it.qtype, AiBrainSetItem.multi == it.multi
        )
        if ctx.used_items:
            stmt = stmt.where(AiBrainSetItem.id.not_in(ctx.used_items))
        rows += (await db.scalars(stmt.limit(200))).all()
    if "ai" in sources and it.qtype == "mcq" and not it.multi:
        rows += [q for q in await ai_bank_questions(db, s.sector, grade, it.subject, fmt) if q.id not in ctx.used_bank][:200]
    rows = [q for q in rows if isinstance(q, AiBrainTestQuestion) or (q.options or {}).get("correct_key") or q.qtype == "essay"]
    n_ch = int((it.options or {}).get("n_choices") or 0)
    if n_ch:
        rows = [q for q in rows if len((q.options or {}).get("choices") or []) == n_ch]
    if not rows:
        return None
    want_bloom = (it.options or {}).get("bloom_target")
    rows.sort(key=lambda q: (q.topic_id != it.topic_id, difficulty_level(q.difficulty) != it.target, bool(want_bloom) and q.bloom != want_bloom, random.random()))
    q = rows[0]
    (ctx.used_bank if isinstance(q, BankPick) else ctx.used_items if isinstance(q, AiBrainSetItem) else ctx.used_q).add(q.id)
    return q


async def _pick_old(db: AsyncSession, ctx: _Ctx, it: AiBrainSetItem, *, in_bank: bool) -> AiBrainTestQuestion | AiBrainSetItem | None:
    if ctx.cards is not None:
        return await _pick_card(db, ctx, it, ctx.cards.get("bank" if in_bank else "variant") or {})
    rows = (await db.scalars(_old_questions(ctx, it, in_bank=in_bank).limit(200))).all()
    if not rows:
        return None
    want_bloom = (it.options or {}).get("bloom_target")
    rows.sort(key=lambda q: (q.topic_id != it.topic_id, difficulty_level(q.difficulty) != it.target, bool(want_bloom) and q.bloom != want_bloom, random.random()))
    ctx.used_q.add(rows[0].id)
    return rows[0]


def _set_source(it: AiBrainSetItem, q: AiBrainTestQuestion | AiBrainSetItem | BankPick) -> None:
    if isinstance(q, BankPick):
        it.source_bank_id = q.id
    elif isinstance(q, AiBrainSetItem):
        it.source_item_id = q.id
    else:
        it.source_question_id = q.id


async def _source_of(db: AsyncSession, it: AiBrainSetItem) -> AiBrainTestQuestion | AiBrainSetItem | None:
    if it.source_question_id:
        return await db.get(AiBrainTestQuestion, it.source_question_id)
    if it.source_item_id:
        return await db.get(AiBrainSetItem, it.source_item_id)
    if it.source_bank_id:
        row = await db.get(BankQuestion, it.source_bank_id)
        return BankPick(row, it.subject or "") if row is not None else None
    return None


async def _examples(db: AsyncSession, ctx: _Ctx, it: AiBrainSetItem) -> list[AiBrainTestQuestion]:
    if it.topic_id is None:
        return []
    stmt = _old_questions(ctx, it, in_bank=False).where(AiBrainTestQuestion.topic_id == it.topic_id).limit(EXAMPLES)
    return list((await db.scalars(stmt)).all())


WORDS_PER_SENTENCE = 10


def passage_cfg(ctx: _Ctx, section: str) -> dict:
    return (((ctx.cards or {}).get("passages") or {}).get("per") or {}).get(section) or {}


def test_assets(sector: str, grade: int | None, subject: str | None, kind: str):
    """«İmtahandan» mənbəyi: köhnə testlərdən çıxarılmış şəkil/mətnlər."""
    stmt = (
        select(AiBrainAsset)
        .join(AiBrainTest, AiBrainTest.id == AiBrainAsset.test_id)
        .where(AiBrainTest.sector == sector, AiBrainAsset.kind == kind, AiBrainAsset.hidden.is_(False))
    )
    if grade:
        stmt = stmt.where(AiBrainTest.grade_level == grade)
    if subject:
        stmt = stmt.where(AiBrainAsset.subject == subject)
    return stmt


def card_sources(card: dict | None) -> set[str]:
    raw = (card or {}).get("sources")
    if isinstance(raw, list) and raw:
        return {str(s) for s in raw if s in ("book", "exam", "ai")} or {"book"}
    src = (card or {}).get("source") or "book"
    if src == "all":
        return {"book", "exam", "ai"}
    return {src} if src in ("book", "exam", "ai") else {"book"}


def bank_sources(card: dict | None) -> set[str]:
    raw = (card or {}).get("sources")
    if isinstance(raw, list) and raw:
        return {str(s) for s in raw if s in ("book", "exam", "ai")} or {"book", "exam", "ai"}
    src = (card or {}).get("source") or "all"
    if src == "all":
        return {"book", "exam", "ai"}
    return {src} if src in ("book", "exam", "ai") else {"book", "exam", "ai"}


def _rule_asset(asset: AiBrainAsset) -> bool:
    blob = " ".join(str(x or "") for x in (asset.title, asset.caption, asset.description, asset.text)).lower()
    return any(word in blob for word in ("qayda", "yadda saxla", "qaydanı"))


async def _pick_asset(db: AsyncSession, ctx: _Ctx, it: AiBrainSetItem, kind: str) -> AiBrainAsset | None:
    card = (ctx.cards or {}).get("images" if kind == "image" else "passages") or {}
    sources = card_sources(card)
    rows: list[AiBrainAsset] = []
    visual = (it.options or {}).get("image_kind")
    categories = SCHEME_CATEGORIES if visual == "scheme" else PICTURE_CATEGORIES if visual == "picture" else IMAGE_CATEGORIES
    if "exam" in sources:
        stmt = test_assets(ctx.set.sector, ctx.set.grade_level, it.subject, kind)
        if kind == "image":
            stmt = stmt.where(AiBrainAsset.category.in_(categories))
        else:
            stmt = stmt.where(AiBrainAsset.word_count.between(30, 700))
        if ctx.used_assets:
            stmt = stmt.where(AiBrainAsset.id.not_in(ctx.used_assets))
        rows += list((await db.scalars(stmt.limit(300))).all())
    if "book" in sources:
        books = ctx.books.get(it.section) or []
        if books:
            stmt = select(AiBrainAsset).where(AiBrainAsset.book_id.in_(books), AiBrainAsset.kind == kind, AiBrainAsset.hidden.is_(False))
            if kind == "image":
                stmt = stmt.where(AiBrainAsset.category.in_(categories))
            else:
                stmt = stmt.where(AiBrainAsset.word_count.between(30, 700))
            if ctx.used_assets:
                stmt = stmt.where(AiBrainAsset.id.not_in(ctx.used_assets))
            rows += list((await db.scalars(stmt.limit(300))).all())
    if kind == "image":
        figures = [a for a in rows if not _rule_asset(a)]
        if figures:
            rows = figures
    if not rows:
        return None
    own = (it.options or {}).get("passage_sentences") or passage_cfg(ctx, it.section).get("sentences")
    want = int(own or 0) * WORDS_PER_SENTENCE
    rows = sorted(rows, key=lambda a: (a.topic_id != it.topic_id, abs((a.word_count or 0) - want) // 40 if want else 0, random.random()))
    ctx.used_assets.add(rows[0].id)
    return rows[0]


def _copy_old(it: AiBrainSetItem, q: AiBrainTestQuestion | AiBrainSetItem | BankPick) -> None:
    _set_source(it, q)
    n_ch = (it.options or {}).get("n_choices")
    it.stem, it.options = q.stem, {**dict(q.options or {}), **({"n_choices": n_ch} if n_ch else {})}
    it.answer_1, it.answer_2 = q.answer_1, q.answer_2
    it.explanation, it.bloom, it.steps, it.difficulty = q.explanation, q.bloom, q.steps, q.difficulty
    if q.topic_id:
        it.topic_id, it.topic_title = q.topic_id, q.topic_title or it.topic_title
    it.status, it.flag_reason = "draft", None


async def remember_item(db: AsyncSession, s: AiBrainSet, it: AiBrainSetItem) -> None:
    """Yoxlanmış sualı beyinə yazır. Növbəti sual bu qeyddən yeni mətnlə düzəlir."""
    if it.status not in ("draft", "approved") or not (it.stem or "").strip() or it.id is None:
        return
    row = await db.scalar(select(AiBrainMemory).where(AiBrainMemory.item_id == it.id))
    if row is None:
        row = AiBrainMemory(item_id=it.id, stem=it.stem.strip(), sector=s.sector, grade_level=s.grade_level, qtype=it.qtype)
        db.add(row)
    row.sector, row.grade_level, row.subject = s.sector, s.grade_level, it.subject
    row.topic_title, row.qtype, row.multi, row.target = it.topic_title, it.qtype, bool(it.multi), it.target or "medium"
    row.stem = it.stem.strip()
    row.answer = str((it.options or {}).get("correct_key") or it.answer_1 or "") or None
    row.explanation = it.explanation
    row.choices = (it.options or {}).get("choices") or None


async def forget_item(db: AsyncSession, item_id: int) -> None:
    row = await db.scalar(select(AiBrainMemory).where(AiBrainMemory.item_id == item_id))
    if row is not None:
        await db.delete(row)


async def brain_rows(db: AsyncSession, ctx: _Ctx, it: AiBrainSetItem) -> list[AiBrainMemory]:
    s = ctx.set
    stmt = (
        select(AiBrainMemory)
        .where(
            AiBrainMemory.sector == s.sector,
            AiBrainMemory.grade_level == s.grade_level,
            AiBrainMemory.subject == it.subject,
            AiBrainMemory.qtype == it.qtype,
            AiBrainMemory.multi == bool(it.multi),
        )
        .order_by(AiBrainMemory.id.desc())
        .limit(12)
    )
    rows = list((await db.scalars(stmt)).all())
    if it.topic_title:
        rows.sort(key=lambda r: r.topic_title != it.topic_title)
    if len(rows) < 3:
        old = (
            await db.scalars(
                select(AiBrainSetItem)
                .join(AiBrainSet, AiBrainSet.id == AiBrainSetItem.set_id)
                .where(
                    AiBrainSet.sector == s.sector,
                    AiBrainSet.grade_level == s.grade_level,
                    AiBrainSetItem.subject == it.subject,
                    AiBrainSetItem.qtype == it.qtype,
                    AiBrainSetItem.status == "approved",
                    AiBrainSetItem.stem.is_not(None),
                    AiBrainSetItem.id != (it.id or 0),
                )
                .order_by(AiBrainSetItem.id.desc())
                .limit(6)
            )
        ).all()
        known = {r.item_id for r in rows}
        for prev in old:
            if prev.id in known:
                continue
            host = await db.get(AiBrainSet, prev.set_id)
            if host is None:
                continue
            await remember_item(db, host, prev)
            known.add(prev.id)
        rows = list((await db.scalars(stmt)).all())
        if it.topic_title:
            rows.sort(key=lambda r: r.topic_title != it.topic_title)
    return rows[:3]


def brain_block(rows: list[AiBrainMemory]) -> str:
    lines = ["Beyindəki yoxlanmış suallar. Mövzunu, tipi və cavab qaydasını götür. Mətni köçürmə, yeni sual yaz:"]
    for r in rows:
        bit = f"- [{r.topic_title or 'mövzu'} · {r.target}] {r.stem}"
        if r.answer:
            bit += f" Cavab: {r.answer}."
        if r.explanation:
            bit += f" İzah: {r.explanation[:240]}"
        lines.append(bit)
    return "\n".join(lines)


def _old_block(q: AiBrainTestQuestion) -> str:
    lines = [q.stem]
    for c in (q.options or {}).get("choices") or []:
        lines.append(f"{c['key']}) {c.get('text', '')}")
    key = (q.options or {}).get("correct_key")
    if key:
        lines.append(f"Cavab: {key}")
    return "\n".join(lines)


async def _generate(db: AsyncSession, ctx: _Ctx, batch: list[AiBrainSetItem], image: bytes | None, asset: AiBrainAsset | None) -> float:
    s, first = ctx.set, batch[0]
    subject = SET_SUBJECT_NAMES.get(first.subject or "", first.subject or "ümumi")
    passage = first.passage
    extra = ""
    passage_field = ""
    passage_ai = "ai" in card_sources((ctx.cards or {}).get("passages")) or not (ctx.cards or {}).get("passages")
    if first.group_no is not None and not passage and passage_ai:
        sentences = (first.options or {}).get("passage_sentences") or passage_cfg(ctx, first.section).get("sentences")
        layout = (ctx.set.config or {}).get("layout") or {}
        if not (first.options or {}).get("passage_sentences"):
            for a, b in layout.get("passages") or []:
                if a <= first.number <= b:
                    own = (layout.get("passage_sentences") or {}).get(str(a))
                    if own:
                        sentences = own
                    break
        size = f"təxminən {int(sentences)} cümləlik" if sentences else "120–200 sözlük"
        extra += (
            f"Əvvəlcə {s.grade_level}-ci sinif üçün {size} orijinal oxu mətni yaz (passage), suallar həmin mətnə aid olsun. "
            "Mətni bir bütöv yaz: sətir sonunda sözü tire ilə kəsmə, sözlərin arasına boşluq qoy, mətnə izah və ya işarə əlavə etmə.\n"
        )
        passage_field = '"passage":"oxu mətni",'
    parts: list[str] = []
    topic = await _topic_text(db, ctx, first.topic_id)
    if first.topic_title:
        parts.append(f"Mövzu: «{first.topic_title}»")
    if topic:
        parts.append(f"Dərslik mətni:\n{topic}")
    examples = await _examples(db, ctx, first)
    if examples:
        parts.append("Köhnə testlərimizdən nümunələr (üslub üçün, köçürmə):\n\n" + "\n\n".join(_old_block(q) for q in examples))
    brains = await brain_rows(db, ctx, first) if db is not None else []
    if brains:
        parts.append(brain_block(brains))
    if passage:
        parts.append(f"Oxu mətni (suallar bu mətnə aid olsun):\n{passage}")
    tasks = []
    for it in batch:
        line = f"#{it.number} [{_qkey(it)}] çətinlik: {it.target}"
        book = it.options or {}
        bloom = book.get("bloom_target")
        if isinstance(bloom, int) and 1 <= bloom <= 6:
            line += f", Bloom {bloom} ({BLOOM_NAMES[bloom - 1]})"
        if book.get("steps_target"):
            line += f", həll addımı {book['steps_target']}"
        if book.get("sentence_len"):
            line += f", cümlə təxminən {book['sentence_len']} söz"
        dens = book.get("concept_density")
        if dens is not None:
            line += f", anlayış sıxlığı {dens}/1000 söz"
            if float(dens) >= 8:
                line += "; sual mövzunun terminləri və anlayışlar arasındakı əlaqə üzərində qurulsun"
        aq = sample_match(ctx.sample, it.number, it.subject, (ctx.set.config or {}).get("layout"))
        prof = (aq.analysis or {}) if aq is not None else {}
        if prof.get("chars"):
            line += f" — nümunədə təxminən {prof['chars']} simvol"
        if prof.get("distractor"):
            line += f", çaşdırıcılıq {prof['distractor']}/5"
        if prof.get("reason"):
            line += f". Nümunənin çətinlik səbəbi: {prof['reason']}"
        spec = choice_spec(it)
        if spec:
            line += f" — {spec[0]} bənd, hər bənd üçün hərflər: {'/'.join('ABCDE'[: spec[1]])}"
        n_ch = int((it.options or {}).get("n_choices") or 0)
        if n_ch and it.qtype == "mcq":
            line += f" — dəqiq {n_ch} variant ({'–'.join('ABCDE'[:n_ch][:: n_ch - 1])})"
        if (it.options or {}).get("rewrite"):
            line += " — əvvəlki mətn köhnə suala oxşadı. Eyni mövzuda tamamilə yeni sual yaz, köhnə mətni təkrarlama."
        if it.origin == "variant":
            q = await _source_of(db, it)
            if q is not None:
                keep = "rəqəmləri, adları, konteksti dəyiş" + ("; quruluş nümunədəki eyni nömrə kimi olsun" if ctx.sample else "; quruluş və çətinlik eyni qalsın")
                line += f" — bu sualın variantını yaz ({keep}):\n" + _old_block(q)
        if image is not None:
            line += " — sual verilən şəkilə əsaslansın, şəkil sualın yanında çap olunacaq («şəkildə…» deyə istinad et). Stemə şəklin təsvirini və mötərizəli izah yazma."
            if asset is not None and asset.description:
                line += f" Şəklin təsviri: {asset.description}"
        elif it.want_image and "ai" in card_sources((ctx.cards or {}).get("images")):
            kind_word = "sxem" if (it.options or {}).get("image_kind") == "scheme" else "şəkil" if (it.options or {}).get("image_kind") == "picture" else "şəkil və ya sxem"
            line += f" — sual {kind_word} əsasında olsun; {kind_word} sualın mətnində aydın təsvir et."
        tasks.append(line)
    sample_rows = [q for it in batch if (q := sample_match(ctx.sample, it.number, it.subject, (ctx.set.config or {}).get("layout")))]
    sample_text, sample_images = await sample_parts(ctx.sample, [it.number for it in batch], sample_rows)
    if sample_text:
        parts.append(sample_text)
    parts.append("Yazılacaq suallar:\n" + "\n".join(tasks))
    content: list[dict] | str = "\n\n".join(parts)
    images = ([image] if image is not None else []) + sample_images
    if images:
        content = [{"type": "text", "text": content}] + [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(img).decode('ascii')}"}} for img in images
        ]
    prompt = GEN_PROMPT.format(
        grade=s.grade_level, subject=subject, lang=lang_rule(s.sector, first.subject),
        qrule="\n".join(f"[{k}] {QTYPE_RULES[k]}" for k in dict.fromkeys(_qkey(it) for it in batch)),
        extra=extra, passage_field=passage_field,
    )
    reply, cost = await claude_chat(db, [{"role": "system", "content": prompt}, {"role": "user", "content": content}], max_tokens=12000)
    got, new_passage = parse_generated(_extract_json_object(reply))
    for it in batch:
        g = got.get(it.number)
        if not g or not g["stem"]:
            it.status, it.flag_reason = "error", "AI bu nömrəyə sual qaytarmadı"
            continue
        if new_passage and it.group_no is not None:
            from app.services.ai_brain_set_outputs import clean_passage

            it.passage = clean_passage(new_passage)
        a1 = norm_item_answer(it.qtype, it.multi, g["answer"])
        opts: dict = {"choices": g["choices"] if it.qtype in ("mcq", "choice_group") else [], "correct_key": a1}
        spec = choice_spec(it)
        if spec:
            opts["choices"] = opts["choices"][: spec[0]]
            opts["parts"], opts["letters"] = spec
        if it.qtype == "essay":
            opts["model_answer"] = str(g["answer"] or "")
        n_ch = int((it.options or {}).get("n_choices") or 0)
        if n_ch and it.qtype == "mcq" and len(opts["choices"]) > n_ch:
            # Nümunədəki variant sayı: artıq variant atılır, düzgün cavab kənarda qalarsa sual yoxlanmalı olur.
            src = opts["choices"]
            correct = next((c for c in src if c["key"] == a1), None)
            picked = ([correct] if correct else []) + [c for c in src if c is not correct]
            picked = sorted(picked[:n_ch], key=src.index)
            remap = {c["key"]: "ABCDE"[j] for j, c in enumerate(picked)}
            opts["choices"] = [{"key": remap[c["key"]], "text": c["text"]} for c in picked]
            a1 = remap.get(a1) if a1 else a1
            opts["correct_key"] = a1
        if n_ch:
            opts["n_choices"] = n_ch
        it.stem, it.options, it.answer_1 = g["stem"], opts, a1 if it.qtype != "essay" else None
        it.explanation, it.bloom, it.steps, it.source_page = g["explanation"], g["bloom"], g["steps"], g["source_page"]
        it.difficulty = question_difficulty(it.bloom, it.steps)
        it.status = "checking"
        old = [row.stem for row in brains]
        sq = sample_match(ctx.sample, it.number, it.subject, (ctx.set.config or {}).get("layout"))
        if sq is not None:
            old.append(sq.text)
        old.extend(q.stem for q in examples if q.stem)
        if it.origin == "variant":
            src = await _source_of(db, it) if db is not None else None
            if src is not None and getattr(src, "stem", None):
                old.append(src.stem)
        if any(too_similar(it.stem, text) for text in old):
            it.status, it.flag_reason = "flagged", "Köhnə mətnə çox oxşayır"
    return cost


async def _check(db: AsyncSession, ctx: _Ctx, batch: list[AiBrainSetItem], image: bytes | None) -> float:
    todo = [it for it in batch if it.status == "checking" and it.qtype != "essay"]
    cost = 0.0
    answers: dict[int, str | None] = {}
    if todo:
        first = todo[0]
        subject = SET_SUBJECT_NAMES.get(first.subject or "", first.subject or "ümumi")
        text = "\n\n".join(question_text(it.number, it) for it in todo)
        if first.passage:
            text = f"Oxu mətni:\n{first.passage}\n\n{text}"
        content: list[dict] | str = text
        if image is not None:
            b64 = base64.b64encode(image).decode("ascii")
            content = [{"type": "text", "text": text}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        prompt = CHECK_PROMPT.format(grade=ctx.set.grade_level, subject=subject)
        reply, cost = await claude_chat(db, [{"role": "system", "content": prompt}, {"role": "user", "content": content}], max_tokens=3000)
        for a in _extract_json_object(reply).get("answers") or []:
            if isinstance(a, dict):
                try:
                    answers[int(a.get("n"))] = a.get("answer")
                except (TypeError, ValueError):
                    continue
    for it in batch:
        if it.status != "checking":
            continue
        if it.qtype != "essay":
            it.answer_2 = norm_item_answer(it.qtype, it.multi, answers.get(it.number))
        it.status, it.flag_reason = judge(it.qtype, it.multi, (it.options or {}).get("choices") or [], it.answer_1, it.answer_2)
    return cost


async def _store_image(asset: AiBrainAsset) -> tuple[bytes | None, str | None]:
    if not asset.object_key:
        return None, None
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    data = await asyncio.to_thread(storage.get_bytes, bucket, asset.object_key)
    if not data:
        return None, None
    name = f"{uuid.uuid4().hex}.jpg"
    await asyncio.to_thread(storage.upload_bytes, bucket, f"questions/{name}", data, "image/jpeg")
    return data, f"/api/media/questions/{name}"


def make_batches(items: list[AiBrainSetItem]) -> list[list[AiBrainSetItem]]:
    """Oxu mətni qrupu, fənn, mövzu və tip üzrə 5-lik; şəkilli sual tək. Mətn qrupun ilk uğurlu sorğusunda yazılır, sonra paylaşılır."""
    groups: dict[tuple, list[AiBrainSetItem]] = {}
    out: list[list[AiBrainSetItem]] = []
    for it in sorted(items, key=lambda x: x.number):
        if it.want_image:
            out.append([it])
            continue
        key = ("g", it.section, it.group_no) if it.group_no is not None else (it.section, it.topic_id, _qkey(it), it.origin == "variant")
        groups.setdefault(key, []).append(it)
    for rows in groups.values():
        out.extend(rows[i : i + BATCH] for i in range(0, len(rows), BATCH))
    return sorted(out, key=lambda b: b[0].number)


def share_passage(batch: list[AiBrainSetItem], items: list[AiBrainSetItem]) -> None:
    text = next((it.passage for it in batch if it.passage), None)
    group = batch[0].group_no
    if not text or group is None:
        return
    section = batch[0].section
    for it in items:
        if it.group_no == group and it.section == section:
            it.passage = text


async def recount_set(db: AsyncSession, s: AiBrainSet) -> None:
    rows = (await db.execute(select(AiBrainSetItem.status, func.count()).where(AiBrainSetItem.set_id == s.id).group_by(AiBrainSetItem.status))).all()
    counts = dict(rows)
    s.n_items = sum(counts.values())
    s.n_done = sum(c for st, c in counts.items() if st not in ("pending", "checking"))
    s.n_flagged = counts.get("flagged", 0) + counts.get("error", 0)


async def claim_next_set(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainSet)
        .where(
            or_(
                AiBrainSet.status == "queued",
                and_(AiBrainSet.status == "processing", or_(AiBrainSet.lease_until.is_(None), AiBrainSet.lease_until < now)),
                and_(AiBrainSet.status == "ready", AiBrainSet.n_items > 0, AiBrainSet.n_done < AiBrainSet.n_items),
            )
        )
        .order_by(AiBrainSet.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    s = await db.scalar(stmt)
    if s is None:
        await db.rollback()
        return None
    s.status, s.status_message, s.lease_until = "processing", "Suallar yaradılır…", now + timedelta(seconds=LEASE_S)
    await db.commit()
    return s.id


async def process_set(db: AsyncSession, set_id: int) -> None:
    s = await db.get(AiBrainSet, set_id)
    if s is None:
        return
    ctx = _Ctx(s)
    ctx.sample = await load_sample(db, (s.config or {}).get("sample_id"))
    all_items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id))).all()
    ctx.used_q = {it.source_question_id for it in all_items if it.source_question_id}
    ctx.used_items = {it.source_item_id for it in all_items if it.source_item_id}
    ctx.used_bank = {it.source_bank_id for it in all_items if it.source_bank_id}
    ctx.used_assets = {it.asset_id for it in all_items if it.asset_id}
    passages: dict[tuple[str, int], str | None] = {}
    ai_off = False
    for _attempt in range(3):
        all_items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id))).all()
        pending = [it for it in all_items if it.status in ("pending", "checking")]
        if not pending:
            break
        for it in all_items:
            if it.group_no is not None and it.passage:
                passages[(it.section, it.group_no)] = it.passage
        for it in pending:
            if it.origin in ("bank", "variant") and not (it.source_question_id or it.source_item_id or it.source_bank_id):
                q = await _pick_old(db, ctx, it, in_bank=it.origin == "bank")
                if q is None:
                    it.origin = "ai"
                elif it.origin == "bank":
                    if isinstance(q, AiBrainTestQuestion):
                        s.cost_usd = (s.cost_usd or 0) + await ensure_answered(db, q)
                    if isinstance(q, AiBrainTestQuestion) and not answered(q):
                        it.origin = "ai"
                    else:
                        _copy_old(it, q)
                else:
                    _set_source(it, q)
            slot = (it.section, it.group_no) if it.group_no is not None else None
            if slot is not None and slot not in passages:
                asset = await _pick_asset(db, ctx, it, "passage") if card_sources((ctx.cards or {}).get("passages")) & {"book", "exam"} else None
                passages[slot] = asset.text if asset else None
                if asset:
                    it.asset_id = asset.id
            if slot is not None:
                it.passage = passages.get(slot)
        for it in all_items:
            await remember_item(db, s, it)
        await db.commit()

        todo = [it for it in pending if it.status in ("pending", "checking")]
        for batch in make_batches(todo):
            image = asset = None
            s.lease_until = datetime.utcnow() + timedelta(seconds=max(LEASE_S, 600))
            try:
                if batch[0].want_image and card_sources((ctx.cards or {}).get("images")) & {"book", "exam"}:
                    asset = await _pick_asset(db, ctx, batch[0], "image")
                    if asset is not None:
                        image, url = await _store_image(asset)
                        if image is not None:
                            batch[0].asset_id, batch[0].image_url = asset.id, url
                if any(it.status == "pending" for it in batch):
                    s.cost_usd = (s.cost_usd or 0) + await _generate(db, ctx, batch, image, asset)
                    share_passage(batch, todo)
                missing = [it for it in batch if it.status == "error" and it.flag_reason == "AI bu nömrəyə sual qaytarmadı"]
                for it in missing:
                    it.status, it.flag_reason = "pending", None
                    s.cost_usd = (s.cost_usd or 0) + await _generate(db, ctx, [it], image, asset)
                    share_passage([it], todo)
                for _ in range(2):
                    copies = [it for it in batch if it.flag_reason == "Köhnə mətnə çox oxşayır"]
                    if not copies:
                        break
                    for it in copies:
                        it.options = {**(it.options or {}), "rewrite": True}
                        it.status, it.flag_reason = "pending", None
                        s.cost_usd = (s.cost_usd or 0) + await _generate(db, ctx, [it], image, asset)
                        share_passage([it], todo)
                for it in batch:
                    if it.flag_reason == "Köhnə mətnə çox oxşayır":
                        it.status, it.flag_reason = "error", "Köhnə mətnə oxşayan sual yazılmadı"
                s.cost_usd = (s.cost_usd or 0) + await _check(db, ctx, batch, image)
                for it in batch:
                    await remember_item(db, s, it)
            except OcrUnavailable:
                ai_off = True
                break
            except Exception as exc:  # noqa: BLE001
                logger.warning("dəst %s nömrə %s yaradılmadı: %s", set_id, batch[0].number, exc)
                for it in batch:
                    it.status, it.flag_reason = "error", f"Yaradılmadı: {exc}"[:300]
            await recount_set(db, s)
            s.status_message = f"Yaradılır: {s.n_done}/{s.n_items}"
            s.lease_until = datetime.utcnow() + timedelta(seconds=max(LEASE_S, 600))
            await db.commit()
        if ai_off:
            break

    if not ai_off:
        left = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id, AiBrainSetItem.status.in_(("pending", "checking"))))).all()
        for it in left:
            it.status, it.flag_reason = "error", "Sual yarımçıq qaldı"
    await recount_set(db, s)
    if ai_off:
        s.status, s.status_message = "error", "AI deaktivdir — suallar yaradılmadı"
    else:
        s.status = "ready"
        s.status_message = f"{s.n_done}/{s.n_items} sual hazır" + (f" · {s.n_flagged} yoxlanmalı" if s.n_flagged else "")
    s.lease_until = None
    await db.commit()


def _metrics(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: data[k] for k in ("bloom", "steps_avg", "sentence_len", "concept_density") if k in data}


async def topics_for(db: AsyncSession, book_ids: list[int], topic_ids: list[int]) -> list[tuple]:
    stmt = select(AiBrainBookTopic).where(AiBrainBookTopic.start_page.is_not(None))
    stmt = stmt.where(AiBrainBookTopic.id.in_(topic_ids)) if topic_ids else stmt.where(AiBrainBookTopic.book_id.in_(book_ids or [-1]))
    rows = (await db.scalars(stmt.order_by(AiBrainBookTopic.book_id, AiBrainBookTopic.order_no))).all()
    return [(t.id, t.title, float((t.end_page or t.start_page) - t.start_page + 1), _metrics(t.metrics_json)) for t in rows]
