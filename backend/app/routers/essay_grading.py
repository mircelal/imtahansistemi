"""Müəllim açıq sual yoxlaması və admin təyini."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_exam_write, ensure_grading_access, get_current_user, require_roles
from app.models.entities import ExamGradingAssignment, ScanResult, ScanSession, User, UserRole
from app.schemas.essay_grading import (
    EssaySubmitOut,
    ExamGradersPutIn,
    ExamGradingSummaryOut,
    GradeItemSaveIn,
    GradingCountsOut,
    GradingItemOut,
    GradingItemsListOut,
    GradingQueueExamOut,
)
from app.services.essay_grading import (
    grading_progress,
    list_active_graders,
    list_grading_items,
    parse_item_id,
    queue_exams_for_user,
    reopen_essay_results,
    replace_graders,
    save_item_grade,
    submit_essay_results,
    sync_exam_essay_grading_status,
)
from app.services.storage import StorageService

settings = get_settings()

admin_router = APIRouter(prefix="/api/exams", tags=["essay-grading"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["essay-grading"])


def _item_out(raw: dict, *, prev_id: str | None = None, next_id: str | None = None) -> GradingItemOut:
    return GradingItemOut(
        item_id=raw["item_id"],
        source=raw["source"],
        exam_id=raw["exam_id"],
        question_id=raw["question_id"],
        question_number=raw["question_number"],
        stem=raw["stem"],
        rubric=raw.get("rubric"),
        model_answer=raw.get("model_answer"),
        max_points=raw["max_points"],
        scale=raw.get("scale"),
        student_id=raw.get("student_id"),
        student_name=raw["student_name"],
        student_number=raw.get("student_number"),
        student_answer=raw.get("student_answer"),
        has_crop=bool(raw.get("has_crop")),
        crop_url=raw.get("crop_url"),
        awarded_points=raw.get("awarded_points"),
        notes=raw.get("notes"),
        graded_at=raw.get("graded_at"),
        graded_by=raw.get("graded_by"),
        is_graded=bool(raw.get("is_graded")),
        ai_status=raw.get("ai_status"),
        ai_confidence=raw.get("ai_confidence"),
        ai_reason=raw.get("ai_reason"),
        ai_suggested_points=raw.get("ai_suggested_points"),
        ai_ocr_text=raw.get("ai_ocr_text"),
        prev_item_id=prev_id,
        next_item_id=next_id,
    )


def _counts_out(raw: dict) -> GradingCountsOut:
    return GradingCountsOut(
        total=int(raw.get("total") or 0),
        graded=int(raw.get("graded") or 0),
        pending=int(raw.get("pending") or 0),
        doubtful=int(raw.get("doubtful") or 0),
    )


async def _summary_payload(db: AsyncSession, exam: Exam, user: User) -> ExamGradingSummaryOut:
    await sync_exam_essay_grading_status(db, exam)
    counts = await grading_progress(db, exam)
    graders = await list_active_graders(db, exam.id)
    st = exam.essay_grading_status or "not_required"
    can_submit = st == "in_review" and counts["pending"] == 0 and counts["total"] > 0
    can_reopen = st == "submitted" and user.role in (UserRole.ADMIN, UserRole.MANAGER)
    return ExamGradingSummaryOut(
        exam_id=exam.id,
        exam_title=exam.title,
        essay_grading_status=st,
        essay_results_submitted_at=exam.essay_results_submitted_at,
        essay_results_submitted_by=exam.essay_results_submitted_by,
        graders=graders,
        counts=_counts_out(counts),
        can_submit=can_submit,
        can_reopen=can_reopen,
    )


@admin_router.get("/{exam_id}/grading-summary", response_model=ExamGradingSummaryOut)
async def get_grading_summary(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    exam = await ensure_exam_write(exam_id, user, db)
    return await _summary_payload(db, exam, user)


@admin_router.put("/{exam_id}/graders", response_model=ExamGradingSummaryOut)
async def put_exam_graders(
    exam_id: int,
    payload: ExamGradersPutIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    exam = await ensure_exam_write(exam_id, user, db)
    await replace_graders(db, exam, payload.teacher_ids, user.id)
    await db.commit()
    await db.refresh(exam)
    return await _summary_payload(db, exam, user)


@admin_router.post("/{exam_id}/grading/reopen", response_model=ExamGradingSummaryOut)
async def reopen_grading(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER)),
):
    exam = await ensure_exam_write(exam_id, user, db)
    await reopen_essay_results(db, exam)
    await db.commit()
    await db.refresh(exam)
    return await _summary_payload(db, exam, user)


@teacher_router.get("/grading-queue", response_model=list[GradingQueueExamOut])
async def grading_queue(
    status: str = Query("active", pattern="^(active|done)$"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exams = await queue_exams_for_user(db, user, status_filter=status)
    out: list[GradingQueueExamOut] = []
    for exam in exams:
        counts = await grading_progress(db, exam)
        assigned_at = None
        if user.role == UserRole.TEACHER:
            assigned_at = await db.scalar(
                select(ExamGradingAssignment.assigned_at).where(
                    ExamGradingAssignment.exam_id == exam.id,
                    ExamGradingAssignment.teacher_id == user.id,
                    ExamGradingAssignment.unassigned_at.is_(None),
                )
            )
        out.append(
            GradingQueueExamOut(
                exam_id=exam.id,
                title=exam.title,
                course_id=exam.course_id,
                delivery_mode=exam.delivery_mode,
                essay_grading_status=exam.essay_grading_status or "not_required",
                essay_results_submitted_at=exam.essay_results_submitted_at,
                assigned_at=assigned_at,
                counts=_counts_out(counts),
            )
        )
    await db.commit()
    return out


@teacher_router.get("/exams/{exam_id}/items", response_model=GradingItemsListOut)
async def list_items(
    exam_id: int,
    question_number: int | None = None,
    pending_only: bool = False,
    doubtful_only: bool = False,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exam = await ensure_grading_access(exam_id, user, db)
    await sync_exam_essay_grading_status(db, exam)
    items = await list_grading_items(db, exam)
    if question_number is not None:
        items = [it for it in items if int(it["question_number"]) == int(question_number)]
    if pending_only:
        items = [it for it in items if not it.get("is_graded")]
    if doubtful_only:
        items = [
            it
            for it in items
            if not it.get("is_graded")
            and str(it.get("ai_status") or "").lower() in ("doubtful", "mismatch", "error")
        ]
    counts = await grading_progress(db, exam)
    st = exam.essay_grading_status or "not_required"
    can_submit = st == "in_review" and counts["pending"] == 0 and counts["total"] > 0
    ids = [it["item_id"] for it in items]
    out_items = []
    for i, raw in enumerate(items):
        prev_id = ids[i - 1] if i > 0 else None
        next_id = ids[i + 1] if i + 1 < len(ids) else None
        out_items.append(_item_out(raw, prev_id=prev_id, next_id=next_id))
    return GradingItemsListOut(
        exam_id=exam.id,
        exam_title=exam.title,
        essay_grading_status=st,
        counts=_counts_out(counts),
        items=out_items,
        can_submit=can_submit,
    )


@teacher_router.get("/exams/{exam_id}/items/{item_id}", response_model=GradingItemOut)
async def get_item(
    exam_id: int,
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exam = await ensure_grading_access(exam_id, user, db)
    items = await list_grading_items(db, exam)
    ids = [it["item_id"] for it in items]
    try:
        idx = ids.index(item_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Cavab tapılmadı")
    prev_id = ids[idx - 1] if idx > 0 else None
    next_id = ids[idx + 1] if idx + 1 < len(ids) else None
    return _item_out(items[idx], prev_id=prev_id, next_id=next_id)


@teacher_router.put("/exams/{exam_id}/items/{item_id}", response_model=GradingItemOut)
async def put_item_grade(
    exam_id: int,
    item_id: str,
    payload: GradeItemSaveIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exam = await ensure_grading_access(exam_id, user, db)
    saved = await save_item_grade(
        db,
        exam,
        item_id,
        awarded_points=payload.awarded_points,
        notes=payload.notes,
        graded_by=user.id,
    )
    await db.commit()
    items = await list_grading_items(db, exam)
    ids = [it["item_id"] for it in items]
    try:
        idx = ids.index(item_id)
    except ValueError:
        return _item_out(saved)
    prev_id = ids[idx - 1] if idx > 0 else None
    next_id = ids[idx + 1] if idx + 1 < len(ids) else None
    return _item_out(items[idx], prev_id=prev_id, next_id=next_id)


@teacher_router.get("/exams/{exam_id}/items/{item_id}/crop")
async def get_item_crop(
    exam_id: int,
    item_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exam = await ensure_grading_access(exam_id, user, db)
    source, source_pk, question_ref = parse_item_id(item_id)
    if source != "paper":
        raise HTTPException(status_code=404, detail="Bu cavab üçün şəkil yoxdur")
    row = await db.get(ScanResult, source_pk)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    session = await db.get(ScanSession, row.session_id)
    if session is None or session.exam_id != exam.id:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    crops = row.essay_crops if isinstance(row.essay_crops, dict) else {}
    path = crops.get(str(question_ref))
    if not path:
        raise HTTPException(status_code=404, detail="Essay crop tapılmadı")
    storage = StorageService()
    data = storage.get_bytes(settings.minio_bucket_uploads, path)
    if not data:
        raise HTTPException(status_code=404, detail="Essay crop faylı tapılmadı")
    return Response(content=data, media_type="image/jpeg")


@teacher_router.post("/exams/{exam_id}/submit", response_model=EssaySubmitOut)
async def submit_results(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER)),
):
    exam = await ensure_grading_access(exam_id, user, db)
    result = await submit_essay_results(db, exam, user.id)
    await db.commit()
    return EssaySubmitOut(
        exam_id=result["exam_id"],
        essay_grading_status=result["essay_grading_status"],
        essay_results_submitted_at=result["essay_results_submitted_at"],
        counts=_counts_out(result["counts"]),
    )
