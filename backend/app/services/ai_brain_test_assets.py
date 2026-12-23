"""AI Beyni — köhnə test PDF-lərindən şəkil/sxem və oxu mətni çıxarma («İmtahandan» mənbəyi)."""

from __future__ import annotations

import asyncio
import base64
import logging
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainAsset, AiBrainTest
from app.services.ai_brain_assets import (
    CLASSIFY_BATCH,
    GENRES,
    HIDDEN_CATEGORIES,
    PASSAGE_MIN_WORDS,
    PASSAGE_TEXT_CHARS,
    SCAN_PAGES,
    Crop,
    FigureScan,
    locate_passage,
    parse_passages,
    word_count,
)
from app.services.ai_brain_books import LEASE_S, OcrUnavailable, claude_chat, open_document
from app.services.ai_brain_tests import ALL_SUBJECT_NAMES, _read_pages, test_subjects
from app.services.ai_question_generate import _extract_json_object
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

CATEGORIES = ("photo", "illustration", "diagram", "chart", "map", "table", "text", "decoration", "other")

CLASSIFY_PROMPT = """Sən {grade}-ci sinif köhnə imtahan testindən kəsilmiş şəkilləri təsnif edirsən. Test fənləri: {subjects}.
Hər şəkil üçün:
- category: photo, illustration, diagram (sxem, həndəsi fiqur, ədəd oxu), chart (qrafik, diaqram), map, table, text (əsasən mətn), decoration (ikon, loqo)
- subject: şəklin aid olduğu fənnin kodu ({codes})
- description: 1–2 cümlə — nə təsvir olunub, üzərindəki ədəd və işarələr.
Yalnız JSON: {{"items":[{{"n":1,"category":"diagram","subject":"{first}","description":"..."}}]}}"""

PASSAGE_PROMPT = """Bu, {grade}-ci sinif köhnə imtahan testinin mətnidir. Test fənləri: {subjects}.
İçindəki oxu mətnlərini tap: hekayə, nağıl, şeir, təmsil, məqalə, məktub, dialoq — ən az 60 sözlük bütöv mətnlər (sualların aid olduğu mətnlər).
Sual şərtləri, variantlar və təlimatlar oxu mətni deyil.
Hər mətn üçün: title (başlıq; yoxdursa qısa ad), genre ({genres}), subject (fənn kodu: {codes}),
first (mətnin ilk 8 sözü, dəqiq yazıldığı kimi), last (mətnin son 8 sözü, dəqiq yazıldığı kimi).
Mətn yoxdursa boş siyahı. Yalnız JSON: {{"passages":[{{"title":"...","genre":"hekayə","subject":"{first}","first":"...","last":"..."}}]}}"""


def parse_test_classes(raw: dict, n: int, subjects: list[str]) -> list[tuple[str | None, str, str]]:
    """[(category, subject, description)] — tanınmayan fənn birinci fənnə düşür."""
    out: list[tuple[str | None, str, str]] = [(None, subjects[0], "")] * n
    for item in raw.get("items") or []:
        if not isinstance(item, dict):
            continue
        try:
            k = int(item.get("n")) - 1
        except (TypeError, ValueError):
            continue
        if not 0 <= k < n:
            continue
        cat = str(item.get("category") or "").strip().lower()
        subj = str(item.get("subject") or "").strip().lower()
        out[k] = (cat if cat in CATEGORIES else "other", subj if subj in subjects else subjects[0], str(item.get("description") or "").strip()[:1000])
    return out


def _subjects_line(subjects: list[str]) -> tuple[str, str]:
    return ", ".join(f"{s} — {ALL_SUBJECT_NAMES.get(s, s)}" for s in subjects), "|".join(subjects)


def asset_prefix(test_id: int) -> str:
    return f"ai-brain/test-assets/{test_id}/"


async def claim_assets_test(db: AsyncSession) -> int | None:
    now = datetime.utcnow()
    stmt = (
        select(AiBrainTest)
        .where(
            AiBrainTest.status == "ready",
            or_(
                AiBrainTest.assets_status == "queued",
                and_(
                    AiBrainTest.assets_status == "processing",
                    or_(AiBrainTest.assets_lease_until.is_(None), AiBrainTest.assets_lease_until < now),
                ),
            ),
        )
        .order_by(AiBrainTest.id)
        .limit(1)
    )
    if db.bind.dialect.name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    test = await db.scalar(stmt)
    if test is None:
        await db.rollback()
        return None
    test.assets_status, test.assets_message = "processing", "Şəkillər kəsilir…"
    test.assets_lease_until = now + timedelta(seconds=LEASE_S)
    await db.commit()
    return test.id


async def _touch(db: AsyncSession, test: AiBrainTest, message: str) -> None:
    test.assets_message = message
    test.assets_lease_until = datetime.utcnow() + timedelta(seconds=LEASE_S)
    await db.commit()


async def _classify(db: AsyncSession, test: AiBrainTest, subjects: list[str], crops: list[Crop]) -> tuple[list, float]:
    content: list[dict] = [{"type": "text", "text": f"{len(crops)} şəkil:"}]
    for n, c in enumerate(crops, 1):
        content.append({"type": "text", "text": f"Şəkil {n}" + (f" (altındakı yazı: {c.caption[:120]})" if c.caption else "")})
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(c.thumb).decode('ascii')}"}})
    names, codes = _subjects_line(subjects)
    prompt = CLASSIFY_PROMPT.format(grade=test.grade_level or "?", subjects=names, codes=codes, first=subjects[0])
    reply, cost = await claude_chat(db, [{"role": "system", "content": prompt}, {"role": "user", "content": content}], max_tokens=1500)
    return parse_test_classes(_extract_json_object(reply), len(crops), subjects), cost


async def process_test_assets(db: AsyncSession, test_id: int) -> None:
    test = await db.get(AiBrainTest, test_id)
    if test is None:
        return
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    subjects = test_subjects(test)
    await db.execute(delete(AiBrainAsset).where(AiBrainAsset.test_id == test_id))
    await db.commit()
    n_img = n_pass = 0
    try:
        crops: list[Crop] = []
        if test.original_filename.lower().endswith(".pdf"):
            data = await asyncio.to_thread(storage.get_bytes, bucket, test.object_key)
            doc = await asyncio.to_thread(open_document, data, test.original_filename)
            try:
                scan = FigureScan()
                for start in range(0, doc.page_count, SCAN_PAGES):
                    stop = min(start + SCAN_PAGES, doc.page_count)
                    await asyncio.to_thread(scan.scan, doc, start, stop)
                    await _touch(db, test, f"Şəkillər kəsilir: {stop}/{doc.page_count} səhifə")
                    if scan.full:
                        break
                crops = scan.result()
            finally:
                doc.close()
        for k in range(0, len(crops), CLASSIFY_BATCH):
            batch = [c for c in crops[k : k + CLASSIFY_BATCH] if not c.repeated]
            if not batch:
                continue
            got, cost = await _classify(db, test, subjects, batch)
            test.cost_usd = (test.cost_usd or 0) + cost
            for j, (c, (category, subject, description)) in enumerate(zip(batch, got)):
                key = f"{asset_prefix(test_id)}p{c.page_no}_{k + j}.jpg"
                await asyncio.to_thread(storage.upload_bytes, bucket, key, c.jpeg, "image/jpeg")
                hidden = category in HIDDEN_CATEGORIES
                db.add(AiBrainAsset(
                    test_id=test_id, subject=subject, kind="image", page_no=c.page_no, object_key=key,
                    width=c.width, height=c.height, category=category, caption=c.caption or None,
                    description=description or None, hidden=hidden,
                ))
                n_img += 0 if hidden else 1
            await _touch(db, test, f"Şəkillər: {min(k + CLASSIFY_BATCH, len(crops))}/{len(crops)}")

        pages = test.page_texts
        if pages is None:
            pages, cost = await _read_pages(db, test)
            test.page_texts, test.cost_usd = pages, (test.cost_usd or 0) + cost
        text = "\n".join(p or "" for p in pages)
        names, codes = _subjects_line(subjects)
        prompt = PASSAGE_PROMPT.format(grade=test.grade_level or "?", subjects=names, codes=codes, first=subjects[0], genres="|".join(GENRES))
        for start in range(0, len(text), PASSAGE_TEXT_CHARS):
            chunk = text[start : start + PASSAGE_TEXT_CHARS]
            if word_count(chunk) < PASSAGE_MIN_WORDS:
                continue
            reply, cost = await claude_chat(db, [{"role": "system", "content": prompt}, {"role": "user", "content": chunk}], max_tokens=1500)
            test.cost_usd = (test.cost_usd or 0) + cost
            raw = _extract_json_object(reply)
            subj_of = [str(p.get("subject") or "").lower() for p in raw.get("passages") or [] if isinstance(p, dict) and p.get("first") and p.get("last")]
            for p, subj in zip(parse_passages(raw), subj_of):
                span = locate_passage(chunk, p["first"], p["last"])
                if span is None:
                    continue
                body = chunk[span[0] : span[1]].strip()
                if word_count(body) < PASSAGE_MIN_WORDS:
                    continue
                db.add(AiBrainAsset(
                    test_id=test_id, subject=subj if subj in subjects else subjects[0], kind="passage", page_no=0,
                    category=p["genre"], title=p["title"], text=body, word_count=word_count(body),
                ))
                n_pass += 1
        test.assets_status, test.assets_message = "ready", f"{n_img} şəkil/sxem · {n_pass} oxu mətni"
    except OcrUnavailable:
        test.assets_status, test.assets_message = "error", "AI deaktivdir"
    except Exception as exc:  # noqa: BLE001
        logger.warning("test %s şəkil/mətn çıxarılmadı: %s", test_id, exc)
        test.assets_status, test.assets_message = "error", f"Şəkil/mətn çıxarılmadı: {exc}"[:500]
    test.assets_lease_until = None
    await db.commit()
