"""Ümumi beyin: qalan imtahan, sessiya, kurs, şagird və kataloq yazıları — təsdiqdən sonra."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Area,
    BookletCatalogItem,
    Course,
    Exam,
    ExamSession,
    ExamTopicPack,
    Region,
    User,
    UserRole,
)
from app.services.brain_exam_time_command import _parse_baku
from app.services.brain_first_commands import _student_by_name
from app.services.brain_left_commands import _pick_exam
from app.services.brain_rest_commands import RestDraft, _admin_only, _ask, _courses, _done, _fail, _last, _need_course, _yes
from app.services.datetime_utils import as_utc_naive, format_baku
from app.services.online_exam import is_online_exam
from app.services.voice_brain_tools import BrainActionResult, norm_az

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_EXAM = (
    ("city", "Şəhər", r"seher"),
    ("question_count", "Sual sayı", r"sual say"),
    ("options_per_question", "Variant sayı", r"variant"),
    ("columns_count", "Sütun sayı", r"sutun"),
    ("seat_quota", "Yer limiti", r"yer limit|limit"),
    ("max_leave_count", "Tərk sayı", r"terk"),
    ("max_attempts", "Cəhd sayı", r"cehd"),
    ("shuffle_questions", "Sualları qarışdır", r"qarisdir"),
    ("is_active", "Aktivlik", r"aktiv|deaktiv|bagla"),
)
_INT = {
    "question_count": (1, 200),
    "options_per_question": (2, 5),
    "columns_count": (1, 4),
    "seat_quota": (1, 100000),
    "max_leave_count": (0, 50),
    "max_attempts": (1, 10),
}


def _stop(pending, norm: str) -> bool:
    return pending is not None and (norm in _CANCEL or norm.startswith("legv") or norm.startswith("dayandir"))


def _field(fields, text: str) -> str | None:
    norm = norm_az(text)
    hits = [key for key, _label, pat in fields if re.search(pat, norm)]
    return hits[0] if len(hits) == 1 else None


def _label(fields, key: str) -> str:
    return next(label for item, label, _pat in fields if item == key)


def _email(text: str) -> str | None:
    hit = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    return hit.group(0) if hit else None


def _int(field: str, text: str) -> str | None:
    hit = re.search(r"\b(\d{1,6})\b", text)
    if not hit or field not in _INT:
        return None
    value = int(hit.group(1))
    low, high = _INT[field]
    return str(value) if low <= value <= high else None


def _bool(text: str) -> str | None:
    norm = norm_az(text)
    if re.search(r"\b(beli|he|aciq|aktiv|qarisdir)\b", norm) and not re.search(r"deaktiv|bagla|xeyr|yox", norm):
        return "1"
    if re.search(r"\b(xeyr|yox|bagli|deaktiv)\b", norm):
        return "0"
    return None


async def _sessions(db, user, platform_only: bool = False) -> list[ExamSession]:
    rows = list((await db.scalars(select(ExamSession).order_by(ExamSession.id.desc()).limit(20))).all())
    if platform_only:
        rows = [r for r in rows if r.course_id is None]
    if user.role == UserRole.ADMIN:
        return rows
    ids = {c.id for c in await _courses(db, user)}
    return [r for r in rows if r.course_id in ids or r.created_by_id == user.id]


async def _pick_session(db, user, draft, text, prefix, question, platform_only=False):
    rows = await _sessions(db, user, platform_only)
    if draft.order_id is None:
        if len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        elif text:
            hits = [r for r in rows if text.strip() == f"{r.title} №{r.id}" or (norm_az(text) and norm_az(text) in norm_az(r.title))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None:
            if not rows:
                return None, BrainActionResult(answer="Sessiya tapılmadı.", spoken_text="Sessiya yoxdur.")
            draft.stage = "who"
            return None, _ask(prefix, draft, question, "Hansı sessiya?", [f"{r.title} №{r.id}" for r in rows[:6]])
    session = await db.get(ExamSession, int(draft.order_id))
    if session is None:
        return None, BrainActionResult(answer="Sessiya tapılmadı.", spoken_text="Sessiya tapılmadı.")
    draft.name = session.title
    return session, None


async def try_exam_more_command(db, user, text):
    prefix = "exammore:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    field = _field(_EXAM, text)
    if field is None and re.search(r"imtahan", norm) and re.search(r"\b(bagla|ac|deaktiv|aktiv et)\b", norm) and not re.search(r"sual|seher|variant|sutun|limit|terk|cehd|qarisdir", norm):
        field = "is_active"
    start = re.search(r"imtahan", norm) and field and re.search(r"deyis|et|bagla|ac|qarisdir", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_exam_more(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = field or _field(_EXAM, text)
        if draft.role is None and re.search(r"\b(bagla|ac|deaktiv|aktiv)\b", norm):
            draft.role = "is_active"
        if draft.role == "is_active":
            draft.body = "0" if re.search(r"deaktiv|bagla", norm) else "1"
    exam, ask = await _pick_exam_any(db, user, draft, text, prefix)
    if ask:
        return ask
    draft.name = exam.title
    if draft.role in {"max_leave_count", "max_attempts", "shuffle_questions"} and not is_online_exam(exam):
        return BrainActionResult(answer="Bu ayar yalnız onlayn imtahandadır.", spoken_text="Onlayn deyil.")
    if draft.role is None:
        draft.stage = "field"
        return _ask(prefix, draft, "Hansı sahə dəyişsin?", "Hansı sahə?", [label for _k, label, _p in _EXAM])
    if draft.body is None:
        raw = text if pending is not None and draft.stage == "value" else ""
        if draft.role in _INT:
            draft.body = _int(draft.role, raw) if raw else None
        elif draft.role in {"shuffle_questions", "is_active"}:
            draft.body = _bool(raw) if raw else None
        elif raw:
            draft.body = " ".join(raw.split())[:128]
        if not draft.body:
            draft.stage = "value"
            hint = "Bəli və ya xeyr yazın." if draft.role in {"shuffle_questions", "is_active"} else f"Yeni {_label(_EXAM, draft.role).lower()} yazın."
            return _ask(prefix, draft, f"{draft.name}: {hint}", "Yeni dəyər?", ["Ləğv et"])
    shown = {"1": "bəli", "0": "xeyr"}.get(draft.body, draft.body) if draft.role in {"shuffle_questions", "is_active"} else draft.body
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {_label(_EXAM, draft.role)} {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _pick_exam_any(db, user, draft, text, prefix):
    if draft.role != "is_active":
        return await _pick_exam(db, user, draft, text, prefix, "Hansı imtahanı dəyişək?")
    exams = list((await db.scalars(select(Exam).order_by(Exam.id.desc()).limit(40))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        exams = [ex for ex in exams if ex.course_id in ids or ex.created_by_id == user.id]
    if draft.exam_id is None:
        hits = [ex for ex in exams if text.strip() == f"{ex.title} №{ex.id}"]
        if len(hits) == 1:
            draft.exam_id = hits[0].id
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return None, _ask(prefix, draft, "Hansı imtahanın aktivliyini dəyişək?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in exams[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return None, BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    return exam, None


async def _write_exam_more(db, user, draft: RestDraft):
    from app.routers.exams import update_exam
    from app.schemas.exams import ExamUpdate

    value: str | int | bool | None = draft.body
    if draft.role in _INT:
        value = int(draft.body or 0)
    elif draft.role in {"shuffle_questions", "is_active"}:
        value = draft.body == "1"
    try:
        await update_exam(int(draft.exam_id), ExamUpdate(**{draft.role: value}), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan dəyişmədi.")
    return _done(f"{draft.name}: {_label(_EXAM, draft.role or 'city')} dəyişdi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_session_more_command(db, user, text):
    prefix = "sessmore:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"tarix|vaxt|aktiv|deaktiv|bagla|\bac\b", norm) and not re.search(r"\bkurs", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Sessiya dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_session_more(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        if re.search(r"tarix|vaxt", norm):
            draft.role = "scheduled_at"
        else:
            draft.role = "is_active"
            draft.body = "0" if re.search(r"deaktiv|bagla", norm) else "1"
    session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyanı dəyişək?")
    if ask:
        return ask
    if draft.role == "scheduled_at" and draft.body is None:
        parsed = _parse_baku(text) if pending is not None and draft.stage == "value" else None
        if parsed is None:
            draft.stage = "value"
            current = format_baku(session.scheduled_at) if session.scheduled_at else "yoxdur"
            return _ask(prefix, draft, f"{draft.name}: indi {current}. Yeni tarixi yazın, məsələn 15.01.2027 10:00.", "Yeni tarix?", ["Ləğv et"])
        draft.body = parsed.isoformat()
    if draft.role == "scheduled_at":
        parsed = _parse_baku(draft.body or "")
        shown = format_baku(as_utc_naive(parsed)) if parsed else draft.body
    else:
        shown = "aktiv" if draft.body == "1" else "deaktiv"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {'tarix' if draft.role == 'scheduled_at' else 'aktivlik'} {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_session_more(db, user, draft: RestDraft):
    from app.routers.exam_sessions import update_session
    from app.schemas.exam_sessions import ExamSessionUpdate

    if draft.role == "scheduled_at":
        parsed = _parse_baku(draft.body or "")
        payload = ExamSessionUpdate(scheduled_at=parsed)
    else:
        payload = ExamSessionUpdate(is_active=draft.body == "1")
    try:
        await update_session(int(draft.order_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Sessiya dəyişmədi.")
    return _done(f"{draft.name} dəyişdi.", "/exams", "Sessiyalar")


async def try_session_bind_command(db, user, text):
    prefix = "sessbind:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"kurs", norm) and re.search(r"bagla|elave", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs bağlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_bind(db, user, pending)
    draft = pending or RestDraft()
    _session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyaya kurs bağlayaq?", True)
    if ask:
        return ask
    if draft.course_id is None:
        need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursu bağlayaq?")
        if need:
            return need
    course = await db.get(Course, int(draft.course_id))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} sessiyasına {course.name if course else 'kurs'} bağlansın?", "Bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_bind(db, user, draft: RestDraft):
    from app.routers.exam_sessions import SessionCourseIn, get_session_courses, put_session_courses

    try:
        current = await get_session_courses(int(draft.order_id), db, user)
        payload = [
            SessionCourseIn(
                course_id=row.course_id,
                per_ticket_amount=row.per_ticket_amount,
                per_scan_amount=row.per_scan_amount,
                effective_mode=row.effective_mode,
                check_enabled=row.check_enabled,
            )
            for row in current
        ]
        if not any(row.course_id == int(draft.course_id) for row in payload):
            payload.append(SessionCourseIn(course_id=int(draft.course_id)))
        await put_session_courses(int(draft.order_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs bağlanmadı.")
    return _done(f"{draft.name}: kurs bağlandı.", "/exams", "Sessiyalar")


async def try_course_more_command(db, user, text):
    prefix = "coursemore:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bkurs", norm) and re.search(r"e\s*poct|email|xerite|bolge|erazi|koordinat", norm) and re.search(r"deyis", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Kursu kurs işçisi redaktə edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_course_more(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        if re.search(r"e\s*poct|email", norm):
            draft.role = "email"
        elif re.search(r"xerite", norm):
            draft.role = "map_url"
        elif re.search(r"koordinat", norm):
            draft.role = "coords"
        elif re.search(r"erazi", norm):
            draft.role = "area_id"
        else:
            draft.role = "region_id"
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursu dəyişək?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    draft.name = course.name if course else "Kurs"
    if draft.body is None:
        raw = text.strip() if pending is not None and draft.stage == "value" else ""
        if draft.role == "email":
            draft.body = _email(raw)
        elif draft.role == "map_url" and raw:
            draft.body = raw[:1024]
        elif draft.role == "region_id" and raw:
            region = await _region(db, raw)
            draft.body = str(region.id) if region else None
            draft.email = region.name if region else None
        elif draft.role == "area_id" and raw:
            area = await _area(db, course, raw)
            draft.body = str(area.id) if area else None
            draft.email = area.name if area else None
        elif draft.role == "coords" and raw:
            draft.body = _coords(raw)
        if not draft.body:
            draft.stage = "value"
            ask = "Bölgə adını yazın." if draft.role == "region_id" else "Ərazi adını yazın." if draft.role == "area_id" else "Enlik və uzunluğu yazın, məsələn 40.40 49.86." if draft.role == "coords" else "Yeni dəyəri yazın."
            return _ask(prefix, draft, f"{draft.name}: {ask}", "Yeni dəyər?", ["Ləğv et"])
    shown = draft.email or draft.body
    label = {"email": "E-poçt", "map_url": "Xəritə linki", "region_id": "Bölgə", "area_id": "Ərazi", "coords": "Koordinat"}[draft.role]
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {label} {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _region(db, text: str) -> Region | None:
    rows = list((await db.scalars(select(Region).where(Region.is_active.is_(True)))).all())
    hits = [r for r in rows if text.strip() == f"{r.name} №{r.id}" or (norm_az(text) and norm_az(r.name) in norm_az(text))]
    return hits[0] if len(hits) == 1 else None


async def _area(db, course: Course | None, text: str) -> Area | None:
    stmt = select(Area).where(Area.is_active.is_(True))
    if course is not None and course.region_id:
        stmt = stmt.where(Area.region_id == course.region_id)
    rows = list((await db.scalars(stmt)).all())
    hits = [r for r in rows if text.strip() == f"{r.name} №{r.id}" or (norm_az(text) and norm_az(r.name) in norm_az(text))]
    return hits[0] if len(hits) == 1 else None


def _coords(text: str) -> str | None:
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", text.replace(",", "."))
    if len(nums) != 2:
        return None
    lat, lon = float(nums[0]), float(nums[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return f"{lat},{lon}"


async def _write_course_more(db, user, draft: RestDraft):
    from app.routers.courses import CourseCoordinates, set_course_coordinates, update_course
    from app.schemas.courses import CourseUpdate

    try:
        if draft.role == "coords":
            lat, lon = (draft.body or "").split(",", 1)
            await set_course_coordinates(int(draft.course_id), CourseCoordinates(latitude=float(lat), longitude=float(lon)), db, user)
        else:
            value: str | int | None = int(draft.body) if draft.role in {"region_id", "area_id"} else draft.body
            await update_course(int(draft.course_id), CourseUpdate(**{draft.role: value}), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs dəyişmədi.")
    return _done(f"{draft.name} dəyişdi.", f"/courses/{draft.course_id}", "Kurs")


async def try_course_manager_command(db, user, text):
    prefix = "coursemgr:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bkurs", norm) and re.search(r"menecer", norm) and re.search(r"deyis", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Menecer dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_manager(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun menecerini dəyişək?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    draft.name = course.name if course else "Kurs"
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            manager = await _manager(db, text)
            if manager:
                draft.user_id = manager.id
                draft.body = manager.full_name
        if draft.user_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Yeni menecerin adını və ya e-poçtunu yazın.", "Menecer?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: menecer {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _manager(db, text: str) -> User | None:
    email = _email(text)
    stmt = select(User).where(User.role == UserRole.MANAGER)
    if email:
        return await db.scalar(stmt.where(User.email == email))
    rows = list((await db.scalars(stmt.where(User.full_name.ilike(f"%{text.strip()}%")).limit(4))).all())
    return rows[0] if len(rows) == 1 else None


async def _write_manager(db, user, draft: RestDraft):
    from app.routers.courses import update_course
    from app.schemas.courses import CourseUpdate

    try:
        await update_course(int(draft.course_id), CourseUpdate(manager_id=int(draft.user_id)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Menecer dəyişmədi.")
    return _done(f"{draft.name}: menecer dəyişdi.", f"/courses/{draft.course_id}", "Kurs")


async def try_course_active_command(db, user, text):
    prefix = "courseoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bkurs", norm) and re.search(r"\b(bagla|ac|deaktiv|aktiv)", norm) and not re.search(r"\bsil|menyu|sessiya", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Kursu administrator və ya menecer bağlaya bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis", "beli bagla", "bagla"):
        return await _write_course_active(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        draft.body = "0" if re.search(r"bagla|deaktiv", norm) else "1"
    if draft.course_id is None:
        rows = list((await db.scalars(select(Course).order_by(Course.id.desc()).limit(40))).all())
        if user.role != UserRole.ADMIN:
            rows = [c for c in rows if c.manager_id == user.id]
        if draft.body == "0":
            rows = [c for c in rows if c.is_active]
        picked = [c for c in rows if text.strip() == f"{c.name} №{c.id}" or (norm_az(c.name) and norm_az(c.name) in norm)]
        if len(picked) == 1:
            draft.course_id = picked[0].id
            draft.name = picked[0].name
        elif len(rows) == 1:
            draft.course_id = rows[0].id
            draft.name = rows[0].name
        else:
            draft.stage = "course"
            return _ask(prefix, draft, "Hansı kurs?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in rows[:6]])
    draft.stage = "confirm"
    verb = "bağlansın" if draft.body == "0" else "açılsın"
    return _ask(prefix, draft, f"{draft.name} {verb}?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_course_active(db, user, draft: RestDraft):
    from app.routers.courses import update_course
    from app.schemas.courses import CourseUpdate

    try:
        await update_course(int(draft.course_id), CourseUpdate(is_active=draft.body == "1"), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs dəyişmədi.")
    return _done(f"{draft.name} {'bağlandı' if draft.body == '0' else 'açıldı'}.", "/courses", "Kurslar")


async def try_student_delete_command(db, user, text):
    prefix = "studel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsagird", norm) and re.search(r"\bsil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Şagird silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_student_del(db, user, pending)
    draft = pending or RestDraft()
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, text)
            if hit:
                draft.student_id = hit.id
                draft.name = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdi silək? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} silinsin?", "Şagirdi silim?", ["Bəli, sil", "Ləğv et"])


async def _write_student_del(db, user, draft: RestDraft):
    from app.routers.students_admin import admin_delete_student

    try:
        await admin_delete_student(int(draft.student_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Şagird silinmedi.")
    return _done(f"{draft.name} silindi.", "/students", "Şagirdlər")


async def try_student_login_command(db, user, text):
    prefix = "stulogin:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kabinet", norm) and re.search(r"\bac", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kabinet açılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "ac"):
        return await _write_login(db, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, raw)
            if hit:
                draft.student_id = hit.id
                draft.name = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdə kabinet açaq? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    if draft.email is None:
        if pending is not None and draft.stage == "email":
            draft.email = _email(raw)
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "Kabinet e-poçtunu yazın.", "E-poçt?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
        else:
            draft.stage = "password"
            return _ask(prefix, draft, "Şifrə yazın. Ən azı 6 simvol.", "Şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} üçün {draft.email} kabineti açılsın?", "Kabineti açım?", ["Bəli, aç", "Ləğv et"])


async def _write_login(db, draft: RestDraft):
    from app.routers.students_admin import admin_create_student_login
    from app.schemas.courses import StudentLoginCreate

    try:
        await admin_create_student_login(int(draft.student_id), StudentLoginCreate(email=draft.email, password=draft.password or ""), db)
    except HTTPException as exc:
        return _fail(exc, "Kabinet açılmadı.")
    return _done(f"{draft.name} kabineti açıldı.", "/students", "Şagirdlər")


async def try_topic_command(db, user, text):
    prefix = "topic:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"movzu", norm) and re.search(r"yarat|elave|deyis", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Mövzu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "beli deyis", "yaz", "deyis"):
        return await _write_topic(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "edit" if re.search(r"deyis", norm) else "add"
    if draft.role == "edit" and draft.order_id is None:
        packs = list((await db.scalars(select(ExamTopicPack).order_by(ExamTopicPack.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [p for p in packs if text.strip() == f"{p.title} №{p.id}" or norm_az(text) in norm_az(p.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(packs) == 1:
            draft.order_id = packs[0].id
            draft.name = packs[0].title
        if draft.order_id is None:
            if not packs:
                return BrainActionResult(answer="Mövzu paketi yoxdur.", spoken_text="Paket yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı mövzu paketinin adını dəyişək?", "Hansı paket?", [f"{p.title} №{p.id}" for p in packs[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Mövzu paketinin adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    verb = "adı dəyişsin" if draft.role == "edit" else "yaradılsın"
    return _ask(prefix, draft, f"{draft.body} {verb}?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_topic(db, user, draft: RestDraft):
    from app.routers.exam_topics import AdminPackCreateIn, AdminPackUpdateIn, admin_create_pack, admin_update_pack

    try:
        if draft.role == "edit":
            await admin_update_pack(int(draft.order_id), AdminPackUpdateIn(title=draft.body), db, user)
        else:
            await admin_create_pack(AdminPackCreateIn(title=draft.body or "", raw_text=draft.body or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Mövzu yazılmadı.")
    return _done("Mövzu paketi yazıldı.", "/exam-topics", "Mövzular")


async def try_stock_command(db, user, text):
    prefix = "stock:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"stok", norm) and re.search(r"yarat|elave", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Stoku işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Stok yaranmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_stock(db, user, pending)
    draft = pending or RestDraft()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and text.strip():
            draft.name = text.strip()[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Stok kartın adını yazın.", "Ad?", ["Ləğv et"])
    if draft.body is None:
        count = _int("question_count", text) if pending is not None and draft.stage == "value" else None
        if count:
            draft.body = count
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Ən çox neçə sual olsun?", "Sual sayı?", ["Ləğv et"])
    if user.role != UserRole.ADMIN and draft.course_id is None:
        need = await _need_course(db, user, draft, text, prefix, "Hansı kursun stoku olsun?")
        if need:
            return need
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} stoku, {draft.body} sual, yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_stock(db, user, draft: RestDraft):
    from app.routers.answer_sheet_stocks import create_answer_sheet_stock
    from app.schemas.answer_sheet_stocks import AnswerSheetStockCreate

    try:
        await create_answer_sheet_stock(
            AnswerSheetStockCreate(name=draft.name or "Stok", course_id=draft.course_id, max_question_count=int(draft.body or 0)),
            db,
            user,
        )
    except HTTPException as exc:
        return _fail(exc, "Stok yaranmadı.")
    return _done(f"{draft.name} stoku yaradıldı.", "/exam-structure", "Stok")


async def try_catalog_command(db, user, text):
    prefix = "catalog:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kataloq", norm) and re.search(r"yayimla|bagla", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kataloq dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_catalog(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        draft.body = "0" if re.search(r"bagla", norm) else "1"
    if draft.order_id is None:
        rows = list((await db.scalars(select(BookletCatalogItem).order_by(BookletCatalogItem.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.title} №{r.id}" or norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Kataloq boşdur. PDF imtahan səhifəsindən yüklənir.", spoken_text="Kataloq boşdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kataloq elementi?", "Hansı?", [f"{r.title} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    verb = "yayımlansın" if draft.body == "1" else "bağlansın"
    return _ask(prefix, draft, f"{draft.name} {verb}?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_catalog(db, user, draft: RestDraft):
    from app.routers.booklet_sales import patch_catalog_publish
    from app.schemas.booklet_sales import BookletCatalogPublishPatch

    try:
        await patch_catalog_publish(int(draft.order_id), BookletCatalogPublishPatch(is_published=draft.body == "1"), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kataloq dəyişmədi.")
    return _done(f"{draft.name} kataloqu dəyişdi.", "/admin/ticket-sales", "Kataloq")


async def try_marker_command(db, user, text):
    prefix = "marker:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"yoxlayan|marker", norm) and re.search(r"elave|yarat", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Yoxlayan yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_marker(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yoxlayanın adını yazın.", "Ad?", ["Ləğv et"])
    if draft.email is None:
        if pending is not None and draft.stage == "email":
            draft.email = _email(raw)
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "Yoxlayanın e-poçtunu yazın.", "E-poçt?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 4:
            draft.password = raw[:128]
        else:
            draft.stage = "password"
            return _ask(prefix, draft, "Şifrə yazın.", "Şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.email} yoxlayanı yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_marker(db, user, draft: RestDraft):
    from app.routers.open_questions import post_create_marker
    from app.schemas.open_questions import MarkerProfileCreateIn

    try:
        await post_create_marker(MarkerProfileCreateIn(full_name=draft.name or "", email=draft.email or "", password=draft.password or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Yoxlayan yaradılmadı.")
    return _done(f"{draft.name} yoxlayanı yaradıldı.", "/yoxlama", "Yoxlama")


async def try_payout_command(db, user, text):
    prefix = "payout:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"yoxlayan|marker", norm) and re.search(r"ode", norm)):
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Ödəniş yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ode", "ode"):
        return await _write_payout(db, user, pending)
    draft = pending or RestDraft()
    if draft.user_id is None:
        from app.services.open_questions import list_markers

        markers = await list_markers(db)
        if pending is not None and draft.stage == "who":
            hits = [m for m in markers if text.strip() == f"{m.full_name} №{m.user_id}" or norm_az(text) in norm_az(m.full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].user_id
                draft.name = hits[0].full_name
        if draft.user_id is None:
            if not markers:
                return BrainActionResult(answer="Yoxlayan yoxdur.", spoken_text="Yoxlayan yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı yoxlayana ödəniş edək?", "Hansı yoxlayan?", [f"{m.full_name} №{m.user_id}" for m in markers[:6]])
    if draft.body is None:
        hit = re.search(r"\d+(?:[.,]\d+)?", text.replace(",", ".")) if pending is not None and draft.stage == "value" else None
        if hit and float(hit.group(0)) > 0:
            draft.body = hit.group(0)
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Ödəniş məbləğini yazın.", "Məbləğ?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body} AZN ödəniş yazılsın?", "Ödəyim?", ["Bəli, ödə", "Ləğv et"])


async def _write_payout(db, user, draft: RestDraft):
    from app.routers.open_questions import post_create_marker_payout
    from app.schemas.open_questions import CreateMarkerPayoutIn

    try:
        await post_create_marker_payout(CreateMarkerPayoutIn(marker_user_id=int(draft.user_id), amount_azn=float(draft.body or 0)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Ödəniş yazılmadı.")
    return _done(f"{draft.name}: ödəniş yazıldı.", "/yoxlama", "Yoxlama")


async def _pick_pack(db, draft, text, prefix, question):
    packs = list((await db.scalars(select(ExamTopicPack).order_by(ExamTopicPack.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if text:
            hits = [p for p in packs if text.strip() == f"{p.title} №{p.id}" or (norm_az(text) and norm_az(text) in norm_az(p.title))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None and len(packs) == 1:
            draft.order_id = packs[0].id
            draft.name = packs[0].title
        if draft.order_id is None:
            if not packs:
                return None, BrainActionResult(answer="Mövzu paketi yoxdur.", spoken_text="Paket yoxdur.")
            draft.stage = "who"
            return None, _ask(prefix, draft, question, "Hansı paket?", [f"{p.title} №{p.id}" for p in packs[:6]])
    pack = await db.get(ExamTopicPack, int(draft.order_id))
    if pack is None:
        return None, BrainActionResult(answer="Mövzu paketi tapılmadı.", spoken_text="Paket tapılmadı.")
    draft.name = pack.title
    return pack, None


async def try_student_login_close_command(db, user, text):
    prefix = "stulogoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kabinet", norm) and re.search(r"bagla|sil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kabinet bağlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli bagla", "bagla"):
        return await _write_login_close(db, user, pending)
    draft = pending or RestDraft()
    if draft.student_id is None:
        if pending is not None and draft.stage == "who":
            hit = await _student_by_name(db, text)
            if hit:
                draft.student_id = hit.id
                draft.name = hit.full_name
        if draft.student_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı şagirdin kabinetini bağlayaq? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kabineti bağlansın?", "Kabineti bağlayım?", ["Bəli, bağla", "Ləğv et"])


async def _write_login_close(db, user, draft: RestDraft):
    from app.routers.students_admin import admin_delete_student_login

    try:
        await admin_delete_student_login(int(draft.student_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kabinet bağlanmadı.")
    return _done(f"{draft.name} kabineti bağlandı.", "/students", "Şagirdlər")


async def try_topic_delete_command(db, user, text):
    prefix = "topicdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"movzu", norm) and re.search(r"\bsil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Mövzu silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_topic_del(db, user, pending)
    draft = pending or RestDraft()
    _pack, ask = await _pick_pack(db, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı mövzu paketini silək?")
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_topic_del(db, user, draft: RestDraft):
    from app.routers.exam_topics import admin_delete_pack

    try:
        await admin_delete_pack(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Mövzu silinmedi.")
    return _done(f"{draft.name} silindi.", "/exam-topics", "Mövzular")


async def try_topic_open_command(db, user, text):
    prefix = "topicopen:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"movzu", norm) and re.search(r"sagird", norm) and re.search(r"\bac|\bbagla", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Mövzunu kurs işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Mövzu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ac", "beli bagla", "ac", "bagla"):
        return await _write_topic_open(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        draft.body = "0" if re.search(r"bagla", norm) else "1"
    _pack, ask = await _pick_pack(db, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı mövzu paketini dəyişək?")
    if ask:
        return ask
    if draft.course_id is None:
        need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursun mövzusunu dəyişək?")
        if need:
            return need
    draft.stage = "confirm"
    verb = "şagirdə açılsın" if draft.body == "1" else "şagirdə bağlansın"
    chip = "Bəli, aç" if draft.body == "1" else "Bəli, bağla"
    return _ask(prefix, draft, f"{draft.name} {verb}?", "Dəyişim?", [chip, "Ləğv et"])


async def _write_topic_open(db, user, draft: RestDraft):
    from app.routers.exam_topics import ManagerPackPatchIn, manager_update_pack

    try:
        await manager_update_pack(int(draft.order_id), ManagerPackPatchIn(is_open_to_students=draft.body == "1"), int(draft.course_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Mövzu dəyişmədi.")
    return _done(f"{draft.name}: mövzu dəyişdi.", "/exam-topics", "Mövzular")


async def try_session_unbind_command(db, user, text):
    prefix = "sessunbind:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"kurs", norm) and re.search(r"cixar|sil", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs çıxarılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli cixar", "cixar"):
        return await _write_unbind(db, user, pending)
    draft = pending or RestDraft()
    _session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyadan kursu çıxaraq?", True)
    if ask:
        return ask
    if draft.course_id is None:
        need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursu çıxaraq?")
        if need:
            return need
    course = await db.get(Course, int(draft.course_id))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} sessiyasından {course.name if course else 'kurs'} çıxarılsın?", "Çıxarım?", ["Bəli, çıxar", "Ləğv et"])


async def _write_unbind(db, user, draft: RestDraft):
    from app.routers.exam_sessions import SessionCourseIn, get_session_courses, put_session_courses

    try:
        current = await get_session_courses(int(draft.order_id), db, user)
        payload = [
            SessionCourseIn(
                course_id=row.course_id,
                per_ticket_amount=row.per_ticket_amount,
                per_scan_amount=row.per_scan_amount,
                effective_mode=row.effective_mode,
                check_enabled=row.check_enabled,
            )
            for row in current
            if row.course_id != int(draft.course_id)
        ]
        if len(payload) == len(current):
            return BrainActionResult(answer="Bu kurs sessiyaya bağlı deyil.", spoken_text="Kurs bağlı deyil.")
        await put_session_courses(int(draft.order_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs çıxarılmadı.")
    return _done(f"{draft.name}: kurs çıxarıldı.", "/exams", "Sessiyalar")


async def try_catalog_archive_command(db, user, text):
    prefix = "catalogarc:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kataloq", norm) and re.search(r"arxiv", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kataloq arxivlənmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli arxivle", "arxivle"):
        return await _write_catalog_archive(db, user, pending)
    draft = pending or RestDraft()
    if draft.order_id is None:
        rows = list((await db.scalars(select(BookletCatalogItem).order_by(BookletCatalogItem.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.title} №{r.id}" or norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Kataloq boşdur.", spoken_text="Kataloq boşdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kataloq elementi arxivlənsin?", "Hansı?", [f"{r.title} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} arxivlənsin?", "Arxivləyim?", ["Bəli, arxivlə", "Ləğv et"])


async def _write_catalog_archive(db, user, draft: RestDraft):
    from app.routers.booklet_sales import archive_catalog

    try:
        await archive_catalog(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kataloq arxivlənmədi.")
    return _done(f"{draft.name} arxivləndi.", "/admin/ticket-sales", "Kataloq")


async def try_offer_command(db, user, text):
    prefix = "offer:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kitabca|kataloq", norm) and re.search(r"qiymet", norm) and re.search(r"deyis|yaz|qoy", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Qiymət yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_offer(db, user, pending)
    draft = pending or RestDraft()
    if draft.order_id is None:
        rows = list((await db.scalars(select(BookletCatalogItem).order_by(BookletCatalogItem.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.title} №{r.id}" or norm_az(text) in norm_az(r.title)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Kataloq boşdur.", spoken_text="Kataloq boşdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kitabçanın qiymətini yazaq?", "Hansı?", [f"{r.title} №{r.id}" for r in rows[:6]])
    if draft.course_id is None:
        need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursun qiyməti olsun?")
        if need:
            return need
    if draft.body is None:
        hit = re.search(r"\d+(?:[.,]\d+)?", text.replace(",", ".")) if pending is not None and draft.stage == "value" else None
        if hit and float(hit.group(0)) >= 0:
            draft.body = hit.group(0)
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Kurs qiymətini yazın.", "Qiymət?", ["Ləğv et"])
    course = await db.get(Course, int(draft.course_id))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {course.name if course else 'kurs'} qiyməti {draft.body} AZN olsun?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_offer(db, user, draft: RestDraft):
    from app.routers.booklet_sales import upsert_offer
    from app.schemas.booklet_sales import BookletCourseOfferUpsert

    try:
        await upsert_offer(BookletCourseOfferUpsert(catalog_item_id=int(draft.order_id), course_id=int(draft.course_id), price_amount=float(draft.body or 0)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Qiymət yazılmadı.")
    return _done(f"{draft.name}: kurs qiyməti yazıldı.", "/admin/ticket-sales", "Kataloq")


async def try_marker_edit_command(db, user, text):
    prefix = "markeredit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"yoxlayan|marker", norm) and re.search(r"deyis|bagla|aktiv", norm) and not re.search(r"elave|yarat|ode", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Yoxlayan dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_marker_edit(db, user, pending)
    draft = pending or RestDraft()
    from app.services.open_questions import list_markers

    markers = await list_markers(db)
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            hits = [m for m in markers if text.strip() == f"{m.full_name} №{m.id}" or norm_az(text) in norm_az(m.full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].id
                draft.name = hits[0].full_name
        elif len(markers) == 1:
            draft.user_id = markers[0].id
            draft.name = markers[0].full_name
        if draft.user_id is None:
            if not markers:
                return BrainActionResult(answer="Yoxlayan yoxdur.", spoken_text="Yoxlayan yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı yoxlayanı dəyişək?", "Hansı yoxlayan?", [f"{m.full_name} №{m.id}" for m in markers[:6]])
    if draft.role is None:
        if re.search(r"bagla|deaktiv", norm):
            draft.role = "is_active"
            draft.body = "0"
        elif re.search(r"\baktiv", norm):
            draft.role = "is_active"
            draft.body = "1"
        elif re.search(r"tarif|qiymet", norm):
            draft.role = "default_rate_azn"
        elif re.search(r"\bad", norm):
            draft.role = "full_name"
        else:
            draft.stage = "field"
            return _ask(prefix, draft, "Nə dəyişsin: ad, tarif, yoxsa aktivlik?", "Hansı sahə?", ["Ad", "Tarif", "Aktivlik", "Ləğv et"])
    if draft.body is None:
        raw = text.strip() if pending is not None and draft.stage in {"value", "field"} else ""
        if draft.stage == "field" and pending is not None:
            if re.search(r"tarif|qiymet", norm):
                draft.role = "default_rate_azn"
            elif re.search(r"aktiv", norm):
                draft.role = "is_active"
            elif re.search(r"\bad", norm):
                draft.role = "full_name"
            raw = ""
        if draft.role == "default_rate_azn":
            hit = re.search(r"\d+(?:[.,]\d+)?", raw.replace(",", ".")) if raw else None
            draft.body = hit.group(0) if hit else None
        elif draft.role == "is_active":
            draft.body = _bool(raw) if raw else None
        elif raw:
            draft.body = raw[:255]
        if not draft.body:
            draft.stage = "value"
            hint = "Yeni adı yazın." if draft.role == "full_name" else "Tarifi yazın." if draft.role == "default_rate_azn" else "Bəli və ya xeyr yazın."
            return _ask(prefix, draft, f"{draft.name}: {hint}", "Yeni dəyər?", ["Ləğv et"])
    shown = {"1": "aktiv", "0": "deaktiv"}.get(draft.body, draft.body) if draft.role == "is_active" else draft.body
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_marker_edit(db, user, draft: RestDraft):
    from app.routers.open_questions import patch_update_marker
    from app.schemas.open_questions import MarkerProfileUpdateIn

    payload = {}
    if draft.role == "full_name":
        payload["full_name"] = draft.body
    elif draft.role == "default_rate_azn":
        payload["default_rate_azn"] = float(draft.body or 0)
    else:
        payload["is_active"] = draft.body == "1"
    try:
        await patch_update_marker(int(draft.user_id), MarkerProfileUpdateIn(**payload), db, user)
    except HTTPException as exc:
        return _fail(exc, "Yoxlayan dəyişmədi.")
    return _done(f"{draft.name} yoxlayanı dəyişdi.", "/yoxlama", "Yoxlama")


async def try_essay_operator_command(db, user, text):
    prefix = "essayop:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"aciq\s+sual|yoxlama", norm) and re.search(r"operator", norm) and re.search(r"elave|yarat", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Operator yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_essay_operator(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Operatorun adını yazın.", "Ad?", ["Ləğv et"])
    if draft.email is None:
        if pending is not None and draft.stage == "email":
            draft.email = _email(raw)
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "Operatorun e-poçtunu yazın.", "E-poçt?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 4:
            draft.password = raw[:128]
        else:
            draft.stage = "password"
            return _ask(prefix, draft, "Şifrə yazın.", "Şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.email} açıq sual operatoru yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_essay_operator(db, user, draft: RestDraft):
    from app.routers.open_questions import post_create_essay_operator
    from app.schemas.open_questions import EssayOperatorCreateIn

    try:
        await post_create_essay_operator(EssayOperatorCreateIn(full_name=draft.name or "", email=draft.email or "", password=draft.password or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Operator yaradılmadı.")
    return _done(f"{draft.name} açıq sual operatoru yaradıldı.", "/yoxlama", "Yoxlama")


async def try_ai_grade_command(db, user, text):
    prefix = "aigrade:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bai\b", norm) and re.search(r"yoxla|baslat", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="AI yoxlaması başlamadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli baslat", "baslat"):
        return await _write_ai_grade(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahanın AI yoxlamasını başladaq?")
    if ask:
        return ask
    draft.name = exam.title
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: AI yoxlaması başlasın?", "Başladım?", ["Bəli, başlat", "Ləğv et"])


async def _write_ai_grade(db, user, draft: RestDraft):
    from app.routers.open_questions import post_run_ai_grading
    from app.schemas.open_questions import RunAiGradingIn

    try:
        out = await post_run_ai_grading(int(draft.exam_id), RunAiGradingIn(), db, user)
    except HTTPException as exc:
        return _fail(exc, "AI yoxlaması başlamadı.")
    msg = out.message or f"{draft.name}: AI yoxlaması başladı."
    return _done(msg, "/yoxlama", "Yoxlama")


async def try_approval_command(db, user, text):
    prefix = "approve:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"yoxlama", norm) and re.search(r"tesdiq", norm) and not re.search(r"\bai\b", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Təsdiq yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tesdiqle", "tesdiqle"):
        return await _write_approval(db, user, pending)
    draft = pending or RestDraft()
    from app.services.open_questions import list_approval_queue, resolve_open_question_access

    access = await resolve_open_question_access(db, user)
    if not access.can_approve_results:
        return BrainActionResult(answer="Mərkəzi təsdiq icazəniz yoxdur.", spoken_text="İcazə yoxdur.")
    rows = await list_approval_queue(db, access, status="graded", limit=8)
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.exam_title} №{r.task_id}" or norm_az(text) in norm_az(f"{r.exam_title} {r.question_number}")]
            if len(hits) == 1:
                draft.order_id = hits[0].task_id
                draft.name = f"{hits[0].exam_title} sual {hits[0].question_number}"
        elif len(rows) == 1:
            draft.order_id = rows[0].task_id
            draft.name = f"{rows[0].exam_title} sual {rows[0].question_number}"
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Təsdiq gözləyən yoxlama yoxdur.", spoken_text="Növbə boşdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı yoxlamanı təsdiqləyək?", "Hansı?", [f"{r.exam_title} №{r.task_id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} təsdiqlənsin?", "Təsdiqləyim?", ["Bəli, təsdiqlə", "Ləğv et"])


async def _write_approval(db, user, draft: RestDraft):
    from app.routers.open_questions import post_approval_task_decision
    from app.schemas.open_questions import ReviewTaskActionIn

    try:
        await post_approval_task_decision(int(draft.order_id), ReviewTaskActionIn(action="approve"), db, user)
    except HTTPException as exc:
        return _fail(exc, "Təsdiq yazılmadı.")
    return _done(f"{draft.name} təsdiqləndi.", "/yoxlama", "Yoxlama")


async def try_more_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_session_unbind_command,
        try_session_bind_command,
        try_session_more_command,
        try_course_manager_command,
        try_course_active_command,
        try_course_more_command,
        try_exam_more_command,
        try_student_delete_command,
        try_student_login_close_command,
        try_student_login_command,
        try_topic_delete_command,
        try_topic_open_command,
        try_topic_command,
        try_stock_command,
        try_catalog_archive_command,
        try_catalog_command,
        try_offer_command,
        try_payout_command,
        try_marker_edit_command,
        try_marker_command,
        try_essay_operator_command,
        try_ai_grade_command,
        try_approval_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
