"""AI Beyni köhnə testləri — yükləmə, suallara baxış və düzəliş, banka yazma."""

from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import (
    AiBrainAsset,
    AiBrainBook,
    AiBrainBookTopic,
    AiBrainSample,
    AiBrainSampleQuestion,
    AiBrainTest,
    AiBrainTestQuestion,
    BankQuestion,
    QuestionType,
    User,
)
from app.schemas.ai_brain import (
    AiBrainSampleOut,
    AiBrainTestCommit,
    AiBrainTestOut,
    AiBrainTestQuestionOut,
    AiBrainTestQuestionUpdate,
    AiBrainTestSource,
    AiBrainTestUpdate,
    AiBrainTopicOption,
)
from app.services.ai_brain_books import SECTORS, SUBJECTS
from app.services.ai_brain_sets import FORMATS, is_free
from app.services.ai_brain_sample_analysis import measure
from app.services.ai_brain_samples import MAX_SAMPLE_BYTES, store_sample_pages
from app.services.ai_brain_tests import (
    EXTRA_SUBJECTS,
    MAX_TEST_BYTES,
    USABLE_STATUSES,
    TEST_EXT,
    as_sample_question,
    bank_options,
    difficulty_level,
    locate_question_pages,
    norm_answer,
    ensure_answered,
    fill_test_from_sample,
    matching_sample,
    recount_test,
    stem_html,
)
from app.services.bank_question_options import normalize_bank_options
from app.services.html_sanitize import sanitize_question_html
from app.services.storage import StorageService

router = APIRouter(prefix="/api/ai-brain/tests", tags=["ai-brain"])


async def _test(db: AsyncSession, test_id: int) -> AiBrainTest:
    test = await db.get(AiBrainTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="Test tapılmadı")
    return test


@router.get("", response_model=list[AiBrainTestOut])
async def list_tests(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return list((await db.scalars(select(AiBrainTest).order_by(AiBrainTest.id.desc()))).all())


@router.post("", response_model=AiBrainTestOut)
async def upload_test(
    file: UploadFile = File(...),
    title: str = Form(...),
    sector: str = Form(...),
    subjects: str = Form(...),
    grade_level: int = Form(...),
    format: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
):
    picked = list(dict.fromkeys(s.strip() for s in subjects.split(",") if s.strip()))
    if sector not in SECTORS or not picked or not 1 <= grade_level <= 11:
        raise HTTPException(status_code=400, detail="Bölmə, fənn və ya sinif yanlışdır")
    if any(s not in SUBJECTS and s not in EXTRA_SUBJECTS for s in picked):
        raise HTTPException(status_code=400, detail="Naməlum fənn")
    if format and (format not in FORMATS or is_free(format)):
        raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
    fname = (file.filename or "test.pdf").replace("\\", "_").replace("/", "_")[:180]
    if not fname.lower().endswith(TEST_EXT):
        raise HTTPException(status_code=400, detail="Yalnız Word (.docx) və ya PDF qəbul olunur")
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş fayl")
    if len(raw) > MAX_TEST_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 50 MB-dan böyük ola bilməz")
    key = f"ai-brain/tests/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(
        StorageService().upload_bytes, get_settings().minio_bucket_uploads, key, raw, file.content_type or "application/octet-stream"
    )
    test = AiBrainTest(
        title=title.strip()[:255] or fname, sector=sector, subject=picked[0], subjects=picked, format=format or None,
        grade_level=grade_level,
        original_filename=fname, object_key=key, byte_size=len(raw), status="queued", status_message="Növbədə",
        uploaded_by_id=user.id,
    )
    db.add(test)
    await db.commit()
    await db.refresh(test)
    return test


@router.post("/{test_id}/sample", response_model=AiBrainSampleOut)
async def test_to_sample(test_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    """Hazır köhnə testi format nümunəsinə qoyur. Səhifələr yenidən oxunmur, test öz yerində qalır."""
    test = await _test(db, test_id)
    if test.status != "ready" or not test.n_questions:
        raise HTTPException(status_code=409, detail="Test hələ hazır deyil")
    if not test.format or test.format not in FORMATS:
        raise HTTPException(status_code=400, detail="Əvvəl «Növ, sinif, fənlər» ilə imtahan növünü seçin")
    if not (test.original_filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Format nümunəsi üçün PDF lazımdır")
    exists = await db.scalar(
        select(AiBrainSample).where(
            AiBrainSample.title == test.title,
            AiBrainSample.original_filename == test.original_filename,
            AiBrainSample.sector == test.sector,
            AiBrainSample.grade_level == test.grade_level,
            AiBrainSample.format == test.format,
        )
    )
    if exists:
        raise HTTPException(status_code=409, detail="Bu test artıq format nümunəsindədir")
    rows = list(
        (
            await db.scalars(
                select(AiBrainTestQuestion)
                .where(AiBrainTestQuestion.test_id == test.id, AiBrainTestQuestion.status != "rejected")
                .order_by(AiBrainTestQuestion.order_no)
            )
        ).all()
    )
    if not rows:
        raise HTTPException(status_code=409, detail="Testdə hazır sual yoxdur")
    try:
        raw = await asyncio.to_thread(StorageService().get_bytes, get_settings().minio_bucket_uploads, test.object_key)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Test faylı tapılmadı")
    if not raw:
        raise HTTPException(status_code=404, detail="Test faylı tapılmadı")
    if len(raw) > MAX_SAMPLE_BYTES:
        raise HTTPException(status_code=400, detail="Fayl 50 MB-dan böyük ola bilməz")
    fname = test.original_filename.replace("\\", "_").replace("/", "_")[:180]
    key = f"ai-brain/samples/src/{uuid.uuid4().hex}_{fname}"
    await asyncio.to_thread(StorageService().upload_bytes, get_settings().minio_bucket_uploads, key, raw, "application/pdf")
    subjects = [s for s in (test.subjects or [test.subject]) if s]
    sample = AiBrainSample(
        title=test.title[:255],
        format=test.format,
        subjects=subjects or None,
        sector=test.sector,
        grade_level=test.grade_level,
        original_filename=fname,
        object_key=key,
        byte_size=len(raw),
        status="ready",
        status_message="Hazır suallar köçürüldü",
        uploaded_by_id=user.id,
    )
    db.add(sample)
    await db.flush()
    page_texts = list(test.page_texts or [])
    try:
        sample.page_count, rendered = await asyncio.to_thread(store_sample_pages, sample, raw)
        if any(p.strip() for p in rendered):
            page_texts = rendered
    except Exception:  # noqa: BLE001
        sample.page_count = len(page_texts)
    for row in rows:
        text, kind = as_sample_question(row.order_no, row.stem, row.options, row.qtype)
        analysis = measure(text)
        if row.has_image and "figure" not in analysis["features"]:
            analysis["features"] = [*analysis["features"], "figure"]
        db.add(
            AiBrainSampleQuestion(
                sample_id=sample.id,
                number=row.order_no,
                kind=kind,
                text=text,
                pages=locate_question_pages(row.stem, page_texts) or None,
                analysis=analysis,
            )
        )
    sample.n_questions = len(rows)
    sample.status_message = f"{len(rows)} sual · səhifə yenidən oxunmadı"
    await db.commit()
    await db.refresh(sample)
    return sample


@router.delete("/{test_id}")
async def delete_test(test_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    test = await _test(db, test_id)
    keys = [test.object_key]
    keys += [k for k in (await db.scalars(select(AiBrainAsset.object_key).where(AiBrainAsset.test_id == test_id))).all() if k]
    await db.execute(delete(AiBrainAsset).where(AiBrainAsset.test_id == test_id))
    await db.delete(test)
    await db.commit()
    for key in keys:
        try:
            await asyncio.to_thread(StorageService().delete_object, get_settings().minio_bucket_uploads, key)
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True}


@router.patch("/{test_id}", response_model=AiBrainTestOut)
async def update_test(
    test_id: int, body: AiBrainTestUpdate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)
):
    test = await _test(db, test_id)
    fields = body.model_fields_set
    if "format" in fields:
        if body.format and (body.format not in FORMATS or is_free(body.format)):
            raise HTTPException(status_code=400, detail="Naməlum imtahan növü")
        test.format = body.format or None
    if "grade_level" in fields and body.grade_level is not None:
        test.grade_level = body.grade_level
    if body.subjects:
        subjects = list(dict.fromkeys(s for s in body.subjects if s in SUBJECTS or s in EXTRA_SUBJECTS))
        if not subjects:
            raise HTTPException(status_code=400, detail="Naməlum fənn")
        test.subjects, test.subject = subjects, subjects[0]
    await db.commit()
    await db.refresh(test)
    return test


@router.post("/{test_id}/retry", response_model=AiBrainTestOut)
async def retry_test(test_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    test = await _test(db, test_id)
    if test.status in ("processing", "recheck", "rechecking", "solve", "solving"):
        raise HTTPException(status_code=409, detail="Test hazırda emal olunur")
    if await db.scalar(
        select(AiBrainTestQuestion.id).where(AiBrainTestQuestion.test_id == test_id, AiBrainTestQuestion.bank_question_id.is_not(None))
    ):
        raise HTTPException(status_code=409, detail="Bu testdən banka sual yazılıb — yenidən emal suallar siyahısını silər")
    sample = await matching_sample(db, test)
    if sample is not None and await fill_test_from_sample(db, test, sample):
        await db.commit()
        await db.refresh(test)
        return test
    if test.assets_status == "hold" and await db.scalar(select(AiBrainTestQuestion.id).where(AiBrainTestQuestion.test_id == test_id)):
        test.status, test.status_message = "solve", "Hazır suallar həll növbəsində"
        await db.commit()
        await db.refresh(test)
        return test
    await db.execute(delete(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test_id))
    test.status, test.status_message, test.n_questions, test.n_flagged = "queued", "Növbədə", 0, 0
    await db.commit()
    await db.refresh(test)
    return test


@router.post("/{test_id}/recheck", response_model=AiBrainTestOut)
async def recheck_flagged(test_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    """Yalnız «yoxlanmalı» sualları yenidən həll etdirir — səhifələr yenidən oxunmur, digər suallar qalır."""
    test = await _test(db, test_id)
    if test.status != "ready":
        raise HTTPException(status_code=409, detail="Test hazır deyil")
    if not test.n_flagged:
        raise HTTPException(status_code=400, detail="Yoxlanmalı sual yoxdur")
    test.status, test.status_message = "recheck", "Yoxlanmalı suallar növbədə"
    await db.commit()
    await db.refresh(test)
    return test


@router.get("/sources", response_model=list[AiBrainTestSource])
async def test_sources(sector: str = Query(...), db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    """Sual dəsti üçün mənbə seçimi: hər hazır test və onun fənlər üzrə istifadəyə yararlı sual sayı."""
    tests = (await db.scalars(select(AiBrainTest).where(AiBrainTest.sector == sector, AiBrainTest.status == "ready"))).all()
    rows = (
        await db.execute(
            select(AiBrainTestQuestion.test_id, func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject), func.count())
            .join(AiBrainTest, AiBrainTest.id == AiBrainTestQuestion.test_id)
            .where(
                AiBrainTest.sector == sector,
                AiBrainTestQuestion.status.in_(USABLE_STATUSES),
                AiBrainTestQuestion.has_image.is_(False),
            )
            .group_by(AiBrainTestQuestion.test_id, func.coalesce(AiBrainTestQuestion.subject, AiBrainTest.subject))
        )
    ).all()
    counts: dict[int, dict[str, int]] = {}
    for tid, subject, n in rows:
        counts.setdefault(tid, {})[subject] = n
    return [
        AiBrainTestSource(
            id=t.id, title=t.title, sector=t.sector, format=t.format, grade_level=t.grade_level,
            subjects=t.subjects or [t.subject], counts=counts.get(t.id, {}),
        )
        for t in sorted(tests, key=lambda t: t.id, reverse=True)
    ]


@router.get("/topic-options", response_model=list[AiBrainTopicOption])
async def topic_options(
    sector: str = Query(...),
    subject: str = Query(...),
    grade_level: int = Query(...),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    rows = (
        await db.execute(
            select(AiBrainBookTopic.id, AiBrainBookTopic.title, AiBrainBookTopic.section)
            .join(AiBrainBook, AiBrainBook.id == AiBrainBookTopic.book_id)
            .where(AiBrainBook.sector == sector, AiBrainBook.subject == subject, AiBrainBook.grade_level == grade_level)
            .order_by(AiBrainBook.id, AiBrainBookTopic.order_no)
        )
    ).all()
    return [AiBrainTopicOption(id=tid, label=f"{section} — {title}" if section else title) for tid, title, section in rows]


@router.get("/{test_id}/questions", response_model=list[AiBrainTestQuestionOut])
async def list_questions(test_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _test(db, test_id)
    return list(
        (
            await db.scalars(
                select(AiBrainTestQuestion).where(AiBrainTestQuestion.test_id == test_id).order_by(AiBrainTestQuestion.order_no)
            )
        ).all()
    )


@router.patch("/questions/{question_id}", response_model=AiBrainTestQuestionOut)
async def update_question(
    question_id: int,
    body: AiBrainTestQuestionUpdate,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    q = await db.get(AiBrainTestQuestion, question_id)
    if q is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    fields = body.model_fields_set
    if "correct_key" in fields:
        opts = dict(q.options or {})
        key = norm_answer(q.qtype, body.correct_key) if body.correct_key else None
        if body.correct_key and key is None:
            raise HTTPException(status_code=400, detail="Cavab bu sual tipinə uyğun deyil")
        if key is None:
            opts.pop("correct_key", None)
        else:
            opts["correct_key"] = key
        q.options = opts
        if key and q.status == "flagged":
            q.status, q.flag_reason = "draft", None
    if "topic_id" in fields:
        topic = await db.get(AiBrainBookTopic, body.topic_id) if body.topic_id else None
        q.topic_id, q.topic_title = (topic.id, topic.title) if topic else (None, None)
    if body.explanation is not None:
        q.explanation = body.explanation.strip() or None
    if body.stem is not None:
        q.stem = body.stem.strip()
    if body.status is not None:
        q.status = body.status
        if body.status != "draft":
            q.flag_reason = None
    test = await db.get(AiBrainTest, q.test_id)
    await db.flush()
    await recount_test(db, test)
    await db.commit()
    await db.refresh(q)
    return q


@router.post("/{test_id}/commit")
async def commit_questions(
    test_id: int,
    body: AiBrainTestCommit,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    test = await _test(db, test_id)
    qs = (
        await db.scalars(
            select(AiBrainTestQuestion).where(
                AiBrainTestQuestion.test_id == test_id, AiBrainTestQuestion.id.in_(body.question_ids)
            )
        )
    ).all()
    created, skipped = 0, []
    for q in qs:
        if q.bank_question_id or q.status in ("rejected", "duplicate"):
            skipped.append(f"#{q.order_no}: artıq bankdadır və ya rədd olunub")
            continue
        if q.qtype != "essay" and not (q.options or {}).get("correct_key"):
            test.cost_usd = (test.cost_usd or 0) + await ensure_answered(db, q)
        if q.qtype != "essay" and not (q.options or {}).get("correct_key"):
            skipped.append(f"#{q.order_no}: düzgün cavab seçilməyib")
            continue
        try:
            opts = normalize_bank_options(QuestionType(q.qtype), bank_options(q))
        except HTTPException as exc:
            skipped.append(f"#{q.order_no}: {exc.detail}")
            continue
        row = BankQuestion(
            difficulty=difficulty_level(q.difficulty),
            qtype=QuestionType(q.qtype),
            stem=sanitize_question_html(stem_html(q.stem)),
            options=opts,
            points=1.0,
            explanation_text=q.explanation,
            metadata_json={
                "source": "old_test",
                "ai_brain_test_id": test.id,
                "sector": test.sector,
                "subject": q.subject or test.subject,
                "grade_level": test.grade_level,
                "topic_id": q.topic_id,
                "topic_title": q.topic_title,
                "bloom": q.bloom,
                "steps": q.steps,
                "difficulty_score": q.difficulty,
                "stem_hash": q.stem_hash,
                "has_image": q.has_image,
            },
        )
        db.add(row)
        await db.flush()
        q.bank_question_id, q.status, q.flag_reason = row.id, "approved", None
        created += 1
    await recount_test(db, test)
    await db.commit()
    return {"created": created, "skipped": skipped}
