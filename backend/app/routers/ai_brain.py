"""AI Beyni — material yükləmə (bilik bazası mənbəyi). Emal/RAG sonrakı mərhələdə."""

from __future__ import annotations

import uuid
from datetime import datetime

from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainMaterial, AiBrainTopic, User
from app.schemas.ai_brain import (
    AiBrainMaterialOut,
    AiBrainMaterialUpdate,
    AiBrainTopicCreate,
    AiBrainTopicImportResult,
    AiBrainTopicOut,
    AiBrainTopicUpdate,
    BrainBookletRequest,
    BrainGenerateRequest,
    BrainGenerateResult,
)
from app.services.ai_brain_generate import generate_from_brain
from app.services.ai_brain_process import process_material, search_chunks
from app.services.ai_brain_topics_import import parse_topics_file
from app.services.question_booklet_docx import generate_question_booklet_docx
from app.services.question_booklet_pdf import generate_full_question_booklet_pdf
from app.services.storage import StorageService

router = APIRouter(prefix="/api/ai-brain", tags=["ai-brain"])

ALLOWED_KINDS = frozenset(
    {
        "buraxilis_9",
        "buraxilis_10_11",
        "blok",
        "monitorinq_4",
        "monitorinq_6",
        "serbest_1",
        "serbest_2",
        "serbest_3",
        "serbest_4",
    }
)
MONITOR_KINDS = frozenset({"monitorinq_4", "monitorinq_6"})
MAX_BYTES = 40 * 1024 * 1024
ALLOWED_EXT = (
    ".pdf",
    ".docx",
    ".doc",
    ".xlsx",
    ".xls",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
)


def _ext_ok(name: str) -> bool:
    lower = name.lower()
    return any(lower.endswith(ext) for ext in ALLOWED_EXT)


def _to_out(row: AiBrainMaterial) -> AiBrainMaterialOut:
    return AiBrainMaterialOut.model_validate(row)


@router.get("/materials", response_model=list[AiBrainMaterialOut])
async def list_materials(
    exam_kind: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    q = select(AiBrainMaterial).order_by(AiBrainMaterial.created_at.desc())
    if exam_kind:
        if exam_kind not in ALLOWED_KINDS:
            raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
        q = q.where(AiBrainMaterial.exam_kind == exam_kind)
    rows = (await db.execute(q)).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("/materials", response_model=AiBrainMaterialOut)
async def upload_material(
    file: UploadFile = File(...),
    exam_kind: str = Form(...),
    title: str = Form(""),
    grade_level: int | None = Form(None),
    subject_name: str | None = Form(None),
    material_date: str | None = Form(None),
    notes: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    kind = (exam_kind or "").strip()
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 40 MB-dan böyük ola bilməz")

    fname = (file.filename or "material").strip() or "material"
    if not _ext_ok(fname):
        raise HTTPException(
            status_code=400,
            detail="Yalnız PDF, DOCX, DOC, XLSX və şəkil formatları qəbul olunur",
        )

    settings = get_settings()
    storage = StorageService()
    safe = fname.replace("\\", "_").replace("/", "_")[:180]
    key = f"ai-brain/{kind}/{uuid.uuid4().hex}_{safe}"
    ctype = file.content_type or "application/octet-stream"
    storage.upload_bytes(settings.minio_bucket_uploads, key, raw, ctype)

    display = (title or "").strip() or safe
    monitor_variant = "arti" if kind in MONITOR_KINDS else None

    row = AiBrainMaterial(
        exam_kind=kind,
        monitor_variant=monitor_variant,
        title=display[:255],
        grade_level=grade_level,
        subject_name=(subject_name or "").strip()[:128] or None,
        material_date=(material_date or "").strip()[:32] or None,
        notes=(notes or "").strip() or None,
        original_filename=safe[:512],
        content_type=ctype[:128],
        byte_size=len(raw),
        object_key=key,
        status="pending",
        status_message="Yükləndi — emal başlayır…",
        chunk_count=0,
        uploaded_by_id=user.id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    # dərhal bilik bazasına emal
    row = await process_material(db, row.id)
    return _to_out(row)


@router.post("/materials/{material_id}/process", response_model=AiBrainMaterialOut)
async def process_material_endpoint(
    material_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await db.get(AiBrainMaterial, material_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Material tapılmadı")
    row = await process_material(db, material_id)
    return _to_out(row)


@router.post("/materials/process-pending", response_model=list[AiBrainMaterialOut])
async def process_pending_materials(
    exam_kind: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    q = select(AiBrainMaterial).where(AiBrainMaterial.status.in_(("pending", "error")))
    if exam_kind:
        if exam_kind not in ALLOWED_KINDS:
            raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
        q = q.where(AiBrainMaterial.exam_kind == exam_kind)
    rows = list((await db.execute(q.order_by(AiBrainMaterial.id))).scalars().all())
    out: list[AiBrainMaterialOut] = []
    for row in rows:
        processed = await process_material(db, row.id)
        out.append(_to_out(processed))
    return out


@router.post("/generate", response_model=BrainGenerateResult)
async def generate_brain_questions(
    body: BrainGenerateRequest,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    kind = (body.exam_kind or "").strip()
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    if not body.subjects:
        raise HTTPException(status_code=400, detail="Ən azı bir fənn lazımdır")
    return await generate_from_brain(db, body)


def _brain_booklet_by_order(body: BrainBookletRequest) -> tuple[str, dict[int, dict], str]:
    kind = (body.exam_kind or "").strip()
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    by_order: dict[int, dict] = {}
    for i, q in enumerate(body.questions, start=1):
        by_order[i] = {
            "order_index": i,
            "stem": q.stem or "",
            "qtype": (q.qtype or "mcq").strip().lower(),
            "options": dict(q.options) if isinstance(q.options, dict) else None,
        }
    title = (body.title or "").strip() or f"AI Beyni · {kind}"
    return kind, by_order, title


@router.post("/booklet.docx")
async def download_brain_booklet_docx(
    body: BrainBookletRequest,
    _user: User = Depends(require_admin),
):
    """Draft suallardan Word kitabça — imtahan yaratmadan."""
    kind, by_order, title = _brain_booklet_by_order(body)
    docx_bytes = generate_question_booklet_docx(
        exam_title=title,
        question_count=len(body.questions),
        options_per_question=body.options_per_question,
        db_questions_by_order=by_order,
        variant=(body.variant or "A").upper()[:8],
        cover_subtitle=f"İmtahan növü: {kind}",
        organiser="AI Beyni",
    )
    safe_kind = "".join(c if c.isalnum() or c in "-_" else "_" for c in kind)[:40]
    fn = f"ai-beyni-{safe_kind}-kitabca.docx"
    return StreamingResponse(
        BytesIO(docx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.post("/booklet.pdf")
async def download_brain_booklet_pdf(
    body: BrainBookletRequest,
    _user: User = Depends(require_admin),
):
    """Draft suallardan PDF kitabça — imtahan yaratmadan."""
    kind, by_order, title = _brain_booklet_by_order(body)
    pdf_bytes = generate_full_question_booklet_pdf(
        exam_title=title,
        question_count=len(body.questions),
        options_per_question=body.options_per_question,
        db_questions_by_order=by_order,
        variant=(body.variant or "A").upper()[:8],
        cover_subtitle=f"İmtahan növü: {kind}",
        organiser="AI Beyni",
    )
    safe_kind = "".join(c if c.isalnum() or c in "-_" else "_" for c in kind)[:40]
    fn = f"ai-beyni-{safe_kind}-kitabca.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fn}"'},
    )


@router.get("/knowledge/search")
async def knowledge_search(
    exam_kind: str = Query(...),
    q: str = Query(..., min_length=1),
    limit: int = Query(8, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    if exam_kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    chunks = await search_chunks(db, exam_kind=exam_kind, query=q, limit=limit)
    return {
        "exam_kind": exam_kind,
        "query": q,
        "hits": [
            {
                "id": c.id,
                "material_id": c.material_id,
                "chunk_index": c.chunk_index,
                "content": c.content[:800],
            }
            for c in chunks
        ],
    }


@router.patch("/materials/{material_id}", response_model=AiBrainMaterialOut)
async def update_material(
    material_id: int,
    body: AiBrainMaterialUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await db.get(AiBrainMaterial, material_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Material tapılmadı")
    data = body.model_dump(exclude_unset=True)
    if "title" in data and data["title"] is not None:
        row.title = data["title"].strip()[:255] or row.title
    if "grade_level" in data:
        row.grade_level = data["grade_level"]
    if "subject_name" in data:
        v = data["subject_name"]
        row.subject_name = (v or "").strip()[:128] or None
    if "material_date" in data:
        v = data["material_date"]
        row.material_date = (v or "").strip()[:32] or None
    if "notes" in data:
        v = data["notes"]
        row.notes = (v or "").strip() or None
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return _to_out(row)


@router.delete("/materials/{material_id}")
async def delete_material(
    material_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await db.get(AiBrainMaterial, material_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Material tapılmadı")
    key = row.object_key
    await db.delete(row)
    await db.commit()
    if key:
        try:
            settings = get_settings()
            StorageService().delete_object(settings.minio_bucket_uploads, key)
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True}


def _topic_out(row: AiBrainTopic) -> AiBrainTopicOut:
    return AiBrainTopicOut.model_validate(row)


@router.get("/topics", response_model=list[AiBrainTopicOut])
async def list_topics(
    exam_kind: str = Query(...),
    grade_level: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    if exam_kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    q = (
        select(AiBrainTopic)
        .where(AiBrainTopic.exam_kind == exam_kind)
        .order_by(
            AiBrainTopic.grade_level.nulls_last(),
            AiBrainTopic.subject_name,
            AiBrainTopic.sort_order,
            AiBrainTopic.id,
        )
    )
    if grade_level is not None:
        q = q.where(AiBrainTopic.grade_level == grade_level)
    rows = (await db.execute(q)).scalars().all()
    return [_topic_out(r) for r in rows]


@router.post("/topics", response_model=AiBrainTopicOut)
async def create_topic(
    body: AiBrainTopicCreate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    kind = (body.exam_kind or "").strip()
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    subject = body.subject_name.strip()
    topic = body.topic_title.strip()
    if not subject or not topic:
        raise HTTPException(status_code=400, detail="Fənn və mövzu vacibdir")
    sub = (body.subtopic_title or "").strip() or None
    now = datetime.utcnow()
    row = AiBrainTopic(
        exam_kind=kind,
        grade_level=body.grade_level,
        subject_name=subject[:128],
        topic_title=topic[:512],
        subtopic_title=sub[:512] if sub else None,
        sort_order=body.sort_order,
        source="manual",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _topic_out(row)


@router.patch("/topics/{topic_id}", response_model=AiBrainTopicOut)
async def update_topic(
    topic_id: int,
    body: AiBrainTopicUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await db.get(AiBrainTopic, topic_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mövzu tapılmadı")
    data = body.model_dump(exclude_unset=True)
    if "grade_level" in data:
        row.grade_level = data["grade_level"]
    if "subject_name" in data and data["subject_name"] is not None:
        row.subject_name = data["subject_name"].strip()[:128] or row.subject_name
    if "topic_title" in data and data["topic_title"] is not None:
        row.topic_title = data["topic_title"].strip()[:512] or row.topic_title
    if "subtopic_title" in data:
        v = data["subtopic_title"]
        row.subtopic_title = (v or "").strip()[:512] or None
    if "sort_order" in data and data["sort_order"] is not None:
        row.sort_order = int(data["sort_order"])
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return _topic_out(row)


@router.delete("/topics/{topic_id}")
async def delete_topic(
    topic_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = await db.get(AiBrainTopic, topic_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Mövzu tapılmadı")
    await db.delete(row)
    await db.commit()
    return {"ok": True}


@router.post("/topics/import", response_model=AiBrainTopicImportResult)
async def import_topics(
    file: UploadFile = File(...),
    exam_kind: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    kind = (exam_kind or "").strip()
    if kind not in ALLOWED_KINDS:
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 40 MB-dan böyük ola bilməz")
    fname = file.filename or "topics.xlsx"
    try:
        parsed = parse_topics_file(fname, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Fayl oxunmadı: {exc}") from exc

    if not parsed:
        return AiBrainTopicImportResult(imported=0, skipped=0, message="Mövzu tapılmadı")

    now = datetime.utcnow()
    imported = 0
    for item in parsed:
        db.add(
            AiBrainTopic(
                exam_kind=kind,
                grade_level=item.grade_level,
                subject_name=item.subject_name,
                topic_title=item.topic_title,
                subtopic_title=item.subtopic_title,
                sort_order=imported,
                source=item.source,
                created_at=now,
                updated_at=now,
            )
        )
        imported += 1
    await db.commit()
    return AiBrainTopicImportResult(
        imported=imported,
        message=f"{imported} mövzu əlavə olundu ({fname})",
    )
