from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.deps import ensure_exam_content_write, get_current_user
from app.models.entities import BankQuestion, BankSubject, Exam, Question, QuestionType, User, UserRole
from app.schemas.ai_question_generate import AiCommitRequest, AiCommitResult, AiGenerateResult
from app.schemas.bank_subjects import BankSubjectCreate, BankSubjectOut, BankSubjectUpdate
from app.schemas.question_bank import (
    BankQuestionCreate,
    BankQuestionOut,
    BankQuestionPageOut,
    BankQuestionUpdate,
    BankSubjectBrief,
    QuestionFromBankCreate,
)
from app.services.ai_brain_sets import ai_scope
from app.services.ai_question_generate import generate_questions
from app.services.answer_key_from_question import ensure_answer_key_from_question
from app.services.bank_question_options import normalize_bank_options
from app.services.course_menu import owner_clause, staff_menu_course
from app.services.dim_exam_models import list_dim_models, resolve_dim_context
from app.services.html_sanitize import sanitize_question_html
from app.services.question_bank_norm import normalize_difficulty

router = APIRouter(prefix="/api/question-bank", tags=["question-bank"])


_BANK_KEYS = ("question_bank",)


def _require_admin(user: User) -> None:
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Bu funksiya yalnız administratora açıqdır")


async def _bank_scope(
    db: AsyncSession, user: User, course_id: int | None, keys: tuple[str, ...] = _BANK_KEYS
) -> int | None:
    """Admin → platforma bazası (None); kurs heyəti → yalnız öz kursunun bazası."""
    course = await staff_menu_course(db, user, keys, course_id)
    return None if course is None else course.id


async def _scoped_subject(
    db: AsyncSession, subject_id: int, scope: int | None, *, require_active: bool = True
) -> BankSubject:
    sub = await db.get(BankSubject, subject_id)
    if sub is None or sub.course_id != scope:
        raise HTTPException(status_code=400, detail="Seçilmiş fənn tapılmadı")
    if require_active and not sub.is_active:
        raise HTTPException(status_code=400, detail="Bu fənn qeyri-aktivdir")
    return sub


async def _scoped_question(db: AsyncSession, bank_id: int, scope: int | None) -> BankQuestion:
    row = await db.scalar(
        _stmt_bank_list_base().where(BankQuestion.id == bank_id, owner_clause(BankQuestion.course_id, scope))
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    return row


def _bank_question_out(row: BankQuestion) -> BankQuestionOut:
    subj = None
    if row.subject_ref:
        subj = BankSubjectBrief(
            id=row.subject_ref.id,
            name=row.subject_ref.name,
            short_code=row.subject_ref.short_code,
        )
    return BankQuestionOut(
        id=row.id,
        subject_id=row.subject_id,
        subject=subj,
        difficulty=row.difficulty,
        qtype=row.qtype,
        stem=row.stem,
        options=row.options,
        points=row.points,
        explanation_text=row.explanation_text,
        explanation_audio_url=row.explanation_audio_url,
        explanation_video_url=row.explanation_video_url,
        metadata_json=dict(row.metadata_json or {}),
        created_at=row.created_at,
    )


def _stmt_bank_list_base():
    return select(BankQuestion).options(selectinload(BankQuestion.subject_ref))


# ----- Fənlər -----


@router.get("/subjects", response_model=list[BankSubjectOut])
async def list_bank_subjects(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    active_only: bool = False,
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    stmt = (
        select(BankSubject)
        .where(owner_clause(BankSubject.course_id, scope))
        .order_by(BankSubject.sort_order.asc(), BankSubject.name.asc())
    )
    if active_only:
        stmt = stmt.where(BankSubject.is_active.is_(True))
    rows = (await db.scalars(stmt)).all()
    return [BankSubjectOut.model_validate(r) for r in rows]


@router.post("/subjects", response_model=BankSubjectOut)
async def create_bank_subject(
    payload: BankSubjectCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    sc = (payload.short_code.strip()[:32] if payload.short_code else None) or None
    if sc:
        taken = await db.scalar(
            select(BankSubject.id).where(
                BankSubject.short_code == sc, owner_clause(BankSubject.course_id, scope)
            )
        )
        if taken is not None:
            raise HTTPException(status_code=400, detail="Bu qısa kod artıq mövcuddur")
    row = BankSubject(
        course_id=scope,
        name=payload.name.strip(),
        short_code=sc,
        description=(payload.description or "").strip() or None,
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return BankSubjectOut.model_validate(row)


@router.put("/subjects/{subject_id}", response_model=BankSubjectOut)
async def update_bank_subject(
    subject_id: int,
    payload: BankSubjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    row = await db.get(BankSubject, subject_id)
    if row is None or row.course_id != scope:
        raise HTTPException(status_code=404, detail="Fənn tapılmadı")
    data = payload.model_dump(exclude_unset=True)
    if "short_code" in data:
        data["short_code"] = (data["short_code"] or "").strip()[:32] or None
        if data["short_code"]:
            clash = await db.scalar(
                select(BankSubject.id).where(
                    BankSubject.short_code == data["short_code"],
                    BankSubject.id != subject_id,
                    owner_clause(BankSubject.course_id, scope),
                )
            )
            if clash is not None:
                raise HTTPException(status_code=400, detail="Bu qısa kod artıq mövcuddur")
    if "name" in data and data["name"] is not None:
        data["name"] = data["name"].strip()
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    await db.refresh(row)
    return BankSubjectOut.model_validate(row)


@router.delete("/subjects/{subject_id}")
async def delete_bank_subject(
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    row = await db.get(BankSubject, subject_id)
    if row is None or row.course_id != scope:
        raise HTTPException(status_code=404, detail="Fənn tapılmadı")
    n = await db.scalar(select(func.count()).select_from(BankQuestion).where(BankQuestion.subject_id == subject_id))
    if int(n or 0) > 0:
        raise HTTPException(
            status_code=400,
            detail="Bu fənə bağlı suallar var — əvvəl sualları başqa fənə köçürün və ya silin",
        )
    await db.delete(row)
    await db.commit()
    return {"message": "Deleted"}


# ----- AI sual hazırlama (/{bank_id}-dan əvvəl) -----


@router.get("/ai/dim-models")
async def ai_dim_models(user: User = Depends(get_current_user)):
    """DİM buraxılış/qəbul modelləri — AI sual generasiyası üçün kataloq."""
    _require_admin(user)
    return {"models": list_dim_models()}


@router.post("/ai/generate", response_model=AiGenerateResult)
async def ai_generate_questions(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    source_type: str = Form("prompt"),
    prompt: str | None = Form(None),
    text: str | None = Form(None),
    count: int = Form(5),
    qtype: str = Form("mcq"),
    difficulty: str = Form("medium"),
    subject_id: int | None = Form(None),
    dim_model: str | None = Form(None),
    dim_subject: str | None = Form(None),
    dim_block: str | None = Form(None),
    file: UploadFile | None = File(None),
):
    """Prompt / mətn / PDF / şəkil → draft suallar (DB-yə yazmır)."""
    _require_admin(user)
    try:
        qt = QuestionType(str(qtype or "mcq").strip().lower())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Naməlum sual tipi") from exc

    subject_name: str | None = None
    if subject_id is not None:
        sub = await _scoped_subject(db, subject_id, None, require_active=False)
        subject_name = sub.name

    dim_ctx = None
    if dim_model and str(dim_model).strip():
        dim_ctx = resolve_dim_context(
            str(dim_model).strip(),
            subject_id=str(dim_subject).strip() if dim_subject else None,
            block_id=str(dim_block).strip() if dim_block else None,
        )

    file_bytes: bytes | None = None
    content_type: str | None = None
    if file is not None and file.filename:
        file_bytes = await file.read()
        content_type = file.content_type

    return await generate_questions(
        db,
        source_type=source_type,
        prompt=prompt,
        text=text,
        file_bytes=file_bytes,
        file_content_type=content_type,
        count=count,
        qtype=qt,
        difficulty=difficulty,
        subject_name=subject_name,
        dim_ctx=dim_ctx,
    )


@router.post("/ai/commit", response_model=AiCommitResult)
async def ai_commit_questions(
    payload: AiCommitRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Seçilmiş draft-ları banka yazır; opsional exam_id ilə imtahana da əlavə edir."""
    _require_admin(user)
    scope = None

    if payload.subject_id is not None:
        await _scoped_subject(db, payload.subject_id, scope)

    if payload.exam_id is not None:
        await ensure_exam_content_write(payload.exam_id, user, db)

    created_rows: list[BankQuestion] = []
    errors: list[str] = []
    skipped = 0

    for i, item in enumerate(payload.questions):
        try:
            opts = normalize_bank_options(item.qtype, item.options)
            stem = sanitize_question_html(item.stem or "")
            if not stem.replace("<p></p>", "").strip():
                skipped += 1
                errors.append(f"#{i + 1}: boş sual atıldı")
                continue
            meta = dict(item.metadata or {})
            meta["source"] = "ai"
            row = BankQuestion(
                course_id=scope,
                subject_id=payload.subject_id,
                difficulty=normalize_difficulty(item.difficulty),
                qtype=item.qtype,
                stem=stem,
                options=opts,
                points=item.points,
                explanation_text=item.explanation_text,
                metadata_json=meta,
            )
            db.add(row)
            await db.flush()
            created_rows.append(row)
        except HTTPException as exc:
            skipped += 1
            detail = exc.detail if isinstance(exc.detail, str) else "xəta"
            errors.append(f"#{i + 1}: {detail}")
        except Exception as exc:  # noqa: BLE001
            skipped += 1
            errors.append(f"#{i + 1}: {exc}")

    exam = await db.get(Exam, payload.exam_id) if payload.exam_id is not None else None
    for bank in created_rows:
        meta = dict(bank.metadata_json or {})
        sec, grd, kind = ai_scope(meta, exam)
        if sec:
            meta["sector"] = sec
        if grd:
            meta["grade_level"] = grd
        if kind:
            meta["format"] = kind
        bank.metadata_json = meta

    exam_imported = 0
    if payload.exam_id is not None and created_rows:
        if payload.start_order_index is not None:
            next_order = int(payload.start_order_index)
        else:
            max_order = await db.scalar(
                select(func.max(Question.order_index)).where(Question.exam_id == payload.exam_id)
            )
            next_order = int(max_order or 0) + 1

        for bank in created_rows:
            clash = await db.scalar(
                select(Question.id).where(
                    Question.exam_id == payload.exam_id,
                    Question.order_index == next_order,
                )
            )
            if clash is not None:
                errors.append(f"Bank #{bank.id}: sıra {next_order} doludur — imtahana əlavə olunmadı")
                next_order += 1
                continue
            qrow = Question(
                exam_id=payload.exam_id,
                bank_question_id=bank.id,
                order_index=next_order,
                qtype=bank.qtype,
                stem=bank.stem,
                options=bank.options,
                points=bank.points,
                explanation_text=bank.explanation_text,
                explanation_audio_url=bank.explanation_audio_url,
                explanation_video_url=bank.explanation_video_url,
                metadata_json=dict(bank.metadata_json or {}),
            )
            db.add(qrow)
            await db.flush()
            await ensure_answer_key_from_question(db, qrow, overwrite=True)
            exam_imported += 1
            next_order += 1

    await db.commit()

    out_banks: list[BankQuestionOut] = []
    for row in created_rows:
        loaded = await db.scalar(
            select(BankQuestion)
            .options(selectinload(BankQuestion.subject_ref))
            .where(BankQuestion.id == row.id)
        )
        if loaded is not None:
            out_banks.append(_bank_question_out(loaded))

    return AiCommitResult(
        bank_created=len(out_banks),
        exam_imported=exam_imported,
        skipped=skipped,
        errors=errors,
        bank_questions=out_banks,
    )


# ----- Suallar -----


def _bank_list_filters(
    subject_id: int | None,
    difficulty: str | None,
    qtype: QuestionType | None,
    search: str | None,
):
    clauses = []
    if subject_id is not None:
        clauses.append(BankQuestion.subject_id == subject_id)
    if difficulty is not None and difficulty.strip():
        clauses.append(BankQuestion.difficulty == normalize_difficulty(difficulty))
    if qtype is not None:
        clauses.append(BankQuestion.qtype == qtype)
    if search is not None and search.strip():
        clauses.append(BankQuestion.stem.ilike(f"%{search.strip()}%"))
    return clauses


@router.get("/", response_model=BankQuestionPageOut)
async def list_bank_questions(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    subject_id: int | None = None,
    difficulty: str | None = None,
    qtype: QuestionType | None = None,
    search: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    filters = _bank_list_filters(subject_id, difficulty, qtype, search)
    filters.append(owner_clause(BankQuestion.course_id, scope))
    count_stmt = select(func.count()).select_from(BankQuestion)
    for f in filters:
        count_stmt = count_stmt.where(f)
    total = int(await db.scalar(count_stmt) or 0)

    stmt = _stmt_bank_list_base()
    for f in filters:
        stmt = stmt.where(f)
    stmt = stmt.order_by(BankQuestion.id.desc()).limit(limit).offset(offset)
    rows = (await db.scalars(stmt)).all()
    return BankQuestionPageOut(
        items=[_bank_question_out(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/", response_model=BankQuestionOut)
async def create_bank_question(
    payload: BankQuestionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    if payload.subject_id is not None:
        await _scoped_subject(db, payload.subject_id, scope)
    opts = normalize_bank_options(payload.qtype, payload.options)
    meta = payload.metadata if payload.metadata is not None else {}
    row = BankQuestion(
        course_id=scope,
        subject_id=payload.subject_id,
        difficulty=normalize_difficulty(payload.difficulty),
        qtype=payload.qtype,
        stem=sanitize_question_html(payload.stem or ""),
        options=opts,
        points=payload.points,
        explanation_text=payload.explanation_text,
        explanation_audio_url=payload.explanation_audio_url,
        explanation_video_url=payload.explanation_video_url,
        metadata_json=meta,
    )
    db.add(row)
    await db.commit()
    loaded = await db.scalar(
        select(BankQuestion).options(selectinload(BankQuestion.subject_ref)).where(BankQuestion.id == row.id)
    )
    if loaded is None:
        raise HTTPException(status_code=500, detail="Sual yaradılmadı")
    return _bank_question_out(loaded)


@router.get("/{bank_id}", response_model=BankQuestionOut)
async def get_bank_question(
    bank_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    return _bank_question_out(await _scoped_question(db, bank_id, scope))


@router.put("/{bank_id}", response_model=BankQuestionOut)
async def update_bank_question(
    bank_id: int,
    payload: BankQuestionUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    row = await _scoped_question(db, bank_id, scope)
    data = payload.model_dump(exclude_unset=True)
    if "metadata" in data:
        data["metadata_json"] = data.pop("metadata")
    if "difficulty" in data and data["difficulty"] is not None:
        data["difficulty"] = normalize_difficulty(data["difficulty"])
    new_qtype = data.get("qtype", row.qtype)
    if "options" in data:
        data["options"] = normalize_bank_options(new_qtype, data["options"])
    elif "qtype" in data and data["qtype"] != row.qtype:
        data["options"] = normalize_bank_options(data["qtype"], row.options)

    if "subject_id" in data:
        sid = data["subject_id"]
        if sid is not None:
            await _scoped_subject(db, sid, scope)

    if "stem" in data and data["stem"] is not None:
        data["stem"] = sanitize_question_html(str(data["stem"]))
    for key, value in data.items():
        setattr(row, key, value)
    await db.commit()
    loaded = await db.scalar(
        select(BankQuestion).options(selectinload(BankQuestion.subject_ref)).where(BankQuestion.id == bank_id)
    )
    if loaded is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    return _bank_question_out(loaded)


class BankBulkDeleteIn(BaseModel):
    ids: list[int] = Field(default_factory=list)
    delete_all_matching: bool = False
    subject_id: int | None = None
    difficulty: str | None = None
    qtype: QuestionType | None = None
    search: str | None = None


class BankBulkDeleteOut(BaseModel):
    deleted: int
    skipped_in_use: list[int] = Field(default_factory=list)


@router.post("/bulk-delete", response_model=BankBulkDeleteOut)
async def bulk_delete_bank_questions(
    payload: BankBulkDeleteIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    """Seçilmiş (və ya filtrə uyğun bütün) bank suallarını toplu silir."""
    scope = await _bank_scope(db, user, course_id)
    if payload.delete_all_matching:
        filters = _bank_list_filters(
            payload.subject_id, payload.difficulty, payload.qtype, payload.search
        )
        filters.append(owner_clause(BankQuestion.course_id, scope))
        stmt = select(BankQuestion.id)
        for f in filters:
            stmt = stmt.where(f)
        target_ids = [int(i) for i in (await db.scalars(stmt)).all()]
    else:
        req_ids = list({int(i) for i in payload.ids if int(i) > 0})
        if not req_ids:
            return BankBulkDeleteOut(deleted=0, skipped_in_use=[])
        target_ids = [
            int(i)
            for i in (
                await db.scalars(
                    select(BankQuestion.id).where(
                        BankQuestion.id.in_(req_ids),
                        owner_clause(BankQuestion.course_id, scope),
                    )
                )
            ).all()
        ]

    if not target_ids:
        return BankBulkDeleteOut(deleted=0, skipped_in_use=[])

    in_use = {
        int(i)
        for i in (
            await db.scalars(
                select(Question.bank_question_id)
                .where(Question.bank_question_id.in_(target_ids))
                .distinct()
            )
        ).all()
        if i is not None
    }
    deletable = [i for i in target_ids if i not in in_use]
    if deletable:
        await db.execute(delete(BankQuestion).where(BankQuestion.id.in_(deletable)))
        await db.commit()
    return BankBulkDeleteOut(
        deleted=len(deletable),
        skipped_in_use=sorted(in_use),
    )


@router.delete("/{bank_id}")
async def delete_bank_question(
    bank_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    course_id: int | None = None,
):
    scope = await _bank_scope(db, user, course_id)
    row = await _scoped_question(db, bank_id, scope)
    n = await db.scalar(select(func.count()).select_from(Question).where(Question.bank_question_id == bank_id))
    if int(n or 0) > 0:
        raise HTTPException(
            status_code=400,
            detail="Bu sual ən azı bir imtahanda istifadə olunur — əvvəl imtahan suallarından ayırın və ya silin",
        )
    await db.delete(row)
    await db.commit()
    return {"message": "Deleted"}


