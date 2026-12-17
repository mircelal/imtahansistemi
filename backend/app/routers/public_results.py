"""İctimai nəticə yoxlama — yalnız FIN kodu, ən son imtahan."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.limiter import limiter
from app.models.entities import (
    Course,
    Exam,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    User,
    UserRole,
)
from app.schemas.public_results import PublicResultItemOut, PublicResultLookupIn, PublicResultLookupOut
from app.services.student_helpers import percent_for_result, scope_label

try:
    from app.services.essay_grading import essay_results_released_db
except ImportError:  # köhnə image-də modul olmaya bilər

    async def essay_results_released_db(_db: AsyncSession, _exam: Exam) -> bool:
        return True

router = APIRouter(prefix="/api/public/results", tags=["public-results"])


@router.post("/lookup", response_model=PublicResultLookupOut)
@limiter.limit("10/minute")
async def lookup_results(request: Request, payload: PublicResultLookupIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(
        select(User).where(
            func.upper(User.fin_code) == payload.fin_code,
            User.deleted_at.is_(None),
        )
    )
    if user is None or user.role != UserRole.STUDENT or user.linked_student_id is None:
        raise HTTPException(status_code=404, detail="FIN koduna uyğun nəticə tapılmadı")

    student = await db.get(Student, user.linked_student_id)
    if student is None:
        raise HTTPException(status_code=404, detail="FIN koduna uyğun nəticə tapılmadı")
    if payload.student_number and student.student_number != payload.student_number:
        raise HTTPException(status_code=404, detail="FIN koduna uyğun nəticə tapılmadı")

    student_ids = {int(student.id)}
    # Eyni kod başqa kursda başqa şagird ola bilər — yalnız bu kurs (və ya kurssuz) daxilində genişlət.
    if student.student_number:
        scope = (
            Student.course_id == student.course_id
            if student.course_id is not None
            else Student.course_id.is_(None)
        )
        extra = (
            await db.scalars(
                select(Student.id).where(Student.student_number == student.student_number, scope)
            )
        ).all()
        student_ids.update(int(i) for i in extra)

    row = (
        await db.execute(
            select(ScanResult, ScanSession, Exam)
            .join(ScanSession, ScanResult.session_id == ScanSession.id)
            .join(Exam, ScanSession.exam_id == Exam.id)
            .where(
                ScanResult.student_id.in_(student_ids),
                ScanResult.status != ResultStatus.ERROR,
            )
            .order_by(ScanResult.processed_at.desc(), ScanResult.id.desc())
            .limit(1)
        )
    ).first()

    results: list[PublicResultItemOut] = []
    if row is not None:
        r, _sess, ex = row
        scope_names: dict[int, str] = {}
        if ex.course_id is not None:
            course = await db.get(Course, ex.course_id)
            if course is not None:
                scope_names[course.id] = course.name
        released = await essay_results_released_db(db, ex)
        results.append(
            PublicResultItemOut(
                exam_id=ex.id,
                exam_title=ex.title,
                exam_scope_label=scope_label(ex, scope_names),
                score=r.score if released else None,
                max_score=r.max_score if released else None,
                percent=percent_for_result(r) if released else None,
                status=(r.status.value if hasattr(r.status, "value") else str(r.status))
                if released
                else "pending_grading",
                processed_at=r.processed_at,
            )
        )

    return PublicResultLookupOut(
        student_name=student.full_name or user.full_name,
        student_number=student.student_number,
        results=results,
    )
