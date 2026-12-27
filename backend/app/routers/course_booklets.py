"""Kursa «İmtahan satışı» ilə açılmış imtahanların PDF kitabçaları — yalnız qorunan baxış."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from io import BytesIO
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import ensure_course_access, get_current_user
from app.models.entities import Exam, ExamB2cSaleCourse, ExamSession, User, UserRole
from app.services import booklet_view as view_svc
from app.services.audit import write_audit
from app.services.booklet_catalog import catalog_title_for, exam_type_slug_for
from app.services.course_exam_listings import exam_offered_to_course
from app.services.storage import StorageService

router = APIRouter(prefix="/api/course-booklets", tags=["course-booklets"])

_PDF_CACHE_TTL_SEC = 30.0
_PDF_CACHE_MAX_ITEMS = 4
_PDF_CACHE_LOCK = threading.Lock()
_PDF_CACHE: OrderedDict[str, tuple[float, bytes]] = OrderedDict()


def invalidate_course_booklet_cache(object_key: str | None) -> None:
    if not object_key:
        return
    with _PDF_CACHE_LOCK:
        _PDF_CACHE.pop(object_key, None)


def _load_booklet_bytes_sync(object_key: str) -> bytes:
    now = time.monotonic()
    with _PDF_CACHE_LOCK:
        entry = _PDF_CACHE.get(object_key)
        if entry is not None and (now - entry[0]) < _PDF_CACHE_TTL_SEC:
            _PDF_CACHE.move_to_end(object_key)
            return entry[1]
        _PDF_CACHE.pop(object_key, None)
    raw = StorageService().get_bytes(get_settings().minio_bucket_uploads, object_key)
    with _PDF_CACHE_LOCK:
        _PDF_CACHE[object_key] = (now, raw)
        _PDF_CACHE.move_to_end(object_key)
        while len(_PDF_CACHE) > _PDF_CACHE_MAX_ITEMS:
            _PDF_CACHE.popitem(last=False)
    return raw


class CourseBookletOut(BaseModel):
    exam_id: int
    title: str
    session_id: int | None = None
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int | None = None
    language_section: str | None = None


class CourseBookletMetaOut(BaseModel):
    exam_id: int
    title: str
    page_count: int
    course_name: str
    viewer_label: str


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


async def _resolve_booklet_access(
    db: AsyncSession,
    *,
    course_id: int,
    exam_id: int,
    user: User,
):
    course = await ensure_course_access(course_id, user, db)
    exam = await db.get(Exam, int(exam_id))
    if exam is None or not _has_pdf(exam) or not await exam_offered_to_course(db, exam, int(course_id)):
        raise HTTPException(status_code=404, detail="PDF tapılmadı")
    user_label = getattr(user, "full_name", None) or getattr(user, "email", None) or f"user-{user.id}"
    return course, exam, str(user_label)


@router.get("/{exam_id}/meta", response_model=CourseBookletMetaOut)
async def get_course_booklet_meta(
    exam_id: int,
    request: Request,
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Qorunan daxili görüntüləyici üçün səhifə sayı və başlıq; xam PDF göndərilmir."""
    course, exam, user_label = await _resolve_booklet_access(
        db, course_id=course_id, exam_id=exam_id, user=user
    )
    try:
        raw = await asyncio.to_thread(_load_booklet_bytes_sync, str(exam.external_booklet_object_key))
        page_count = await asyncio.to_thread(view_svc.get_pdf_page_count, raw)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="PDF tapılmadı") from exc
    await write_audit(
        db,
        action="course_booklet.view",
        actor_user_id=user.id,
        resource_type="exam",
        resource_id=int(exam.id),
        ip_address=request.client.host if request.client else None,
        meta={"course_id": int(course_id), "page_count": int(page_count), "mode": "protected_pages"},
    )
    await db.commit()
    return CourseBookletMetaOut(
        exam_id=int(exam.id),
        title=catalog_title_for(exam),
        page_count=int(page_count),
        course_name=course.name,
        viewer_label=user_label,
    )


@router.get("/{exam_id}/pages/{page_number}")
async def get_course_booklet_page(
    exam_id: int,
    page_number: int,
    course_id: int = Query(...),
    dpi: int = Query(default=150, ge=96, le=220),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Tək səhifəni diaqonal + alt sətir watermark ilə PNG şəkil kimi qaytarır."""
    course, exam, user_label = await _resolve_booklet_access(
        db, course_id=course_id, exam_id=exam_id, user=user
    )
    try:
        raw = await asyncio.to_thread(_load_booklet_bytes_sync, str(exam.external_booklet_object_key))
        png = await asyncio.to_thread(
            view_svc.render_watermarked_page_png,
            raw,
            page_number=int(page_number),
            course_name=course.name,
            user_label=user_label,
            dpi=int(dpi),
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="Səhifə açılmadı") from exc
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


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
    """Xam PDF yalnız administrator üçündür; kurslar qorunan səhifə görüntüləyicisindən istifadə edir."""
    view_svc.reject_download_attempt(disposition=disposition, download=download)
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Birbaşa PDF yükləmə/açılış bağlıdır; tətbiqdaxili baxışdan istifadə edin",
        )
    course, exam, user_label = await _resolve_booklet_access(
        db, course_id=course_id, exam_id=exam_id, user=user
    )
    try:
        raw = await asyncio.to_thread(_load_booklet_bytes_sync, str(exam.external_booklet_object_key))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="PDF tapılmadı") from exc
    data = await asyncio.to_thread(
        view_svc.apply_watermark, raw, course_name=course.name, user_label=user_label
    )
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
