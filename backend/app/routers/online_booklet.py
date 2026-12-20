"""Onlayn imtahan: kitabça PDF → növün formatında suallar."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import ensure_exam_content_write, get_current_user
from app.models.entities import AnswerKey, ExamAttempt, Question, User, UserRole
from app.routers.questions import _prepare_question_payload
from app.schemas.questions import OnlineBookletImportResult
from app.services.online_booklet_questions import build_online_questions, extract_booklet_questions
from app.services.scan_scoring import question_types_from_grading_config

router = APIRouter(prefix="/api/exams", tags=["questions"])


def choice_meta_from_grading_config(gc: dict | None) -> dict[int, tuple[int, int]]:
    out: dict[int, tuple[int, int]] = {}
    for run in (gc or {}).get("kind_runs") or []:
        if not isinstance(run, dict) or str(run.get("qtype") or "") != "choice_group":
            continue
        try:
            lo, hi = int(run["from_q"]), int(run["to_q"])
            meta = (int(run.get("parts") or 4), int(run.get("choices") or 2))
        except (KeyError, TypeError, ValueError):
            continue
        for n in range(lo, hi + 1):
            out[n] = meta
    return out


@router.post("/{exam_id}/questions/online-booklet", response_model=OnlineBookletImportResult)
async def import_online_booklet(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    file: UploadFile = File(...),
):
    """Mətn kitabçadan, tip növün formatından, doğru cavab cavab açarından."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Yalnız administrator")
    exam = await ensure_exam_content_write(exam_id, user, db)
    mode = str(getattr(exam.delivery_mode, "value", exam.delivery_mode) or "").lower()
    if mode not in ("online", "hybrid"):
        raise HTTPException(status_code=400, detail="Bu yalnız onlayn imtahan üçündür")
    started = await db.scalar(
        select(func.count()).select_from(ExamAttempt).where(ExamAttempt.exam_id == exam_id)
    )
    if started:
        raise HTTPException(status_code=400, detail="Şagirdlər artıq başlayıb — suallar dəyişdirilə bilməz")
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Yalnız .pdf faylı qəbul edilir")
    question_count = int(exam.question_count or 0)
    if question_count < 1:
        raise HTTPException(status_code=400, detail="İmtahanın sual sayı yoxdur")

    extracted, warnings = await extract_booklet_questions(db, await file.read())
    keys = {
        int(k.question_number): str(k.correct_answer or "")
        for k in (
            await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam_id, AnswerKey.variant == "A"))
        ).all()
    }
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    rows, build_warnings = build_online_questions(
        extracted=extracted,
        question_count=question_count,
        kinds=question_types_from_grading_config(gc),
        choice_meta=choice_meta_from_grading_config(gc),
        options_per_question=int(exam.options_per_question or 4),
        keys=keys,
    )

    existing = {
        int(q.order_index): q
        for q in (await db.scalars(select(Question).where(Question.exam_id == exam_id))).all()
    }
    created = updated = 0
    for row in rows:
        stem, opts, _meta = _prepare_question_payload(
            qtype=row["qtype"], stem=row["stem"], options=row["options"], metadata=None
        )
        q = existing.get(row["n"])
        if q is None:
            db.add(
                Question(
                    exam_id=exam_id,
                    order_index=row["n"],
                    qtype=row["qtype"],
                    stem=stem,
                    options=opts,
                    points=1.0,
                    metadata_json={"imported_from": "online_booklet"},
                )
            )
            created += 1
        else:
            q.qtype = row["qtype"]
            q.stem = stem
            q.options = opts
            updated += 1

    await db.commit()
    return OnlineBookletImportResult(created=created, updated=updated, warnings=warnings + build_warnings)
