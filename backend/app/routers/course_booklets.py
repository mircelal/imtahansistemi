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
from app.models.entities import (
    AuditLog,
    Course,
    Exam,
    ExamB2cSaleCourse,
    ExamSession,
    User,
    UserRole,
)
from app.services import booklet_view as view_svc
from app.services.audit import write_audit
from app.services.booklet_catalog import catalog_title_for, exam_type_slug_for
from app.services.course_exam_listings import exam_offered_to_course
from app.services.course_menu import staff_menu_course
from app.services.course_sale_access import sale_access, sale_access_map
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
    print_count: int = 0
    view_count: int = 0


class CourseBookletCourseStatOut(BaseModel):
    course_id: int
    course_name: str
    print_count: int = 0
    view_count: int = 0
    last_printed_at: str | None = None
    last_actor_name: str | None = None


class CourseBookletExamStatOut(BaseModel):
    exam_id: int
    print_count: int = 0
    view_count: int = 0
    last_printed_at: str | None = None
    courses: list[CourseBookletCourseStatOut] = []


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
    rows = (await db.execute(q)).all()
    access = await sale_access_map(db, [e for e, _ in rows], int(course_id))
    for exam, sess in rows:
        acc = access.get(int(exam.id))
        if acc is not None and not acc.pdf_allowed:
            continue
        if await exam_offered_to_course(db, exam, int(course_id)):
            out.append((exam, sess))
    return out


async def _collect_booklet_stats(
    db: AsyncSession,
    *,
    exam_ids: list[int] | None = None,
    course_id: int | None = None,
) -> dict[int, CourseBookletExamStatOut]:
    q = select(AuditLog).where(
        AuditLog.action.in_(["course_booklet.print", "course_booklet.view"]),
        AuditLog.resource_type == "exam",
    )
    if exam_ids is not None:
        if not exam_ids:
            return {}
        q = q.where(AuditLog.resource_id.in_([str(int(eid)) for eid in exam_ids]))
    q = q.order_by(AuditLog.created_at.asc(), AuditLog.id.asc())
    logs = list((await db.scalars(q)).all())
    if not logs:
        return {}

    cids: set[int] = set()
    uids: set[int] = set()
    for row in logs:
        meta = row.meta if isinstance(row.meta, dict) else {}
        cid_raw = meta.get("course_id")
        try:
            cid = int(cid_raw) if cid_raw is not None else 0
        except (TypeError, ValueError):
            cid = 0
        if course_id is not None and cid != int(course_id):
            continue
        if cid > 0:
            cids.add(cid)
        if row.actor_user_id:
            uids.add(int(row.actor_user_id))

    course_names: dict[int, str] = {}
    if cids:
        for c in (await db.scalars(select(Course).where(Course.id.in_(cids)))).all():
            course_names[int(c.id)] = c.name
    user_names: dict[int, str] = {}
    if uids:
        for u in (await db.scalars(select(User).where(User.id.in_(uids)))).all():
            user_names[int(u.id)] = (u.full_name or u.email or f"İstifadəçi #{u.id}").strip()

    per_exam: dict[int, dict[int, CourseBookletCourseStatOut]] = {}
    exam_totals: dict[int, dict[str, object]] = {}

    for row in logs:
        try:
            eid = int(row.resource_id or 0)
        except (TypeError, ValueError):
            continue
        if eid <= 0:
            continue
        meta = row.meta if isinstance(row.meta, dict) else {}
        try:
            cid = int(meta.get("course_id") or 0)
        except (TypeError, ValueError):
            cid = 0
        if course_id is not None and cid != int(course_id):
            continue

        tot = exam_totals.setdefault(eid, {"prints": 0, "views": 0, "last": None})
        cmap = per_exam.setdefault(eid, {})
        c_entry = cmap.get(cid)
        if c_entry is None:
            cname = course_names.get(cid) or str(meta.get("course_name") or (f"Kurs #{cid}" if cid else "Naməlum kurs"))
            c_entry = CourseBookletCourseStatOut(course_id=cid, course_name=cname)
            cmap[cid] = c_entry

        iso = row.created_at.isoformat() if row.created_at else None
        actor = (
            user_names.get(int(row.actor_user_id))
            if row.actor_user_id
            else (str(meta.get("user_label")) if meta.get("user_label") else None)
        )
        if row.action == "course_booklet.print":
            tot["prints"] = int(tot["prints"]) + 1
            tot["last"] = iso
            c_entry.print_count += 1
            c_entry.last_printed_at = iso
            if actor:
                c_entry.last_actor_name = actor
        elif row.action == "course_booklet.view":
            tot["views"] = int(tot["views"]) + 1
            c_entry.view_count += 1

    out: dict[int, CourseBookletExamStatOut] = {}
    for eid, tot in exam_totals.items():
        courses_list = sorted(
            per_exam.get(eid, {}).values(),
            key=lambda x: (-x.print_count, -x.view_count, x.course_name.lower()),
        )
        out[eid] = CourseBookletExamStatOut(
            exam_id=eid,
            print_count=int(tot["prints"]),
            view_count=int(tot["views"]),
            last_printed_at=tot["last"] if isinstance(tot["last"], str) else None,
            courses=courses_list,
        )
    return out


@router.get("", response_model=list[CourseBookletOut])
async def list_course_booklets(
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_course_access(course_id, user, db)
    await staff_menu_course(db, user, "question_booklets", course_id)
    rows = await list_course_booklet_exams(db, course_id)
    stats = await _collect_booklet_stats(
        db,
        exam_ids=[int(exam.id) for exam, _ in rows],
        course_id=int(course_id),
    )
    return [
        CourseBookletOut(
            exam_id=int(exam.id),
            title=catalog_title_for(exam),
            session_id=exam.session_id,
            session_title=sess.title if sess is not None else None,
            exam_type_slug=exam_type_slug_for(exam),
            grade_level=exam.grade_level,
            language_section=exam.language_section,
            print_count=stats[int(exam.id)].print_count if int(exam.id) in stats else 0,
            view_count=stats[int(exam.id)].view_count if int(exam.id) in stats else 0,
        )
        for exam, sess in rows
    ]


@router.get("/stats", response_model=list[CourseBookletExamStatOut])
async def get_course_booklet_stats(
    session_id: int | None = Query(None),
    course_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """PDF kitabça çap və baxış sayı (admin bütün kurslar üzrə, kurs heyəti öz kursu üzrə)."""
    if user.role != UserRole.ADMIN:
        if course_id is None:
            raise HTTPException(status_code=403, detail="Kurs ID tələb olunur")
        await ensure_course_access(course_id, user, db)
    exam_ids: list[int] | None = None
    if session_id is not None:
        exam_ids = [
            int(eid)
            for eid in (
                await db.scalars(select(Exam.id).where(Exam.session_id == int(session_id)))
            ).all()
        ]
    stats = await _collect_booklet_stats(db, exam_ids=exam_ids, course_id=course_id)
    return sorted(stats.values(), key=lambda x: x.exam_id)


@router.post("/{exam_id}/print")
async def record_course_booklet_print(
    exam_id: int,
    request: Request,
    course_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Qorunan görüntüləyicidə «Çap et» klikini qeydə alır."""
    course, exam, user_label = await _resolve_booklet_access(
        db, course_id=course_id, exam_id=exam_id, user=user
    )
    await write_audit(
        db,
        action="course_booklet.print",
        actor_user_id=user.id,
        resource_type="exam",
        resource_id=int(exam.id),
        ip_address=request.client.host if request.client else None,
        meta={
            "course_id": int(course_id),
            "course_name": course.name,
            "user_label": user_label,
        },
    )
    await db.commit()
    stats = await _collect_booklet_stats(db, exam_ids=[int(exam.id)], course_id=int(course_id))
    entry = stats.get(int(exam.id))
    return {"ok": True, "print_count": entry.print_count if entry else 1}


async def _resolve_booklet_access(
    db: AsyncSession,
    *,
    course_id: int,
    exam_id: int,
    user: User,
):
    course = await ensure_course_access(course_id, user, db)
    await staff_menu_course(db, user, "question_booklets", course_id)
    exam = await db.get(Exam, int(exam_id))
    if exam is None or not _has_pdf(exam) or not await exam_offered_to_course(db, exam, int(course_id)):
        raise HTTPException(status_code=404, detail="PDF tapılmadı")
    acc = await sale_access(db, exam, int(course_id))
    if acc is not None and not acc.pdf_allowed:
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
