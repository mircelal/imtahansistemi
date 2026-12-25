"""AI Beyni dərslikləri: səhifə-səhifə oxuma (mətn → Tesseract → Claude) və fon növbəsi."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable

import httpx
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainBook, AiBrainBookPage, AiBrainTest
from app.services.ai_brain_sources import download_book
from app.services.ai_brain_telegram import download as tg_download, is_telegram
from app.services.ai_settings_store import resolve_ai_settings
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

SECTORS = ("az", "ru")
# Dərslik fənni. Sıra kataloq süzgəcində də eynidir.
SUBJECT_LABELS = {
    "ana_dili": "Azərbaycan dili",
    "dovlet_dili": "Dövlət dili",
    "riyaziyyat": "Riyaziyyat",
    "ingilis": "İngilis dili",
    "rus_dili": "Rus dili",
    "alman": "Alman dili",
    "fransiz": "Fransız dili",
    "ereb": "Ərəb dili",
    "fars": "Fars dili",
    "tebiet": "Təbiət",
    "hayat_bilgisi": "Həyat bilgisi",
    "informatika": "İnformatika",
    "edebiyyat": "Ədəbiyyat",
    "az_tarixi": "Azərbaycan tarixi",
    "umumi_tarix": "Ümumi tarix",
    "turk_tarixi": "Ortaq türk tarixi",
    "zefer_tarixi": "Zəfər tarixi",
    "cografiya": "Coğrafiya",
    "fizika": "Fizika",
    "kimya": "Kimya",
    "biologiya": "Biologiya",
    "musiqi": "Musiqi",
    "tesviri": "Təsviri incəsənət",
    "texnologiya": "Texnologiya",
    "fiziki_terbiye": "Fiziki tərbiyə",
    "cagiris": "Çağırışaqədərki hazırlıq",
    "talis": "Talış dili",
    "saxur": "Saxur dili",
    "xinaliq": "Xınalıq dili",
    "haput": "Haput dili",
    "tat": "Tat dili",
    "buduq": "Buduq dili",
    "udi": "Udi dili",
    "qriz": "Qrız dili",
}
SUBJECTS = tuple(SUBJECT_LABELS)
TESS_LANGS = {"az": "aze+eng", "ru": "rus+eng"}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
BOOK_EXT = (".pdf", ".png", ".jpg", ".jpeg")

OCR_DPI = 200
CLAUDE_DPI = 130
TEXT_MIN_QUALITY = 0.7
TESS_MIN_CONF = {"riyaziyyat": 82.0}
TESS_MIN_CONF_DEFAULT = 75.0
EMPTY_INK = 0.004
LEASE_S = 300
LOOP_IDLE_S = 15
PRICE_IN_PER_M = 3.0
PRICE_OUT_PER_M = 15.0

_VOWELS = set("aeıioöuüəаеёиоуыэюяә")
_OPERATORS = set("+-−–—=×·÷<>/:?…•№")
_WORD = re.compile(r"^[(«\"'„“]?([^\W\d_]+(?:[-'’][^\W\d_]+)*)[).,:;!?»\"'”]*$")
_NUM = re.compile(r"^[(№]?[-−+]?\d+(?:[.,/:]\d+)*[)%°.,:;!?]*$")

CLAUDE_PROMPT = (
    "Sən dərslik səhifəsini mətnə çevirirsən. Səhifədəki bütün mətni orijinal dildə, "
    "yuxarıdan aşağı sıra ilə, dəqiq yaz. Tapşırıq nömrələrini saxla. "
    "Düsturları sadə mətnlə yaz (məs. x^2, 3/4, √x). Cədvəlləri sətir-sətir « | » ilə yaz. "
    "Şəkilləri [Şəkil: qısa təsvir] kimi qeyd et. Heç bir şərh və ya izah əlavə etmə."
)


@dataclass
class PageResult:
    content: str
    method: str
    quality: float | None = None
    weak: bool = False
    cost_usd: float = 0.0


class OcrUnavailable(Exception):
    pass


def _nonspace(t: str) -> str:
    return "".join((t or "").split())


def _good_token(tok: str) -> bool:
    if tok in _OPERATORS:
        return True
    if _NUM.match(tok):
        return True
    m = _WORD.match(tok)
    if not m:
        return False
    core = m.group(1)
    return len(core) == 1 or any(c.lower() in _VOWELS for c in core)


def text_quality(t: str) -> float:
    """0..1 — mətn qatının oxunaqlılığı (pozuq şrift kodlaşmasını tutur)."""
    tokens = (t or "").split()
    total = sum(len(x) for x in tokens)
    if total < 20:
        return 0.0
    good = [x for x in tokens if _good_token(x)]
    ratio = sum(len(x) for x in good) / total
    letters = [c for x in good for c in x if c.isalpha()]
    if len(letters) >= 20:
        vowels = sum(c.lower() in _VOWELS for c in letters) / len(letters)
        if not 0.2 <= vowels <= 0.65:
            ratio *= 0.4
    return round(ratio, 3)


def parse_tesseract_tsv(tsv: str) -> tuple[str, float]:
    """Tesseract TSV → (mətn, söz uzunluğuna görə orta əminlik)."""
    lines: dict[tuple[str, str, str], list[str]] = {}
    order: list[tuple[str, str, str]] = []
    weight = 0
    score = 0.0
    for row in tsv.splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12:
            continue
        word = cols[11].strip()
        try:
            conf = float(cols[10])
        except ValueError:
            continue
        if not word or conf < 0:
            continue
        key = (cols[2], cols[3], cols[4])
        if key not in lines:
            lines[key] = []
            order.append(key)
        lines[key].append(word)
        weight += len(word)
        score += conf * len(word)
    text = "\n".join(" ".join(lines[k]) for k in order)
    return text, (score / weight if weight else 0.0)


def claude_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return round(prompt_tokens * PRICE_IN_PER_M / 1e6 + completion_tokens * PRICE_OUT_PER_M / 1e6, 5)


async def read_page(
    *,
    layer_text: str,
    ink: float,
    subject: str,
    tesseract: Callable[[], Awaitable[tuple[str, float]]] | None,
    claude: Callable[[], Awaitable[tuple[str, float]]] | None,
    force_claude: bool = False,
) -> PageResult:
    if not force_claude:
        q = text_quality(layer_text)
        if q >= TEXT_MIN_QUALITY and len(_nonspace(layer_text)) >= 60:
            return PageResult(layer_text.strip(), "text", q)
        if ink < EMPTY_INK and len(_nonspace(layer_text)) < 20:
            return PageResult("", "empty")

    tess_text, tess_conf = "", 0.0
    if tesseract is not None and not force_claude:
        try:
            tess_text, tess_conf = await tesseract()
        except Exception as exc:  # noqa: BLE001
            logger.warning("tesseract alınmadı: %s", exc)
        min_conf = TESS_MIN_CONF.get(subject, TESS_MIN_CONF_DEFAULT)
        tq = text_quality(tess_text)
        if tess_conf >= min_conf and tq >= TEXT_MIN_QUALITY and len(_nonspace(tess_text)) >= 40:
            return PageResult(tess_text.strip(), "tesseract", round(tess_conf / 100, 3))

    if claude is not None:
        try:
            text, cost = await claude()
            if text.strip():
                return PageResult(text.strip(), "claude", None, False, cost)
        except OcrUnavailable:
            pass
        except Exception as exc:  # noqa: BLE001
            logger.warning("claude OCR alınmadı: %s", exc)

    if len(_nonspace(tess_text)) >= 20:
        return PageResult(tess_text.strip(), "tesseract", round(tess_conf / 100, 3), True)
    if text_quality(layer_text) >= 0.4:
        return PageResult(layer_text.strip(), "text", text_quality(layer_text), True)
    return PageResult("", "failed", None, True)


async def tesseract_png(png: bytes, langs: str) -> tuple[str, float]:
    proc = await asyncio.create_subprocess_exec(
        "tesseract", "stdin", "stdout", "-l", langs, "--psm", "3", "tsv",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, _ = await asyncio.wait_for(proc.communicate(png), timeout=180)
    return parse_tesseract_tsv(out.decode("utf-8", "ignore"))


async def claude_image_text(db: AsyncSession, jpeg: bytes) -> tuple[str, float]:
    b64 = base64.b64encode(jpeg).decode("ascii")
    return await claude_chat(
        db,
        [
            {"role": "system", "content": CLAUDE_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Bu səhifəni mətnə çevir."},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            },
        ],
        max_tokens=4000,
    )


async def claude_chat(db: AsyncSession, messages: list[dict], *, max_tokens: int) -> tuple[str, float]:
    """(cavab mətni, xərc $). AI söndürülübsə OcrUnavailable."""
    ai = await resolve_ai_settings(db)
    if not ai.enabled or not (ai.api_key or "").strip():
        raise OcrUnavailable
    body = {"model": ai.model, "max_tokens": max_tokens, "messages": messages}
    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(
            f"{ai.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {ai.api_key}", "Content-Type": "application/json"},
            content=json.dumps(body),
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"AI {resp.status_code}: {resp.text[:200]}")
    data = resp.json()
    text = str(data["choices"][0]["message"]["content"] or "")
    usage = data.get("usage") or {}
    cost = claude_cost(int(usage.get("prompt_tokens") or 1600), int(usage.get("completion_tokens") or len(text) // 3))
    return text, cost


def _ink_ratio(page) -> float:
    import fitz

    pix = page.get_pixmap(dpi=20, colorspace=fitz.csGRAY)
    data = pix.samples
    if not data:
        return 0.0
    return sum(1 for b in data if b < 200) / len(data)


def _render(page, dpi: int, fmt: str) -> bytes:
    return page.get_pixmap(dpi=dpi).tobytes(fmt)


def open_document(data: bytes, filename: str):
    import fitz

    name = (filename or "").lower()
    kind = "pdf" if name.endswith(".pdf") else name.rsplit(".", 1)[-1] if "." in name else "pdf"
    return fitz.open(stream=data, filetype=kind)


async def read_document_page(db: AsyncSession, doc, index: int, book: AiBrainBook, *, force_claude: bool = False) -> PageResult:
    page = doc[index]
    layer = await asyncio.to_thread(lambda: page.get_text("text") or "")
    ink = await asyncio.to_thread(_ink_ratio, page)
    langs = TESS_LANGS.get(book.sector, "aze+eng")

    async def tess() -> tuple[str, float]:
        png = await asyncio.to_thread(_render, page, OCR_DPI, "png")
        return await tesseract_png(png, langs)

    async def claude() -> tuple[str, float]:
        jpeg = await asyncio.to_thread(_render, page, CLAUDE_DPI, "jpeg")
        return await claude_image_text(db, jpeg)

    return await read_page(
        layer_text=layer,
        ink=ink,
        subject=book.subject,
        tesseract=tess if shutil.which("tesseract") else None,
        claude=claude,
        force_claude=force_claude,
    )


async def save_page(db: AsyncSession, book_id: int, page_no: int, r: PageResult) -> None:
    row = await db.scalar(
        select(AiBrainBookPage).where(AiBrainBookPage.book_id == book_id, AiBrainBookPage.page_no == page_no)
    )
    if row is None:
        row = AiBrainBookPage(book_id=book_id, page_no=page_no)
        db.add(row)
    row.content = r.content
    row.method = r.method
    row.quality = r.quality
    row.weak = r.weak
    row.cost_usd = (row.cost_usd or 0.0) + r.cost_usd if row.id else r.cost_usd
    row.updated_at = datetime.utcnow()


async def recount(db: AsyncSession, book: AiBrainBook) -> None:
    rows = (
        await db.execute(
            select(AiBrainBookPage.method, func.count(), func.coalesce(func.sum(AiBrainBookPage.cost_usd), 0.0))
            .where(AiBrainBookPage.book_id == book.id)
            .group_by(AiBrainBookPage.method)
        )
    ).all()
    counts = {m: n for m, n, _ in rows}
    book.n_text = counts.get("text", 0)
    book.n_tesseract = counts.get("tesseract", 0)
    book.n_claude = counts.get("claude", 0)
    book.n_empty = counts.get("empty", 0)
    book.n_failed = counts.get("failed", 0)
    book.pages_done = sum(counts.values())
    book.cost_usd = round(float(sum(c for *_, c in rows)), 4)


def summary_message(book: AiBrainBook) -> str:
    parts = [f"{book.n_text} mətn", f"{book.n_tesseract} Tesseract", f"{book.n_claude} Claude"]
    if book.n_empty:
        parts.append(f"{book.n_empty} boş")
    if book.n_failed:
        parts.append(f"{book.n_failed} oxunmadı")
    return f"{book.page_count} səhifə: " + ", ".join(parts) + f" · xərc {book.cost_usd:.2f} $"


async def claim_next_book(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainBook)
        .where(
            or_(
                AiBrainBook.status == "queued",
                and_(
                    AiBrainBook.status == "processing",
                    or_(AiBrainBook.lease_until.is_(None), AiBrainBook.lease_until < now),
                ),
            )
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
    book.status = "processing"
    book.lease_until = now + timedelta(seconds=LEASE_S)
    book.status_message = "Oxunur…"
    await db.commit()
    return book.id


async def process_book(db: AsyncSession, book_id: int) -> None:
    book = await db.get(AiBrainBook, book_id)
    if book is None:
        return
    stage = "Fayl açılmadı"
    try:
        bucket = get_settings().minio_bucket_uploads
        if not book.object_key and book.source_url:
            stage = "Endirilmədi"
            book.status_message = "Endirilir…"
            await db.commit()
            if is_telegram(book.source_url):
                data, fname = await tg_download(db, book.source_url)
            else:
                data, fname = await download_book(book.source_url)
            key = f"ai-brain/books/{uuid.uuid4().hex}_{fname}"
            mime = "application/pdf" if fname.lower().endswith(".pdf") else "image/png" if fname.lower().endswith(".png") else "image/jpeg"
            await asyncio.to_thread(StorageService().upload_bytes, bucket, key, data, mime)
            book.object_key, book.original_filename, book.byte_size = key, fname, len(data)
            await db.commit()
            stage = "Fayl açılmadı"
        elif not book.object_key:
            raise ValueError("Fayl yoxdur")
        else:
            data = await asyncio.to_thread(StorageService().get_bytes, bucket, book.object_key)
        doc = await asyncio.to_thread(open_document, data, book.original_filename or "")
    except Exception as exc:  # noqa: BLE001
        book.status = "error"
        book.status_message = f"{stage}: {exc}"[:500]
        book.lease_until = None
        await db.commit()
        return

    try:
        book.page_count = doc.page_count
        done = set((await db.scalars(select(AiBrainBookPage.page_no).where(AiBrainBookPage.book_id == book.id))).all())
        await recount(db, book)
        await db.commit()
        for i in range(doc.page_count):
            if i + 1 in done:
                continue
            try:
                result = await read_document_page(db, doc, i, book)
            except Exception as exc:  # noqa: BLE001
                logger.warning("kitab %s səh %s oxunmadı: %s", book_id, i + 1, exc)
                result = PageResult("", "failed", None, True)
            if await db.get(AiBrainBook, book_id, populate_existing=True) is None:
                return
            await save_page(db, book.id, i + 1, result)
            await db.flush()
            await recount(db, book)
            book.status_message = f"Oxunur {book.pages_done}/{book.page_count}"
            book.lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
            await db.commit()
        await recount(db, book)
        book.status = "partial" if book.n_failed else "ready"
        book.status_message = summary_message(book)
        book.lease_until = None
        await db.commit()
    finally:
        doc.close()


async def requeue_failed(db: AsyncSession, book: AiBrainBook) -> None:
    await db.execute(
        delete(AiBrainBookPage).where(AiBrainBookPage.book_id == book.id, AiBrainBookPage.method == "failed")
    )
    book.status = "queued"
    book.status_message = "Növbədə"
    book.lease_until = None


async def run_book_loop() -> None:
    from app.database import AsyncSessionLocal
    from app.services.ai_brain_assets import claim_assets_book, process_assets
    from app.services.ai_brain_difficulty import claim_analysis_book, process_analysis
    from app.services.ai_brain_samples import claim_next_sample, process_sample
    from app.services.ai_brain_sets import claim_next_set, process_set
    from app.services.ai_brain_test_assets import claim_assets_test, process_test_assets
    from app.services.ai_brain_tests import claim_next_test, process_test, recheck_test, solve_imported_test
    from app.services.ai_brain_topics import claim_topics_book, process_topics

    while True:
        try:
            async with AsyncSessionLocal() as db:
                set_id = await claim_next_set(db)
                if set_id is not None:
                    await process_set(db, set_id)
                    continue
                sample_id = await claim_next_sample(db)
                if sample_id is not None:
                    await process_sample(db, sample_id)
                    continue
                test_id = await claim_next_test(db)
                if test_id is not None:
                    test = await db.get(AiBrainTest, test_id)
                    if test is not None and test.status == "rechecking":
                        await recheck_test(db, test_id)
                    elif test is not None and test.status == "solving":
                        await solve_imported_test(db, test_id)
                    else:
                        await process_test(db, test_id)
                    continue
                test_id = await claim_assets_test(db)
                if test_id is not None:
                    await process_test_assets(db, test_id)
                    continue
                book_id = await claim_next_book(db)
                if book_id is not None:
                    await process_book(db, book_id)
                    continue
                book_id = await claim_topics_book(db)
                if book_id is not None:
                    await process_topics(db, book_id)
                    continue
                book_id = await claim_analysis_book(db)
                if book_id is not None:
                    await process_analysis(db, book_id)
                    continue
                book_id = await claim_assets_book(db)
                if book_id is not None:
                    await process_assets(db, book_id)
                    continue
        except Exception:  # noqa: BLE001
            logger.exception("dərslik emalı alınmadı")
        await asyncio.sleep(LOOP_IDLE_S)
