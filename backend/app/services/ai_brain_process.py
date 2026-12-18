"""AI Beyni material emalı — mətn çıxarma + chunk + bilik bazası."""

from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import AiBrainChunk, AiBrainMaterial
from app.services.storage import StorageService

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150


def extract_text_from_bytes(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    if name.endswith(".pdf"):
        return _pdf_text(data)
    if name.endswith(".docx") or name.endswith(".doc"):
        return _docx_text(data)
    if name.endswith(".xlsx") or name.endswith(".xls"):
        return _xlsx_text(data)
    if any(name.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif")):
        return ""
    # naməlum — boş
    return ""


def _pdf_text(data: bytes) -> str:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    parts: list[str] = []
    try:
        for page in doc:
            parts.append(page.get_text("text") or "")
    finally:
        doc.close()
    return "\n".join(parts)


def _docx_text(data: bytes) -> str:
    from docx import Document

    doc = Document(BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs if (p.text or "").strip())


def _xlsx_text(data: bytes) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    lines: list[str] = []
    for ws in wb.worksheets:
        lines.append(f"# {ws.title}")
        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    cleaned = re.sub(r"\r\n?", "\n", text or "")
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if not cleaned:
        return []
    if len(cleaned) <= size:
        return [cleaned]
    chunks: list[str] = []
    i = 0
    n = len(cleaned)
    while i < n:
        end = min(n, i + size)
        # paraqraf sərhədinə yaxınlaş
        if end < n:
            cut = cleaned.rfind("\n\n", i, end)
            if cut <= i + size // 3:
                cut = cleaned.rfind("\n", i, end)
            if cut > i + size // 3:
                end = cut
        piece = cleaned[i:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        i = max(end - overlap, i + 1)
    return chunks


async def process_material(db: AsyncSession, material_id: int) -> AiBrainMaterial:
    row = await db.get(AiBrainMaterial, material_id)
    if row is None:
        raise ValueError("Material tapılmadı")

    row.status = "processing"
    row.status_message = "Emal olunur…"
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)

    try:
        settings = get_settings()
        raw = StorageService().get_bytes(settings.minio_bucket_uploads, row.object_key)
        text = extract_text_from_bytes(row.original_filename, raw)
        name = (row.original_filename or "").lower()
        is_image = any(name.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"))

        await db.execute(delete(AiBrainChunk).where(AiBrainChunk.material_id == row.id))

        chunks = chunk_text(text)
        now = datetime.utcnow()
        for idx, content in enumerate(chunks):
            db.add(
                AiBrainChunk(
                    material_id=row.id,
                    exam_kind=row.exam_kind,
                    chunk_index=idx,
                    content=content,
                    created_at=now,
                )
            )

        row.chunk_count = len(chunks)
        row.status = "ready"
        if is_image and not chunks:
            row.status_message = "Şəkil saxlandı — OCR emalı hələ yoxdur (0 parça)"
        elif not chunks:
            row.status_message = "Mətn çıxmadı — fayl boş və ya oxuna bilmədi (0 parça)"
        else:
            row.status_message = f"Bilik bazasına yazıldı · {len(chunks)} parça"
        row.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(row)
        return row
    except Exception as exc:  # noqa: BLE001
        row.status = "error"
        row.status_message = f"Emal xətası: {exc}"[:500]
        row.chunk_count = 0
        row.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(row)
        return row


async def search_chunks(
    db: AsyncSession,
    *,
    exam_kind: str,
    query: str,
    limit: int = 8,
) -> list[AiBrainChunk]:
    q = (query or "").strip()
    if not q:
        return []
    # sadə, rahat axtarış — növ üzrə ayrılmış
    tokens = [t for t in re.split(r"\s+", q) if len(t) >= 2][:6]
    stmt = select(AiBrainChunk).where(AiBrainChunk.exam_kind == exam_kind)
    if tokens:
        # bütün tokenlərdən ən azı biri
        from sqlalchemy import or_

        stmt = stmt.where(or_(*[AiBrainChunk.content.ilike(f"%{t}%") for t in tokens]))
    stmt = stmt.order_by(AiBrainChunk.id.desc()).limit(max(1, min(limit, 20)))
    return list((await db.execute(stmt)).scalars().all())
