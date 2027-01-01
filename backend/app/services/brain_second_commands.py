"""Ümumi beyin: ikinci növbə — şifrə, silmə, imtahan adı."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CertificateProgram, ContentPost, ExamSession, Student, User, UserRole
from app.services.brain_left_commands import _pick_exam
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _courses, _done, _fail, _last, _menu, _need_course, _yes
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


async def _student_by_name(db, text: str) -> Student | None:
    rows = list((await db.scalars(select(Student).where(Student.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
    return rows[0] if len(rows) == 1 else None


async def _user_by_name(db, text: str) -> User | None:
    rows = list(
        (
            await db.scalars(
                select(User).where(User.full_name.ilike(f"%{text.strip()}%"), User.deleted_at.is_(None), User.role != UserRole.STUDENT).limit(6)
            )
        ).all()
    )
    return rows[0] if len(rows) == 1 else None


def _take_password(draft: RestDraft, pending, text: str) -> BrainActionResult | None:
    raw = text.strip()
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
            return None
        retry = pending is not None and draft.stage == "password"
        draft.stage = "password"
        hint = "Şifrə ən azı 6 simvol olmalıdır." if retry else "Yeni şifrəni yazın. Ən azı 6 simvol."
        return BrainActionResult(answer=hint, spoken_text="Yeni şifrə?", cards=[{"kind": "reply", "title": "Ləğv et", "subtitle": "Ləğv et"}])
    return None


async def try_student_password_command(db, user, text):
    prefix = "stupw:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsagird", norm) and re.search(r"\bsifre", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şagird şifrəsi dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_student_password(db, user, pending)
    draft = pending or RestDraft()
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, text)
            if hit is not None:
                draft.student_id = hit.id
                draft.body = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdin şifrəsini dəyişək? Adını yazın.", "Şagird adı?", ["Ləğv et"])
        login = await db.scalar(select(User.id).where(User.linked_student_id == int(draft.student_id)))
        if login is None:
            return BrainActionResult(answer="Kabinet hesabı yoxdur.", spoken_text="Kabinet yoxdur.")
    blocked = _take_password(draft, pending, text)
    if blocked:
        return _ask(prefix, draft, blocked.answer, blocked.spoken_text, ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} şagirdinin şifrəsi dəyişsin?", "Şifrəni dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_student_password(db, user, draft: RestDraft):
    from app.routers.students_admin import admin_reset_student_password
    from app.schemas.courses import StudentPasswordReset

    try:
        await admin_reset_student_password(int(draft.student_id), StudentPasswordReset(password=draft.password or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Şifrə dəyişmədi.")
    return _done(f"{draft.body} şagirdinin şifrəsi dəyişdi.", "/students", "Şagirdlər")


async def try_user_password_command(db, user, text):
    prefix = "userpw:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"istifadeci", norm) and re.search(r"\bsifre", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="İstifadəçi şifrəsi dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_user_password(db, user, pending)
    draft = pending or RestDraft()
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _user_by_name(db, text)
            if hit is not None:
                draft.user_id = hit.id
                draft.body = hit.full_name
        if draft.user_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı istifadəçinin şifrəsini dəyişək? Adını yazın.", "İstifadəçi adı?", ["Ləğv et"])
    blocked = _take_password(draft, pending, text)
    if blocked:
        return _ask(prefix, draft, blocked.answer, blocked.spoken_text, ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} üçün şifrə dəyişsin?", "Şifrəni dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_user_password(db, user, draft: RestDraft):
    from app.routers.users import set_user_password
    from app.schemas.users_admin import AdminUserPasswordSet

    try:
        await set_user_password(int(draft.user_id), AdminUserPasswordSet(password=draft.password or ""), user, db)
    except HTTPException as exc:
        return _fail(exc, "Şifrə dəyişmədi.")
    return _done(f"{draft.body} şifrəsi dəyişdi.", "/admin/users", "İstifadəçilər")


async def try_exam_title_command(db, user, text):
    prefix = "examname:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"imtahan", norm) and re.search(r"\b(ad|basliq)", norm) and re.search(r"deyis", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan adı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_exam_title(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanın adını dəyişək?")
    if ask:
        return ask
    draft.body = exam.title
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"{draft.body}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» adı {draft.name} olsun?", "Adı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_exam_title(db, user, draft: RestDraft):
    from app.routers.exams import update_exam
    from app.schemas.exams import ExamUpdate

    try:
        await update_exam(int(draft.exam_id), ExamUpdate(title=draft.name), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan adı dəyişmədi.")
    return _done(f"İmtahan adı {draft.name} oldu.", f"/exams", "İmtahanlar")


async def _pick_session(db, user, draft, text, prefix):
    rows = list((await db.scalars(select(ExamSession).order_by(ExamSession.id.desc()).limit(20))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.created_by_id == user.id]
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = rows[0].title
        elif pending_text := (text if draft.stage == "who" else ""):
            hits = [r for r in rows if norm_az(pending_text) and norm_az(pending_text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Silinəcək sessiya yoxdur.", spoken_text="Sessiya yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı sessiyanı silək?", "Hansı sessiya?", [r.title for r in rows[:6]])
    return None


async def try_course_delete_command(db, user, text):
    prefix = "coursedel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bkurs", norm) and re.search(r"\bsil", norm) and not re.search(r"kart", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Kursu administrator və ya menecer silə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_course_del(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursu silək?")
    if ask:
        return ask
    course = next((c for c in await _courses(db, user) if c.id == draft.course_id), None)
    draft.body = course.name if course else "Kurs"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} silinsin?", "Kursu silim?", ["Bəli, sil", "Ləğv et"])


async def _write_course_del(db, user, draft: RestDraft):
    from app.routers.courses import delete_course

    try:
        await delete_course(int(draft.course_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs silinmedi.")
    return _done(f"{draft.body} silindi.", "/courses", "Kurslar")


async def try_session_delete_command(db, user, text):
    prefix = "sessdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"sessiya", norm) and re.search(r"\bsil", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sessiya silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_session_del(db, user, pending)
    draft = pending or RestDraft()
    ask = await _pick_session(db, user, draft, text if pending is not None else "", prefix)
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» sessiyası silinsin?", "Sessiyanı silim?", ["Bəli, sil", "Ləğv et"])


async def _write_session_del(db, user, draft: RestDraft):
    from app.routers.exam_sessions import delete_session

    try:
        await delete_session(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sessiya silinmedi.")
    return _done(f"{draft.body} sessiyası silindi.", "/exams", "İmtahanlar")


async def try_cert_program_delete_command(db, user, text):
    prefix = "certpdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"sertifikat", norm) and re.search(r"proqram", norm) and re.search(r"\bsil", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "certificates"):
        return BrainActionResult(answer="Sertifikat proqramını icazəsi olan işçi silə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Proqram silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_cert_del(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(CertificateProgram).order_by(CertificateProgram.id.desc()).limit(20))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids]
    if draft.program_id is None:
        if len(rows) == 1:
            draft.program_id = rows[0].id
            draft.body = rows[0].name
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and norm_az(text) in norm_az(r.name)]
            if len(hits) == 1:
                draft.program_id = hits[0].id
                draft.body = hits[0].name
        if draft.program_id is None:
            if not rows:
                return BrainActionResult(answer="Silinəcək proqram yoxdur.", spoken_text="Proqram yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı proqramı silək?", "Hansı proqram?", [r.name for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» proqramı silinsin?", "Proqramı silim?", ["Bəli, sil", "Ləğv et"])


async def _write_cert_del(db, user, draft: RestDraft):
    from app.routers.certificates import delete_program

    try:
        out = await delete_program(int(draft.program_id), user, db)
    except HTTPException as exc:
        return _fail(exc, "Proqram silinmedi.")
    msg = out.get("message") if isinstance(out, dict) else None
    return _done(msg or f"{draft.body} silindi.", "/certificates", "Sertifikatlar")


async def try_news_delete_command(db, user, text):
    prefix = "newsdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"xeber|elan", norm) and re.search(r"\bsil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Xəbər silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_news_del(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(ContentPost).order_by(ContentPost.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = rows[0].title
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Silinəcək xəbər yoxdur.", spoken_text="Xəbər yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı xəbəri silək?", "Hansı xəbər?", [r.title for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.body}» silinsin?", "Xəbəri silim?", ["Bəli, sil", "Ləğv et"])


async def _write_news_del(db, user, draft: RestDraft):
    from app.routers.content import admin_delete_content

    try:
        await admin_delete_content(int(draft.order_id), user, db)
    except HTTPException as exc:
        return _fail(exc, "Xəbər silinmedi.")
    return _done(f"{draft.body} silindi.", "/admin/content", "Xəbərlər")


async def try_second_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_student_password_command,
        try_user_password_command,
        try_exam_title_command,
        try_course_delete_command,
        try_session_delete_command,
        try_cert_program_delete_command,
        try_news_delete_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
