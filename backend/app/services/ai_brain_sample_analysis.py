"""Format nümunəsinin xırda analizi: həcm, çətinlik səbəbi, çaşdırıcılıq, şəkil və sxem."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AiBrainSample, AiBrainSampleQuestion
from app.services.ai_brain_books import claude_chat
from app.services.ai_question_generate import _extract_json_object

LEVELS = ("easy", "medium", "hard")
FEATURES = ("figure", "scheme", "table", "formula", "passage")
FEATURE_WORDS = {
    "figure": re.compile(r"şəkil|şəkl|foto|rasm", re.I),
    "scheme": re.compile(r"sxem|diaqram|qrafik|çertyoj", re.I),
    "table": re.compile(r"cədvəl|jadval", re.I),
    "formula": re.compile(r"[=+\-×÷√^]|düstur|tənlik", re.I),
    "passage": re.compile(r"mətn|oxu", re.I),
}
BATCH = 6

ANALYZE_PROMPT = """Sən imtahan analitiksən. Hər sualı ayrıca qiymətləndir.
Yalnız JSON qaytar: {"items":[{"n":nömrə,"difficulty":"easy|medium|hard","reason":"niyə asan, orta və ya çətin","steps":1-8,"bloom":1-6,"distractor":1-5 və ya null,"distractor_reason":"səhv variantlar nə qədər inandırıcıdır","features":["figure","scheme","table","formula","passage"]}]}
Qaydalar:
- easy: 1 addım, birbaşa xatırlama və ya tanıma. medium: 2-3 addım, tətbiq. hard: 4 və daha çox addım, təhlil və ya bir neçə şərt.
- reason qısa və konkret olsun: hansı bilik, neçə addım, nəyə görə.
- distractor yalnız variantlı sual üçündür: 1 zəif, 5 çox çaşdırıcı. Səbəbdə hansı variantın niyə inandırıcı olduğunu yaz.
- features yalnız sualda həqiqətən olanlar."""


def measure(text: str) -> dict:
    raw = text or ""
    words = re.findall(r"\w+", raw, flags=re.UNICODE)
    symbols = re.findall(r"[^\w\s]", raw, flags=re.UNICODE)
    choices = re.findall(r"(?:^|\n)\s*([A-Ea-e])\s*[\)\.]", raw)
    return {
        "chars": len(raw),
        "words": len(words),
        "symbols": len(symbols),
        "choices": len({c.upper() for c in choices}),
        "features": [name for name, rx in FEATURE_WORDS.items() if rx.search(raw)],
    }


def _pct(part: int, total: int) -> int:
    return round(100 * part / total) if total else 0


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    diffs = {lvl: 0 for lvl in LEVELS}
    kinds: dict[str, int] = {}
    feats = {f: 0 for f in FEATURES}
    distract = []
    hardest = easiest = None
    for row in rows:
        a = row.get("analysis") or {}
        lvl = a.get("difficulty") if a.get("difficulty") in LEVELS else None
        if lvl:
            diffs[lvl] += 1
        kind = row.get("kind") or "other"
        kinds[kind] = kinds.get(kind, 0) + 1
        for f in a.get("features") or []:
            if f in feats:
                feats[f] += 1
        if isinstance(a.get("distractor"), (int, float)):
            distract.append(float(a["distractor"]))
        chars = int(a.get("chars") or 0)
        if hardest is None or chars > hardest["chars"]:
            hardest = {"number": row["number"], "chars": chars, "difficulty": lvl, "reason": a.get("reason")}
        if lvl == "easy" and (easiest is None or chars < easiest["chars"]):
            easiest = {"number": row["number"], "chars": chars, "reason": a.get("reason")}
    judged = sum(diffs.values()) or 1
    return {
        "questions": n,
        "chars": sum(int((r.get("analysis") or {}).get("chars") or 0) for r in rows),
        "words": sum(int((r.get("analysis") or {}).get("words") or 0) for r in rows),
        "symbols": sum(int((r.get("analysis") or {}).get("symbols") or 0) for r in rows),
        "avg_chars": round(sum(int((r.get("analysis") or {}).get("chars") or 0) for r in rows) / n) if n else 0,
        "difficulty": {lvl: _pct(diffs[lvl], judged) for lvl in LEVELS},
        "kinds": {k: _pct(v, n) for k, v in kinds.items()},
        "features": {f: _pct(feats[f], n) for f in FEATURES},
        "avg_distractor": round(sum(distract) / len(distract), 1) if distract else None,
        "hardest": hardest,
        "easy_example": easiest,
    }


def mix_for(rows: list[AiBrainSampleQuestion], numbers: list[int]) -> list[int] | None:
    want = set(numbers)
    counts = {lvl: 0 for lvl in LEVELS}
    for q in rows:
        if q.number not in want:
            continue
        lvl = (q.analysis or {}).get("difficulty")
        if lvl in counts:
            counts[lvl] += 1
    total = sum(counts.values())
    if not total:
        return None
    return [_pct(counts[lvl], total) for lvl in LEVELS]


async def analyze_sample(db: AsyncSession, sample: AiBrainSample) -> float:
    rows = list((await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id).order_by(AiBrainSampleQuestion.number))).all())
    cost = 0.0
    for q in rows:
        q.analysis = measure(q.text)
    for i in range(0, len(rows), BATCH):
        batch = rows[i : i + BATCH]
        body = "\n\n".join(f"#{q.number} [{q.kind or 'other'}]\n{q.text}" for q in batch)
        try:
            reply, c = await claude_chat(db, [{"role": "system", "content": ANALYZE_PROMPT}, {"role": "user", "content": body}], max_tokens=4000)
            cost += c
            got = {int(it["n"]): it for it in (_extract_json_object(reply).get("items") or []) if isinstance(it, dict) and str(it.get("n", "")).isdigit()}
        except Exception:  # noqa: BLE001
            got = {}
        for q in batch:
            base = dict(q.analysis or {})
            it = got.get(q.number) or {}
            feats = [f for f in (it.get("features") or base.get("features") or []) if f in FEATURES]
            diff = it.get("difficulty") if it.get("difficulty") in LEVELS else None
            dist = it.get("distractor")
            base.update(
                {
                    "difficulty": diff,
                    "reason": str(it.get("reason") or "")[:400] or None,
                    "steps": it.get("steps") if isinstance(it.get("steps"), int) else None,
                    "bloom": it.get("bloom") if isinstance(it.get("bloom"), int) else None,
                    "distractor": int(dist) if isinstance(dist, (int, float)) else None,
                    "distractor_reason": str(it.get("distractor_reason") or "")[:300] or None,
                    "features": feats or base.get("features") or [],
                }
            )
            q.analysis = base
        sample.lease_until = sample.lease_until
        await db.commit()
    sample.analysis = summarize([{"number": q.number, "kind": q.kind, "analysis": q.analysis} for q in rows])
    await db.commit()
    return cost
