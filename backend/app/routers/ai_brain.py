"""AI Beyni — material yükləmə (bilik bazası mənbəyi). Emal/RAG sonrakı mərhələdə."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainMaterial, User
from app.schemas.ai_brain import AiBrainMaterialOut, AiBrainMaterialUpdate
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
        status_message="Yükləndi — bilik bazasına emal növbəti mərhələdə başlayacaq",
        uploaded_by_id=user.id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _to_out(row)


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
