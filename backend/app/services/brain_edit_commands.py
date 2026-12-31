"""Ümumi beyin: kurs, sessiya və imtahanın təhlükəsiz sahələrini təsdiqdən sonra dəyişir."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamSession, User, UserRole
from app.services.brain_left_commands import _pick_exam
from app.services.brain_rest_commands import RestDraft, _ask, _courses, _done, _fail, _last, _need_course, _yes
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_COURSE = (("name", "Ad", r"\bad"), ("description", "Təsvir", r"tesvir"), ("address", "Ünvan", r"unvan"), ("phone", "Telefon", r"telefon"))
_SESSION = (("title", "Ad", r"\bad"), ("description", "Təsvir", r"tesvir"), ("venue", "Məkan", r"mekan"), ("city", "Şəhər", r"seher"))
_EXAM = (("description", "Təsvir", r"tesvir"), ("duration_minutes", "Müddət", r"muddet"), ("venue", "Məkan", r"mekan"))


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


def _field(fields, text: str) -> str | None:
    norm = norm_az(text)
    hits = [key for key, _label, pat in fields if re.search(pat, norm)]
    return hits[0] if len(hits) == 1 else None


def _label(fields, key: str) -> str:
    return next(label for item, label, _pat in fields if item == key)


def _value(field: str, text: str) -> str | None:
    raw = " ".join(text.strip().split())
    if not raw:
        return None
    if field == "duration_minutes":
        hit = re.search(r"\b(\d{1,3})\b", raw)
        if not hit:
            return None
        minutes = int(hit.group(1))
        return str(minutes) if 1 <= minutes <= 600 else None
    if field == "phone":
        return raw[:64]
    if field in {"name", "title", "venue", "city"}:
        return raw[:255]
    if field == "address":
        return raw[:512]
    return raw[:500]


async def _sessions(db, user) -> list[ExamSession]:
    rows = list((await db.scalars(select(ExamSession).order_by(ExamSession.id.desc()).limit(20))).all())
    if user.role == UserRole.ADMIN:
        return rows
    ids = {c.id for c in await _courses(db, user)}
    return [r for r in rows if r.course_id in ids or r.created_by_id == user.id]


async def try_course_edit_command(db, user, text):
    prefix = "courseedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bkurs", norm) and re.search(r"redakte|deyis", norm) and not re.search(r"\bsil|menyu|yarat", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Kursu kurs işçisi redaktə edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_course(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = _field(_COURSE, text)
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursu redaktə edək?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    if course is None:
        return BrainActionResult(answer="Kurs tapılmadı.", spoken_text="Kurs tapılmadı.")
    draft.name = course.name
    if draft.role is None:
        key = _field(_COURSE, text)
        if key:
            draft.role = key
        else:
            draft.stage = "field"
            return _ask(prefix, draft, "Hansı sahə dəyişsin?", "Hansı sahə?", [label for _k, label, _p in _COURSE])
    if draft.body is None:
        value = _value(draft.role, text) if pending is not None and draft.stage == "value" else None
        if value:
            draft.body = value
        else:
            draft.stage = "value"
            return _ask(prefix, draft, f"{draft.name}: yeni {_label(_COURSE, draft.role).lower()} yazın.", "Yeni dəyər?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {_label(_COURSE, draft.role)} {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_course(db, user, draft: RestDraft):
    from app.routers.courses import update_course
    from app.schemas.courses import CourseUpdate

    try:
        await update_course(int(draft.course_id), CourseUpdate(**{draft.role: draft.body}), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs dəyişmədi.")
    return _done(f"{draft.name}: {_label(_COURSE, draft.role or 'name')} dəyişdi.", f"/courses/{draft.course_id}", "Kurs")


async def try_session_edit_command(db, user, text):
    prefix = "sessedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"redakte|deyis", norm) and not re.search(r"\bsil|yarat", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sessiya dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_session(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = _field(_SESSION, text)
    rows = await _sessions(db, user)
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        elif pending is not None and draft.stage == "who":
            hits = [r for r in rows if norm_az(text) and (norm_az(text) in norm_az(r.title) or text.strip() == f"{r.title} №{r.id}")]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Sessiya tapılmadı.", spoken_text="Sessiya yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı sessiyanı redaktə edək?", "Hansı sessiya?", [f"{r.title} №{r.id}" for r in rows[:6]])
    if draft.role is None:
        key = _field(_SESSION, text)
        if key:
            draft.role = key
        else:
            draft.stage = "field"
            return _ask(prefix, draft, "Hansı sahə dəyişsin?", "Hansı sahə?", [label for _k, label, _p in _SESSION])
    if draft.body is None:
        value = _value("title" if draft.role == "title" else draft.role, text) if pending is not None and draft.stage == "value" else None
        if value:
            draft.body = value
        else:
            draft.stage = "value"
            return _ask(prefix, draft, f"{draft.name}: yeni {_label(_SESSION, draft.role).lower()} yazın.", "Yeni dəyər?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {_label(_SESSION, draft.role)} {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_session(db, user, draft: RestDraft):
    from app.routers.exam_sessions import update_session
    from app.schemas.exam_sessions import ExamSessionUpdate

    try:
        await update_session(int(draft.order_id), ExamSessionUpdate(**{draft.role: draft.body}), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sessiya dəyişmədi.")
    return _done(f"{draft.name}: {_label(_SESSION, draft.role or 'title')} dəyişdi.", "/exams", "Sessiyalar")


async def try_exam_edit_command(db, user, text):
    prefix = "examedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan", norm) and re.search(r"redakte|melumat|tesvir|muddet|mekan", norm) and re.search(r"deyis|redakte", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_exam(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = _field(_EXAM, text)
    exam, ask = await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanı redaktə edək?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.role is None:
        key = _field(_EXAM, text)
        if key:
            draft.role = key
        else:
            draft.stage = "field"
            return _ask(prefix, draft, "Hansı sahə dəyişsin?", "Hansı sahə?", [label for _k, label, _p in _EXAM])
    if draft.body is None:
        value = _value(draft.role, text) if pending is not None and draft.stage == "value" else None
        if value:
            draft.body = value
        else:
            draft.stage = "value"
            hint = "Müddəti dəqiqə ilə yazın." if draft.role == "duration_minutes" else f"Yeni {_label(_EXAM, draft.role).lower()} yazın."
            return _ask(prefix, draft, hint, "Yeni dəyər?", ["Ləğv et"])
    shown = f"{draft.body} dəqiqə" if draft.role == "duration_minutes" else draft.body
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {_label(_EXAM, draft.role)} {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_exam(db, user, draft: RestDraft):
    from app.routers.exams import update_exam
    from app.schemas.exams import ExamUpdate

    value: str | int | None = int(draft.body) if draft.role == "duration_minutes" else draft.body
    try:
        await update_exam(int(draft.exam_id), ExamUpdate(**{draft.role: value}), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan dəyişmədi.")
    return _done(f"{draft.name}: {_label(_EXAM, draft.role or 'description')} dəyişdi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_edit_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (try_course_edit_command, try_session_edit_command, try_exam_edit_command):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
