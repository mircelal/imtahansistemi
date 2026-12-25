"""AI Beyni dərslik idxalı — mənbə linkləri, skan, seçilmiş kitabların növbəyə qoyulması."""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainBook, AiBrainSample, AiBrainSource, AiBrainSourceItem, AiBrainTest, User
from app.schemas.ai_brain import (
    AiBrainImportRequest,
    AiBrainImportResult,
    AiBrainSourceCreate,
    AiBrainSourceItemOut,
    AiBrainSourceOut,
)
from app.services.ai_brain_books import SECTORS, SUBJECTS
from app.services.ai_brain_sources import (
    FoundBook,
    SourceError,
    guess_meta,
    item_ref,
    normalize_url,
    scan_source,
)
from app.services.ai_brain_sets import FORMATS
from app.services.ai_brain_telegram import BOOK_EXT as BOOK_FILE_EXT, TEST_EXT as TEST_FILE_EXT
from app.services.ai_brain_telegram import file_name_of, is_telegram, scan as tg_scan
from app.services.ai_brain_tests import EXTRA_SUBJECTS

router = APIRouter(prefix="/api/ai-brain/sources", tags=["ai-brain"])


async def _source(db: AsyncSession, source_id: int) -> AiBrainSource:
    src = await db.get(AiBrainSource, source_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Mənbə tapılmadı")
    return src


async def _fetch(url: str, db: AsyncSession) -> tuple[str, str, list[FoundBook]]:
    try:
        if is_telegram(url):
            return await tg_scan(db, url)
        return await scan_source(url)
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="Sayt açılmadı — linki yoxlayın") from exc


async def _store(db: AsyncSession, src: AiBrainSource, kind: str, found: list[FoundBook]) -> None:
    known = {i.ref: i for i in (await db.scalars(select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == src.id))).all()}
    added = 0
    for b in found:
        ref = item_ref(b.url)
        if ref in known:
            old = known[ref]
            meta = guess_meta(b.title)
            old.sector = meta["sector"] or old.sector
            old.subject = meta["subject"] or old.subject
            old.grade_level = meta["grade_level"] or old.grade_level
            old.part = meta["part"] or old.part
            continue
        known[ref] = None
        fname = file_name_of(b.title) if kind == "telegram" else None
        db.add(AiBrainSourceItem(source_id=src.id, ref=ref, url=b.url[:1024], title=b.title[:512], file_name=fname, **guess_meta(b.title)))
        added += 1
    src.kind = kind
    src.item_count = len(known)
    src.scanned_at = datetime.utcnow()
    src.status_message = f"{len(found)} kitab tapıldı" + (f", {added} yeni" if added != len(found) else "")


@router.get("", response_model=list[AiBrainSourceOut])
async def list_sources(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return list((await db.scalars(select(AiBrainSource).order_by(AiBrainSource.id))).all())


@router.post("", response_model=AiBrainSourceOut)
async def add_source(body: AiBrainSourceCreate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    url = normalize_url(body.url)
    if await db.scalar(select(AiBrainSource.id).where(AiBrainSource.url == url)):
        raise HTTPException(status_code=409, detail="Bu link artıq əlavə olunub")
    kind, name, found = await _fetch(url, db)
    src = AiBrainSource(name=(body.name or "").strip()[:255] or name[:255], url=url[:1024], kind=kind)
    db.add(src)
    await db.flush()
    await _store(db, src, kind, found)
    await db.commit()
    await db.refresh(src)
    return src


@router.post("/{source_id}/scan", response_model=AiBrainSourceOut)
async def rescan_source(source_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    src = await _source(db, source_id)
    kind, _name, found = await _fetch(src.url, db)
    await _store(db, src, kind, found)
    await db.commit()
    await db.refresh(src)
    return src


@router.delete("/{source_id}")
async def delete_source(source_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await db.delete(await _source(db, source_id))
    await db.commit()
    return {"ok": True}


@router.get("/{source_id}/items", response_model=list[AiBrainSourceItemOut])
async def list_items(source_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _source(db, source_id)
    items = (
        await db.scalars(
            select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == source_id).order_by(AiBrainSourceItem.id)
        )
    ).all()
    refs = [i.ref for i in items] or [""]
    books = {
        ref: (bid, status)
        for ref, bid, status in (
            await db.execute(select(AiBrainBook.source_ref, AiBrainBook.id, AiBrainBook.status).where(AiBrainBook.source_ref.in_(refs)))
        ).all()
    }
    tests = dict((await db.execute(select(AiBrainTest.source_ref, AiBrainTest.id).where(AiBrainTest.source_ref.in_(refs)))).all())
    samples = dict((await db.execute(select(AiBrainSample.source_ref, AiBrainSample.id).where(AiBrainSample.source_ref.in_(refs)))).all())
    out = []
    for i in items:
        meta = guess_meta(i.title)
        out.append(
            AiBrainSourceItemOut(
                id=i.id, url=i.url, title=i.title,
                sector=meta["sector"] or i.sector, subject=meta["subject"] or i.subject, grade_level=meta["grade_level"] or i.grade_level,
                part=meta["part"] or i.part, file_name=i.file_name, book_id=books.get(i.ref, (None, None))[0], book_status=books.get(i.ref, (None, None))[1],
                test_id=tests.get(i.ref), sample_id=samples.get(i.ref),
            )
        )
    return out


@router.post("/{source_id}/import", response_model=AiBrainImportResult)
async def import_items(
    source_id: int,
    body: AiBrainImportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    await _source(db, source_id)
    wanted = {it.id: it for it in body.items}
    subjects = SUBJECTS if body.target == "book" else (*SUBJECTS, *EXTRA_SUBJECTS)
    for it in wanted.values():
        if it.sector not in SECTORS or it.subject not in subjects:
            raise HTTPException(status_code=400, detail="Bölmə və ya fənn yanlışdır")
    items = (
        await db.scalars(
            select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == source_id, AiBrainSourceItem.id.in_(list(wanted)))
        )
    ).all()
    if body.target in ("test", "sample"):
        return await _import_docs(db, items, wanted, user, body.target, body.format)
    bad = [i.file_name for i in items if i.file_name and not i.file_name.lower().endswith(BOOK_FILE_EXT)]
    if bad:
        raise HTTPException(status_code=400, detail=f"Dərslik üçün yalnız PDF və şəkil olar: {bad[0]}")
    existing = set(
        (await db.scalars(select(AiBrainBook.source_ref).where(AiBrainBook.source_ref.in_([i.ref for i in items] or [""])))).all()
    )
    created = 0
    for item in items:
        if item.ref in existing:
            continue
        sel = wanted[item.id]
        item.sector, item.subject, item.grade_level = sel.sector, sel.subject, sel.grade_level
        db.add(
            AiBrainBook(
                title=((sel.title or "").strip() or re.sub(r"\s*\[[^\[\]]+\]$", "", item.title))[:255],
                sector=sel.sector,
                subject=sel.subject,
                grade_level=sel.grade_level,
                source="import",
                source_url=item.url,
                source_ref=item.ref,
                status="queued",
                status_message="Növbədə — endiriləcək",
                uploaded_by_id=user.id,
            )
        )
        created += 1
    await db.commit()
    return AiBrainImportResult(created=created, skipped=len(wanted) - created)


async def _import_docs(db: AsyncSession, items, wanted: dict, user: User, target: str, fmt: str | None) -> AiBrainImportResult:
    """Link fayllarını köhnə testə və ya format nümunəsinə növbəyə qoyur. Fayl emalda endirilir."""
    if target == "sample" and (not fmt or fmt not in FORMATS):
        raise HTTPException(status_code=400, detail="Format seçilməyib")
    model = AiBrainSample if target == "sample" else AiBrainTest
    existing = set((await db.scalars(select(model.source_ref).where(model.source_ref.in_([i.ref for i in items] or [""])))).all())
    created = 0
    for item in items:
        fname = item.file_name or ""
        if fname and target == "sample" and not fname.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail=f"Format nümunəsi üçün yalnız PDF olar: {fname}")
        if fname and target == "test" and not fname.lower().endswith(TEST_FILE_EXT):
            raise HTTPException(status_code=400, detail=f"Test üçün yalnız PDF və Word (.docx) olar: {fname}")
        if item.ref in existing:
            continue
        sel = wanted[item.id]
        item.sector, item.subject, item.grade_level = sel.sector, sel.subject, sel.grade_level
        title = ((sel.title or "").strip() or re.sub(r"\s*\[[^\[\]]+\]$", "", item.title))[:255]
        common = dict(
            title=title, sector=sel.sector, grade_level=sel.grade_level, original_filename=fname or "gozleme.pdf",
            object_key="", byte_size=0, source_url=item.url, source_ref=item.ref, status="queued",
            status_message="Növbədə — endiriləcək", uploaded_by_id=user.id,
        )
        if target == "sample":
            db.add(AiBrainSample(format=fmt, subjects=[sel.subject], **common))
        else:
            db.add(AiBrainTest(subject=sel.subject, subjects=[sel.subject], **common))
        created += 1
    await db.commit()
    return AiBrainImportResult(created=created, skipped=len(wanted) - created)
