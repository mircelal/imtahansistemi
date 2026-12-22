"""AI Beyni sual dəstləri — format seçimi, plan, yaradılma, baxış və düzəliş."""

from __future__ import annotations

import asyncio
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_exam_content_write, require_admin
from app.models.entities import AiBrainSet, AiBrainSetItem, BankQuestion, BankSubject, Question, QuestionType, User
from app.schemas.ai_brain import (
    AiBrainSetCommit,
    AiBrainSetCreate,
    AiBrainSetDetail,
    AiBrainSetItemOut,
    AiBrainSetItemUpdate,
    AiBrainSetOut,
)
from app.services.ai_brain_books import SECTORS, SUBJECTS
from app.services.ai_brain_set_outputs import (
    build_docx,
    build_xlsx,
    item_bank_options,
    item_stem_html,
    output_items,
    parse_xlsx,
)
from app.services.ai_brain_sets import (
    DEFAULT_SHARES,
    FORMATS,
    RULE_SUBJECTS,
    build_plan,
    format_catalog,
    format_sections,
    norm_item_answer,
    recount_set,
    topics_for,
)
from app.services.ai_brain_tests import difficulty_level
from app.services.answer_key_from_question import ensure_answer_key_from_question
from app.services.html_sanitize import sanitize_question_html
from app.services.storage import StorageService

router = APIRouter(prefix="/api/ai-brain/sets", tags=["ai-brain"])


async def _set(db: AsyncSession, set_id: int) -> AiBrainSet:
    s = await db.get(AiBrainSet, set_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Dəst tapılmadı")
    return s


async def _item(db: AsyncSession, item_id: int) -> AiBrainSetItem:
    it = await db.get(AiBrainSetItem, item_id)
    if it is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    return it


@router.get("/formats")
async def list_formats(_user: User = Depends(require_admin)):
    return format_catalog()


@router.get("", response_model=list[AiBrainSetOut])
async def list_sets(db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    return list((await db.scalars(select(AiBrainSet).order_by(AiBrainSet.id.desc()))).all())


@router.post("", response_model=AiBrainSetOut)
async def create_set(body: AiBrainSetCreate, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    if body.format not in FORMATS:
        raise HTTPException(status_code=400, detail="Naməlum format")
    if body.sector not in SECTORS:
        raise HTTPException(status_code=400, detail="Bölmə az və ya ru olmalıdır")
    subjects = []
    for s in body.subjects:
        subject = RULE_SUBJECTS.get(s.code) if body.format != "serbest" else (s.subject if s.subject in SUBJECTS else None)
        subjects.append({**s.model_dump(), "subject": subject})
    try:
        sections = format_sections(body.format, subjects)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not sections:
        raise HTTPException(status_code=400, detail="Heç bir fənn seçilməyib")
    shares = {k: max(0, min(100, int(body.shares.get(k, v)))) for k, v in DEFAULT_SHARES.items()}
    if shares["bank"] + shares["variant"] > 100:
        raise HTTPException(status_code=400, detail="Bank və variant payının cəmi 100%-dən çox ola bilməz")
    plan_cfg = {}
    for s in subjects:
        plan_cfg[s["code"]] = {"mix": s["mix"], "topics": await topics_for(db, s["book_ids"], s["topic_ids"])}
    row = AiBrainSet(
        title=body.title.strip(),
        format=body.format,
        sector=body.sector,
        grade_level=body.grade_level,
        config={"subjects": subjects, "shares": shares},
        status="queued",
        status_message="Növbədə",
        created_by_id=user.id,
    )
    db.add(row)
    await db.flush()
    plan = build_plan(sections, plan_cfg, shares, seed=row.id)
    for p in plan:
        db.add(AiBrainSetItem(set_id=row.id, status="pending", **p))
    row.n_items = len(plan)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/{set_id}", response_model=AiBrainSetDetail)
async def get_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id).order_by(AiBrainSetItem.number))).all()
    return AiBrainSetDetail(set=AiBrainSetOut.model_validate(s), items=[AiBrainSetItemOut.model_validate(i) for i in items])


@router.delete("/{set_id}")
async def delete_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await db.delete(await _set(db, set_id))
    await db.commit()
    return {"ok": True}


def _requeue(s: AiBrainSet) -> None:
    if s.status != "processing":
        s.status, s.status_message = "queued", "Növbədə"


@router.post("/{set_id}/retry", response_model=AiBrainSetOut)
async def retry_set(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = (await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id, AiBrainSetItem.status == "error"))).all()
    for it in items:
        it.status, it.flag_reason = "pending", None
    _requeue(s)
    await db.commit()
    await db.refresh(s)
    return s


@router.patch("/items/{item_id}", response_model=AiBrainSetItemOut)
async def update_item(item_id: int, body: AiBrainSetItemUpdate, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    opts = dict(it.options or {})
    if body.stem is not None:
        it.stem = body.stem.strip()
    if body.choices is not None and it.qtype == "mcq":
        opts["choices"] = [
            {"key": str(c.get("key") or chr(65 + i)).strip().upper()[:1], "text": str(c.get("text") or "").strip()}
            for i, c in enumerate(body.choices[:5])
            if isinstance(c, dict)
        ]
    if body.correct_key is not None:
        key = norm_item_answer(it.qtype, it.multi, body.correct_key)
        if key is None and it.qtype != "essay":
            raise HTTPException(status_code=400, detail="Cavab bu tipə uyğun deyil")
        opts["correct_key"] = key
    if body.explanation is not None:
        it.explanation = body.explanation.strip() or None
    if body.passage is not None and it.group_no is not None:
        group = (
            await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == it.set_id, AiBrainSetItem.group_no == it.group_no))
        ).all()
        for g in group:
            g.passage = body.passage.strip() or None
    if body.status is not None:
        it.status = body.status
    it.options = opts
    s = await _set(db, it.set_id)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it


async def _set_items(db: AsyncSession, set_id: int) -> list[AiBrainSetItem]:
    return list((await db.scalars(select(AiBrainSetItem).where(AiBrainSetItem.set_id == set_id).order_by(AiBrainSetItem.number))).all())


def _download(data: bytes, name: str, media: str) -> Response:
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=\"set.{name.rsplit('.', 1)[-1]}\"; filename*=UTF-8''{quote(name)}"},
    )


@router.get("/{set_id}/export/docx")
async def export_docx(
    set_id: int,
    teacher: bool = False,
    only_approved: bool = False,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_admin),
):
    s = await _set(db, set_id)
    items = output_items(await _set_items(db, set_id), only_approved)
    if not items:
        raise HTTPException(status_code=400, detail="Kitabçaya düşəcək sual yoxdur")
    storage, bucket = StorageService(), get_settings().minio_bucket_uploads
    images: dict[str, bytes] = {}
    for it in items:
        if it.image_url and it.image_url not in images:
            name = it.image_url.rsplit("/", 1)[-1]
            try:
                images[it.image_url] = await asyncio.to_thread(storage.get_bytes, bucket, f"questions/{name}")
            except Exception:  # noqa: BLE001
                pass
    data = await asyncio.to_thread(build_docx, s, items, images, teacher=teacher)
    suffix = "muellim" if teacher else "kitabca"
    return _download(data, f"{s.title} - {suffix}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


@router.get("/{set_id}/export/xlsx")
async def export_xlsx(set_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    items = output_items(await _set_items(db, set_id))
    data = await asyncio.to_thread(build_xlsx, s, items)
    return _download(data, f"{s.title}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/{set_id}/import/xlsx")
async def import_xlsx(set_id: int, file: UploadFile = File(...), db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    await _set(db, set_id)
    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Fayl ən çox 10 MB ola bilər")
    try:
        rows = await asyncio.to_thread(parse_xlsx, data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Excel oxunmadı: {exc}") from exc
    items = {it.id: it for it in await _set_items(db, set_id)}
    changed, errors = 0, []
    for r in rows:
        it = items.get(r["id"])
        if it is None or it.status in ("pending", "checking"):
            continue
        before = (it.stem, it.explanation, dict(it.options or {}))
        opts = dict(it.options or {})
        if r["stem"]:
            it.stem = r["stem"]
        if r["explanation"] is not None:
            it.explanation = r["explanation"] or None
        if it.qtype == "mcq":
            opts["choices"] = [{"key": k, "text": t} for k, t in r["choices"].items() if t]
        if r["answer"]:
            if it.qtype == "essay":
                opts["model_answer"] = r["answer"]
            else:
                key = norm_item_answer(it.qtype, it.multi, r["answer"])
                if key is None:
                    errors.append(f"№{it.number}: cavab «{r['answer']}» bu tipə uyğun deyil")
                else:
                    opts["correct_key"] = key
        it.options = opts
        if (it.stem, it.explanation, opts) != before:
            changed += 1
    s = await _set(db, set_id)
    await recount_set(db, s)
    await db.commit()
    return {"changed": changed, "errors": errors}


@router.post("/{set_id}/commit")
async def commit_set(set_id: int, body: AiBrainSetCommit, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    s = await _set(db, set_id)
    if body.subject_id is not None and await db.get(BankSubject, body.subject_id) is None:
        raise HTTPException(status_code=404, detail="Bank fənni tapılmadı")
    if body.exam_id is not None:
        await ensure_exam_content_write(body.exam_id, user, db)
    items = output_items(await _set_items(db, set_id), body.only_approved)
    if not items:
        raise HTTPException(status_code=400, detail="Yazılacaq sual yoxdur" + (" — əvvəlcə sualları təsdiqləyin" if body.only_approved else ""))
    cfg = s.config or {}
    subject_of = {str(x["code"]): x.get("subject") for x in cfg.get("subjects") or []}
    created, imported, errors = 0, 0, []
    for it in items:
        bank = await db.get(BankQuestion, it.bank_question_id) if it.bank_question_id else None
        if bank is None:
            try:
                opts = item_bank_options(it)
            except HTTPException as exc:
                errors.append(f"№{it.number}: {exc.detail}")
                continue
            bank = BankQuestion(
                course_id=None,
                subject_id=body.subject_id,
                difficulty=difficulty_level(it.difficulty) if it.difficulty is not None else it.target,
                qtype=QuestionType(it.qtype),
                stem=sanitize_question_html(item_stem_html(it)),
                options=opts,
                points=1.0,
                explanation_text=it.explanation,
                metadata_json={
                    "source": "ai_brain_set",
                    "ai_brain_set_id": s.id,
                    "number": it.number,
                    "origin": it.origin,
                    "sector": s.sector,
                    "subject": it.subject or subject_of.get(it.section),
                    "grade_level": s.grade_level,
                    "topic_id": it.topic_id,
                    "topic_title": it.topic_title,
                    "source_page": it.source_page,
                    "bloom": it.bloom,
                    "steps": it.steps,
                    "difficulty_score": it.difficulty,
                    "multi": it.multi or None,
                },
            )
            db.add(bank)
            await db.flush()
            it.bank_question_id = bank.id
            created += 1
        if body.exam_id is None:
            continue
        clash = await db.scalar(select(Question.id).where(Question.exam_id == body.exam_id, Question.order_index == it.number))
        if clash is not None:
            errors.append(f"№{it.number}: imtahanda bu nömrə doludur")
            continue
        q = Question(
            exam_id=body.exam_id,
            bank_question_id=bank.id,
            order_index=it.number,
            qtype=bank.qtype,
            stem=bank.stem,
            options=bank.options,
            points=bank.points,
            explanation_text=bank.explanation_text,
            metadata_json=dict(bank.metadata_json or {}),
        )
        db.add(q)
        await db.flush()
        await ensure_answer_key_from_question(db, q, overwrite=True)
        imported += 1
    await db.commit()
    return {"bank_created": created, "exam_imported": imported, "errors": errors}


@router.post("/items/{item_id}/regenerate", response_model=AiBrainSetItemOut)
async def regenerate_item(item_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(require_admin)):
    it = await _item(db, item_id)
    if it.status in ("pending", "checking"):
        raise HTTPException(status_code=409, detail="Sual hələ yaradılır")
    it.origin, it.source_question_id = "ai", None
    it.asset_id, it.image_url = None, None
    it.stem = it.options = it.answer_1 = it.answer_2 = it.explanation = None
    it.bloom = it.steps = it.difficulty = it.source_page = None
    it.status, it.flag_reason = "pending", None
    s = await _set(db, it.set_id)
    _requeue(s)
    await recount_set(db, s)
    await db.commit()
    await db.refresh(it)
    return it
