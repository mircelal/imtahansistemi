import csv
import io
import json
import uuid
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, or_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.answer_edits import key_overrides_for_result
from app.services.student_course import courses_of_student, staff_scope, students_of
from app.celery_worker import celery_app
from app.config import get_settings
from app.database import get_db
from app.deps import (
    ensure_course_access,
    ensure_exam_access,
    ensure_scan_session_access,
    get_current_user,
)
from app.models.entities import (
    AnswerKey,
    AnswerSheetTemplate,
    Course,
    CourseOperator,
    EssayGrade,
    Exam,
    ManualCorrection,
    Question,
    ResultStatus,
    ScanResult,
    ScanSession,
    ScanSessionCourse,
    SessionStatus,
    Student,
    User,
    UserRole,
)
from app.schemas.scans import (
    AssignStudentRequest,
    EssayGradeOut,
    EssayGradeRequest,
    ManualCorrectionRequest,
    ScanQrDetectOut,
    ScanQuickUploadOut,
    ScanReadingOut,
    ScanResultOut,
    ScanSessionCoursesUpdate,
    ScanSessionCreate,
    ScanSessionEnsure,
    ScanSessionOut,
)
from app.services.course_caps import (
    assert_course_can_check_exam,
    resolve_billing_course_for_user_exam,
)
from app.services.course_wallet import assert_course_wallet_sufficient_for_scan
from app.services.exam_readiness import assert_exam_ready_for_scan
from app.services.scan_qr import detect_exam_id_from_uploads, read_qr_from_image_bytes, qr_meta_from_service_response
from app.services.scan_reading_payload import (
    build_scan_reading_dict,
    compose_card_identity,
    select_answer_keys_for_scan,
)
from app.services.essay_ai_grading import snap_essay_points
from app.services.exam_score_rules.common import essay_scale_for
from app.services.scan_scoring import (
    blok_pick_for_student,
    essay_question_numbers_from_questions,
    merge_corrected_mcqs,
    question_types_from_questions,
    score_exam,
)
from app.services.student_resolve import async_resolve_student_id_from_scan, template_expects_student_code
from app.services.storage import StorageService
from app.worker.scan_session_lock import mark_scan_session_reprocess_pending

settings = get_settings()


def _scan_result_out(row: ScanResult, student: Student | None = None) -> ScanResultOut:
    """DB şagirdi + kartdan OMR şəxsiyyəti (kursda olmasa belə)."""
    item = ScanResultOut.model_validate(row)
    card = compose_card_identity(row.detected_answers if isinstance(row.detected_answers, dict) else {})
    card_code = card.get("student_code") or None
    card_name = card.get("full_name") or None
    updates: dict[str, Any] = {
        "card_student_number": card_code,
        "card_full_name": card_name,
        "card_identity": card or None,
    }
    if student is not None:
        updates["student_number"] = student.student_number
        updates["student_full_name"] = student.full_name
    else:
        # Kursda qeydiyyat yoxdur — yenə də kartdakı kod/ad göstərilsin
        if card_code:
            updates["student_number"] = card_code
        if card_name:
            updates["student_full_name"] = f"{card_name} (kartdan)"
    return item.model_copy(update=updates)

MAX_UPLOAD_SINGLE = 50 * 1024 * 1024
MAX_UPLOAD_ZIP = 500 * 1024 * 1024
MAX_FILES_PER_REQUEST = 100

_ALLOWED_UPLOAD_EXT = frozenset({".zip", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"})


async def _read_limited(upload: UploadFile, limit: int) -> bytes:
    out = bytearray()
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        out.extend(chunk)
        if len(out) > limit:
            raise HTTPException(status_code=413, detail="Fayl ölçü həddini keçir")
    return bytes(out)


def _safe_filename(name: str | None) -> str:
    if not name:
        return "file.bin"
    base = Path(name).name
    if not base or base.startswith(".") or ".." in base:
        return "file.bin"
    return base[:200]


def _session_status_str(sess: ScanSession) -> str:
    st = sess.status
    return st.value if hasattr(st, "value") else str(st)


def _session_out(
    sess: ScanSession,
    exam: Exam | None,
    operator: User | None,
    *,
    target_course_ids: list[int] | None = None,
) -> ScanSessionOut:
    return ScanSessionOut(
        id=sess.id,
        exam_id=sess.exam_id,
        exam_title=exam.title if exam else None,
        operator_id=sess.operator_id,
        operator_full_name=operator.full_name if operator else None,
        status=_session_status_str(sess),
        total_images=sess.total_images or 0,
        processed_images=sess.processed_images or 0,
        created_at=sess.created_at,
        finished_at=sess.finished_at,
        target_course_ids=list(target_course_ids or []),
    )


async def _session_target_course_ids_map(
    db: AsyncSession, session_ids: list[int]
) -> dict[int, list[int]]:
    if not session_ids:
        return {}
    rows = (
        await db.execute(
            select(ScanSessionCourse.scan_session_id, ScanSessionCourse.course_id)
            .where(ScanSessionCourse.scan_session_id.in_(session_ids))
            .order_by(ScanSessionCourse.course_id.asc())
        )
    ).all()
    out: dict[int, list[int]] = {}
    for sid, cid in rows:
        out.setdefault(int(sid), []).append(int(cid))
    return out


async def _set_session_target_courses(
    db: AsyncSession, session_id: int, course_ids: list[int]
) -> list[int]:
    clean = sorted({int(c) for c in course_ids if int(c) > 0})
    if clean:
        existing = set(
            (await db.scalars(select(Course.id).where(Course.id.in_(clean)))).all()
        )
        missing = [c for c in clean if c not in existing]
        if missing:
            raise HTTPException(status_code=400, detail=f"Kurs tapılmadı: {missing}")
    await db.execute(
        delete(ScanSessionCourse).where(ScanSessionCourse.scan_session_id == session_id)
    )
    for cid in clean:
        db.add(ScanSessionCourse(scan_session_id=session_id, course_id=cid))
    await db.flush()
    return clean


async def _rebind_unlinked_students_for_session(
    db: AsyncSession, session_id: int, exam: Exam, target_course_ids: list[int]
) -> None:
    """Kurs seçiləndən sonra şagird kodu oxunub, amma şagirdə bağlanmamış sətirləri yenidən yoxla."""
    if not target_course_ids or exam.course_id is not None:
        return
    unlinked = list(
        (
            await db.scalars(
                select(ScanResult).where(
                    ScanResult.session_id == session_id,
                    ScanResult.student_id.is_(None),
                )
            )
        ).all()
    )
    if not unlinked:
        return
    for res in unlinked:
        card = compose_card_identity(
            res.detected_answers if isinstance(res.detected_answers, dict) else {}
        )
        code = (card.get("student_code") or "").strip()
        if not code:
            continue
        matches = list(
            (
                await db.scalars(
                    select(Student)
                    .where(
                        students_of(target_course_ids),
                        Student.student_number == code,
                    )
                    .limit(2)
                )
            ).all()
        )
        if len(matches) == 1:
            res.student_id = int(matches[0].id)
            db.add(res)


async def _ensure_session_for_exam(
    db: AsyncSession,
    exam_id: int,
    operator: User,
    *,
    for_upload: bool = False,
    force_new: bool = False,
) -> tuple[ScanSession, Exam]:
    """Açıq partiya / yoxlama / yeni yükləmə üçün skan sessiyası seç.

    - force_new: həmişə yeni PENDING (tarixçə saxlanır).
    - Açıq PENDING/PROCESSING varsa onu qaytarır.
    - for_upload=False (ensure): bitmiş partiyanı nəticələrlə yenidən açır.
    - for_upload=True (quick-upload): bitmişə yazmamaq üçün yeni partiya yaradır —
      əks halda emal köhnə ScanResult sətirlərini silər.
    """
    exam = await ensure_exam_access(exam_id, operator, db)
    await assert_course_can_check_exam(db, operator, exam)

    if not force_new:
        open_rows = list(
            (
                await db.scalars(
                    select(ScanSession)
                    .where(
                        ScanSession.exam_id == exam_id,
                        ScanSession.operator_id == operator.id,
                        ScanSession.status.in_((SessionStatus.PENDING, SessionStatus.PROCESSING)),
                    )
                    .order_by(ScanSession.id.desc())
                )
            ).all()
        )
        # Emalda olan və ya artıq faylı olan açıq partiya — davam et.
        for existing in open_rows:
            if existing.status == SessionStatus.PROCESSING or (existing.total_images or 0) > 0:
                return existing, exam

        # Boş PENDING (0 fayl) köhnə «Yeni partiya» cəhdlərindən qalıb — tarixçəni
        # bağla ki, son bitmiş yoxlama açılsın / təzə partiya yaradılsın.
        for orphan in open_rows:
            if orphan.status == SessionStatus.PENDING and (orphan.total_images or 0) == 0:
                orphan.status = SessionStatus.DONE
                db.add(orphan)
        if open_rows:
            await db.commit()

        if not for_upload:
            # Son məzmunlu partiya (fayl və ya nəticə) — boş DONE-ları atla
            recent = list(
                (
                    await db.scalars(
                        select(ScanSession)
                        .where(
                            ScanSession.exam_id == exam_id,
                            ScanSession.operator_id == operator.id,
                        )
                        .order_by(ScanSession.id.desc())
                        .limit(30)
                    )
                ).all()
            )
            for cand in recent:
                if (cand.total_images or 0) > 0:
                    return cand, exam
                has_results = await db.scalar(
                    select(func.count())
                    .select_from(ScanResult)
                    .where(ScanResult.session_id == cand.id)
                )
                if int(has_results or 0) > 0:
                    return cand, exam

    # force_new / heç bir məzmunlu partiya yoxdur: boş PENDING-ləri bağla
    orphans = list(
        (
            await db.scalars(
                select(ScanSession).where(
                    ScanSession.exam_id == exam_id,
                    ScanSession.operator_id == operator.id,
                    ScanSession.status == SessionStatus.PENDING,
                    ScanSession.total_images == 0,
                )
            )
        ).all()
    )
    for orphan in orphans:
        orphan.status = SessionStatus.DONE
        db.add(orphan)

    row = ScanSession(
        exam_id=exam_id,
        operator_id=operator.id,
        status=SessionStatus.PENDING,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row, exam


async def _upload_bodies_to_session(
    db: AsyncSession,
    sess_row: ScanSession,
    file_bodies: list[tuple[str, bytes]],
    *,
    auto_process: bool,
    billing_user: User | None = None,
) -> int:
    exam = await db.get(Exam, sess_row.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    await assert_exam_ready_for_scan(db, exam)
    billing_course_id = exam.course_id
    if billing_user is not None:
        billing_course_id = await resolve_billing_course_for_user_exam(db, billing_user, exam)
    await assert_course_wallet_sufficient_for_scan(
        db, exam, len(file_bodies), billing_course_id=billing_course_id
    )
    if sess_row.status == SessionStatus.PROCESSING:
        mark_scan_session_reprocess_pending(sess_row.id)
    storage = StorageService()
    uploaded = 0
    for fname, body in file_bodies:
        name_l = fname.lower()
        key = f"scans/{sess_row.id}/files/{uuid.uuid4().hex}_{fname}"
        ctype = "application/zip" if name_l.endswith(".zip") else "application/octet-stream"
        if name_l.endswith((".jpg", ".jpeg")):
            ctype = "image/jpeg"
        elif name_l.endswith(".png"):
            ctype = "image/png"
        elif name_l.endswith(".webp"):
            ctype = "image/webp"
        elif name_l.endswith((".heic", ".heif")):
            ctype = "image/heic"
        storage.upload_bytes(settings.minio_bucket_uploads, key, body, ctype)
        uploaded += 1
    sess_row.total_images = (sess_row.total_images or 0) + uploaded
    await db.commit()
    if auto_process:
        if sess_row.status == SessionStatus.PROCESSING:
            mark_scan_session_reprocess_pending(sess_row.id)
        else:
            celery_app.send_task("scan.process_session", args=[sess_row.id])
    return uploaded


def _guess_media_type(path_hint: str) -> str:
    lower = path_hint.lower()
    if lower.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if lower.endswith(".png"):
        return "image/png"
    if lower.endswith(".webp"):
        return "image/webp"
    if lower.endswith((".heic", ".heif")):
        return "image/heic"
    return "application/octet-stream"


def _validate_upload_content(fname: str, body: bytes) -> None:
    """Uzantıya əlavə magic-byte yoxlaması."""
    lower = fname.lower()
    if lower.endswith(".zip"):
        if not body.startswith(b"PK"):
            raise HTTPException(status_code=400, detail="ZIP fayl formatı etibarsızdır")
        return
    if lower.endswith((".jpg", ".jpeg")) and not body.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="JPEG fayl formatı etibarsızdır")
    if lower.endswith(".png") and not body.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="PNG fayl formatı etibarsızdır")
    if lower.endswith(".webp") and not (body.startswith(b"RIFF") and len(body) > 11 and body[8:12] == b"WEBP"):
        raise HTTPException(status_code=400, detail="WEBP fayl formatı etibarsızdır")


def _zip_read_member(zf: zipfile.ZipFile, inner: str) -> bytes:
    names = zf.namelist()
    if inner in names:
        return zf.read(inner)
    inner_norm = inner.replace("\\", "/").lstrip("/")
    for n in names:
        nn = n.replace("\\", "/")
        if nn == inner_norm or nn.endswith("/" + inner_norm) or nn.endswith(inner_norm):
            return zf.read(n)
    raise KeyError(inner)


def _load_scan_image(storage: StorageService, bucket: str, image_path: str) -> tuple[bytes, str]:
    idx = image_path.find(".zip:")
    if idx != -1:
        zip_key = image_path[: idx + 4]
        inner = image_path[idx + 5 :]
        zdata = storage.get_bytes(bucket, zip_key)
        with zipfile.ZipFile(BytesIO(zdata)) as zf:
            body = _zip_read_member(zf, inner)
        return body, _guess_media_type(inner)
    body = storage.get_bytes(bucket, image_path)
    return body, _guess_media_type(image_path)


router = APIRouter(prefix="/api/scans", tags=["scans"])


async def ensure_scan_result_edit_access(
    result: ScanResult, user: User, db: AsyncSession
) -> None:
    """Admin / skan sessiyası icazəsi / şagirdin kurs heyəti (manual düzəliş). Şagird yox."""
    if user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Nəticəni düzəltmək icazəsi yoxdur")
    if user.role == UserRole.ADMIN:
        return
    exam_id = await db.scalar(select(ScanSession.exam_id).where(ScanSession.id == result.session_id))
    if exam_id is None:
        raise HTTPException(status_code=403, detail="Forbidden")
    exam = await db.get(Exam, exam_id)
    if exam is not None and exam.course_id is None:
        from app.services.course_sale_access import sale_access, staff_menus

        menus = await staff_menus(db, user)
        open_ids = [c for c, m in menus.items() if "scan" in m]
        if not open_ids and not (user.role == UserRole.MANAGER and exam.created_by_id == user.id):
            raise HTTPException(status_code=403, detail="Skan menyusu sizin üçün açılmayıb")
        for cid in open_ids:
            acc = await sale_access(db, exam, cid)
            if acc is not None and acc.check_blocked:
                raise HTTPException(status_code=403, detail="Bu imtahan üzrə yoxlama icazəsi bağlıdır")
    try:
        await ensure_scan_session_access(result.session_id, user, db)
        return
    except HTTPException:
        pass
    if result.student_id is None:
        raise HTTPException(status_code=403, detail="Forbidden")
    await staff_scope(db, user, result.student_id, exam_id)


async def _ensure_result_read(result: ScanResult, user: User, db: AsyncSession) -> None:
    """Partiyaya çıxış və ya öz bilet almış şagirdinin nəticəsi."""
    try:
        await ensure_scan_session_access(result.session_id, user, db)
    except HTTPException:
        if result.student_id is None or user.role not in (UserRole.MANAGER, UserRole.OPERATOR):
            raise
        exam_id = await db.scalar(select(ScanSession.exam_id).where(ScanSession.id == result.session_id))
        await staff_scope(db, user, result.student_id, exam_id)


async def _ticket_guard(db: AsyncSession, user: User, exam: Exam, student_id: int | None) -> bool:
    """Biletə görə satışda nəticə yalnız biletli şagirdə bağlanır. True = məhdudiyyət var."""
    from app.services.course_sale_access import check_course_ids, sale_access, ticket_holders_q

    if exam.course_id is not None or user.role == UserRole.ADMIN:
        return False
    ids = await check_course_ids(db, user, exam)
    if not ids:
        return False
    acc = await sale_access(db, exam, ids[0])
    if acc is None or not acc.ticket_required:
        return False
    holders = {int(s) for s in (await db.scalars(ticket_holders_q(exam.id, ids[0]))).all()}
    if student_id is None or int(student_id) not in holders:
        raise HTTPException(status_code=400, detail="Bu şagirdin bu imtahana bileti yoxdur")
    return True


async def _assert_session_writable(db: AsyncSession, session_id: int, user: User) -> None:
    """Kurs işçisi ümumi imtahanda yalnız öz kursunun partiyasına kart yükləyir."""
    if user.role == UserRole.ADMIN:
        return
    from app.services.course_sale_access import check_course_ids, staff_user_ids_q

    sess = await db.get(ScanSession, session_id)
    exam = await db.get(Exam, sess.exam_id) if sess else None
    if exam is None or exam.course_id is not None:
        return
    if user.role == UserRole.MANAGER and exam.created_by_id == user.id:
        return
    await assert_course_can_check_exam(db, user, exam)
    ids = await check_course_ids(db, user, exam)
    if not await db.scalar(staff_user_ids_q(ids).where(User.id == sess.operator_id)):
        raise HTTPException(status_code=403, detail="Bu partiyanı administrator yaradıb. «Yeni partiya» açın.")


@router.post("/sessions", response_model=ScanSessionOut)
async def create_session(
    payload: ScanSessionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        raise HTTPException(status_code=403, detail="Yetkiniz yoxdur")
    exam = await ensure_exam_access(payload.exam_id, user, db)
    await assert_course_can_check_exam(db, user, exam)
    await assert_exam_ready_for_scan(db, exam)
    billing_course_id = await resolve_billing_course_for_user_exam(db, user, exam)
    # En azı 1 kart üçün balans (faktiki debit yükləmə/emal zamanı)
    await assert_course_wallet_sufficient_for_scan(db, exam, 1, billing_course_id=billing_course_id)
    operator = await db.get(User, payload.operator_id)
    if operator is None or operator.deleted_at is not None:
        raise HTTPException(status_code=400, detail="Operator user not found")
    if user.role != UserRole.ADMIN:
        if exam.course_id is None:
            if payload.operator_id != user.id:
                raise HTTPException(
                    status_code=403,
                    detail="Platform imtahanında skan operatoru yalnız siz ola bilərsiniz",
                )
        else:
            same_course = operator.id == user.id or (
                operator.role == UserRole.MANAGER
                and await db.scalar(
                    select(Course.id).where(
                        Course.id == exam.course_id, Course.manager_id == operator.id
                    )
                )
            ) or (
                operator.role == UserRole.OPERATOR
                and await db.scalar(
                    select(CourseOperator.course_id).where(
                        CourseOperator.course_id == exam.course_id,
                        CourseOperator.operator_user_id == operator.id,
                    )
                )
            )
            if not same_course:
                raise HTTPException(
                    status_code=403,
                    detail="Operator bu kursun heyətindən olmalıdır",
                )
    row = ScanSession(
        exam_id=payload.exam_id,
        operator_id=payload.operator_id,
        status=SessionStatus.PENDING,
    )
    db.add(row)
    await db.flush()
    target_cids: list[int] = []
    if payload.target_course_ids and user.role == UserRole.ADMIN:
        target_cids = await _set_session_target_courses(db, row.id, payload.target_course_ids)
    await db.commit()
    await db.refresh(row)
    return _session_out(row, exam, operator, target_course_ids=target_cids)


@router.post("/sessions/ensure", response_model=ScanSessionOut)
async def ensure_session(
    payload: ScanSessionEnsure,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """İmtahan skan axını: cari istifadəçi üçün aktiv partiyanı tap və ya yenisini yarat."""
    if user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Skan icazəsi yoxdur")
    row, exam = await _ensure_session_for_exam(
        db,
        payload.exam_id,
        user,
        for_upload=False,
        force_new=bool(payload.force_new),
    )
    if payload.target_course_ids is not None and user.role == UserRole.ADMIN:
        target_cids = await _set_session_target_courses(db, row.id, payload.target_course_ids)
        await _rebind_unlinked_students_for_session(db, row.id, exam, target_cids)
        await db.commit()
    else:
        target_cids = (await _session_target_course_ids_map(db, [row.id])).get(row.id, [])
    return _session_out(row, exam, user, target_course_ids=target_cids)


@router.post("/detect-qr", response_model=ScanQrDetectOut)
async def detect_qr_from_upload(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    file: UploadFile = File(...),
):
    """Cavab kartı şəkilindən QR oxuyub imtahanı tanı (yükləmədən əvvəl önizləmə)."""
    if user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Skan icazəsi yoxdur")
    fname = _safe_filename(file.filename)
    ext = Path(fname).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXT or ext == ".zip":
        raise HTTPException(status_code=400, detail="QR üçün tək şəkil faylı (JPG, PNG, WEBP, HEIC) yükləyin")
    body = await _read_limited(file, MAX_UPLOAD_SINGLE)
    _validate_upload_content(fname, body)
    meta = qr_meta_from_service_response(read_qr_from_image_bytes(body))
    meta["source_file"] = fname
    exam_title = None
    if meta.get("exam_id"):
        exam = await ensure_exam_access(int(meta["exam_id"]), user, db)
        exam_title = exam.title
    return ScanQrDetectOut(
        qr_raw=meta.get("qr_raw"),
        sheet_uuid=meta.get("sheet_uuid"),
        exam_id=meta.get("exam_id"),
        exam_title=exam_title,
        source_file=meta.get("source_file"),
    )


@router.post("/quick-upload", response_model=ScanQuickUploadOut)
async def quick_upload_scans(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    files: list[UploadFile] = File(...),
    auto_process: bool = True,
):
    """
    QR-dan imtahanı avtomatik tanıyıb skan partiyasını açır və faylları yükləyir.
    İmtahan seçimi tələb olunmur.
    """
    if user.role == UserRole.STUDENT:
        raise HTTPException(status_code=403, detail="Skan icazəsi yoxdur")
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(status_code=400, detail="Bir sorğuda çox fayl (max 100)")

    file_bodies: list[tuple[str, bytes]] = []
    for f in files:
        fname = _safe_filename(f.filename)
        ext = Path(fname).suffix.lower()
        if ext not in _ALLOWED_UPLOAD_EXT:
            raise HTTPException(
                status_code=400,
                detail="Dəstəklənən formatlar: ZIP, JPG, PNG, WEBP, HEIC",
            )
        name_l = fname.lower()
        limit = MAX_UPLOAD_ZIP if name_l.endswith(".zip") else MAX_UPLOAD_SINGLE
        body = await _read_limited(f, limit)
        _validate_upload_content(fname, body)
        file_bodies.append((fname, body))

    qr_meta = detect_exam_id_from_uploads(file_bodies)
    if not qr_meta or not qr_meta.get("exam_id"):
        raise HTTPException(
            status_code=400,
            detail="Cavab kartındakı QR kod oxunmadı. Tam skan və ya foto yükləyin — aşağı sağ künc görünməlidir.",
        )

    exam_id = int(qr_meta["exam_id"])
    sess_row, exam = await _ensure_session_for_exam(
        db, exam_id, user, for_upload=True, force_new=False
    )
    uploaded = await _upload_bodies_to_session(
        db, sess_row, file_bodies, auto_process=auto_process, billing_user=user
    )

    target_cids = (await _session_target_course_ids_map(db, [sess_row.id])).get(sess_row.id, [])
    return ScanQuickUploadOut(
        session=_session_out(sess_row, exam, user, target_course_ids=target_cids),
        uploaded=uploaded,
        queued=auto_process,
        qr=ScanQrDetectOut(
            qr_raw=qr_meta.get("qr_raw"),
            sheet_uuid=qr_meta.get("sheet_uuid"),
            exam_id=exam_id,
            exam_title=exam.title,
            source_file=qr_meta.get("source_file"),
        ),
    )


@router.get("/sessions", response_model=list[ScanSessionOut])
async def list_sessions(
    exam_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = (
        select(ScanSession, Exam, User)
        .join(Exam, Exam.id == ScanSession.exam_id)
        .join(User, User.id == ScanSession.operator_id)
        .order_by(ScanSession.id.desc())
    )
    from app.services.course_sale_access import staff_menus, staff_user_ids_q

    own_staff = ScanSession.operator_id.in_(
        staff_user_ids_q([c for c, m in (await staff_menus(db, user)).items() if "scan" in m])
    )
    if user.role == UserRole.MANAGER:
        managed_course_ids = select(Course.id).where(Course.manager_id == user.id)
        shared_sessions = select(ScanSessionCourse.scan_session_id).where(
            ScanSessionCourse.course_id.in_(managed_course_ids)
        )
        exam_ids = select(Exam.id).where(
            or_(
                Exam.course_id.in_(managed_course_ids),
                (Exam.course_id.is_(None)) & (Exam.created_by_id == user.id),
            )
        )
        query = query.where(
            or_(
                ScanSession.exam_id.in_(exam_ids),
                ScanSession.id.in_(shared_sessions),
                Exam.course_id.is_(None) & own_staff,
            )
        )
    elif user.role == UserRole.OPERATOR:
        assigned_courses = select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
        shared_sessions = select(ScanSessionCourse.scan_session_id).where(
            ScanSessionCourse.course_id.in_(assigned_courses)
        )
        exam_ids_for_course = select(Exam.id).where(Exam.course_id.in_(assigned_courses))
        query = query.where(
            or_(
                ScanSession.exam_id.in_(exam_ids_for_course),
                ScanSession.id.in_(shared_sessions),
                Exam.course_id.is_(None) & own_staff,
            )
        )
    elif user.role == UserRole.STUDENT:
        return []
    if exam_id is not None:
        await ensure_exam_access(exam_id, user, db)
        query = query.where(ScanSession.exam_id == exam_id)
    rows = (await db.execute(query)).all()
    cids_map = await _session_target_course_ids_map(db, [s.id for s, _e, _o in rows])
    return [_session_out(s, e, o, target_course_ids=cids_map.get(s.id, [])) for s, e, o in rows]


@router.get("/sessions/{session_id}", response_model=ScanSessionOut)
async def get_session(
    session_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    row = await ensure_scan_session_access(session_id, user, db)
    exam = await db.get(Exam, row.exam_id)
    operator = await db.get(User, row.operator_id)
    target_cids = (await _session_target_course_ids_map(db, [row.id])).get(row.id, [])
    return _session_out(row, exam, operator, target_course_ids=target_cids)


@router.put("/sessions/{session_id}/courses", response_model=ScanSessionOut)
async def set_session_courses(
    session_id: int,
    payload: ScanSessionCoursesUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Yoxlanılan skan partiyasının nəticələri hansı kurs(lar)ın menecer profilinə getsin."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Kurs seçimini yalnız administrator dəyişə bilər")
    row = await ensure_scan_session_access(session_id, user, db)
    exam = await db.get(Exam, row.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    target_cids = await _set_session_target_courses(db, row.id, payload.course_ids)
    await _rebind_unlinked_students_for_session(db, row.id, exam, target_cids)
    await db.commit()
    operator = await db.get(User, row.operator_id)
    return _session_out(row, exam, operator, target_course_ids=target_cids)


@router.post("/sessions/{session_id}/upload")
async def upload_images(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    files: list[UploadFile] = File(...),
    auto_process: bool = True,
):
    await ensure_scan_session_access(session_id, user, db)
    await _assert_session_writable(db, session_id, user)
    if len(files) > MAX_FILES_PER_REQUEST:
        raise HTTPException(status_code=400, detail="Bir sorğuda çox fayl (max 100)")
    sess_row = await db.get(ScanSession, session_id)
    if sess_row is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    if sess_row.status in (SessionStatus.DONE, SessionStatus.ERROR):
        raise HTTPException(
            status_code=409,
            detail="Bu skan partiyası bitib. Köhnə yoxlamaları saxlamaq üçün «Yeni partiya» açın, sonra kartları yükləyin.",
        )

    file_bodies: list[tuple[str, bytes]] = []
    for f in files:
        fname = _safe_filename(f.filename)
        ext = Path(fname).suffix.lower()
        if ext not in _ALLOWED_UPLOAD_EXT:
            raise HTTPException(
                status_code=400,
                detail="Dəstəklənən formatlar: ZIP, JPG, PNG, WEBP, HEIC",
            )
        name_l = fname.lower()
        limit = MAX_UPLOAD_ZIP if name_l.endswith(".zip") else MAX_UPLOAD_SINGLE
        body = await _read_limited(f, limit)
        _validate_upload_content(fname, body)
        file_bodies.append((fname, body))

    uploaded = await _upload_bodies_to_session(
        db, sess_row, file_bodies, auto_process=auto_process, billing_user=user
    )
    return {"session_id": session_id, "uploaded": uploaded, "queued": auto_process}


@router.post("/sessions/{session_id}/process")
async def queue_process_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_scan_session_access(session_id, user, db)
    await _assert_session_writable(db, session_id, user)
    sess_row = await db.get(ScanSession, session_id)
    if sess_row is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    if sess_row.status == SessionStatus.PROCESSING:
        from app.worker.scan_session_lock import is_scan_session_locked, mark_scan_session_reprocess_pending

        if is_scan_session_locked(session_id):
            mark_scan_session_reprocess_pending(session_id)
            return {"session_id": session_id, "queued": True, "deferred": True}
        sess_row.status = SessionStatus.PENDING
        await db.commit()
    celery_app.send_task("scan.process_session", args=[session_id])
    return {"session_id": session_id, "queued": True}


@router.get("/sessions/{session_id}/results", response_model=list[ScanResultOut])
async def list_results(
    session_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
):
    await ensure_scan_session_access(session_id, user, db)
    res = await db.execute(
        select(ScanResult, Student)
        .outerjoin(Student, Student.id == ScanResult.student_id)
        .where(ScanResult.session_id == session_id)
        .order_by(ScanResult.id)
    )
    out: list[ScanResultOut] = []
    for row, stu in res.all():
        out.append(_scan_result_out(row, stu))
    return out


@router.get("/sessions/{session_id}/results/export")
async def export_results(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_scan_session_access(session_id, user, db)
    rows = (
        await db.scalars(
            select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id)
        )
    ).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "id",
            "card_student_number",
            "card_full_name",
            "card_school",
            "card_class",
            "card_variant",
            "card_language",
            "image_path",
            "score",
            "max_score",
            "status",
            "error_message",
            "processed_at",
            "detected_answers_json",
        ]
    )
    for r in rows:
        st = r.status
        st_s = st.value if hasattr(st, "value") else str(st)
        card = compose_card_identity(r.detected_answers if isinstance(r.detected_answers, dict) else {})
        w.writerow(
            [
                r.id,
                card.get("student_code", ""),
                card.get("full_name", ""),
                card.get("school", ""),
                card.get("class", ""),
                card.get("variant", ""),
                card.get("language", ""),
                r.image_path,
                r.score if r.score is not None else "",
                r.max_score if r.max_score is not None else "",
                st_s,
                r.error_message or "",
                r.processed_at.isoformat() if r.processed_at else "",
                json.dumps(r.detected_answers or {}, ensure_ascii=False),
            ]
        )
    raw = "\ufeff" + buf.getvalue()
    return Response(
        content=raw.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="scan_session_{session_id}_results.csv"'},
    )


@router.get("/results/{result_id}/image")
async def get_result_image(
    result_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await _ensure_result_read(row, user, db)
    if not (row.image_path or "").strip():
        raise HTTPException(status_code=404, detail="Skan şəkli artıq saxlanılmır")
    storage = StorageService()
    try:
        body, media = _load_scan_image(storage, settings.minio_bucket_uploads, row.image_path)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Şəkil ZIP içində tapılmadı") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Fayl oxuna bilmədi") from exc
    return Response(content=body, media_type=media)


@router.get("/results/{result_id}", response_model=ScanResultOut)
async def get_result(result_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await _ensure_result_read(row, user, db)
    stu = await db.get(Student, row.student_id) if row.student_id else None
    return _scan_result_out(row, stu)



async def _essay_score_kwargs(
    db: AsyncSession,
    exam_id: int,
    result_id: int | None = None,
    template_config: dict[str, Any] | None = None,
):
    from app.services.essay_ai_grading import grade_is_final
    from app.services.scan_scoring import essay_question_numbers_for_scan

    q_rows = list(
        (await db.scalars(select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index))).all()
    )
    essay_qnums = essay_question_numbers_for_scan(q_rows, template_config)
    essay_max = {int(q.order_index): float(q.points or 1.0) for q in q_rows if int(q.order_index) in essay_qnums}
    keys = list(
        (await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam_id))).all()
    )
    for k in keys:
        qn = int(k.question_number)
        if qn in essay_qnums and qn not in essay_max:
            essay_max[qn] = float(k.points or 1.0)
    essay_grades: dict[int, float] = {}
    if result_id is not None:
        grades = list(
            (await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result_id))).all()
        )
        essay_grades = {
            int(g.question_number): float(g.awarded_points) for g in grades if grade_is_final(g)
        }
    return dict(
        essay_question_numbers=essay_qnums,
        essay_max_points=essay_max,
        essay_grades=essay_grades or None,
        question_types=question_types_from_questions(q_rows),
    )

async def _template_config_for_result(db: AsyncSession, exam_id: int, detected: dict[str, Any]) -> dict[str, Any] | None:
    su = (detected or {}).get("__sheet_uuid__")
    if not su:
        return None
    sheet_row = await db.scalar(
        select(AnswerSheetTemplate).where(
            AnswerSheetTemplate.exam_id == exam_id,
            AnswerSheetTemplate.sheet_uuid == str(su),
            AnswerSheetTemplate.is_draft.is_(False),
        )
    )
    if sheet_row and sheet_row.template_config:
        return dict(sheet_row.template_config)
    from app.services.card_registry import card_cfg_for_uuid

    return await card_cfg_for_uuid(db, exam_id, str(su))


@router.get("/results/{result_id}/reading", response_model=ScanReadingOut)
async def get_result_reading(result_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await _ensure_result_read(row, user, db)
    session = await db.get(ScanSession, row.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    exam = await db.get(Exam, session.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    tc = await _template_config_for_result(db, exam.id, row.detected_answers or {})
    keys = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            )
        ).all()
    )
    payload = build_scan_reading_dict(
        result=row,
        session=session,
        exam=exam,
        template_config=tc,
        qr_raw_hint=None,
        answer_keys=keys,
    )
    return ScanReadingOut.model_validate(payload)


@router.get("/sessions/{session_id}/results/export-reading.json")
async def export_session_reading_json(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await ensure_scan_session_access(session_id, user, db)
    session = await db.get(ScanSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    exam = await db.get(Exam, session.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    rows = (
        await db.scalars(select(ScanResult).where(ScanResult.session_id == session_id).order_by(ScanResult.id))
    ).all()
    out_list: list[dict[str, Any]] = []
    for r in rows:
        tc = await _template_config_for_result(db, exam.id, r.detected_answers or {})
        keys = list(
            (
                await db.scalars(
                    select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
                )
            ).all()
        )
        keys_for_row, _, _ = select_answer_keys_for_scan(exam, keys, r.detected_answers or {})
        out_list.append(
            build_scan_reading_dict(
                result=r,
                session=session,
                exam=exam,
                template_config=tc,
                qr_raw_hint=None,
                answer_keys=keys_for_row,
            )
        )
    body = json.dumps(out_list, ensure_ascii=False, indent=2).encode("utf-8")
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="scan_session_{session_id}_reading.json"'},
    )


@router.put("/results/{result_id}/correct", response_model=ScanResultOut)
async def save_correction(
    result_id: int,
    payload: ManualCorrectionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await ensure_scan_result_edit_access(row, user, db)

    session = await db.get(ScanSession, row.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    exam = await db.get(Exam, session.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    keys = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            )
        ).all()
    )

    await _ticket_guard(db, user, exam, row.student_id)
    merged = merge_corrected_mcqs(row.detected_answers or {}, payload.corrected_answers or {})

    sheet_key = None
    su = merged.get("__sheet_uuid__")
    if su:
        sheet_row = await db.scalar(
            select(AnswerSheetTemplate).where(
                AnswerSheetTemplate.exam_id == exam.id,
                AnswerSheetTemplate.sheet_uuid == str(su),
                AnswerSheetTemplate.is_draft.is_(False),
            )
        )
        if sheet_row and sheet_row.template_config:
            sk = sheet_row.template_config.get("sheet_answer_key")
            sheet_key = sk if isinstance(sk, dict) else None

    tc = await _template_config_for_result(db, exam.id, merged)
    essay_kw = await _essay_score_kwargs(db, exam.id, result_id, tc)
    keys_for_score, scored_variant, variant_err = select_answer_keys_for_scan(exam, keys, merged)
    if scored_variant:
        merged["__booklet_variant__"] = scored_variant
    score_v, max_v, breakdown = score_exam(
        merged,
        keys_for_score,
        exam,
        sheet_answer_key=sheet_key,
        blok_pick=await blok_pick_for_student(db, exam.id, row.student_id),
        key_overrides=await key_overrides_for_result(db, exam.id, row.student_id) or None,
        **essay_kw,
    )
    if max_v <= 0 and row.max_score is not None:
        max_v = float(row.max_score)

    # Düzəliş yalnız cavablara aiddir — bağlı şagird saxlanılır.
    new_sid, st_reason = (row.student_id, None) if row.student_id else await async_resolve_student_id_from_scan(
        db, exam, merged, tc, billing_course_id=await resolve_billing_course_for_user_exam(db, user, exam)
    )

    row.detected_answers = merged
    row.score = score_v
    row.max_score = max_v
    row.score_breakdown = breakdown or None
    row.student_id = new_sid
    if new_sid is None:
        row.status = ResultStatus.MANUAL_REVIEW
        if template_expects_student_code(tc):
            card = compose_card_identity(merged)
            code = card.get("student_code") or ""
            if st_reason == "student_code_incomplete":
                hint = "İş nömrəsi kartda tam doldurulmayıb"
            elif code:
                hint = (
                    f"İş nömrəsi {code} bu kursda qeydiyyatda deyil — nəticə kartdakı məlumatlarla saxlanılıb."
                )
            else:
                hint = "İş nömrəsi kartda oxunmayıb"
            prev = row.error_message or ""
            row.error_message = f"{prev}; {hint}" if prev and hint not in prev else (prev or hint)
        else:
            row.error_message = row.error_message or "Şagird təyin edilməyib"
    else:
        row.status = ResultStatus.OK
        row.error_message = None

    if variant_err:
        row.status = ResultStatus.MANUAL_REVIEW
        prev = row.error_message or ""
        row.error_message = (
            f"{prev}; {variant_err}" if prev and variant_err not in prev else (prev or variant_err)
        )

    db.add(
        ManualCorrection(
            scan_result_id=result_id,
            corrected_answers=payload.corrected_answers,
            corrected_by=user.id,
        )
    )
    await db.commit()
    await db.refresh(row)
    stu = await db.get(Student, row.student_id) if row.student_id else None
    return _scan_result_out(row, stu)


@router.post("/results/{result_id}/essay-grade", response_model=EssayGradeOut)
async def save_essay_grade(
    result_id: int,
    payload: EssayGradeRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Sərbəst mətn (essay) sualına əl ilə bal ver."""
    from datetime import datetime

    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await ensure_scan_result_edit_access(row, user, db)
    session = await db.get(ScanSession, row.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    exam = await db.get(Exam, session.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")
    from app.services.essay_grading import assert_grading_unlocked

    assert_grading_unlocked(exam)

    qn = int(payload.question_number)
    q_row = await db.scalar(
        select(Question).where(Question.exam_id == exam.id, Question.order_index == qn)
    )
    from app.models.entities import AnswerSheetStock
    from app.services.scan_scoring import essay_question_numbers_for_scan

    tpl_cfg: dict | None = None
    stock_id = getattr(exam, "stock_sheet_id", None)
    if stock_id:
        st = await db.get(AnswerSheetStock, int(stock_id))
        if st and isinstance(st.template_config, dict):
            tpl_cfg = dict(st.template_config)
    if tpl_cfg is None:
        su = (row.detected_answers or {}).get("__sheet_uuid__") if isinstance(row.detected_answers, dict) else None
        if su:
            sheet = await db.scalar(
                select(AnswerSheetTemplate).where(
                    AnswerSheetTemplate.exam_id == exam.id,
                    AnswerSheetTemplate.sheet_uuid == str(su),
                    AnswerSheetTemplate.is_draft.is_(False),
                )
            )
            if sheet and isinstance(sheet.template_config, dict):
                tpl_cfg = dict(sheet.template_config)
            else:
                tpl_cfg = await _template_config_for_result(db, exam.id, row.detected_answers)
        if tpl_cfg is None and getattr(exam, "answer_sheet_preset_id", None):
            from app.models.entities import AnswerSheetLayoutPreset

            pr = await db.get(AnswerSheetLayoutPreset, int(exam.answer_sheet_preset_id))
            if pr and isinstance(pr.template_config, dict):
                tpl_cfg = dict(pr.template_config)

    q_rows_probe = list(
        (await db.scalars(select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index))).all()
    )
    essay_allowed = essay_question_numbers_for_scan(q_rows_probe, tpl_cfg)
    crops = row.essay_crops if isinstance(row.essay_crops, dict) else {}
    has_crop = str(qn) in crops and bool(crops.get(str(qn)))

    is_essay_q = False
    if q_row is not None:
        qt_raw = (q_row.qtype.value if hasattr(q_row.qtype, "value") else str(q_row.qtype)).lower()
        is_essay_q = qt_raw == "essay" or str(getattr(q_row.qtype, "name", "")).upper() == "ESSAY"
    if not is_essay_q and qn not in essay_allowed and not has_crop:
        raise HTTPException(
            status_code=400,
            detail=f"Sual {qn} açıq/esse yoxlaması üçün uyğun deyil (sual, open_blocks və ya crop lazımdır)",
        )

    ak = await db.scalar(
        select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.question_number == qn).limit(1)
    )
    max_pts = float(
        (q_row.points if q_row is not None else None)
        or (ak.points if ak is not None else None)
        or 1.0
    )
    awarded = float(payload.awarded_points)
    if awarded < 0 or awarded > max_pts + 1e-6:
        raise HTTPException(status_code=400, detail=f"Bal 0–{max_pts} aralığında olmalıdır")
    awarded = snap_essay_points(awarded, max_pts, essay_scale_for(exam.grading_config, qn))

    existing = await db.scalar(
        select(EssayGrade).where(
            EssayGrade.scan_result_id == result_id,
            EssayGrade.question_number == qn,
        )
    )
    if existing:
        existing.awarded_points = awarded
        existing.max_points = max_pts
        existing.notes = payload.notes
        existing.graded_by = user.id
        existing.graded_at = datetime.utcnow()
        existing.question_id = q_row.id if q_row is not None else existing.question_id
        grade = existing
    else:
        grade = EssayGrade(
            scan_result_id=result_id,
            question_id=q_row.id if q_row is not None else None,
            question_number=qn,
            awarded_points=awarded,
            max_points=max_pts,
            notes=payload.notes,
            graded_by=user.id,
            graded_at=datetime.utcnow(),
        )
        db.add(grade)

    await db.flush()
    from app.services.essay_ai_grading import refresh_scan_score_after_essay_ai

    await refresh_scan_score_after_essay_ai(db, row, int(exam.id))
    became_ok = row.status == ResultStatus.OK

    await db.commit()
    await db.refresh(grade)
    if became_ok and row.student_id is not None:
        try:
            from app.services.notify import enqueue_result_ready

            enqueue_result_ready(row.id)
        except Exception:  # noqa: BLE001
            pass
    return EssayGradeOut(
        id=grade.id,
        scan_result_id=grade.scan_result_id,
        question_number=grade.question_number,
        awarded_points=grade.awarded_points,
        max_points=grade.max_points,
        notes=grade.notes,
        graded_by=grade.graded_by,
        graded_at=grade.graded_at,
        ai_status=grade.ai_status,
        ai_confidence=grade.ai_confidence,
        ai_reason=grade.ai_reason,
        ai_suggested_points=grade.ai_suggested_points,
        ai_ocr_text=grade.ai_ocr_text,
    )


@router.get("/results/{result_id}/essay-grades", response_model=list[EssayGradeOut])
async def list_essay_grades(
    result_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await _ensure_result_read(row, user, db)
    grades = list(
        (
            await db.scalars(
                select(EssayGrade)
                .where(EssayGrade.scan_result_id == result_id)
                .order_by(EssayGrade.question_number)
            )
        ).all()
    )
    return [
        EssayGradeOut(
            id=g.id,
            scan_result_id=g.scan_result_id,
            question_number=g.question_number,
            awarded_points=g.awarded_points,
            max_points=g.max_points,
            notes=g.notes,
            graded_by=g.graded_by,
            graded_at=g.graded_at,
            ai_status=g.ai_status,
            ai_confidence=g.ai_confidence,
            ai_reason=g.ai_reason,
            ai_suggested_points=g.ai_suggested_points,
            ai_ocr_text=g.ai_ocr_text,
        )
        for g in grades
    ]


@router.get("/results/{result_id}/essay-crop/{question_number}")
async def get_essay_crop(
    result_id: int,
    question_number: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await _ensure_result_read(row, user, db)
    crops = row.essay_crops if isinstance(row.essay_crops, dict) else {}
    path = crops.get(str(question_number))
    if not path:
        raise HTTPException(status_code=404, detail="Essay crop tapılmadı")
    storage = StorageService()
    data = storage.get_bytes(settings.minio_bucket_uploads, path)
    if not data:
        raise HTTPException(status_code=404, detail="Essay crop faylı tapılmadı")
    return Response(content=data, media_type="image/jpeg")


@router.put("/results/{result_id}/assign-student", response_model=ScanResultOut)
async def assign_student_to_result(
    result_id: int,
    payload: AssignStudentRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = await db.get(ScanResult, result_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Skan nəticəsi tapılmadı")
    await ensure_scan_result_edit_access(row, user, db)

    session = await db.get(ScanSession, row.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Skan oturumu tapılmadı")
    exam = await db.get(Exam, session.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="İmtahan tapılmadı")

    student: Student | None = None
    if payload.student_id is not None:
        student = await db.get(Student, payload.student_id)
    elif payload.student_number:
        num = str(payload.student_number).strip()
        if exam.course_id is None:
            from app.services.student_codes import is_valid_work_number

            bill = await resolve_billing_course_for_user_exam(db, user, exam)
            if is_valid_work_number(num):
                student = await db.scalar(select(Student).where(Student.student_number == num).limit(1))
            elif bill is not None:
                student = await db.scalar(select(Student).where(students_of(bill), Student.student_number == num))
            else:
                raise HTTPException(status_code=400, detail="Kurssuz imtahanda şagird kodu təyin olunmur")
    if payload.student_id is None and payload.student_number and exam.course_id is not None:
        student = await db.scalar(
            select(Student).where(students_of(exam.course_id), Student.student_number == num)
        )
    elif payload.student_id is None and not payload.student_number:
        raise HTTPException(status_code=400, detail="student_id və ya student_number tələb olunur")

    if student is None:
        raise HTTPException(status_code=404, detail="Şagird tapılmadı")
    if exam.course_id is not None and exam.course_id not in await courses_of_student(db, student.id):
        raise HTTPException(status_code=400, detail="Şagird bu imtahanın kursundan bilet almayıb")
    if await _ticket_guard(db, user, exam, student.id) and row.student_id is None:
        raise HTTPException(status_code=400, detail="Bu kart qəbul edilməyib. Şagirdin adına çıxarılmış kartı skan edin.")

    merged = dict(row.detected_answers or {})
    num = str(student.student_number)
    for i, ch in enumerate(num if len(num) == 7 else num.zfill(6)[-6:], start=1):
        merged[f"id_student_code{i}"] = ch

    keys = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id).order_by(AnswerKey.question_number)
            )
        ).all()
    )
    sheet_key = None
    su = merged.get("__sheet_uuid__")
    if su:
        sheet_row = await db.scalar(
            select(AnswerSheetTemplate).where(
                AnswerSheetTemplate.exam_id == exam.id,
                AnswerSheetTemplate.sheet_uuid == str(su),
                AnswerSheetTemplate.is_draft.is_(False),
            )
        )
        if sheet_row and sheet_row.template_config:
            sk = sheet_row.template_config.get("sheet_answer_key")
            sheet_key = sk if isinstance(sk, dict) else None

    essay_kw = await _essay_score_kwargs(
        db, exam.id, row.id, await _template_config_for_result(db, exam.id, merged)
    )
    keys_for_score, scored_variant, variant_err = select_answer_keys_for_scan(exam, keys, merged)
    if scored_variant:
        merged["__booklet_variant__"] = scored_variant
    score_v, max_v, breakdown = score_exam(
        merged,
        keys_for_score,
        exam,
        sheet_answer_key=sheet_key,
        blok_pick=await blok_pick_for_student(db, exam.id, row.student_id),
        key_overrides=await key_overrides_for_result(db, exam.id, row.student_id) or None,
        **essay_kw,
    )
    if max_v <= 0 and row.max_score is not None:
        max_v = float(row.max_score)

    dup_msg = "Eyni şagird üçün təkrar skan nəticəsi — manual yoxlama tələb olunur"
    dup_count = int(
        await db.scalar(
            select(func.count())
            .select_from(ScanResult)
            .where(
                ScanResult.session_id == row.session_id,
                ScanResult.student_id == student.id,
                ScanResult.id != row.id,
            )
        )
        or 0
    )

    row.detected_answers = merged
    row.student_id = student.id
    row.score = score_v
    row.max_score = max_v
    row.score_breakdown = breakdown or None
    row.status = ResultStatus.OK
    row.error_message = None
    if dup_count > 0:
        row.status = ResultStatus.MANUAL_REVIEW
        row.error_message = dup_msg
    if variant_err:
        row.status = ResultStatus.MANUAL_REVIEW
        prev = row.error_message or ""
        row.error_message = (
            f"{prev}; {variant_err}" if prev and variant_err not in prev else (prev or variant_err)
        )
    await db.commit()
    await db.refresh(row)

    return _scan_result_out(row, student)
