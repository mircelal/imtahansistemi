"""AI Beyni çətinlik analizi: mövzu mətninin ağırlığı (yerli), anlayışlar və tapşırıqların Bloom səviyyəsi (AI) → 0–100 bal."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AiBrainBook, AiBrainBookPage, AiBrainBookTopic
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat
from app.services.ai_question_generate import _extract_json_object

logger = logging.getLogger(__name__)

TOPIC_MAX_PAGES = 15
TOPIC_TEXT_CHARS = 12000
MIN_WORDS_FOR_AI = 40
LONG_WORD = 10
BLOOM_LABELS = ("Xatırlama", "Anlama", "Tətbiq", "Təhlil", "Qiymətləndirmə", "Yaratma")
SUBJECT_NAMES = {"ana_dili": "ana dili", "riyaziyyat": "riyaziyyat", "ingilis": "ingilis dili", "tebiet": "təbiət"}
WEIGHTS = {"text": 0.2, "concepts": 0.2, "bloom": 0.35, "steps": 0.25}

PROMPT = (
    "Sən təhsil metodistisən. {grade}-ci sinif {subject} dərsliyinin «{title}» mövzusunun mətni verilib (OCR ola bilər).\n"
    'Yalnız JSON qaytar: {{"concepts":["mövzuda yeni öyrədilən anlayış və ya qayda"],'
    '"tasks":[{{"bloom":1-6,"steps":1-10}}]}}\n'
    "- concepts: yalnız bu mövzuda yeni təqdim olunan anlayışlar, terminlər, qaydalar (ən çoxu 30), kitabın dilində.\n"
    "- tasks: mətndəki hər tapşırıq, sual və çalışma üçün bir element (ən çoxu 40).\n"
    "- bloom: 1 xatırlama, 2 anlama, 3 tətbiq, 4 təhlil, 5 qiymətləndirmə, 6 yaratma.\n"
    "- steps: şagirdin cavaba çatmaq üçün etməli olduğu ayrı düşüncə və ya hesablama addımlarının sayı."
)


def text_metrics(text: str) -> dict:
    words = re.findall(r"[^\W\d_]+", text or "")
    n = len(words)
    sentences = [s for s in re.split(r"[.!?…]+", text or "") if re.search(r"[^\W\d_]{2,}", s)]
    return {
        "words": n,
        "sentence_len": round(n / max(1, len(sentences)), 1),
        "long_ratio": round(sum(1 for w in words if len(w) >= LONG_WORD) / max(1, n), 3),
    }


def parse_analysis(raw: dict) -> tuple[list[str], list[tuple[int, int]]]:
    concepts = [" ".join(str(c).split())[:120] for c in (raw.get("concepts") or []) if str(c).strip()][:30]
    tasks: list[tuple[int, int]] = []
    for t in (raw.get("tasks") or [])[:40]:
        if not isinstance(t, dict):
            continue
        try:
            bloom = min(6, max(1, int(t.get("bloom"))))
            steps = min(10, max(1, int(t.get("steps") or 1)))
        except (TypeError, ValueError):
            continue
        tasks.append((bloom, steps))
    return concepts, tasks


def build_metrics(text: str, concepts: list[str], tasks: list[tuple[int, int]]) -> dict:
    m = text_metrics(text)
    bloom = [0] * 6
    for b, _ in tasks:
        bloom[b - 1] += 1
    m.update(
        concepts=len(concepts),
        concept_list=concepts,
        concept_density=round(len(concepts) * 1000 / max(1, m["words"]), 1),
        tasks=len(tasks),
        bloom=bloom,
        bloom_avg=round(sum(b for b, _ in tasks) / len(tasks), 2) if tasks else None,
        steps_avg=round(sum(s for _, s in tasks) / len(tasks), 2) if tasks else None,
    )
    return m


def _scale(v: float, lo: float, hi: float) -> float:
    return min(1.0, max(0.0, (v - lo) / (hi - lo)))


def difficulty_score(m: dict) -> float:
    parts = {"text": 0.6 * _scale(m["sentence_len"], 6, 20) + 0.4 * _scale(m["long_ratio"], 0.05, 0.3)}
    if m.get("concepts") is not None and m.get("words", 0) >= MIN_WORDS_FOR_AI:
        parts["concepts"] = _scale(m["concept_density"], 0, 25)
    if m.get("bloom_avg") is not None:
        parts["bloom"] = _scale(m["bloom_avg"], 1, 5)
    if m.get("steps_avg") is not None:
        parts["steps"] = _scale(m["steps_avg"], 1, 6)
    total = sum(WEIGHTS[k] for k in parts)
    return round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()) / total, 1)


def book_summary(topics: list[tuple[float, dict]]) -> dict:
    """topics: (bal, metrics). Söz sayına görə çəkili orta."""
    weight = sum(max(1, m.get("words", 0)) for _, m in topics)
    bloom = [sum(m.get("bloom", [0] * 6)[i] for _, m in topics) for i in range(6)]
    n_tasks = sum(bloom)

    def avg(key: str) -> float | None:
        vals = [(m[key], max(1, m.get("words", 0))) for _, m in topics if m.get(key) is not None]
        return round(sum(v * w for v, w in vals) / sum(w for _, w in vals), 2) if vals else None

    return {
        "topics": len(topics),
        "difficulty": round(sum(d * max(1, m.get("words", 0)) for d, m in topics) / max(1, weight), 1),
        "bloom": bloom,
        "bloom_avg": round(sum((i + 1) * c for i, c in enumerate(bloom)) / n_tasks, 2) if n_tasks else None,
        "sentence_len": avg("sentence_len"),
        "concept_density": avg("concept_density"),
        "steps_avg": avg("steps_avg"),
    }


def topic_text(pages: dict[int, str], start: int, end: int | None) -> str:
    last = min(end or start, start + TOPIC_MAX_PAGES - 1)
    return "\n".join(pages.get(p, "") for p in range(start, last + 1))[:TOPIC_TEXT_CHARS]


async def analyze_topic(db: AsyncSession, book: AiBrainBook, title: str, text: str) -> tuple[dict, float]:
    if len(re.findall(r"[^\W\d_]+", text)) < MIN_WORDS_FOR_AI:
        return build_metrics(text, [], []), 0.0
    prompt = PROMPT.format(grade=book.grade_level or "?", subject=SUBJECT_NAMES.get(book.subject, book.subject), title=title)
    reply, cost = await claude_chat(
        db, [{"role": "system", "content": prompt}, {"role": "user", "content": text}], max_tokens=3000
    )
    concepts, tasks = parse_analysis(_extract_json_object(reply))
    return build_metrics(text, concepts, tasks), cost


async def claim_analysis_book(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainBook)
        .where(
            AiBrainBook.status.in_(("ready", "partial")),
            AiBrainBook.topics_status == "ready",
            or_(
                AiBrainBook.analysis_status == "pending",
                and_(
                    AiBrainBook.analysis_status == "processing",
                    or_(AiBrainBook.lease_until.is_(None), AiBrainBook.lease_until < now),
                ),
            ),
        )
        .order_by(AiBrainBook.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    book = await db.scalar(stmt)
    if book is None:
        await db.rollback()
        return None
    book.analysis_status = "processing"
    book.analysis_message = "Çətinlik analiz olunur…"
    book.lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return book.id


async def process_analysis(db: AsyncSession, book_id: int) -> None:
    book = await db.get(AiBrainBook, book_id)
    if book is None:
        return
    topics = (
        await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id).order_by(AiBrainBookTopic.order_no))
    ).all()
    todo = [t for t in topics if t.difficulty is None and t.start_page]
    pages = {}
    if todo:
        rows = (
            await db.execute(select(AiBrainBookPage.page_no, AiBrainBookPage.content).where(AiBrainBookPage.book_id == book_id))
        ).all()
        pages = {p: c or "" for p, c in rows}
    failed = 0
    for i, t in enumerate(todo, 1):
        try:
            metrics, cost = await analyze_topic(db, book, t.title, topic_text(pages, t.start_page, t.end_page))
        except OcrUnavailable:
            book.analysis_status, book.analysis_message, book.lease_until = "error", "AI deaktivdir — analiz edilmədi", None
            await db.commit()
            return
        except Exception as exc:  # noqa: BLE001
            logger.warning("kitab %s mövzu %s analiz olunmadı: %s", book_id, t.id, exc)
            failed += 1
            continue
        t.difficulty = difficulty_score(metrics)
        t.metrics_json = json.dumps(metrics, ensure_ascii=False)
        book.cost_usd = (book.cost_usd or 0) + cost
        book.analysis_message = f"Analiz: {i}/{len(todo)} mövzu"
        book.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
        await db.commit()

    done = [(t.difficulty, json.loads(t.metrics_json)) for t in topics if t.difficulty is not None and t.metrics_json]
    if done:
        summary = book_summary(done)
        book.difficulty = summary["difficulty"]
        book.analysis_json = json.dumps(summary, ensure_ascii=False)
        book.analysis_status = "ready"
        book.analysis_message = f"Çətinlik {summary['difficulty']:.0f}/100 · {len(done)} mövzu" + (
            f" · {failed} mövzu analiz olunmadı" if failed else ""
        )
    else:
        book.analysis_status = "error"
        book.analysis_message = "Analiz üçün səhifəsi olan mövzu yoxdur" if not failed else "Analiz alınmadı"
    book.lease_until = None
    await db.commit()
