"""Kursa «İmtahan satışı» ilə açılmış imtahanların PDF kitabçaları — yalnız qorunan baxış."""

from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_course_access, get_current_user
from app.models.entities import Exam, ExamB2cSaleCourse, ExamSession, User
from app.services import booklet_view as view_svc
from app.services.audit import write_audit
from app.services.booklet_catalog import catalog_title_for, exam_type_slug_for
from app.services.course_exam_listings import exam_offered_to_course
from app.services.storage import StorageService

router = APIRouter(prefix="/api/course-booklets", tags=["course-booklets"])


class CourseBookletOut(BaseModel):
    exam_id: int
    title: str
    session_id: int | None = None
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int | None = None
    language_section: str | None = None


def _has_pdf(exam: Exam) -> bool:
    return bool((exam.external_booklet_object_key or "").strip())


async def list_course_booklet_exams(db: AsyncSession, course_id: int) -> list[tuple[Exam, ExamSession | None]]:
    q = (
        select(Exam, ExamSession)
        .outerjoin(ExamSession, ExamSession.id == Exam.session_id)
        .where(
            Exam.is_active.is_(True),
            Exam.b2c_sale_published.is_(True),
            Exam.external_booklet_object_key.isnot(None),
            Exam.external_booklet_object_key != "",
            or_(
                Exam.b2c_sale_all_courses.is_(True),
                Exam.id.in_(
                    select(ExamB2cSaleCourse.exam_id).where(
                        ExamB2cSaleCourse.course_id == int(course_id)
                    )
                ),
            ),
        )
        .order_by(Exam.session_id.desc(), Exam.grade_level, Exam.id)
    )
    out: list[tuple[Exam, ExamSession | None]] = []
    for exam, sess in (await db.execute(q)).all():
        if await exam_offered_to_course(db, exam, int(course_id)):
            out.append((exam, sess))
    return out


@router.get("", response_model=list[CourseBookletOut])
async def list_course_booklets(
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    return [
        CourseBookletOut(
            exam_id=int(exam.id),
            title=catalog_title_for(exam),
            session_id=exam.session_id,
            session_title=sess.title if sess is not None else None,
            exam_type_slug=exam_type_slug_for(exam),
            grade_level=exam.grade_level,
            language_section=exam.language_section,
        )
        for exam, sess in await list_course_booklet_exams(db, course_id)
    ]


@router.get("/{exam_id}/view")
async def view_course_booklet(
    exam_id: int,
    request: Request,
    course_id: int = Query(...),
    disposition: str | None = Query(None),
    download: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Yalnız inline baxış/çap; attachment/download → 403."""
    view_svc.reject_download_attempt(disposition=disposition, download=download)
    course = await ensure_course_access(course_id, user, db)
    exam = await db.get(Exam, int(exam_id))
    if exam is None or not _has_pdf(exam) or not await exam_offered_to_course(db, exam, int(course_id)):
        raise HTTPException(status_code=404, detail="PDF tapılmadı")
    try:
        raw = StorageService().get_bytes(
            get_settings().minio_bucket_uploads, exam.external_booklet_object_key
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="PDF tapılmadı") from exc
    user_label = getattr(user, "full_name", None) or getattr(user, "email", None) or f"user-{user.id}"
    data = view_svc.apply_watermark(raw, course_name=course.name, user_label=str(user_label))
    await write_audit(
        db,
        action="course_booklet.view",
        actor_user_id=user.id,
        resource_type="exam",
        resource_id=int(exam.id),
        ip_address=request.client.host if request.client else None,
        meta={"course_id": int(course_id), "bytes": len(data)},
    )
    await db.commit()
    return StreamingResponse(
        BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="kitabca-{exam.id}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
