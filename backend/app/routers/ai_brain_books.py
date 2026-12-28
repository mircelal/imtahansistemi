"""AI Beyni dərslikləri — yükləmə, siyahı, səhifə mətnləri, yenidən oxutma."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin, require_roles
from app.models.entities import AiBrainAsset, AiBrainBook, AiBrainBookPage, AiBrainBookTopic, Course, User, UserRole
from app.schemas.ai_brain import (
    AiBrainAssetOut,
    AiBrainAssetUpdate,
    AiBrainBookOut,
    AiBrainBookPageOut,
    AiBrainBookTopicOut,
    AiBrainBookTopicsUpdate,
    AiBrainBookUpdate,
    AiBrainDifficultyRow,
)
from app.services.ai_brain_assets import asset_prefix, topic_for_page
from app.services.ai_brain_difficulty import book_summary
from app.services.ai_brain_books import (
    BOOK_EXT,
    MAX_UPLOAD_BYTES,
    SECTORS,
    SUBJECTS,
    open_document,
    read_document_page,
    recount,
    requeue_failed,
    save_page,
    summary_message,
)
from app.services.ai_brain_topics import TopicRow, save_topics
from app.services.audit import write_audit
from app.services.book_page_view import load_book_pdf_sync, render_page_png
from app.services.brain_set_command import BRAIN_ROLES
from app.services.storage import StorageService
from app.services.voice_brain_tools import scoped_course_ids

router = APIRouter(prefix="/api/ai-brain/books", tags=["ai-brain"])


def _check_scope(sector: str | None, subject: str | None, grade: int | None) -> None:
    if sector is not None and sector not in SECTORS:
        raise HTTPException(status_code=400, detail="Naməlum bölmə")
    if subject is not None and subject not in SUBJECTS:
        raise HTTPException(status_code=400, detail="Naməlum fənn")
    if grade is not None and not 1 <= grade <= 11:
        raise HTTPException(status_code=400, detail="Sinif 1–11 olmalıdır")


async def _book(db: AsyncSession, book_id: int) -> AiBrainBook:
    book = await db.get(AiBrainBook, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Kitab tapılmadı")
    return book


@router.get("", response_model=list[AiBrainBookOut])
async def list_books(
    sector: str | None = Query(None),
    subject: str | None = Query(None),
    grade_level: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    stmt = select(AiBrainBook).order_by(AiBrainBook.sector, AiBrainBook.subject, AiBrainBook.grade_level, AiBrainBook.title)
    if sector:
        stmt = stmt.where(AiBrainBook.sector == sector)
    if subject:
        stmt = stmt.where(AiBrainBook.subject == subject)
    if grade_level is not None:
        stmt = stmt.where(AiBrainBook.grade_level == grade_level)
    return list((await db.scalars(stmt)).all())


@router.post("", response_model=AiBrainBookOut)
async def upload_book(
    file: UploadFile = File(...),
    title: str = Form(...),
    sector: str = Form(...),
    subject: str = Form(...),
    grade_level: int = Form(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    _check_scope(sector, subject, grade_level)
    fname = (file.filename or "kitab.pdf").replace("\\", "_").replace("/", "_")[:180]
    if not fname.lower().endswith(BOOK_EXT):
        raise HTTPException(status_code=400, detail="Yalnız PDF və ya şəkil (PNG, JPG) qəbul olunur")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 100 MB-dan böyük ola bilməz")
    try:
        doc = await asyncio.to_thread(open_document, raw, fname)
        pages = doc.page_count
        doc.close()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="Fayl açılmadı — zədəli və ya dəstəklənməyən formatdır") from exc

    key = f"ai-brain/books/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(
        StorageService().upload_bytes,
        get_settings().minio_bucket_uploads,
        key,
        raw,
        file.content_type or "application/octet-stream",
    )
    book = AiBrainBook(
        title=title.strip()[:255] or fname,
        sector=sector,
        subject=subject,
        grade_level=grade_level,
        source="upload",
        original_filename=fname,
        object_key=key,
        byte_size=len(raw),
        page_count=pages,
        status="queued",
        status_message="Növbədə",
        uploaded_by_id=user.id,
    )
    db.add(book)
    await db.commit()
    await db.refresh(book)
    return book


@router.patch("/{book_id}", response_model=AiBrainBookOut)
async def update_book(
    book_id: int,
    body: AiBrainBookUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    book = await _book(db, book_id)
    _check_scope(body.sector, body.subject, body.grade_level)
    for field in ("sector", "subject", "grade_level"):
        value = getattr(body, field)
        if value is not None:
            setattr(book, field, value)
    if body.title is not None and body.title.strip():
        book.title = body.title.strip()[:255]
    book.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(book)
    return book


@router.delete("/{book_id}")
async def delete_book(
    book_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    book = await _book(db, book_id)
    key = book.object_key
    await db.delete(book)
    await db.commit()
    bucket = get_settings().minio_bucket_uploads
    try:
        if key:
            await asyncio.to_thread(StorageService().delete_object, bucket, key)
        await asyncio.to_thread(StorageService().delete_prefix, bucket, asset_prefix(book_id))
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}


@router.post("/{book_id}/retry", response_model=AiBrainBookOut)
async def retry_book(
    book_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    book = await _book(db, book_id)
    if book.status == "processing":
        raise HTTPException(status_code=409, detail="Kitab hazırda oxunur")
    await requeue_failed(db, book)
    await db.commit()
    await db.refresh(book)
    return book


@router.get("/difficulty-summary", response_model=list[AiBrainDifficultyRow])
async def difficulty_summary(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    books = (await db.scalars(select(AiBrainBook).where(AiBrainBook.analysis_json.is_not(None)))).all()
    groups: dict[tuple, list[AiBrainBook]] = {}
    for b in books:
        groups.setdefault((b.sector, b.subject, b.grade_level), []).append(b)
    out = []
    for (sector, subject, grade), bs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0)):
        parsed = [json.loads(b.analysis_json) for b in bs]
        # kitablar mövzu sayına görə çəkilir
        s = book_summary([(b.difficulty or 0, {**p, "words": p["topics"]}) for b, p in zip(bs, parsed)])
        out.append(
            AiBrainDifficultyRow(
                sector=sector, subject=subject, grade_level=grade, books=len(bs),
                topics=sum(p["topics"] for p in parsed),
                difficulty=s["difficulty"], bloom=s["bloom"], bloom_avg=s["bloom_avg"], sentence_len=s["sentence_len"],
                concept_density=s["concept_density"], steps_avg=s["steps_avg"],
            )
        )
    return out


@router.get("/{book_id}/topics", response_model=list[AiBrainBookTopicOut])
async def list_topics(book_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _book(db, book_id)
    rows = (
        await db.scalars(
            select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id).order_by(AiBrainBookTopic.order_no)
        )
    ).all()
    return [
        AiBrainBookTopicOut(
            id=t.id, order_no=t.order_no, section=t.section, title=t.title, printed_page=t.printed_page,
            start_page=t.start_page, end_page=t.end_page, source=t.source, difficulty=t.difficulty,
            metrics=json.loads(t.metrics_json) if t.metrics_json else None,
        )
        for t in rows
    ]


@router.post("/{book_id}/analysis", response_model=AiBrainBookOut)
async def reanalyze_book(book_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    book = await _book(db, book_id)
    if book.topics_status != "ready":
        raise HTTPException(status_code=409, detail="Əvvəlcə mövzular hazır olmalıdır")
    if book.analysis_status == "processing":
        raise HTTPException(status_code=409, detail="Analiz hazırda gedir")
    await db.execute(
        update(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id).values(difficulty=None, metrics_json=None)
    )
    book.analysis_status, book.analysis_message = "pending", "Növbədə"
    await db.commit()
    await db.refresh(book)
    return book


@router.get("/{book_id}/assets", response_model=list[AiBrainAssetOut])
async def list_assets(
    book_id: int,
    kind: str | None = Query(None, pattern="^(image|passage)$"),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    await _book(db, book_id)
    topics = (await db.scalars(select(AiBrainBookTopic).where(AiBrainBookTopic.book_id == book_id))).all()
    titles = {t.id: t.title for t in topics}
    ranges = [(t.id, t.start_page, t.end_page) for t in topics]
    stmt = select(AiBrainAsset).where(AiBrainAsset.book_id == book_id)
    if kind:
        stmt = stmt.where(AiBrainAsset.kind == kind)
    rows = (await db.scalars(stmt.order_by(AiBrainAsset.page_no, AiBrainAsset.id))).all()
    out = []
    for a in rows:
        tid = a.topic_id if a.topic_id in titles else topic_for_page(ranges, a.page_no)
        out.append(
            AiBrainAssetOut(
                id=a.id, kind=a.kind, page_no=a.page_no, topic_id=tid, topic_title=titles.get(tid),
                category=a.category, title=a.title, caption=a.caption, description=a.description, text=a.text,
                word_count=a.word_count or 0, width=a.width, height=a.height, hidden=bool(a.hidden),
            )
        )
    return out


async def _asset(db: AsyncSession, asset_id: int) -> AiBrainAsset:
    row = await db.get(AiBrainAsset, asset_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Material tapılmadı")
    return row


@router.get("/assets/{asset_id}/image")
async def asset_image(asset_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    row = await _asset(db, asset_id)
    if not row.object_key:
        raise HTTPException(status_code=404, detail="Şəkil yoxdur")
    data = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, row.object_key)
    if not data:
        raise HTTPException(status_code=404, detail="Şəkil faylı tapılmadı")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.patch("/assets/{asset_id}")
async def update_asset(
    asset_id: int,
    body: AiBrainAssetUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await _asset(db, asset_id)
    if body.hidden is not None:
        row.hidden = body.hidden
    if body.description is not None:
        row.description = body.description.strip() or None
    if body.title is not None:
        row.title = body.title.strip() or None
    await db.commit()
    return {"ok": True}


@router.post("/{book_id}/assets/extract", response_model=AiBrainBookOut)
async def reextract_assets(book_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    book = await _book(db, book_id)
    if book.topics_status != "ready":
        raise HTTPException(status_code=409, detail="Əvvəlcə mövzular hazır olmalıdır")
    if book.assets_status == "processing":
        raise HTTPException(status_code=409, detail="Materiallar hazırda çıxarılır")
    book.assets_status, book.assets_message = "pending", "Növbədə"
    await db.commit()
    await db.refresh(book)
    return book


@router.put("/{book_id}/topics", response_model=list[AiBrainBookTopicOut])
async def replace_topics(
    book_id: int,
    body: AiBrainBookTopicsUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    book = await _book(db, book_id)
    rows = [
        TopicRow(
            section=(t.section or "").strip() or None,
            title=t.title.strip(),
            printed_page=None,
            start_page=t.start_page,
            end_page=max(t.end_page, t.start_page) if t.end_page and t.start_page else t.end_page,
        )
        for t in body.items
        if t.title.strip()
    ]
    await save_topics(db, book.id, rows, "manual")
    book.topics_status = "ready"
    book.topics_message = f"{len(rows)} mövzu · əl ilə düzəldilib"
    await db.commit()
    return await list_topics(book_id, db, _user)


@router.post("/{book_id}/topics/extract", response_model=AiBrainBookOut)
async def reextract_topics(book_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    book = await _book(db, book_id)
    if book.status not in ("ready", "partial"):
        raise HTTPException(status_code=409, detail="Kitab hələ oxunub qurtarmayıb")
    if book.topics_status == "processing":
        raise HTTPException(status_code=409, detail="Mövzular hazırda çıxarılır")
    book.topics_status = "pending"
    book.topics_message = "Növbədə"
    await db.commit()
    await db.refresh(book)
    return book


@router.get("/{book_id}/pages", response_model=list[AiBrainBookPageOut])
async def list_pages(
    book_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    await _book(db, book_id)
    rows = (
        await db.scalars(
            select(AiBrainBookPage).where(AiBrainBookPage.book_id == book_id).order_by(AiBrainBookPage.page_no)
        )
    ).all()
    return [
        AiBrainBookPageOut(
            page_no=r.page_no, method=r.method, quality=r.quality, weak=r.weak, cost_usd=r.cost_usd, chars=len(r.content or "")
        )
        for r in rows
    ]


@router.get("/{book_id}/pages/{page_no}", response_model=AiBrainBookPageOut)
async def get_page(
    book_id: int,
    page_no: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    r = await db.scalar(
        select(AiBrainBookPage).where(AiBrainBookPage.book_id == book_id, AiBrainBookPage.page_no == page_no)
    )
    if r is None:
        raise HTTPException(status_code=404, detail="Səhifə hələ oxunmayıb")
    return AiBrainBookPageOut(
        page_no=r.page_no, method=r.method, quality=r.quality, weak=r.weak, cost_usd=r.cost_usd,
        chars=len(r.content or ""), content=r.content,
    )


@router.get("/{book_id}/pages/{page_no}/image")
async def page_image(
    book_id: int,
    page_no: int,
    request: Request,
    dpi: int = Query(default=130, ge=96, le=200),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(*BRAIN_ROLES)),
):
    """Ümumi beyin: dərslik səhifəsi PNG kimi; kurs işçilərinə kurs + istifadəçi + vaxt su nişanı ilə."""
    book = await db.get(AiBrainBook, book_id)
    if book is None or not book.object_key:
        raise HTTPException(status_code=404, detail="Kitab tapılmadı")
    course_name = user_label = None
    if user.role != UserRole.ADMIN:
        cids = await scoped_course_ids(db, user) or []
        names = list(await db.scalars(select(Course.name).where(Course.id.in_(cids or [-1])).order_by(Course.id).limit(2)))
        course_name = ", ".join(names) or "Kurs"
        user_label = user.full_name or user.email or f"user-{user.id}"
    try:
        pdf = await asyncio.to_thread(load_book_pdf_sync, book.object_key, book.original_filename or "")
        png = await asyncio.to_thread(render_page_png, pdf, page_no, course_name=course_name, user_label=user_label, dpi=dpi)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Səhifə açılmadı") from exc
    if course_name is not None:
        await write_audit(
            db,
            action="ai_book.page_view",
            actor_user_id=user.id,
            resource_type="ai_brain_book",
            resource_id=book.id,
            ip_address=request.client.host if request.client else None,
            meta={"page_no": page_no},
        )
        await db.commit()
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/{book_id}/pages/{page_no}/reread", response_model=AiBrainBookPageOut)
async def reread_page(
    book_id: int,
    page_no: int,
    claude: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    book = await _book(db, book_id)
    if not book.object_key or not 1 <= page_no <= max(book.page_count, 1):
        raise HTTPException(status_code=400, detail="Səhifə nömrəsi yanlışdır")
    if book.status == "processing":
        raise HTTPException(status_code=409, detail="Kitab hazırda oxunur — bitəndən sonra yenidən cəhd edin")
    data = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, book.object_key)
    doc = await asyncio.to_thread(open_document, data, book.original_filename or "")
    try:
        result = await read_document_page(db, doc, page_no - 1, book, force_claude=claude)
    finally:
        doc.close()
    await save_page(db, book.id, page_no, result)
    await db.flush()
    await recount(db, book)
    if book.status in ("ready", "partial"):
        book.status = "partial" if book.n_failed else "ready"
        book.status_message = summary_message(book)
    await db.commit()
    return await get_page(book_id, page_no, db, _user)
