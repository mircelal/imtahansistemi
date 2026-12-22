"""AI Beyni dərslik idxalı — mənbə linkləri, skan, seçilmiş kitabların növbəyə qoyulması."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainBook, AiBrainSource, AiBrainSourceItem, User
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

router = APIRouter(prefix="/api/ai-brain/sources", tags=["ai-brain"])


async def _source(db: AsyncSession, source_id: int) -> AiBrainSource:
    src = await db.get(AiBrainSource, source_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Mənbə tapılmadı")
    return src


async def _fetch(url: str) -> tuple[str, str, list[FoundBook]]:
    try:
        return await scan_source(url)
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail="Sayt açılmadı — linki yoxlayın") from exc


async def _store(db: AsyncSession, src: AiBrainSource, kind: str, found: list[FoundBook]) -> None:
    known = set((await db.scalars(select(AiBrainSourceItem.ref).where(AiBrainSourceItem.source_id == src.id))).all())
    added = 0
    for b in found:
        ref = item_ref(b.url)
        if ref in known:
            continue
        known.add(ref)
        db.add(AiBrainSourceItem(source_id=src.id, ref=ref, url=b.url[:1024], title=b.title[:512], **guess_meta(b.title)))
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
    kind, name, found = await _fetch(url)
    src = AiBrainSource(name=(body.name or "").strip()[:255] or name[:255], url=url, kind=kind)
    db.add(src)
    await db.flush()
    await _store(db, src, kind, found)
    await db.commit()
    await db.refresh(src)
    return src


@router.post("/{source_id}/scan", response_model=AiBrainSourceOut)
async def rescan_source(source_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    src = await _source(db, source_id)
    kind, _name, found = await _fetch(src.url)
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
    books = {
        ref: (bid, status)
        for ref, bid, status in (
            await db.execute(
                select(AiBrainBook.source_ref, AiBrainBook.id, AiBrainBook.status).where(
                    AiBrainBook.source_ref.in_([i.ref for i in items] or [""])
                )
            )
        ).all()
    }
    return [
        AiBrainSourceItemOut(
            id=i.id, url=i.url, title=i.title, sector=i.sector, subject=i.subject, grade_level=i.grade_level,
            part=i.part, book_id=books.get(i.ref, (None, None))[0], book_status=books.get(i.ref, (None, None))[1],
        )
        for i in items
    ]


@router.post("/{source_id}/import", response_model=AiBrainImportResult)
async def import_items(
    source_id: int,
    body: AiBrainImportRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    await _source(db, source_id)
    wanted = {it.id: it for it in body.items}
    for it in wanted.values():
        if it.sector not in SECTORS or it.subject not in SUBJECTS:
            raise HTTPException(status_code=400, detail="Bölmə və ya fənn yanlışdır")
    items = (
        await db.scalars(
            select(AiBrainSourceItem).where(AiBrainSourceItem.source_id == source_id, AiBrainSourceItem.id.in_(list(wanted)))
        )
    ).all()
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
                title=((sel.title or "").strip() or item.title)[:255],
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
