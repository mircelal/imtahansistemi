"""AI Beyni format nümunələri — nümunə imtahan PDF-i yükləmə, baxış, silmə."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import AiBrainSample, AiBrainSampleQuestion, AiBrainTest, AiBrainTestQuestion, User
from app.schemas.ai_brain import AiBrainSampleOut, AiBrainSampleQuestionOut, AiBrainSampleUpdate, AiBrainTestOut
from app.services.ai_brain_books import SECTORS, SUBJECTS, open_document
from app.services.ai_brain_samples import MAX_SAMPLE_BYTES, infer_subject, load_layout, page_image, page_key
from app.services.ai_brain_sets import FORMATS, is_free
from app.services.ai_brain_tests import EXTRA_SUBJECTS, MAX_TEST_BYTES, sample_question, stem_hash
from app.services.storage import StorageService

router = APIRouter(prefix="/api/ai-brain/samples", tags=["ai-brain"])


async def _sample(db: AsyncSession, sample_id: int) -> AiBrainSample:
    sample = await db.get(AiBrainSample, sample_id)
    if sample is None:
        raise HTTPException(status_code=404, detail="Nümunə tapılmadı")
    return sample


@router.get("", response_model=list[AiBrainSampleOut])
async def list_samples(
    format: str | None = Query(None), db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)
):
    stmt = select(AiBrainSample).order_by(AiBrainSample.id.desc())
    if format:
        stmt = stmt.where(AiBrainSample.format == format)
    return list((await db.scalars(stmt)).all())


@router.post("", response_model=AiBrainSampleOut)
async def upload_sample(
    file: UploadFile = File(...),
    title: str = Form(...),
    format: str = Form(...),
    sector: str = Form(...),
    grade_level: int | None = Form(None),
    subjects: str = Form(""),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    if format not in FORMATS:
        raise HTTPException(status_code=400, detail="Format seçilməyib")
    picked = list(dict.fromkeys(s.strip() for s in subjects.split(",") if s.strip()))
    if any(s not in SUBJECTS and s not in EXTRA_SUBJECTS for s in picked):
        raise HTTPException(status_code=400, detail="Naməlum fənn")
    if sector not in SECTORS or (grade_level is not None and not 1 <= grade_level <= 11):
        raise HTTPException(status_code=400, detail="Bölmə və ya sinif yanlışdır")
    fname = (file.filename or "numune.pdf").replace("\\", "_").replace("/", "_")[:180]
    if not fname.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Yalnız PDF qəbul olunur")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > MAX_SAMPLE_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 50 MB-dan böyük ola bilməz")
    key = f"ai-brain/samples/src/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(StorageService().upload_bytes, get_settings().minio_bucket_uploads, key, raw, "application/pdf")
    sample = AiBrainSample(
        title=title.strip()[:255] or fname, format=format, subjects=picked or None, sector=sector, grade_level=grade_level,
        original_filename=fname, object_key=key, byte_size=len(raw), status="queued", status_message="Növbədə",
        uploaded_by_id=user.id,
    )
    db.add(sample)
    await db.commit()
    await db.refresh(sample)
    return sample


@router.patch("/{sample_id}", response_model=AiBrainSampleOut)
async def update_sample(sample_id: int, body: AiBrainSampleUpdate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    sample = await _sample(db, sample_id)
    if sample.status == "processing":
        raise HTTPException(status_code=409, detail="Nümunə hazırda emal olunur")
    if body.title is not None:
        title = body.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="Ad boş ola bilməz")
        sample.title = title[:255]
    if body.format is not None:
        if body.format not in FORMATS:
            raise HTTPException(status_code=400, detail="Format seçilməyib")
        sample.format = body.format
    if body.sector is not None:
        if body.sector not in SECTORS:
            raise HTTPException(status_code=400, detail="Bölmə yanlışdır")
        sample.sector = body.sector
    if "grade_level" in body.model_fields_set:
        sample.grade_level = body.grade_level
    if body.subjects is not None:
        picked = list(dict.fromkeys(s.strip() for s in body.subjects if s.strip()))
        if any(s not in SUBJECTS and s not in EXTRA_SUBJECTS for s in picked):
            raise HTTPException(status_code=400, detail="Naməlum fənn")
        sample.subjects = picked or None
    await db.commit()
    await db.refresh(sample)
    return sample


@router.delete("/{sample_id}")
async def delete_sample(sample_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    sample = await _sample(db, sample_id)
    keys = [sample.object_key] + [page_key(sample, p) for p in range(1, sample.page_count + 1)]
    await db.delete(sample)
    await db.commit()
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    for key in keys:
        try:
            await asyncio.to_thread(storage.delete_object, bucket, key)
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True}


@router.post("/{sample_id}/base", response_model=AiBrainTestOut)
async def sample_to_base(sample_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    """Hazır nümunənin PDF-ini ümumi bazaya köhnə test kimi qoyur. Nümunə öz yerində qalır."""
    sample = await _sample(db, sample_id)
    if sample.status != "ready":
        raise HTTPException(status_code=409, detail="Nümunə hələ hazır deyil")
    subjects = [s for s in (sample.subjects or []) if s in SUBJECTS or s in EXTRA_SUBJECTS]
    if not subjects:
        raise HTTPException(status_code=400, detail="Fənn seçilməyib — Redaktə ilə fənn yazın")
    if sample.grade_level is None or not 1 <= sample.grade_level <= 11:
        raise HTTPException(status_code=400, detail="Sinif seçilməyib — Redaktə ilə sinif yazın")
    exists = await db.scalar(
        select(AiBrainTest.id).where(
            AiBrainTest.title == sample.title,
            AiBrainTest.original_filename == sample.original_filename,
            AiBrainTest.sector == sample.sector,
            AiBrainTest.grade_level == sample.grade_level,
        )
    )
    if exists:
        raise HTTPException(status_code=409, detail="Bu nümunə artıq ümumi bazadadır")
    try:
        raw = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, sample.object_key)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Nümunə faylı tapılmadı")
    if not raw:
        raise HTTPException(status_code=404, detail="Nümunə faylı tapılmadı")
    if len(raw) > MAX_TEST_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 50 MB-dan böyük ola bilməz")
    fname = sample.original_filename.replace("\\", "_").replace("/", "_")[:180]
    key = f"ai-brain/tests/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(StorageService().upload_bytes, get_settings().minio_bucket_uploads, key, raw, "application/pdf")
    rows = list(
        (
            await db.scalars(
                select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id).order_by(AiBrainSampleQuestion.number)
            )
        ).all()
    )
    if not rows:
        raise HTTPException(status_code=409, detail="Nümunədə hazır sual yoxdur")
    pages = await asyncio.to_thread(_pdf_texts, raw, fname)
    if not any(p.strip() for p in pages):
        pages = ["\n\n".join(q.text for q in rows)]
    fmt = None if is_free(sample.format) or sample.format not in FORMATS else sample.format
    test = AiBrainTest(
        title=sample.title[:255],
        sector=sample.sector,
        subject=subjects[0],
        subjects=subjects,
        format=fmt,
        grade_level=sample.grade_level,
        original_filename=fname,
        object_key=key,
        byte_size=len(raw),
        page_texts=pages,
        status="solve",
        status_message="Hazır suallar həll növbəsində",
        assets_status="hold",
        assets_message="Həll bitəndən sonra",
        n_questions=len(rows),
        uploaded_by_id=user.id,
    )
    db.add(test)
    await db.flush()
    cur = subjects[0]
    for i, row in enumerate(rows, 1):
        parsed = sample_question(row.text, row.kind)
        guess = infer_subject(row.text, sample.sector)
        if guess in subjects:
            cur = guess
        db.add(
            AiBrainTestQuestion(
                test_id=test.id,
                order_no=i,
                subject=cur,
                qtype=parsed["qtype"],
                stem=parsed["stem"],
                options={"choices": parsed["choices"]} if parsed["choices"] else {},
                has_image=parsed["has_image"],
                stem_hash=stem_hash(parsed["stem"], parsed["choices"]),
            )
        )
    await db.commit()
    await db.refresh(test)
    return test


def _pdf_texts(raw: bytes, filename: str) -> list[str]:
    doc = open_document(raw, filename)
    try:
        return [doc[i].get_text() or "" for i in range(doc.page_count)]
    finally:
        doc.close()


@router.post("/{sample_id}/retry", response_model=AiBrainSampleOut)
async def retry_sample(sample_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    sample = await _sample(db, sample_id)
    if sample.status == "processing":
        raise HTTPException(status_code=409, detail="Nümunə hazırda emal olunur")
    sample.status, sample.status_message, sample.n_questions = "queued", "Növbədə", 0
    await db.commit()
    await db.refresh(sample)
    return sample


@router.get("/{sample_id}/cards")
async def sample_cards(sample_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    """Kartlar üçün nümunə sayı. PDF mətni oxunur, AI çağırılmır."""
    sample = await _sample(db, sample_id)
    if sample.status != "ready":
        raise HTTPException(status_code=409, detail="Nümunə hələ hazır deyil")
    rows = list((await db.scalars(select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample.id))).all())
    layout = await load_layout(
        db,
        sample,
        {q.number: q.text for q in rows},
        {q.number: q.kind for q in rows},
        {q.number: q.analysis for q in rows},
    )
    sentences = layout.get("passage_sentences") or {}
    passages = [
        {
            "from_q": a,
            "to_q": b,
            "questions": b - a + 1,
            "sentences": int(sentences.get(str(a)) or 0),
        }
        for a, b in layout.get("passages") or []
    ]
    return {"images": layout.get("images") or [], "schemes": layout.get("schemes") or [], "passages": passages, "sections": layout.get("sections") or []}


@router.get("/{sample_id}/questions", response_model=list[AiBrainSampleQuestionOut])
async def list_sample_questions(sample_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _sample(db, sample_id)
    stmt = select(AiBrainSampleQuestion).where(AiBrainSampleQuestion.sample_id == sample_id).order_by(AiBrainSampleQuestion.number)
    return list((await db.scalars(stmt)).all())


@router.get("/{sample_id}/pages/{page_no}")
async def sample_page(sample_id: int, page_no: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    sample = await _sample(db, sample_id)
    data = await page_image(sample, page_no)
    if not data:
        raise HTTPException(status_code=404, detail="Səhifə tapılmadı")
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
