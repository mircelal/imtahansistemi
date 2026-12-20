"""Tətbiqdəki «Yoxlama» — şagird kitabçasının şəklindən ilkin nəticə."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models.entities import Exam, Student, User
from app.routers.student_portal import _require_linked_student
from app.services import student_self_check as svc

router = APIRouter(prefix="/api/student/self-check", tags=["student-self-check"])

MAX_IMAGE_BYTES = 8 * 1024 * 1024


class SelfCheckIn(BaseModel):
    variant: str | None = None
    answers: dict[str, str] = Field(default_factory=dict)


async def _available_exam(db: AsyncSession, student: Student, exam_id: int) -> Exam:
    rows = await svc.eligible_exams(db, student, now=datetime.utcnow())
    row = next((r for r in rows if r["exam_id"] == int(exam_id)), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Bu imtahan sizin imtahanlarınız arasında yoxdur")
    if not row["has_answer_key"]:
        raise HTTPException(status_code=400, detail="Bu imtahanın cavabları hələ yüklənməyib")
    if not row["available"]:
        raise HTTPException(status_code=400, detail="Yoxlama imtahan bitdikdən sonra açılır")
    exam = await db.get(Exam, int(exam_id))
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    return exam


@router.get("/exams")
async def list_self_check_exams(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    student = await _require_linked_student(user, db)
    return {"exams": await svc.eligible_exams(db, student, now=datetime.utcnow()), "note": svc.NOTE_AZ}


@router.get("/exams/{exam_id}")
async def self_check_form(
    exam_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    student = await _require_linked_student(user, db)
    exam = await _available_exam(db, student, exam_id)
    return await svc.exam_form(db, student, exam)


@router.post("/exams/{exam_id}/read")
async def read_self_check_photos(
    exam_id: int,
    files: list[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    exam = await _available_exam(db, student, exam_id)
    if not files:
        raise HTTPException(status_code=400, detail="Şəkil seçin")
    if len(files) > svc.MAX_IMAGES:
        raise HTTPException(status_code=400, detail=f"Ən çox {svc.MAX_IMAGES} şəkil")
    images: list[tuple[bytes, str]] = []
    for f in files:
        raw = await f.read()
        if not raw:
            continue
        if len(raw) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=400, detail="Şəkil çox böyükdür (8 MB-dan az olmalıdır)")
        images.append((raw, f.content_type or "image/jpeg"))
    if not images:
        raise HTTPException(status_code=400, detail="Şəkil boşdur")
    try:
        return await svc.read_answers_from_images(db, exam, images)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Şəkil oxunmadı. Cavabları əllə daxil edin və ya bir az sonra yenidən cəhd edin.",
        ) from exc


@router.post("/exams/{exam_id}/check")
async def run_self_check(
    exam_id: int,
    body: SelfCheckIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    exam = await _available_exam(db, student, exam_id)
    result = await svc.run_check(db, student, exam, variant=body.variant, answers=body.answers)
    await db.commit()
    return result
