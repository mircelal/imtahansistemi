"""AI Beyni dərslik mövzuları: mündəricatı oxunmuş mətndən tapmaq, AI ilə bölmə → mövzu siyahısı, PDF səhifə aralıqları."""

from __future__ import annotations

import asyncio
import base64
import logging
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainBook, AiBrainBookPage, AiBrainBookTopic
from app.services.ai_brain_books import CLAUDE_DPI, LEASE_S, OcrUnavailable, _render, claude_chat, open_document
from app.services.ai_question_generate import _extract_json_object
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

TOC_KEYS = ("mündəricat", "mündərəcat", "içindəkilər", "mundericat", "содержание", "оглавление", "contents")
TOC_WINDOW = 20
TOC_MAX_PAGES = 6
_NUM_END = re.compile(r"[^\W\d_].*?\D(\d{1,3})\s*$")

TOC_PROMPT = (
    "Aşağıda dərsliyin mündəricat səhifələrinin mətni var (OCR ola bilər). Bölmələri və mövzuları çıxar.\n"
    'Yalnız JSON qaytar: {"items":[{"section":"bölmənin adı və ya null","title":"mövzunun adı","page":çap səhifəsi (int) və ya null}]}\n'
    "Qaydalar:\n"
    "- Mövzuları kitabdakı ardıcıllıqla ver.\n"
    "- Bölmə başlığını ayrıca mövzu kimi yazma — onu ardınca gələn mövzuların section sahəsinə yaz.\n"
    "- «Mündəricat», «Ön söz», «Lüğət», «Cavablar», «Ədəbiyyat» kimi xidməti hissələri at.\n"
    "- Mündəricat cədvəl şəklindədirsə, səhifə şəklinə bax; səhifə aralığı verilibsə (6-10) page = başlanğıc (6).\n"
    "- Mövzu adlarını kitabın dilində saxla, OCR səhvlərini düzəlt, nömrələri (1.2, §3) adın əvvəlindən sil."
)
HEADINGS_PROMPT = (
    "Dərsliyin mündəricatı yoxdur. Aşağıda hər PDF səhifəsinin ilk sətirləri verilib (p<nömrə>: ...).\n"
    "Bu başlıqlara əsasən kitabın bölmə və mövzularını müəyyən et.\n"
    'Yalnız JSON qaytar: {"items":[{"section":"bölmə və ya null","title":"mövzunun adı","page":mövzunun başladığı PDF səhifəsi (int)}]}\n'
    "Qaydalar: ardıcıllığı saxla; tapşırıq, şəkil altı yazısı və səhifə nömrəsini mövzu sayma; mövzu adlarını kitabın dilində yaz."
)


@dataclass
class TopicRow:
    section: str | None
    title: str
    printed_page: int | None
    start_page: int | None = None
    end_page: int | None = None


def _low(t: str) -> str:
    return (t or "").replace("İ", "i").lower()


def _norm(t: str) -> str:
    return re.sub(r"[^\w]|_|\d", "", _low(t))


def numbered_ratio(text: str) -> tuple[float, int]:
    """Sonu səhifə nömrəsi ilə bitən sətirlərin payı və sayı."""
    lines = [ln.strip() for ln in (text or "").splitlines() if len(re.findall(r"[^\W\d_]", ln)) >= 3]
    if not lines:
        return 0.0, 0
    n = sum(1 for ln in lines if _NUM_END.search(ln))
    return n / len(lines), n


def find_toc_pages(pages: dict[int, str], page_count: int) -> list[int]:
    window = [p for p in sorted(pages) if p <= TOC_WINDOW or p > page_count - TOC_WINDOW]
    keyed = [p for p in window if any(k in _low(pages[p]) for k in TOC_KEYS)]
    if keyed:
        start = max(keyed, key=lambda p: numbered_ratio(pages[p])[1])
    else:
        dense = [p for p in window if numbered_ratio(pages[p])[0] >= 0.5 and numbered_ratio(pages[p])[1] >= 8]
        if not dense:
            return []
        start = max(dense, key=lambda p: numbered_ratio(pages[p])[1])
    out = [start]
    while len(out) < TOC_MAX_PAGES and (nxt := out[-1] + 1) in pages:
        ratio, n = numbered_ratio(pages[nxt])
        if ratio < 0.35 or n < 4:
            break
        out.append(nxt)
    return out


def parse_items(raw: dict) -> list[TopicRow]:
    out: list[TopicRow] = []
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        title = " ".join(str(it.get("title") or "").split())[:500]
        if len(title) < 2:
            continue
        section = " ".join(str(it.get("section") or "").split())[:250] or None
        if section and section.lower() in ("null", "none"):
            section = None
        try:
            page = int(it.get("page")) if it.get("page") not in (None, "") else None
        except (TypeError, ValueError):
            page = None
        out.append(TopicRow(section, title, page))
    return out


def page_offset(rows: list[TopicRow], pages: dict[int, str], skip: set[int]) -> int:
    """PDF səhifəsi − çap səhifəsi: səhifədəki tək nömrə sətirləri və kitabda tapılan mövzu başlıqları üzrə səsvermə."""
    offsets: Counter[int] = Counter()
    for p, text in pages.items():
        for ln in text.splitlines():
            s = ln.strip()
            if s.isdigit() and 0 < int(s) <= p and 0 <= p - int(s) <= 40:
                offsets[p - int(s)] += 1
    normed = {p: _norm(t) for p, t in pages.items() if p not in skip}
    for r in rows:
        key = _norm(r.title)[:24]
        if r.printed_page is None or len(key) < 6:
            continue
        for p in range(max(1, r.printed_page - 5), r.printed_page + 41):
            if key in normed.get(p, ""):
                offsets[p - r.printed_page] += 3
                break
    return offsets.most_common(1)[0][0] if offsets else 0


def assign_ranges(rows: list[TopicRow], offset: int, page_count: int) -> list[TopicRow]:
    for r in rows:
        if r.printed_page is not None:
            r.start_page = min(max(1, r.printed_page + offset), max(page_count, 1))
    starts = [r.start_page for r in rows]
    for i, r in enumerate(rows):
        if r.start_page is None:
            continue
        nxt = next((s for s in starts[i + 1 :] if s is not None and s >= r.start_page), None)
        r.end_page = max(r.start_page, nxt - 1) if nxt is not None else page_count
    return rows


def headings_digest(pages: dict[int, str], skip: set[int]) -> str:
    out = []
    for p in sorted(pages):
        if p in skip:
            continue
        lines = [ln.strip() for ln in pages[p].splitlines() if len(re.findall(r"[^\W\d_]", ln)) >= 3][:3]
        if lines:
            out.append(f"p{p}: " + " | ".join(ln[:100] for ln in lines))
    return "\n".join(out)[:60000]


async def _toc_images(book: AiBrainBook, toc: list[int]) -> list[bytes]:
    """Mündəricat cədvəl şəklində ola bilər — düzülüşü görmək üçün səhifə şəkilləri."""
    if not book.object_key:
        return []
    try:
        data = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, book.object_key)
        doc = await asyncio.to_thread(open_document, data, book.original_filename or "")
    except Exception:  # noqa: BLE001
        return []
    try:
        return [await asyncio.to_thread(_render, doc[p - 1], CLAUDE_DPI, "jpeg") for p in toc if p <= doc.page_count]
    finally:
        doc.close()


async def extract_topics(db: AsyncSession, book: AiBrainBook) -> tuple[list[TopicRow], str, float]:
    """(mövzular, mənbə toc|ai, xərc)."""
    rows = (
        await db.execute(
            select(AiBrainBookPage.page_no, AiBrainBookPage.content).where(AiBrainBookPage.book_id == book.id)
        )
    ).all()
    pages = {p: c or "" for p, c in rows}
    toc = find_toc_pages(pages, book.page_count)
    if toc:
        text = "\n\n".join(f"--- səhifə {p} ---\n{pages[p]}" for p in toc)
        content: list[dict] = [{"type": "text", "text": text}]
        content += [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(j).decode()}"}}
            for j in await _toc_images(book, toc)
        ]
        reply, cost = await claude_chat(
            db, [{"role": "system", "content": TOC_PROMPT}, {"role": "user", "content": content}], max_tokens=6000
        )
        items = parse_items(_extract_json_object(reply))
        if len(items) >= 3:
            return assign_ranges(items, page_offset(items, pages, set(toc)), book.page_count), "toc", cost
    else:
        cost = 0.0
    reply, cost2 = await claude_chat(
        db,
        [{"role": "system", "content": HEADINGS_PROMPT}, {"role": "user", "content": headings_digest(pages, set(toc))}],
        max_tokens=6000,
    )
    items = parse_items(_extract_json_object(reply))
    return assign_ranges(items, 0, book.page_count), "ai", cost + cost2


async def save_topics(db: AsyncSession, book_id: int, rows: list[TopicRow], source: str) -> None:
    """Mövzuları əvəz edir; adı və səhifələri dəyişməyən mövzuların çətinlik analizi saxlanılır, kitab yenidən analizə düşür."""
    kept = {
        (t.title, t.start_page, t.end_page): (t.difficulty, t.metrics_json)
        for t in (await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id))).all()
        if t.difficulty is not None
    }
    await db.execute(delete(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id))
    for i, r in enumerate(rows, 1):
        difficulty, metrics = kept.get((r.title, r.start_page, r.end_page), (None, None))
        db.add(
            AiBrainBookTopic(
                book_id=book_id, order_no=i, section=r.section, title=r.title, printed_page=r.printed_page,
                start_page=r.start_page, end_page=r.end_page, source=source, difficulty=difficulty, metrics_json=metrics,
            )
        )
    book = await db.get(AiBrainBook, book_id)
    if book is not None:
        book.analysis_status = "pending"
        book.analysis_message = "Növbədə"


async def claim_topics_book(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainBook)
        .where(
            AiBrainBook.status.in_(("ready", "partial")),
            or_(
                AiBrainBook.topics_status == "pending",
                and_(
                    AiBrainBook.topics_status == "processing",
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
    book.topics_status = "processing"
    book.topics_message = "Mövzular çıxarılır…"
    book.lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return book.id


async def process_topics(db: AsyncSession, book_id: int) -> None:
    book = await db.get(AiBrainBook, book_id)
    if book is None:
        return
    try:
        rows, source, cost = await extract_topics(db, book)
    except OcrUnavailable:
        book.topics_status, book.topics_message = "error", "AI deaktivdir — mövzular çıxarılmadı"
    except Exception as exc:  # noqa: BLE001
        logger.warning("kitab %s mövzuları çıxarılmadı: %s", book_id, exc)
        book.topics_status, book.topics_message = "error", f"Mövzular çıxarılmadı: {exc}"[:500]
    else:
        await save_topics(db, book.id, rows, source)
        book.cost_usd = (book.cost_usd or 0) + cost
        book.topics_status = "ready" if rows else "error"
        book.topics_message = (
            f"{len(rows)} mövzu · {'mündəricatdan' if source == 'toc' else 'başlıqlardan (mündəricat tapılmadı)'}"
            if rows
            else "Mövzu tapılmadı — əl ilə əlavə edin"
        )
    book.lease_until = None
    await db.commit()
