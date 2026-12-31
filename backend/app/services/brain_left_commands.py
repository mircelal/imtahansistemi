"""Ümumi beyin: qalan satış, imtahan, sertifikat, admin və redaktə yazıları — təsdiqdən sonra."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerSheetLayoutPreset,
    BankQuestion,
    BonusReward,
    Certificate,
    CertificateProgram,
    ContentPost,
    CourseRoom,
    Exam,
    ExamSaleApplication,
    ExamScoringProfile,
    ExamTicket,
    ScanResult,
    ScanSession,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
)
from app.services.brain_exam_command import _grade_of, _match_exams
from app.services.brain_rest_commands import (
    RestDraft,
    _admin_only,
    _ask,
    _courses,
    _done,
    _fail,
    _flag_off,
    _last,
    _menu,
    _need_course,
    _num,
    _yes,
)
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def _amount(text: str) -> float | None:
    hit = re.search(r"-?\d+(?:[.,]\d+)?", text.replace(",", "."))
    return float(hit.group(0)) if hit else None


async def _pick_exam(db, user, draft, text, prefix, question):
    exams = list((await db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all())
    if user.role != UserRole.ADMIN:
        courses = await _courses(db, user)
        ids = {c.id for c in courses}
        exams = [ex for ex in exams if ex.course_id in ids or ex.created_by_id == user.id]
    if not exams:
        return None, BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return None, _ask(prefix, draft, question, "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in exams[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return None, BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    return exam, None


async def try_ticket_cancel_command(db, user, text):
    prefix = "tixoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"bilet", norm) and re.search(r"legv", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Bileti satış işçisi ləğv edə bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("imtina") or norm in {"dayandir", "yox", "xeyr"}):
        return BrainActionResult(answer="Bilet ləğv olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli legv et", "legv et"):
        return await _write_ticket_cancel(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun biletini ləğv edək?")
    if ask:
        return ask
    apps = list(
        (
            await db.scalars(
                select(ExamSaleApplication).where(
                    ExamSaleApplication.course_id == int(draft.course_id),
                    ExamSaleApplication.status.in_(("pending", "confirmed")),
                )
            )
        ).all()
    )
    if draft.order_id is None:
        hits = [a for a in apps if norm_az(a.student_full_name) and norm_az(a.student_full_name) in norm]
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].student_full_name
        elif pending is not None and draft.stage == "who":
            hits = [a for a in apps if norm_az(text) and norm_az(text) in norm_az(a.student_full_name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].student_full_name
        if draft.order_id is None:
            if not apps:
                return BrainActionResult(answer="Ləğv ediləcək bilet müraciəti yoxdur.", spoken_text="Bilet yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdin biletini ləğv edək?", "Hansı şagird?", [a.student_full_name for a in apps[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} bileti ləğv olunsun?", "Bileti ləğv edim?", ["Bəli, ləğv et", "Dayandır"])


async def _write_ticket_cancel(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import exam_sale_applications as app_svc

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        row = await db.get(ExamSaleApplication, int(draft.order_id))
        if row is None:
            return BrainActionResult(answer="Müraciət tapılmadı.", spoken_text="Müraciət yoxdur.")
        if row.status == "confirmed":
            await app_svc.cancel_confirmed_application(db, application_id=row.id, actor=user, reason="Beyin")
        else:
            await app_svc.cancel_pending_application(db, application_id=row.id, actor=user, reason="Beyin")
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Bilet ləğv olunmadı.")
    return _done(f"{draft.name} bileti ləğv olundu.", f"/courses/{int(draft.course_id)}?tab=exam-sales", "Satış")


async def try_application_cancel_command(db, user, text):
    prefix = "appoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"muraciet", norm) and re.search(r"legv", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Müraciəti satış işçisi ləğv edə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in {"imtina", "dayandir", "yox", "xeyr"} or norm.startswith("dayandir")):
        return BrainActionResult(answer="Müraciət ləğv olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli legv et", "legv et"):
        return await _write_ticket_cancel(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun müraciətini ləğv edək?")
    if ask:
        return ask
    apps = list(
        (
            await db.scalars(
                select(ExamSaleApplication).where(
                    ExamSaleApplication.course_id == int(draft.course_id),
                    ExamSaleApplication.status.in_(("pending", "confirmed")),
                )
            )
        ).all()
    )
    if draft.order_id is None:
        if len(apps) == 1 and pending is None:
            draft.order_id = apps[0].id
            draft.name = apps[0].student_full_name
        elif pending is not None and draft.stage == "who":
            hits = [a for a in apps if norm_az(text) in norm_az(a.student_full_name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].student_full_name
        if draft.order_id is None:
            if not apps:
                return BrainActionResult(answer="Ləğv ediləcək müraciət yoxdur.", spoken_text="Müraciət yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı müraciəti ləğv edək?", "Hansı şagird?", [a.student_full_name for a in apps[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} müraciəti ləğv olunsun?", "Müraciəti ləğv edim?", ["Bəli, ləğv et", "Dayandır"])


async def try_auto_seat_command(db, user, text):
    prefix = "seatall:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"yer", norm) and re.search(r"yerlesdir", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Yerləri satış işçisi yerləşdirə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Yerlər dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yerlesdir", "yerlesdir"):
        return await _write_auto_seat(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursda yerləri yerləşdirək?")
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, "Boş biletlərə avtomatik yer verilsin?", "Yerləşdirim?", ["Bəli, yerləşdir", "Ləğv et"])


async def _write_auto_seat(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        n = await seating.auto_assign(db, int(draft.course_id), strict=False)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Yerlər yazılmadı.")
    return _done(f"{n} biletə yer verildi.", f"/courses/{int(draft.course_id)}?tab=exam-sales", "Oturacaq")


async def try_room_rename_command(db, user, text):
    prefix = "roomname:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"ota[qg]", norm) and re.search(r"\bad", norm) and re.search(r"deyis", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Otaq adını satış işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Otaq adı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_room_name(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun otaq adını dəyişək?")
    if ask:
        return ask
    rooms = list((await db.scalars(select(CourseRoom).where(CourseRoom.course_id == int(draft.course_id)).order_by(CourseRoom.id))).all())
    if not rooms:
        return BrainActionResult(answer="Bu kursda otaq yoxdur.", spoken_text="Otaq yoxdur.")
    if draft.room_id is None:
        if len(rooms) == 1:
            draft.room_id = rooms[0].id
        else:
            draft.stage = "room"
            return _ask(prefix, draft, "Hansı otağın adını dəyişək?", "Hansı otaq?", [f"Otaq {r.name}" for r in rooms[:6]])
    room = await db.get(CourseRoom, int(draft.room_id))
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:32]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"Otaq {room.name}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Otaq {room.name} adı {draft.name} olsun?", "Adı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_room_name(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        room = await db.get(CourseRoom, int(draft.room_id))
        if room is None:
            return BrainActionResult(answer="Otaq tapılmadı.", spoken_text="Otaq tapılmadı.")
        await seating.update_room(db, int(draft.course_id), room.id, draft.name or room.name, room.capacity)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Otaq adı yazılmadı.")
    return _done(f"Otaq adı {draft.name} oldu.", f"/courses/{int(draft.course_id)}?tab=exam-sales", "Oturacaq")


async def try_session_create_command(db, user, text):
    prefix = "sessadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"sessiya", norm) and re.search(r"yarat", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Sessiyanı menecer və ya administrator yarada bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sessiya yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_session(db, user, pending)
    draft = pending or RestDraft()
    if user.role != UserRole.ADMIN:
        ask = await _need_course(db, user, draft, text, prefix, "Hansı kurs üçün sessiya yaradaq?")
        if ask:
            return ask
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Sessiyanın adını yazın.", "Sessiya adı?", ["Ləğv et"])
    if draft.capacity is None:
        grade = _grade_of(norm) or (_num(text) if pending is not None and draft.stage == "grade" else None)
        if grade and 1 <= grade <= 11:
            draft.capacity = grade
        else:
            draft.stage = "grade"
            return _ask(prefix, draft, "Hansı sinif üçün? 1–11.", "Sinif?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.capacity}-ci sinif üçün sessiya yaradılsın?", "Sessiyanı yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_session(db, user, draft: RestDraft):
    from app.routers.exam_sessions import create_session
    from app.schemas.exam_sessions import ExamSessionCreate, SessionGradeSpec

    try:
        payload = ExamSessionCreate(
            title=(draft.name or "").strip(),
            course_id=draft.course_id,
            grades=[SessionGradeSpec(grade_level=int(draft.capacity), language_section="az")],
        )
        out = await create_session(payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Sessiya yaradılmadı.")
    return _done(f"{out.session.title} sessiyası yaradıldı.", "/exams", "İmtahanlar")


async def try_exam_delete_command(db, user, text):
    prefix = "examdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"imtahan", norm) and re.search(r"\bsil", norm)):
        return None
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="İmtahan silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_exam_del(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanı silək?")
    if ask:
        return ask
    draft.stage = "confirm"
    draft.name = exam.title
    return _ask(prefix, draft, f"{exam.title} silinsin?", "İmtahanı silim?", ["Bəli, sil", "Ləğv et"])


async def _write_exam_del(db, user, draft: RestDraft):
    from app.deps import ensure_exam_write
    from app.services.exam_delete import delete_block_reason, purge_exams
    from sqlalchemy.exc import IntegrityError

    try:
        await ensure_exam_write(int(draft.exam_id), user, db)
        await purge_exams(db, [int(draft.exam_id)])
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "İmtahan silinmedi.")
    except IntegrityError:
        await db.rollback()
        detail = await delete_block_reason(db, [int(draft.exam_id)], "İmtahan silinə bilmədi — əlaqəli qeydlər qalıb.")
        return BrainActionResult(answer=detail, spoken_text=detail)
    return _done(f"{draft.name} silindi.", "/exams", "İmtahanlar")


async def try_booklet_upload_command(db, user, text):
    norm = norm_az(text)
    if not (re.search(r"kitabca", norm) and re.search(r"yukle", norm)):
        return None
    return BrainActionResult(
        answer="Kitabça faylını imtahan səhifəsindən yükləyin. Beyin fayl qəbul etmir.",
        spoken_text="Kitabçanı imtahan səhifəsindən yükləyin.",
        navigate_to="/exams",
        navigate_label="İmtahanlar",
    )


async def try_scan_student_command(db, user, text):
    prefix = "scanstu:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"skan", norm) and re.search(r"sagird", norm)):
        return None
    if user.role not in _STAFF:
        return BrainActionResult(answer="Skan şagirdini işçi bağlaya bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Şagird bağlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_scan_student(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın skanına şagird bağlayaq?")
    if ask:
        return ask
    if draft.order_id is None:
        rows = list(
            (
                await db.scalars(
                    select(ScanResult)
                    .join(ScanSession, ScanResult.session_id == ScanSession.id)
                    .where(ScanSession.exam_id == exam.id, ScanResult.student_id.is_(None))
                    .order_by(ScanResult.id)
                )
            ).all()
        )
        if not rows:
            return BrainActionResult(answer="Şagirdi olmayan skan nəticəsi yoxdur.", spoken_text="Boş skan yoxdur.")
        draft.order_id = rows[0].id
    if draft.student_id is None:
        if pending is not None and draft.stage == "student":
            students = list((await db.scalars(select(Student).where(Student.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
            if len(students) == 1:
                draft.student_id = students[0].id
                draft.name = students[0].full_name
        if draft.student_id is None:
            draft.stage = "student"
            return _ask(prefix, draft, "Hansı şagirdi bağlayaq? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Skan nəticəsi {draft.name} adına bağlansın?", "Şagirdi bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_scan_student(db, user, draft: RestDraft):
    from app.routers.scans import assign_student_to_result
    from app.schemas.scans import AssignStudentRequest

    try:
        await assign_student_to_result(int(draft.order_id), AssignStudentRequest(student_id=int(draft.student_id)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Şagird bağlanmadı.")
    return _done(f"Skan {draft.name} adına bağlandı.", f"/scan?exam={int(draft.exam_id)}", "Skan")


async def try_cert_program_command(db, user, text):
    prefix = "certprog:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"sertifikat", norm) and re.search(r"proqram", norm) and re.search(r"yarat", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "certificates"):
        return BrainActionResult(answer="Sertifikat proqramını icazəsi olan işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Proqram yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_cert_program(db, user, pending)
    draft = pending or RestDraft()
    if user.role != UserRole.ADMIN:
        ask = await _need_course(db, user, draft, text, prefix, "Hansı kurs üçün proqram yaradaq?")
        if ask:
            return ask
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Proqramın adını yazın.", "Proqram adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» sertifikat proqramı yaradılsın?", "Proqramı yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_cert_program(db, user, draft: RestDraft):
    from app.routers.certificates import ProgramIn, create_program

    try:
        await create_program(ProgramIn(course_id=draft.course_id, name=draft.name or "", rule_type="participation"), user, db)
    except HTTPException as exc:
        return _fail(exc, "Proqram yaradılmadı.")
    return _done(f"{draft.name} proqramı yaradıldı.", "/certificates", "Sertifikatlar")


async def try_cert_revoke_command(db, user, text):
    prefix = "certlegv:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    restore = bool(re.search(r"berpa", norm))
    if pending is None and not (re.search(r"sertifikat", norm) and re.search(r"legv|berpa", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "certificates"):
        return BrainActionResult(answer="Sertifikatı icazəsi olan işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in {"imtina", "dayandir", "yox", "xeyr"}):
        return BrainActionResult(answer="Sertifikat dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli legv et", "beli berpa et", "legv et", "berpa et"):
        return await _write_cert_state(db, user, pending)
    draft = pending or RestDraft(role="restore" if restore else "revoke")
    if draft.student_id is None:
        if pending is not None and draft.stage == "student":
            students = list((await db.scalars(select(Student).where(Student.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
            if len(students) == 1:
                draft.student_id = students[0].id
                draft.name = students[0].full_name
        if draft.student_id is None:
            draft.stage = "student"
            verb = "bərpa" if draft.role == "restore" else "ləğv"
            return _ask(prefix, draft, f"Hansı şagirdin sertifikatını {verb} edək? Adını yazın.", "Şagird adı?", ["Dayandır"])
    draft.stage = "confirm"
    verb = "bərpa olunsun" if draft.role == "restore" else "ləğv olunsun"
    yes = "Bəli, bərpa et" if draft.role == "restore" else "Bəli, ləğv et"
    return _ask(prefix, draft, f"{draft.name} sertifikatı {verb}?", "Təsdiq?", [yes, "Dayandır"])


async def _write_cert_state(db, user, draft: RestDraft):
    from app.routers.certificates import RevokeIn, restore, revoke

    cert = await db.scalar(select(Certificate).where(Certificate.student_id == int(draft.student_id)).order_by(Certificate.id.desc()))
    if cert is None:
        return BrainActionResult(answer="Sertifikat tapılmadı.", spoken_text="Sertifikat yoxdur.")
    try:
        if draft.role == "restore":
            await restore(cert.id, user, db)
            msg = f"{draft.name} sertifikatı bərpa olundu."
        else:
            await revoke(cert.id, RevokeIn(reason="Beyin"), user, db)
            msg = f"{draft.name} sertifikatı ləğv olundu."
    except HTTPException as exc:
        return _fail(exc, "Sertifikat dəyişmədi.")
    return _done(msg, "/certificates", "Sertifikatlar")


async def try_news_publish_command(db, user, text):
    prefix = "newspub:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"xeber|elan", norm) and re.search(r"yayimla", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Xəbər yayımlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yayimla", "yayimla"):
        return await _write_news_pub(db, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ContentPost).where(ContentPost.is_published.is_(False)).order_by(ContentPost.id.desc()).limit(8))).all())
    if draft.order_id is None:
        hits = [r for r in rows if norm_az(r.title) and norm_az(r.title) in norm]
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Yayımlanacaq qaralama yoxdur.", spoken_text="Qaralama yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı xəbəri yayımlayaq?", "Hansı xəbər?", [r.title for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» yayımlansın?", "Xəbəri yayımlayım?", ["Bəli, yayımla", "Ləğv et"])


async def _write_news_pub(db, draft: RestDraft):
    from app.routers.content import _should_send_content_push

    row = await db.get(ContentPost, int(draft.order_id))
    if row is None:
        return BrainActionResult(answer="Xəbər tapılmadı.", spoken_text="Xəbər yoxdur.")
    row.is_published = True
    row.published_at = datetime.utcnow()
    row.updated_at = datetime.utcnow()
    await db.commit()
    if _should_send_content_push(row.kind, None):
        from app.services.notify import enqueue_content_published

        enqueue_content_published(row.id)
    return _done(f"{row.title} yayımlandı.", "/admin/content", "Xəbərlər")


async def try_user_delete_command(db, user, text):
    prefix = "userdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"istifadeci", norm) and re.search(r"\bsil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="İstifadəçi silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_user_del(db, user, pending)
    draft = pending or RestDraft()
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            rows = list((await db.scalars(select(User).where(User.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
            if len(rows) == 1:
                draft.user_id = rows[0].id
                draft.name = rows[0].full_name
        if draft.user_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı istifadəçini silək? Adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} silinsin?", "İstifadəçini silim?", ["Bəli, sil", "Ləğv et"])


async def _write_user_del(db, user, draft: RestDraft):
    from app.routers.users import delete_user

    try:
        await delete_user(int(draft.user_id), user, db)
    except HTTPException as exc:
        return _fail(exc, "İstifadəçi silinmedi.")
    return _done(f"{draft.name} silindi.", "/admin/users", "İstifadəçilər")


async def try_bonus_off_command(db, user, text):
    prefix = "bonusoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"bonus", norm) and re.search(r"bagla|deaktiv", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonusu administrator və ya menecer bağlaya bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Bonus açıq qaldı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_bonus_off(db, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(BonusReward).where(BonusReward.is_active.is_(True)).order_by(BonusReward.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Açıq bonus yoxdur.", spoken_text="Bonus yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bonusu bağlayaq?", "Hansı bonus?", [r.title for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» bağlansın?", "Bonusu bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_bonus_off(db, draft: RestDraft):
    row = await db.get(BonusReward, int(draft.order_id))
    if row is None:
        return BrainActionResult(answer="Bonus tapılmadı.", spoken_text="Bonus yoxdur.")
    row.is_active = False
    await db.commit()
    return _done(f"{row.title} bağlandı.", "/admin/bonuses", "Bonuslar")


async def try_scan_price_command(db, user, text):
    prefix = "scanprc:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"skan", norm) and re.search(r"qiymet", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Skan qiyməti dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_scan_price(db, pending)
    draft = pending or RestDraft()
    from app.routers.settings import KEY_SCAN_PRICE_PER_SHEET_CENTS, _get_setting
    from app.services.course_wallet import cents_to_amount

    raw = await _get_setting(db, KEY_SCAN_PRICE_PER_SHEET_CENTS)
    current = cents_to_amount(int(raw)) if raw and str(raw).isdigit() else 0
    if draft.email is None:
        amount = _amount(text) if pending is not None and draft.stage == "amount" else None
        if amount is not None and amount >= 0:
            draft.email = str(amount)
        else:
            draft.stage = "amount"
            return _ask(prefix, draft, f"İndiki skan qiyməti {current:g} AZN. Yeni qiymət?", "Yeni qiymət?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Skan qiyməti {current:g} → {draft.email} AZN. Dəyişim?", "Qiyməti dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_scan_price(db, draft: RestDraft):
    from app.routers.settings import KEY_SCAN_PRICE_PER_SHEET_CENTS, _set_setting
    from app.services.course_wallet import amount_to_cents

    await _set_setting(db, KEY_SCAN_PRICE_PER_SHEET_CENTS, str(amount_to_cents(float(draft.email or 0))))
    await db.commit()
    return _done(f"Skan qiyməti {draft.email} AZN oldu.", "/admin/settings", "Ayarlar")


async def try_wallet_command(db, user, text):
    prefix = "wallet:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"balans", norm) and re.search(r"duzelt|elave|cix", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Balans dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_wallet(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun balansını düzəldək?")
    if ask:
        return ask
    if draft.email is None:
        amount = _amount(text) if pending is not None and draft.stage == "amount" else None
        if amount:
            if draft.role == "out" and amount > 0:
                amount = -amount
            draft.email = str(amount)
        else:
            draft.role = "out" if re.search(r"cix", norm) else "in"
            draft.stage = "amount"
            return _ask(prefix, draft, "Məbləği yazın. Çıxarış üçün mənfi də olar.", "Məbləğ?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Balans {draft.email} AZN dəyişsin?", "Balansı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_wallet(db, user, draft: RestDraft):
    from app.services.course_wallet import adjust_wallet_balance, amount_to_cents

    cents = amount_to_cents(float(draft.email or 0))
    if cents == 0:
        return BrainActionResult(answer="Məbləğ sıfır ola bilməz.", spoken_text="Məbləğ sıfırdır.")
    await adjust_wallet_balance(db, course_id=int(draft.course_id), amount_cents=cents, created_by=user.id, note="Beyin")
    await db.commit()
    return _done(f"Balans {draft.email} AZN dəyişdi.", f"/courses/{int(draft.course_id)}?tab=finance", "Balans")


async def _named_rows(db, model, course_ids):
    stmt = select(model).order_by(model.id.desc()).limit(20)
    if course_ids is not None and hasattr(model, "course_id"):
        stmt = stmt.where(model.course_id.in_(course_ids))
    return list((await db.scalars(stmt)).all())


async def try_preset_edit_command(db, user, text):
    return await _edit_named(
        db, user, text, "preset", AnswerSheetLayoutPreset, "name",
        r"sablon", "/designer", "Şablon",
    )


async def try_bank_edit_command(db, user, text):
    return await _edit_named(
        db, user, text, "bank", BankQuestion, "stem",
        r"sual\s*baza|bank\s*sual", "/question-bank", "Sual bazası", delete_word="sil", edit_word="deyis|duzelt",
    )


async def try_score_edit_command(db, user, text):
    return await _edit_named(
        db, user, text, "score", ExamScoringProfile, "name",
        r"hesablama|profil", "/scoring-profiles", "Hesablama",
    )


async def _edit_named(db, user, text, kind, model, field, noun, path, label, delete_word="sil", edit_word="deyis|duzelt"):
    prefix = f"{kind}ed:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    deleting = bool(re.search(delete_word, norm))
    editing = bool(re.search(edit_word, norm))
    if pending is None and not (re.search(noun, norm) and (deleting or editing)):
        return None
    if user.role not in _STAFF:
        return BrainActionResult(answer="Bu yazını işçi edə bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Dəyişiklik olmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "beli deyis", "sil", "deyis"):
        return await _write_named(db, user, pending, model, field, path, label)
    draft = pending or RestDraft(role="del" if deleting else "edit")
    courses = await _courses(db, user)
    ids = None if user.role == UserRole.ADMIN else [c.id for c in courses]
    rows = await _named_rows(db, model, ids)
    if kind == "score":
        rows = [r for r in rows if not getattr(r, "is_builtin", False) and getattr(r, "is_active", True)]
    if draft.order_id is None:
        title = lambda r: str(getattr(r, field) or "")
        hits = [r for r in rows if norm_az(title(r)) and norm_az(title(r))[:24] in norm]
        if len(hits) == 1:
            draft.order_id = hits[0].id
            draft.body = title(hits[0])
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = title(rows[0])
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and norm_az(text) in norm_az(title(r))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = title(hits[0])
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Dəyişəcək qeyd yoxdur.", spoken_text="Qeyd yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansını seçək?", "Hansı?", [title(r)[:40] for r in rows[:6]])
    if draft.role != "del" and draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yeni adı və ya mətni yazın.", "Yeni mətn?", ["Ləğv et"])
    draft.stage = "confirm"
    if draft.role == "del":
        return _ask(prefix, draft, f"«{draft.body}» silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])
    return _ask(prefix, draft, f"«{draft.body}» → «{draft.name}». Dəyişim?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_named(db, user, draft: RestDraft, model, field, path, label):
    row = await db.get(model, int(draft.order_id))
    if row is None:
        return BrainActionResult(answer="Qeyd tapılmadı.", spoken_text="Qeyd yoxdur.")
    try:
        if model is AnswerSheetLayoutPreset:
            from app.services.answer_sheet_preset_merge import ensure_preset_library_write

            await ensure_preset_library_write(row, user, db)
        elif model is BankQuestion:
            from app.routers.question_bank import _bank_scope, _scoped_question

            await _scoped_question(db, row.id, await _bank_scope(db, user, row.course_id))
        elif model is ExamScoringProfile:
            from app.routers.exam_scoring_profiles import _owned_profile, _write_scope

            if getattr(row, "is_builtin", False):
                return BrainActionResult(answer="Sistem profili dəyişmir.", spoken_text="Sistem profili.")
            await _owned_profile(db, row.id, await _write_scope(db, user, row.course_id))
        if draft.role == "del":
            if model is AnswerSheetLayoutPreset:
                from app.routers.answer_sheet_presets import delete_answer_sheet_preset

                await delete_answer_sheet_preset(row.id, db, user)
            elif model is BankQuestion:
                from app.routers.question_bank import delete_bank_question

                await delete_bank_question(row.id, db, user)
            elif model is ExamScoringProfile:
                from app.routers.exam_scoring_profiles import delete_scoring_profile

                await delete_scoring_profile(row.id, None, db, user)
            else:
                await db.delete(row)
                await db.commit()
            msg = f"{draft.body} silindi."
        else:
            setattr(row, field, draft.name)
            await db.commit()
            msg = f"{draft.name} yazıldı."
    except HTTPException as exc:
        return _fail(exc, "Yazılmadı.")
    return _done(msg, path, label)


async def try_left_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_application_cancel_command,
        try_ticket_cancel_command,
        try_auto_seat_command,
        try_room_rename_command,
        try_session_create_command,
        try_exam_delete_command,
        try_booklet_upload_command,
        try_scan_student_command,
        try_cert_program_command,
        try_cert_revoke_command,
        try_news_publish_command,
        try_user_delete_command,
        try_bonus_off_command,
        try_scan_price_command,
        try_wallet_command,
        try_preset_edit_command,
        try_bank_edit_command,
        try_score_edit_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
