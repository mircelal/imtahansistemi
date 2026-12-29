from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models.entities import (
    Exam,
    Question,
    QuestionAIMessage,
    ScanResult,
    ScanSession,
    Student,
    StudentDevice,
    StudentNotification,
    StudentNotificationPrefs,
    User,
    UserRole,
)
from app.schemas.common import MessageResponse
from app.schemas.notifications import (
    DeviceUnregister,
    NotificationPrefsOut,
    NotificationPrefsUpdate,
    StudentNotificationOut,
    UnreadCountOut,
)
from app.schemas.question_ai import QuestionAIChatRequest, QuestionAIChatResponse, QuestionAIMessageOut
from app.schemas.student_portal import (
    StudentDeviceRegister,
    StudentExamDetailOut,
    StudentProfileOut,
    StudentProfileUpdate,
)
from app.services.answer_review import build_scan_attempt_review
from app.services.question_ai import chat_about_question
from app.services.storage import StorageService
from app.services.student_profile import build_student_exam_detail, build_student_profile
from app.services.essay_grading import essay_results_released_db

router = APIRouter(prefix="/api/me/student", tags=["student-portal"])
_settings = get_settings()
_storage = StorageService()


async def _require_linked_student(user: User, db: AsyncSession) -> Student:
    if user.role != UserRole.STUDENT or user.linked_student_id is None:
        raise HTTPException(status_code=403, detail="Bu məlumat yalnız şagird hesabları üçündür")
    student = await db.get(Student, user.linked_student_id)
    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Şagird qeydiyyatı tapılmadı — administrator ilə əlaqə saxlayın",
        )
    return student


async def _own_profile(db: AsyncSession, student, user: User):
    import asyncio

    from app.security import verify_password

    profile = await build_student_profile(db, student, account_user=user)
    try:
        profile.account.password_is_work_number = await asyncio.to_thread(
            verify_password, student.student_number, user.password_hash
        )
    except (ValueError, TypeError, AttributeError):
        pass
    return profile


@router.get("", response_model=StudentProfileOut)
async def my_student_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    student = await _require_linked_student(user, db)
    return await _own_profile(db, student, user)


@router.get("/rating")
async def my_season_rating(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from app.services.season_rating import season_rating

    return await season_rating(db, await _require_linked_student(user, db))


@router.patch("", response_model=StudentProfileOut)
async def update_my_student_profile(
    payload: StudentProfileUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    if payload.full_name is not None:
        name = payload.full_name.strip()
        user.full_name = name
        student.full_name = name
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.preferred_region_id is not None:
        user.preferred_region_id = payload.preferred_region_id
    if payload.preferred_area_id is not None:
        user.preferred_area_id = payload.preferred_area_id
    if payload.bio is not None:
        user.bio = payload.bio.strip() or None
    if payload.school_name is not None:
        user.school_name = payload.school_name.strip() or None
    if payload.grade_label is not None:
        user.grade_label = payload.grade_label.strip() or None
    from app.services.ticket_helpers import apply_student_study

    study = payload.model_dump(
        include={"grade_level", "language_section", "foreign_language"}, exclude_none=True
    )
    await apply_student_study(db, student, study, user)
    await db.commit()
    await db.refresh(user)
    await db.refresh(student)
    return await _own_profile(db, student, user)


@router.post("/avatar", response_model=MessageResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Şəkil maksimum 5MB ola bilər")
    ct = (file.content_type or "image/jpeg").lower()
    if not ct.startswith("image/"):
        raise HTTPException(status_code=400, detail="Yalnız şəkil faylı qəbul olunur")
    ext = Path(file.filename or "avatar.jpg").suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"
    object_name = f"avatars/student-{user.id}-{uuid.uuid4().hex}{ext}"
    _storage.upload_bytes(_settings.minio_bucket_uploads, object_name, raw, ct)
    user.avatar_object_key = object_name
    await db.commit()
    return MessageResponse(message="Profil şəkli yeniləndi")


@router.get("/avatar")
async def get_avatar(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await _require_linked_student(user, db)
    key = user.avatar_object_key
    if not key:
        raise HTTPException(status_code=404, detail="Avatar yoxdur")
    try:
        data = _storage.get_bytes(_settings.minio_bucket_uploads, key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Avatar tapılmadı") from exc
    ct = "image/jpeg"
    if key.endswith(".png"):
        ct = "image/png"
    elif key.endswith(".webp"):
        ct = "image/webp"
    return Response(
        content=data,
        media_type=ct,
        headers={"Cache-Control": "private, no-cache, no-store, must-revalidate"},
    )


@router.post("/devices", response_model=MessageResponse)
async def register_device(
    payload: StudentDeviceRegister,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    platform = payload.platform.strip().lower()
    if platform not in {"ios", "android", "web", "windows"}:
        raise HTTPException(status_code=400, detail="platform: ios | android | web | windows")
    existing = await db.scalar(
        select(StudentDevice).where(
            StudentDevice.user_id == user.id,
            StudentDevice.push_token == payload.push_token,
        )
    )
    now = datetime.utcnow()
    if existing:
        existing.platform = platform
        existing.app_version = payload.app_version
        existing.is_active = True
        existing.updated_at = now
    else:
        db.add(
            StudentDevice(
                user_id=user.id,
                platform=platform,
                push_token=payload.push_token,
                app_version=payload.app_version,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
    await db.commit()
    return MessageResponse(message="Cihaz qeydə alındı")


@router.delete("/devices", response_model=MessageResponse)
async def unregister_device(
    payload: DeviceUnregister,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    row = await db.scalar(
        select(StudentDevice).where(
            StudentDevice.user_id == user.id,
            StudentDevice.push_token == payload.push_token,
        )
    )
    if row is not None:
        row.is_active = False
        row.updated_at = datetime.utcnow()
        await db.commit()
    return MessageResponse(message="Cihaz deaktiv edildi")


def _prefs_out(row: StudentNotificationPrefs | None) -> NotificationPrefsOut:
    if row is None:
        return NotificationPrefsOut()
    return NotificationPrefsOut(
        results=bool(row.results),
        news=bool(row.news),
        promos=bool(row.promos),
        broadcast=bool(row.broadcast),
        tickets=bool(row.tickets),
    )


@router.get("/notification-prefs", response_model=NotificationPrefsOut)
async def get_notification_prefs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    row = await db.get(StudentNotificationPrefs, user.id)
    return _prefs_out(row)


@router.put("/notification-prefs", response_model=NotificationPrefsOut)
async def update_notification_prefs(
    payload: NotificationPrefsUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    row = await db.get(StudentNotificationPrefs, user.id)
    if row is None:
        row = StudentNotificationPrefs(user_id=user.id)
        db.add(row)
    data = payload.model_dump(exclude_unset=True)
    for key, val in data.items():
        setattr(row, key, bool(val))
    row.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(row)
    return _prefs_out(row)


@router.get("/notifications", response_model=list[StudentNotificationOut])
async def list_notifications(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    unread_only: bool = False,
):
    await _require_linked_student(user, db)
    q = (
        select(StudentNotification)
        .where(StudentNotification.user_id == user.id)
        .order_by(StudentNotification.created_at.desc())
        .limit(limit)
    )
    if unread_only:
        q = q.where(StudentNotification.is_read.is_(False))
    rows = list((await db.scalars(q)).all())
    return [StudentNotificationOut.model_validate(r) for r in rows]


@router.get("/notifications/unread-count", response_model=UnreadCountOut)
async def unread_notification_count(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    n = await db.scalar(
        select(func.count()).select_from(StudentNotification).where(
            StudentNotification.user_id == user.id,
            StudentNotification.is_read.is_(False),
        )
    )
    return UnreadCountOut(unread_count=int(n or 0))


@router.post("/notifications/read-all", response_model=MessageResponse)
async def mark_all_notifications_read(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    await db.execute(
        update(StudentNotification)
        .where(
            StudentNotification.user_id == user.id,
            StudentNotification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    await db.commit()
    return MessageResponse(message="Hamısı oxundu")


@router.post("/notifications/{notification_id}/read", response_model=MessageResponse)
async def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_linked_student(user, db)
    row = await db.get(StudentNotification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Bildiriş tapılmadı")
    row.is_read = True
    await db.commit()
    return MessageResponse(message="Oxundu")


@router.get("/exams/{exam_id}", response_model=StudentExamDetailOut)
async def my_student_exam_detail(
    exam_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    detail = await build_student_exam_detail(db, student, exam_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Bu imtahan üzrə nəticə tapılmadı")
    return detail


@router.get("/exams/{exam_id}/attempts/{scan_result_id}/review")
async def my_scan_attempt_review(
    exam_id: int,
    scan_result_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Kağız/OMR cəhdi — sual-sual doğru cavab, variantlar və izah."""
    student = await _require_linked_student(user, db)
    result = await db.execute(
        select(ScanResult, ScanSession, Exam)
        .join(ScanSession, ScanResult.session_id == ScanSession.id)
        .join(Exam, ScanSession.exam_id == Exam.id)
        .where(
            ScanResult.id == scan_result_id,
            ScanResult.student_id == student.id,
            Exam.id == exam_id,
        )
    )
    packed = result.first()
    if packed is None:
        raise HTTPException(status_code=404, detail="Cəhd tapılmadı")
    scan_result, _sess, exam = packed
    if not await essay_results_released_db(db, exam):
        raise HTTPException(status_code=403, detail="Nəticələr hələ açıqlanmayıb")
    return await build_scan_attempt_review(db, exam=exam, scan_result=scan_result)


@router.get("/questions/{question_id}/ai-chat", response_model=list[QuestionAIMessageOut])
async def list_question_ai_chat(
    question_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    q = await db.get(Question, question_id)
    if q is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    rows = (
        await db.scalars(
            select(QuestionAIMessage)
            .where(
                QuestionAIMessage.student_id == student.id,
                QuestionAIMessage.question_id == question_id,
            )
            .order_by(QuestionAIMessage.created_at.asc())
        )
    ).all()
    return [
        QuestionAIMessageOut(id=r.id, role=r.role, content=r.content, created_at=r.created_at) for r in rows
    ]


@router.post("/questions/{question_id}/ai-chat", response_model=QuestionAIChatResponse)
async def post_question_ai_chat(
    question_id: int,
    payload: QuestionAIChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    student = await _require_linked_student(user, db)
    q = await db.get(Question, question_id)
    if q is None:
        raise HTTPException(status_code=404, detail="Sual tapılmadı")
    reply, messages = await chat_about_question(
        db, student_id=student.id, question=q, user_message=payload.message
    )
    return QuestionAIChatResponse(
        reply=reply,
        messages=[
            QuestionAIMessageOut(id=m.id, role=m.role, content=m.content, created_at=m.created_at)
            for m in messages
        ],
    )


@router.get("/orders/{order_id}/admit-pdf")
async def download_admit_pdf(
    order_id: int,
    format: str = Query("pdf", pattern="^(pdf|jpg)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Çap üçün A5 giriş bileti (QR + məlumat) — telefonsuz imtahan üçün."""
    await _require_linked_student(user, db)
    from app.services.admit_ticket_pdf import admit_pdf_to_jpg, build_admit_pdf_bytes

    try:
        pdf = await build_admit_pdf_bytes(db, user=user, order_id=order_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if format == "jpg":
        return Response(
            content=admit_pdf_to_jpg(pdf),
            media_type="image/jpeg",
            headers={"Content-Disposition": f'attachment; filename="bilet-{order_id}.jpg"'},
        )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="bilet-{order_id}.pdf"'},
    )
