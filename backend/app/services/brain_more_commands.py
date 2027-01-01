"""Ümumi beyin: qalan imtahan, sessiya, kurs, şagird və kataloq yazıları — təsdiqdən sonra."""

from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    Area,
    BankQuestion,
    BankSubject,
    BookletCatalogItem,
    BookletOrder,
    CertificateProgram,
    Course,
    Exam,
    ExamScoringProfile,
    ExamSession,
    ExamTicket,
    ExamTopicPack,
    ExamType,
    ExamVenue,
    MarkerProfile,
    Region,
    ScoringFormulaPreset,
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
    start = re.search(r"kitabca|kataloq", norm) and re.search(r"qiymet", norm) and re.search(r"deyis|yaz|qoy", norm) and not re.search(r"kursun", norm)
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


def _slug(text: str) -> str:
    raw = re.sub(r"[^a-z0-9]+", "_", norm_az(text)).strip("_")[:32]
    return raw or "nov"


async def _pick_catalog(db, draft, text, prefix, question):
    rows = list((await db.scalars(select(BookletCatalogItem).order_by(BookletCatalogItem.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if text:
            hits = [r for r in rows if text.strip() == f"{r.title} №{r.id}" or (norm_az(text) and norm_az(text) in norm_az(r.title))]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        if draft.order_id is None and len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return None, BrainActionResult(answer="Kataloq boşdur.", spoken_text="Kataloq boşdur.")
            draft.stage = "who"
            return None, _ask(prefix, draft, question, "Hansı?", [f"{r.title} №{r.id}" for r in rows[:6]])
    row = await db.get(BookletCatalogItem, int(draft.order_id))
    if row is None:
        return None, BrainActionResult(answer="Kataloq elementi tapılmadı.", spoken_text="Kataloq yoxdur.")
    draft.name = row.title
    return row, None


async def try_booklet_grant_command(db, user, text):
    prefix = "bookgrant:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kitabca", norm) and re.search(r"odenissiz|pulsuz", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kitabça verilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ver", "ver"):
        return await _write_booklet_grant(db, user, pending)
    draft = pending or RestDraft()
    _row, ask = await _pick_catalog(db, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı kitabçanı verək?")
    if ask:
        return ask
    if draft.course_id is None:
        need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursa verək?")
        if need:
            return need
    course = await db.get(Course, int(draft.course_id))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} {course.name if course else 'kurs'} üçün ödənişsiz verilsin?", "Verim?", ["Bəli, ver", "Ləğv et"])


async def _write_booklet_grant(db, user, draft: RestDraft):
    from app.config import get_settings
    from app.services import booklet_orders as order_svc

    if not get_settings().booklet_course_sales_enabled:
        return BrainActionResult(answer="Kitabça satış modulu aktiv deyil", spoken_text="Modul bağlıdır.")
    try:
        await order_svc.admin_grant_booklet(db, course_id=int(draft.course_id), catalog_item_id=int(draft.order_id), actor=user)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Kitabça verilmədi.")
    return _done(f"{draft.name} ödənişsiz verildi.", "/sales-tools", "Satış")


async def try_booklet_refund_command(db, user, text):
    prefix = "bookrefund:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kitabca", norm) and re.search(r"geri\s*ode|qaytar", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Geri ödəniş yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli qaytar", "qaytar"):
        return await _write_booklet_refund(db, user, pending)
    draft = pending or RestDraft()
    if draft.order_id is None:
        rows = list((await db.scalars(select(BookletOrder).where(BookletOrder.status == "confirmed").order_by(BookletOrder.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"№{r.id}" or text.strip() == str(r.id)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
        elif len(rows) == 1:
            draft.order_id = rows[0].id
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Təsdiqlənmiş kitabça sifarişi yoxdur.", spoken_text="Sifariş yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı sifarişin pulunu qaytaraq?", "Hansı?", [f"№{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"№{draft.order_id} sifarişinin pulu qaytarılsın?", "Qaytarım?", ["Bəli, qaytar", "Ləğv et"])


async def _write_booklet_refund(db, user, draft: RestDraft):
    from app.config import get_settings
    from app.services import booklet_orders as order_svc

    if not get_settings().booklet_course_sales_enabled:
        return BrainActionResult(answer="Kitabça satış modulu aktiv deyil", spoken_text="Modul bağlıdır.")
    try:
        await order_svc.refund_booklet_order_wallet(db, order_id=int(draft.order_id), actor=user)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Geri ödəniş yazılmadı.")
    return _done(f"№{draft.order_id} geri ödənildi.", "/sales-tools", "Satış")


async def try_catalog_delete_command(db, user, text):
    prefix = "catalogdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"kataloq", norm) and re.search(r"\bsil", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kataloq silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_catalog_del(db, user, pending)
    draft = pending or RestDraft()
    _row, ask = await _pick_catalog(db, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı kataloq elementi silinsin?")
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])


async def _write_catalog_del(db, user, draft: RestDraft):
    from app.routers.booklet_sales import delete_catalog

    try:
        await delete_catalog(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kataloq silinmedi.")
    return _done(f"{draft.name} silindi.", "/sales-tools?tab=pdf", "Kataloq")


async def try_stock_edit_command(db, user, text):
    prefix = "stockedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"stok", norm) and re.search(r"deyis", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Stoku işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Stok dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_stock_edit(db, user, pending)
    draft = pending or RestDraft()
    if draft.order_id is None:
        rows = list((await db.scalars(select(AnswerSheetStock).order_by(AnswerSheetStock.id.desc()).limit(8))).all())
        if user.role != UserRole.ADMIN:
            ids = {c.id for c in await _courses(db, user)}
            rows = [r for r in rows if r.course_id in ids]
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.name} №{r.id}" or norm_az(text) in norm_az(r.name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Stok yoxdur.", spoken_text="Stok yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı stokun adını dəyişək?", "Hansı?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Stokun yeni adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} adı {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_stock_edit(db, user, draft: RestDraft):
    from app.routers.answer_sheet_stocks import update_answer_sheet_stock
    from app.schemas.answer_sheet_stocks import AnswerSheetStockUpdate

    try:
        await update_answer_sheet_stock(int(draft.order_id), AnswerSheetStockUpdate(name=draft.body), db, user)
    except HTTPException as exc:
        return _fail(exc, "Stok dəyişmədi.")
    return _done(f"{draft.body} stoku dəyişdi.", "/exam-structure", "Stok")


async def try_subject_command(db, user, text):
    prefix = "subject:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"fenn", norm) and re.search(r"yarat|elave|sil", norm) and not re.search(r"imtahan|qurulus", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Fənni işçi yaza bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Fənn yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "beli sil", "yaz", "sil"):
        return await _write_subject(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "del" if re.search(r"\bsil", norm) else "add"
    if user.role != UserRole.ADMIN and draft.course_id is None:
        need = await _need_course(db, user, draft, text, prefix, "Hansı kursun fənni olsun?")
        if need:
            return need
    scope = None if user.role == UserRole.ADMIN else draft.course_id
    if draft.role == "del" and draft.order_id is None:
        rows = list((await db.scalars(select(BankSubject).where(BankSubject.course_id == scope).order_by(BankSubject.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.name} №{r.id}" or norm_az(text) in norm_az(r.name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Fənn yoxdur.", spoken_text="Fənn yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı fənni silək?", "Hansı?", [f"{r.name} №{r.id}" for r in rows[:6]])
        draft.stage = "confirm"
        return _ask(prefix, draft, f"{draft.name} silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Fənnin adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} fənni yaradılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_subject(db, user, draft: RestDraft):
    from app.routers.question_bank import create_bank_subject, delete_bank_subject
    from app.schemas.bank_subjects import BankSubjectCreate

    course_id = None if user.role == UserRole.ADMIN else draft.course_id
    try:
        if draft.role == "del":
            await delete_bank_subject(int(draft.order_id), db, user, course_id)
        else:
            await create_bank_subject(BankSubjectCreate(name=draft.body or ""), db, user, course_id)
    except HTTPException as exc:
        return _fail(exc, "Fənn yazılmadı.")
    return _done("Fənn silindi." if draft.role == "del" else "Fənn yazıldı.", "/question-bank", "Sual bazası")


async def try_essay_operator_edit_command(db, user, text):
    prefix = "essayoped:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"aciq\s+sual|yoxlama", norm) and re.search(r"operator", norm) and re.search(r"deyis|redakte|bagla|aktiv", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Operator dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_essay_operator_edit(db, user, pending)
    draft = pending or RestDraft()
    from app.services.open_questions import list_essay_operators

    rows = await list_essay_operators(db)
    if draft.user_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"{r.full_name} №{r.id}" or norm_az(text) in norm_az(r.full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].id
                draft.name = hits[0].full_name
        elif len(rows) == 1:
            draft.user_id = rows[0].id
            draft.name = rows[0].full_name
        if draft.user_id is None:
            if not rows:
                return BrainActionResult(answer="Açıq sual operatoru yoxdur.", spoken_text="Operator yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı operatoru dəyişək?", "Hansı?", [f"{r.full_name} №{r.id}" for r in rows[:6]])
    if draft.role is None:
        if re.search(r"bagla|deaktiv", norm):
            draft.role = "is_active"
            draft.body = "0"
        elif re.search(r"\baktiv", norm):
            draft.role = "is_active"
            draft.body = "1"
        else:
            draft.role = "full_name"
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Operatorun yeni adını yazın.", "Ad?", ["Ləğv et"])
    shown = {"1": "aktiv", "0": "deaktiv"}.get(draft.body, draft.body) if draft.role == "is_active" else draft.body
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_essay_operator_edit(db, user, draft: RestDraft):
    from app.routers.open_questions import patch_update_essay_operator
    from app.schemas.open_questions import EssayOperatorUpdateIn

    payload = {"is_active": draft.body == "1"} if draft.role == "is_active" else {"full_name": draft.body}
    try:
        await patch_update_essay_operator(int(draft.user_id), EssayOperatorUpdateIn(**payload), db, user)
    except HTTPException as exc:
        return _fail(exc, "Operator dəyişmədi.")
    return _done(f"{draft.name} operatoru dəyişdi.", "/yoxlama", "Yoxlama")


async def try_reassign_command(db, user, text):
    prefix = "reassign:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"tapsiri|yoxlama", norm) and re.search(r"yeniden\s*teyin|teyin", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Tapşırıq dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_reassign(db, user, pending)
    draft = pending or RestDraft()
    from app.services.open_questions import list_markers, list_tasks, resolve_open_question_access

    access = await resolve_open_question_access(db, user)
    if not access.can_assign_tasks:
        return BrainActionResult(answer="Tapşırığı dəyişmək icazəniz yoxdur.", spoken_text="İcazə yoxdur.")
    tasks = await list_tasks(db, access, limit=8)
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [t for t in tasks if text.strip() == f"{t.exam_title} №{t.id}"]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = f"{hits[0].exam_title} sual {hits[0].question_number}"
        elif len(tasks) == 1:
            draft.order_id = tasks[0].id
            draft.name = f"{tasks[0].exam_title} sual {tasks[0].question_number}"
        if draft.order_id is None:
            if not tasks:
                return BrainActionResult(answer="Tapşırıq yoxdur.", spoken_text="Tapşırıq yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı tapşırığı yenidən təyin edək?", "Hansı?", [f"{t.exam_title} №{t.id}" for t in tasks[:6]])
    if draft.user_id is None:
        markers = await list_markers(db)
        if pending is not None and draft.stage == "marker":
            hits = [m for m in markers if text.strip() == f"{m.full_name} №{m.user_id}" or norm_az(text) in norm_az(m.full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].user_id
                draft.email = hits[0].full_name
        elif len(markers) == 1:
            draft.user_id = markers[0].user_id
            draft.email = markers[0].full_name
        if draft.user_id is None:
            if not markers:
                return BrainActionResult(answer="Yoxlayan yoxdur.", spoken_text="Yoxlayan yoxdur.")
            draft.stage = "marker"
            return _ask(prefix, draft, "Hansı yoxlayana təyin edək?", "Hansı yoxlayan?", [f"{m.full_name} №{m.user_id}" for m in markers[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} {draft.email} yoxlayana təyin olunsun?", "Təyin edim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_reassign(db, user, draft: RestDraft):
    from app.routers.open_questions import patch_reassign_task
    from app.schemas.open_questions import ReassignTaskIn

    try:
        await patch_reassign_task(int(draft.order_id), ReassignTaskIn(marker_user_id=int(draft.user_id)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Tapşırıq dəyişmədi.")
    return _done(f"{draft.name} yenidən təyin olundu.", "/yoxlama", "Yoxlama")


async def try_bulk_approve_command(db, user, text):
    prefix = "bulkok:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"toplu", norm) and re.search(r"tesdiq", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Toplu təsdiq yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tesdiqle", "tesdiqle"):
        return await _write_bulk_approve(db, user, pending)
    draft = pending or RestDraft()
    from app.services.open_questions import list_approval_queue, resolve_open_question_access

    access = await resolve_open_question_access(db, user)
    if not access.can_approve_results:
        return BrainActionResult(answer="Mərkəzi təsdiq icazəniz yoxdur.", spoken_text="İcazə yoxdur.")
    rows = await list_approval_queue(db, access, status="graded", limit=50)
    if not rows:
        return BrainActionResult(answer="Təsdiq gözləyən yoxlama yoxdur.", spoken_text="Növbə boşdur.")
    draft.body = ",".join(str(r.task_id) for r in rows)
    draft.capacity = len(rows)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.capacity} yoxlama toplu təsdiqlənsin?", "Təsdiqləyim?", ["Bəli, təsdiqlə", "Ləğv et"])


async def _write_bulk_approve(db, user, draft: RestDraft):
    from app.routers.open_questions import post_bulk_approve_tasks
    from app.schemas.open_questions import BulkApproveTasksIn

    ids = [int(x) for x in (draft.body or "").split(",") if x]
    try:
        out = await post_bulk_approve_tasks(BulkApproveTasksIn(task_ids=ids), db, user)
    except HTTPException as exc:
        return _fail(exc, "Toplu təsdiq yazılmadı.")
    return _done(out.message or f"{out.approved_count} yoxlama təsdiqləndi.", "/yoxlama", "Yoxlama")


async def try_session_child_command(db, user, text):
    prefix = "sesschild:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"sinif|imtahan", norm) and re.search(r"elave|yarat", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan əlavə olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli elave et", "elave et"):
        return await _write_session_child(db, user, pending)
    draft = pending or RestDraft()
    _session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyaya imtahan əlavə edək?")
    if ask:
        return ask
    if draft.body is None:
        hit = re.search(r"\b([1-9]|1[01])\b", text) if pending is not None and draft.stage == "value" else re.search(r"\b([1-9]|1[01])\s*sinif", norm)
        if hit:
            draft.body = hit.group(1)
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Hansı sinif əlavə olunsun?", "Sinif?", ["Ləğv et"])
    if draft.role is None:
        draft.role = "rus" if re.search(r"\brus", norm) else "az"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body}-ci sinif əlavə olunsun?", "Əlavə edim?", ["Bəli, əlavə et", "Ləğv et"])


async def _write_session_child(db, user, draft: RestDraft):
    from app.routers.exam_sessions import add_children
    from app.schemas.exam_sessions import ExamSessionChildrenAdd, SessionGradeSpec

    try:
        await add_children(int(draft.order_id), ExamSessionChildrenAdd(grades=[SessionGradeSpec(grade_level=int(draft.body or 0), language_section=draft.role or "az")]), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan əlavə olunmadı.")
    return _done(f"{draft.name}: imtahan əlavə olundu.", "/exams", "Sessiyalar")


async def try_session_format_command(db, user, text):
    prefix = "sessfmt:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"format", norm) and re.search(r"tetbiq", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Format tətbiq olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tetbiq et", "tetbiq et"):
        return await _write_session_format(db, user, pending)
    draft = pending or RestDraft()
    _session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyanın formatını tətbiq edək?")
    if ask:
        return ask
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} formatı yenidən tətbiq olunsun?", "Tətbiq edim?", ["Bəli, tətbiq et", "Ləğv et"])


async def _write_session_format(db, user, draft: RestDraft):
    from app.routers.exam_sessions import reapply_session_format

    try:
        out = await reapply_session_format(int(draft.order_id), db, user)
    except HTTPException as exc:
        return _fail(exc, "Format tətbiq olunmadı.")
    n = len(out.get("updated") or [])
    return _done(f"{draft.name}: {n} imtahana format tətbiq olundu.", "/exams", "Sessiyalar")


async def try_place_command(db, user, text):
    prefix = "place:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"bolge|erazi|mekan", norm) and re.search(r"yarat|elave", norm) and not re.search(r"kurs|imtahan", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Yer yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_place(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "venue" if re.search(r"mekan", norm) else "area" if re.search(r"erazi", norm) else "region"
    if draft.role == "area" and draft.order_id is None:
        rows = list((await db.scalars(select(Region).where(Region.is_active.is_(True)).order_by(Region.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "region":
            hit = await _region(db, text)
            if hit:
                draft.order_id = hit.id
                draft.email = hit.name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.email = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bölgə yoxdur.", spoken_text="Bölgə yoxdur.")
            draft.stage = "region"
            return _ask(prefix, draft, "Hansı bölgəyə ərazi əlavə edək?", "Hansı bölgə?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if draft.role == "venue" and draft.order_id is None:
        rows = list((await db.scalars(select(Area).where(Area.is_active.is_(True)).order_by(Area.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "area":
            hits = [r for r in rows if text.strip() == f"{r.name} №{r.id}" or norm_az(text) in norm_az(r.name)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.email = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.email = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Ərazi yoxdur.", spoken_text="Ərazi yoxdur.")
            draft.stage = "area"
            return _ask(prefix, draft, "Hansı əraziyə məkan əlavə edək?", "Hansı ərazi?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            label = "Məkanın" if draft.role == "venue" else "Ərazinin" if draft.role == "area" else "Bölgənin"
            return _ask(prefix, draft, f"{label} adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_place(db, user, draft: RestDraft):
    from app.routers.regions import AreaCreate, RegionCreate, VenueCreate, admin_create_area, admin_create_region, admin_create_venue

    try:
        if draft.role == "region":
            await admin_create_region(RegionCreate(name=draft.body or "", slug=_slug(draft.body or "")), db, user)
        elif draft.role == "area":
            await admin_create_area(int(draft.order_id), AreaCreate(name=draft.body or "", slug=_slug(draft.body or "")), db, user)
        else:
            await admin_create_venue(int(draft.order_id), VenueCreate(name=draft.body or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "Yer yazılmadı.")
    return _done(f"{draft.body} yaradıldı.", "/admin/settings", "Yerlər")


async def try_exam_type_command(db, user, text):
    prefix = "examtype:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan\s*nov", norm) and re.search(r"yarat|elave", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="İmtahan növünü menecer və ya administrator yarada bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan növü yaranmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_exam_type(db, user, pending)
    draft = pending or RestDraft()
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:128]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "İmtahan növünün adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.body} imtahan növü yaradılsın?", "Yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_exam_type(db, user, draft: RestDraft):
    from app.routers.exam_types import create_exam_type
    from app.schemas.exam_types import ExamTypeCreate

    try:
        await create_exam_type(ExamTypeCreate(slug=_slug(draft.body or ""), label=draft.body or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan növü yaranmadı.")
    return _done(f"{draft.body} növü yaradıldı.", "/scoring-profiles", "İmtahan növləri")


async def try_free_quota_command(db, user, text):
    prefix = "freeq:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"pulsuz|odenissiz", norm) and re.search(r"bilet", norm) and re.search(r"limit|kvota|deyis|yaz", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Limit dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_free_quota(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun pulsuz bilet limiti dəyişsin?")
    if need:
        return need
    if draft.body is None:
        hit = re.search(r"\b(\d{1,6})\b", text) if pending is not None and draft.stage == "value" else None
        if hit:
            draft.body = hit.group(1)
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Yeni limiti yazın.", "Limit?", ["Ləğv et"])
    course = await db.get(Course, int(draft.course_id))
    draft.name = course.name if course else "Kurs"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: pulsuz bilet limiti {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_free_quota(db, user, draft: RestDraft):
    from app.routers.tickets import set_free_ticket_allowances
    from app.schemas.tickets import FreeTicketAllowanceSet

    try:
        await set_free_ticket_allowances(FreeTicketAllowanceSet(course_ids=[int(draft.course_id)], quota=int(draft.body or 0)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Limit dəyişmədi.")
    return _done(f"{draft.name}: pulsuz bilet limiti dəyişdi.", "/admin/ticket-sales", "Satış")


async def try_course_booklet_command(db, user, text):
    prefix = "coursebook:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kursun", norm) and re.search(r"kitabca", norm) and re.search(r"rejim|qiymet", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kurs dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_course_booklet(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "booklet_mode" if re.search(r"rejim", norm) else "booklet_unit_price"
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursu dəyişək?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    draft.name = course.name if course else "Kurs"
    if draft.body is None:
        raw = text.strip() if pending is not None and draft.stage == "value" else ""
        if draft.role == "booklet_unit_price":
            hit = re.search(r"\d+(?:[.,]\d+)?", raw.replace(",", ".")) if raw else None
            draft.body = hit.group(0) if hit else None
        elif raw:
            key = norm_az(raw)
            draft.body = "named" if re.search(r"adli", key) else "both" if re.search(r"her\s*iki|both", key) else "anonymous" if re.search(r"adsiz|anonim", key) else None
        if not draft.body:
            draft.stage = "value"
            hint = "Rejimi yazın: adlı, adsız, hər ikisi." if draft.role == "booklet_mode" else "Kitabça qiymətini yazın."
            return _ask(prefix, draft, f"{draft.name}: {hint}", "Yeni dəyər?", ["Ləğv et"])
    shown = {"named": "adlı", "anonymous": "adsız", "both": "hər ikisi"}.get(draft.body, draft.body)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: kitabça {shown} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_course_booklet(db, user, draft: RestDraft):
    from app.routers.courses import update_course
    from app.schemas.courses import CourseUpdate

    value: str | float = float(draft.body or 0) if draft.role == "booklet_unit_price" else (draft.body or "anonymous")
    try:
        await update_course(int(draft.course_id), CourseUpdate(**{draft.role: value}), db, user)
    except HTTPException as exc:
        return _fail(exc, "Kurs dəyişmədi.")
    return _done(f"{draft.name} dəyişdi.", f"/courses/{draft.course_id}", "Kurs")


def _money(text: str) -> str | None:
    hit = re.search(r"\b(\d+(?:[.,]\d+)?)\b", text.replace(",", "."))
    return hit.group(1) if hit else None


def _pick_hits(rows, text: str, label):
    raw = text.strip()
    hits = [row for row in rows if raw == f"{label(row)} №{row.id}" or (norm_az(raw) and norm_az(raw) in norm_az(label(row)))]
    return hits


async def try_exam_type_edit_command(db, user, text):
    prefix = "typed:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan\s*nov", norm) and re.search(r"deyis|redakte|bagla|deaktiv", norm) and not re.search(r"profil", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="İmtahan növünü menecer və ya administrator dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="İmtahan növü dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "beli bagla", "deyis", "bagla"):
        return await _write_exam_type_edit(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "off" if re.search(r"bagla|deaktiv", norm) else "edit"
    rows = list((await db.scalars(select(ExamType).where(ExamType.is_active.is_(True)).order_by(ExamType.id.desc()).limit(12))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.label)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].label
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].label
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="İmtahan növü yoxdur.", spoken_text="Növ yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı imtahan növünü dəyişək?", "Hansı növ?", [f"{r.label} №{r.id}" for r in rows[:6]])
    if draft.role == "edit" and draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:128]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, f"{draft.name}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    if draft.role == "off":
        return _ask(prefix, draft, f"{draft.name} növü bağlansın?", "Bağlayım?", ["Bəli, bağla", "Ləğv et"])
    return _ask(prefix, draft, f"{draft.name} → {draft.body}. Dəyişim?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_exam_type_edit(db, user, draft: RestDraft):
    from app.routers.exam_types import deactivate_exam_type, update_exam_type
    from app.schemas.exam_types import ExamTypeUpdate

    try:
        if draft.role == "off":
            await deactivate_exam_type(int(draft.order_id), db, user)
        else:
            await update_exam_type(int(draft.order_id), ExamTypeUpdate(label=draft.body or ""), db, user)
    except HTTPException as exc:
        return _fail(exc, "İmtahan növü dəyişmədi.")
    return _done("İmtahan növü bağlandı." if draft.role == "off" else "İmtahan növü dəyişdi.", "/scoring-profiles", "İmtahan növləri")


async def try_subject_edit_command(db, user, text):
    prefix = "subjedit:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"fenn", norm) and re.search(r"deyis|redakte", norm) and not re.search(r"imtahan|qurulus", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Fənni işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Fənn dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_subject_edit(db, user, pending)
    draft = pending or RestDraft()
    if user.role != UserRole.ADMIN and draft.course_id is None:
        need = await _need_course(db, user, draft, text, prefix, "Hansı kursun fənnini dəyişək?")
        if need:
            return need
    scope = None if user.role == UserRole.ADMIN else draft.course_id
    rows = list((await db.scalars(select(BankSubject).where(BankSubject.course_id == scope).order_by(BankSubject.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Fənn yoxdur.", spoken_text="Fənn yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı fənni dəyişək?", "Hansı fənn?", [f"{r.name} №{r.id}" for r in rows[:6]])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:255]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, f"{draft.name}: yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} → {draft.body}. Dəyişim?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_subject_edit(db, user, draft: RestDraft):
    from app.routers.question_bank import update_bank_subject
    from app.schemas.bank_subjects import BankSubjectUpdate

    course_id = None if user.role == UserRole.ADMIN else draft.course_id
    try:
        await update_bank_subject(int(draft.order_id), BankSubjectUpdate(name=draft.body or ""), db, user, course_id)
    except HTTPException as exc:
        return _fail(exc, "Fənn dəyişmədi.")
    return _done("Fənn dəyişdi.", "/question-bank", "Sual bazası")


async def try_formula_command(db, user, text):
    prefix = "formula:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"formul", norm) and re.search(r"yarat|elave|deyis|redakte|sil", norm) and not re.search(r"muherrik|emsal", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Formula yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "beli deyis", "beli sil", "yaz", "deyis", "sil"):
        return await _write_formula(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "del" if re.search(r"\bsil", norm) else "edit" if re.search(r"deyis|redakte", norm) else "add"
    if draft.role != "add" and draft.order_id is None:
        rows = list((await db.scalars(select(ScoringFormulaPreset).where(ScoringFormulaPreset.is_active.is_(True)).order_by(ScoringFormulaPreset.id.desc()).limit(8))).all())
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.label)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].label
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].label
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Formula yoxdur.", spoken_text="Formula yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı formanı seçək?", "Hansı formula?", [f"{r.label} №{r.id}" for r in rows[:6]])
    if draft.role == "del":
        draft.stage = "confirm"
        return _ask(prefix, draft, f"{draft.name} formulu silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "value" and text.strip():
            draft.body = text.strip()[:128]
        else:
            draft.stage = "value"
            return _ask(prefix, draft, "Formulun adını yazın.", "Ad?", ["Ləğv et"])
    draft.stage = "confirm"
    verb = "dəyişsin" if draft.role == "edit" else "yaradılsın"
    yes = "Bəli, dəyiş" if draft.role == "edit" else "Bəli, yaz"
    return _ask(prefix, draft, f"{draft.body} formulu {verb}?", "Yazım?", [yes, "Ləğv et"])


async def _write_formula(db, user, draft: RestDraft):
    from app.routers.scoring_formula_presets import create_formula_preset, deactivate_formula_preset, update_formula_preset
    from app.schemas.scoring_formula_presets import ScoringFormulaPresetCreate, ScoringFormulaPresetUpdate

    try:
        if draft.role == "del":
            await deactivate_formula_preset(int(draft.order_id), db, user)
        elif draft.role == "edit":
            await update_formula_preset(int(draft.order_id), ScoringFormulaPresetUpdate(label=draft.body or ""), db, user)
        else:
            await create_formula_preset(
                ScoringFormulaPresetCreate(slug=_slug(draft.body or "")[:48], label=draft.body or "", engine="raw_sum"),
                db,
                user,
            )
    except HTTPException as exc:
        return _fail(exc, "Formula yazılmadı.")
    msg = "Formula silindi." if draft.role == "del" else "Formula dəyişdi." if draft.role == "edit" else "Formula yazıldı."
    return _done(msg, "/scoring-profiles", "Formulalar")


async def try_apply_profile_command(db, user, text):
    prefix = "profapply:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan", norm) and re.search(r"profil", norm) and re.search(r"tetbiq", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Profili işçi tətbiq edə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Profil tətbiq olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli tetbiq et", "tetbiq et"):
        return await _write_apply_profile(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana profil tətbiq edək?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(ExamScoringProfile).where(ExamScoringProfile.is_active.is_(True)).order_by(ExamScoringProfile.id.desc()))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.course_id is None]
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Hesablama profili yoxdur.", spoken_text="Profil yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı profili tətbiq edək?", "Hansı profil?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: {draft.body} profili tətbiq olunsun?", "Tətbiq edim?", ["Bəli, tətbiq et", "Ləğv et"])


async def _write_apply_profile(db, user, draft: RestDraft):
    from app.routers.exams import apply_scoring_profile
    from app.schemas.exam_scoring_profiles import ApplyScoringProfileRequest

    try:
        await apply_scoring_profile(int(draft.exam_id), int(draft.order_id), ApplyScoringProfileRequest(), db, user)
    except HTTPException as exc:
        return _fail(exc, "Profil tətbiq olunmadı.")
    return _done(f"{draft.name}: profil tətbiq olundu.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_grading_assign_command(db, user, text):
    prefix = "gradeasg:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"yoxlama", norm) and re.search(r"teyin", norm) and not re.search(r"yeniden", norm)
    if pending is None and not start:
        return None
    if _stop(pending, norm):
        return BrainActionResult(answer="Yoxlama təyin olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli teyin et", "teyin et"):
        return await _write_grading_assign(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana yoxlama təyin edək?")
    if ask:
        return ask
    draft.name = exam.title
    if draft.role is None:
        if pending is not None and draft.stage == "mode":
            if re.search(r"\bai\b", norm):
                draft.role = "ai"
            elif re.search(r"qarisiq|mixed", norm):
                draft.role = "mixed"
            elif re.search(r"marker|muellim", norm):
                draft.role = "marker"
        if draft.role is None:
            draft.stage = "mode"
            return _ask(prefix, draft, "Yoxlama üsulu: AI, marker, yoxsa qarışıq?", "Üsul?", ["AI", "Marker", "Qarışıq", "Ləğv et"])
    if draft.role in {"marker", "mixed"} and draft.user_id is None:
        markers = list((await db.scalars(select(MarkerProfile).where(MarkerProfile.is_active.is_(True)).order_by(MarkerProfile.id.desc()).limit(8))).all())
        users = {u.id: u for u in (await db.scalars(select(User).where(User.id.in_([m.user_id for m in markers])))).all()} if markers else {}
        if pending is not None and draft.stage == "who":
            hits = [m for m in markers if text.strip() == f"{users[m.user_id].full_name} №{m.user_id}" or norm_az(text) in norm_az(users.get(m.user_id).full_name if users.get(m.user_id) else "")]
            if len(hits) == 1:
                draft.user_id = hits[0].user_id
                draft.body = users[hits[0].user_id].full_name
        elif len(markers) == 1:
            draft.user_id = markers[0].user_id
            draft.body = users[markers[0].user_id].full_name
        if draft.user_id is None:
            if not markers:
                return BrainActionResult(answer="Marker yoxdur.", spoken_text="Marker yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı markerə təyin edək?", "Hansı marker?", [f"{users[m.user_id].full_name} №{m.user_id}" for m in markers[:6] if m.user_id in users])
    draft.stage = "confirm"
    who = f" · {draft.body}" if draft.body else ""
    return _ask(prefix, draft, f"{draft.name}: {draft.role} yoxlaması{who} təyin olunsun?", "Təyin edim?", ["Bəli, təyin et", "Ləğv et"])


async def _write_grading_assign(db, user, draft: RestDraft):
    from app.routers.open_questions import post_configure_exam_grading
    from app.schemas.open_questions import ConfigureExamGradingIn

    markers = [int(draft.user_id)] if draft.user_id else []
    try:
        out = await post_configure_exam_grading(
            int(draft.exam_id),
            ConfigureExamGradingIn(mode=draft.role or "ai", marker_user_ids=markers, run_ai_now=draft.role != "marker"),
            db,
            user,
        )
    except HTTPException as exc:
        return _fail(exc, "Yoxlama təyin olunmadı.")
    return _done(out.message or f"{draft.name}: yoxlama təyin olundu.", "/yoxlama", "Yoxlama")


async def try_bank_to_exam_command(db, user, text):
    prefix = "bankexam:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"imtahan", norm) and re.search(r"sual", norm) and re.search(r"baza|bank", norm) and not re.search(r"toplu", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Sualı işçi gətirə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Sual gətirilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli getir", "getir"):
        return await _write_bank_to_exam(db, user, pending)
    draft = pending or RestDraft()
    exam, ask = await _pick_exam(db, user, draft, text if pending is None or draft.stage == "exam" else "", prefix, "Hansı imtahana sual gətirək?")
    if ask:
        return ask
    draft.name = exam.title
    rows = list((await db.scalars(select(BankQuestion).order_by(BankQuestion.id.desc()).limit(8))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids or r.course_id is None]
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = [r for r in rows if text.strip() == f"№{r.id}" or text.strip().endswith(f"№{r.id}") or norm_az(text) in norm_az(r.stem)]
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.body = hits[0].stem[:80]
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.body = rows[0].stem[:80]
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bazada sual yoxdur.", spoken_text="Sual yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı sualı gətirək?", "Hansı sual?", [f"{r.stem[:40]} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: «{draft.body}» gətirilsin?", "Gətirim?", ["Bəli, gətir", "Ləğv et"])


async def _write_bank_to_exam(db, user, draft: RestDraft):
    from sqlalchemy import func

    from app.models.entities import Question
    from app.routers.questions import create_question_from_bank
    from app.schemas.question_bank import QuestionFromBankCreate

    nxt = int(await db.scalar(select(func.max(Question.order_index)).where(Question.exam_id == int(draft.exam_id))) or 0) + 1
    try:
        await create_question_from_bank(int(draft.exam_id), QuestionFromBankCreate(bank_question_id=int(draft.order_id), order_index=nxt), db, user)
    except HTTPException as exc:
        return _fail(exc, "Sual gətirilmədi.")
    return _done(f"{draft.name} imtahanına sual gətirildi.", f"/exams/yarat?exam={draft.exam_id}", "İmtahan")


async def try_course_grant_command(db, user, text):
    prefix = "grant:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"yoxlama", norm) and re.search(r"icaze", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="İcazə dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_course_grant(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "off" if re.search(r"bagla|gotur|sil", norm) else "on"
    exams = list((await db.scalars(select(Exam).where(Exam.course_id.is_(None), Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(12))).all())
    if draft.exam_id is None:
        if pending is not None and draft.stage == "exam":
            hits = _pick_hits(exams, text, lambda r: r.title)
            if len(hits) == 1:
                draft.exam_id = hits[0].id
                draft.name = hits[0].title
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
            draft.name = exams[0].title
        if draft.exam_id is None:
            if not exams:
                return BrainActionResult(answer="Platform imtahanı yoxdur.", spoken_text="İmtahan yoxdur.")
            draft.stage = "exam"
            return _ask(prefix, draft, "Hansı platform imtahanına icazə verək?", "Hansı imtahan?", [f"{r.title} №{r.id}" for r in exams[:6]])
    need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kursa icazə?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    draft.stage = "confirm"
    verb = "bağlansın" if draft.role == "off" else "verilsin"
    return _ask(prefix, draft, f"{draft.name}: {course.name if course else 'kurs'} yoxlama icazəsi {verb}?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_course_grant(db, user, draft: RestDraft):
    from app.routers.tickets import set_exam_course_grant
    from app.schemas.courses import CourseExamGrantSet

    try:
        await set_exam_course_grant(int(draft.exam_id), CourseExamGrantSet(course_id=int(draft.course_id), can_check=draft.role != "off"), db, user)
    except HTTPException as exc:
        return _fail(exc, "İcazə dəyişmədi.")
    return _done("Yoxlama icazəsi dəyişdi.", "/sales-tools", "Satış")


async def try_session_course_command(db, user, text):
    prefix = "sesscrs:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sessiya", norm) and re.search(r"kurs", norm) and re.search(r"qiymet|satis", norm) and re.search(r"deyis|yaz", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Sessiya kursu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_session_course(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "mode" if re.search(r"satis", norm) and not re.search(r"qiymet", norm) else "price"
    _session, ask = await _pick_session(db, user, draft, text if pending is None or draft.stage == "who" else "", prefix, "Hansı sessiyanın kursunu dəyişək?", True)
    if ask:
        return ask
    need = await _need_course(db, user, draft, text if pending is not None and draft.stage == "course" else "", prefix, "Hansı kurs?")
    if need:
        return need
    if draft.body is None:
        if pending is not None and draft.stage == "value":
            if draft.role == "mode":
                if re.search(r"pdf", norm):
                    draft.body = "pdf_and_scan"
                elif re.search(r"skan", norm):
                    draft.body = "scan_only"
                elif re.search(r"bilet", norm):
                    draft.body = "ticket"
            else:
                draft.body = _money(text)
        if draft.body is None:
            draft.stage = "value"
            hint = "Satış növü: bilet, pdf, yoxsa skan?" if draft.role == "mode" else "Yeni qiyməti yazın."
            opts = ["Bilet", "PDF", "Skan", "Ləğv et"] if draft.role == "mode" else ["Ləğv et"]
            return _ask(prefix, draft, hint, "Dəyər?", opts)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: kurs {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_session_course(db, user, draft: RestDraft):
    from app.routers.exam_sessions import SessionCoursePatchIn, patch_session_course

    payload = SessionCoursePatchIn(effective_mode=draft.body) if draft.role == "mode" else SessionCoursePatchIn(per_ticket_amount=float(draft.body or 0))
    try:
        await patch_session_course(int(draft.order_id), int(draft.course_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Sessiya kursu dəyişmədi.")
    return _done("Sessiya kursu dəyişdi.", "/sales-tools", "Satış")


async def try_booklet_entry_command(db, user, text):
    prefix = "bookent:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kitabca", norm) and re.search(r"qeydiyyat", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Kitabça qeydiyyatını işçi yaza bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Qeydiyyat yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_booklet_entry(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun kitabçasına qeydiyyat?")
    if need:
        return need
    course = await db.get(Course, int(draft.course_id))
    mode = (getattr(course, "booklet_mode", None) or "anonymous").strip().lower()
    if draft.role is None:
        grade = None
        if pending is not None and draft.stage == "grade":
            from app.services.brain_exam_command import _grade_of

            grade = _grade_of(norm) or (int(text) if text.strip().isdigit() else None)
        if grade:
            draft.role = str(grade)
        else:
            draft.stage = "grade"
            return _ask(prefix, draft, "Hansı sinif?", "Sinif?", ["Ləğv et"])
    if draft.email is None:
        if pending is not None and draft.stage == "section":
            draft.email = "rus" if re.search(r"rus", norm) else "az" if re.search(r"\baz|azerbaycan", norm) else None
        if draft.email is None:
            draft.stage = "section"
            return _ask(prefix, draft, "Bölmə: Azərbaycan, yoxsa Rus?", "Bölmə?", ["Azərbaycan", "Rus", "Ləğv et"])
    if draft.body is None:
        types = list((await db.scalars(select(ExamType).where(ExamType.is_active.is_(True)).order_by(ExamType.id).limit(8))).all())
        if pending is not None and draft.stage == "type":
            hits = [t for t in types if text.strip() == f"{t.label} №{t.id}" or norm_az(text) in {norm_az(t.label), t.slug}]
            if len(hits) == 1:
                draft.body = hits[0].slug
        elif len(types) == 1:
            draft.body = types[0].slug
        if draft.body is None:
            if not types:
                return BrainActionResult(answer="İmtahan növü yoxdur.", spoken_text="Növ yoxdur.")
            draft.stage = "type"
            return _ask(prefix, draft, "Hansı imtahan növü?", "Növ?", [f"{t.label} №{t.id}" for t in types[:6]])
    if mode in {"named", "both"} and not draft.name:
        if pending is not None and draft.stage == "person" and text.strip():
            draft.name = text.strip()[:128]
        else:
            draft.stage = "person"
            return _ask(prefix, draft, "Soyad, ad və ata adını yazın.", "Ad?", ["Ləğv et"])
    if mode in {"named", "both"} and not draft.password:
        fin = re.search(r"\b([A-Za-z0-9]{7})\b", text) if pending is not None and draft.stage == "fin" else None
        if fin:
            draft.password = fin.group(1)
        else:
            draft.stage = "fin"
            return _ask(prefix, draft, "FİN kodunu yazın.", "FİN?", ["Ləğv et"])
    draft.stage = "confirm"
    who = draft.name or "adsız"
    return _ask(prefix, draft, f"{course.name if course else 'Kurs'}: {who}, {draft.role}-ci sinif qeydiyyatı yazılsın?", "Yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_booklet_entry(db, user, draft: RestDraft):
    from app.routers.courses import create_booklet_entry
    from app.schemas.courses import CourseBookletEntryCreate

    course = await db.get(Course, int(draft.course_id))
    mode = (getattr(course, "booklet_mode", None) or "anonymous").strip().lower()
    parts = (draft.name or "").split()
    payload = CourseBookletEntryCreate(
        mode="named" if mode in {"named", "both"} else "anonymous",
        grade_level=int(draft.role or 0),
        language_section=draft.email or "az",
        exam_type_slug=draft.body or "",
        last_name=parts[0] if mode in {"named", "both"} and parts else None,
        first_name=parts[1] if mode in {"named", "both"} and len(parts) > 1 else None,
        father_name=" ".join(parts[2:]) if mode in {"named", "both"} and len(parts) > 2 else None,
        fin_code=draft.password if mode in {"named", "both"} else None,
    )
    try:
        await create_booklet_entry(int(draft.course_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Qeydiyyat yazılmadı.")
    return _done("Kitabça qeydiyyatı yazıldı.", f"/courses/{draft.course_id}?tab=booklet", "Kitabça")


async def try_ticket_edit_command(db, user, text):
    prefix = "tixed:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"\bbilet", norm) and re.search(r"deyis|sil", norm) and not re.search(r"pulsuz|odenissiz|limit|kvota", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Bileti işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Bilet dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "beli sil", "deyis", "sil"):
        return await _write_ticket_edit(db, user, pending)
    draft = pending or RestDraft()
    if draft.role is None:
        draft.role = "del" if re.search(r"\bsil", norm) else "edit"
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursun biletini dəyişək?")
    if need:
        return need
    rows = list((await db.scalars(select(ExamTicket).where(ExamTicket.course_id == int(draft.course_id)).order_by(ExamTicket.id.desc()).limit(8))).all())
    if draft.order_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.title)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].title
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].title
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Bilet yoxdur.", spoken_text="Bilet yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı bileti seçək?", "Hansı bilet?", [f"{r.title} №{r.id}" for r in rows[:6]])
    if draft.role == "del":
        draft.stage = "confirm"
        return _ask(prefix, draft, f"{draft.name} bileti silinsin?", "Silim?", ["Bəli, sil", "Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "value":
            draft.body = _money(text)
        if draft.body is None:
            draft.stage = "value"
            return _ask(prefix, draft, f"{draft.name}: yeni qiyməti yazın.", "Qiymət?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: qiymət {draft.body} olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_ticket_edit(db, user, draft: RestDraft):
    from app.routers.tickets import delete_ticket, update_ticket
    from app.schemas.tickets import ExamTicketUpdate

    try:
        if draft.role == "del":
            await delete_ticket(int(draft.order_id), db, user)
        else:
            await update_ticket(int(draft.order_id), ExamTicketUpdate(price_amount=float(draft.body or 0)), db, user)
    except HTTPException as exc:
        return _fail(exc, "Bilet dəyişmədi.")
    return _done("Bilet silindi." if draft.role == "del" else "Bilet dəyişdi.", f"/courses/{draft.course_id}?tab=tickets", "Biletlər")


async def try_sheet_assign_command(db, user, text):
    prefix = "sheetasg:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"kurs", norm) and re.search(r"kart|sablon|stok", norm) and re.search(r"teyin", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Kart təyin olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli teyin et", "teyin et"):
        return await _write_sheet_assign(db, user, pending)
    draft = pending or RestDraft()
    need = await _need_course(db, user, draft, text, prefix, "Hansı kursa kart təyin edək?")
    if need:
        return need
    if draft.role is None:
        draft.role = "stock" if re.search(r"stok", norm) else "preset"
    if draft.order_id is None:
        if draft.role == "stock":
            rows = list((await db.scalars(select(AnswerSheetStock).order_by(AnswerSheetStock.id.desc()).limit(8))).all())
            label = lambda r: r.name
        else:
            rows = list((await db.scalars(select(AnswerSheetLayoutPreset).order_by(AnswerSheetLayoutPreset.id.desc()).limit(8))).all())
            label = lambda r: r.name
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, label)
            if len(hits) == 1:
                draft.order_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.order_id = rows[0].id
            draft.name = rows[0].name
        if draft.order_id is None:
            if not rows:
                return BrainActionResult(answer="Kart yoxdur.", spoken_text="Kart yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı kartı təyin edək?", "Hansı kart?", [f"{label(r)} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Kursa {draft.name} təyin olunsun?", "Təyin edim?", ["Bəli, təyin et", "Ləğv et"])


async def _write_sheet_assign(db, user, draft: RestDraft):
    from app.routers.courses import create_course_sheet_assignment
    from app.schemas.courses import CourseSheetAssignmentCreate

    payload = CourseSheetAssignmentCreate(stock_id=int(draft.order_id)) if draft.role == "stock" else CourseSheetAssignmentCreate(preset_id=int(draft.order_id))
    try:
        await create_course_sheet_assignment(int(draft.course_id), payload, db, user)
    except HTTPException as exc:
        return _fail(exc, "Kart təyin olunmadı.")
    return _done("Kart təyin olundu.", f"/courses/{draft.course_id}", "Kurs")


async def try_cert_sync_command(db, user, text):
    prefix = "certsync:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"sertifikat", norm) and re.search(r"sinxron", norm)
    if pending is None and not start:
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Sertifikatı işçi sinxronlaşdıra bilər.", spoken_text="İcazə yoxdur.")
    if _stop(pending, norm):
        return BrainActionResult(answer="Sinxron dayanıb.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sinxron et", "sinxron et"):
        return await _write_cert_sync(db, user, pending)
    draft = pending or RestDraft()
    rows = list((await db.scalars(select(CertificateProgram).where(CertificateProgram.is_active.is_(True)).order_by(CertificateProgram.id.desc()).limit(8))).all())
    if user.role != UserRole.ADMIN:
        ids = {c.id for c in await _courses(db, user)}
        rows = [r for r in rows if r.course_id in ids]
    if draft.program_id is None:
        if pending is not None and draft.stage == "who":
            hits = _pick_hits(rows, text, lambda r: r.name)
            if len(hits) == 1:
                draft.program_id = hits[0].id
                draft.name = hits[0].name
        elif len(rows) == 1:
            draft.program_id = rows[0].id
            draft.name = rows[0].name
        if draft.program_id is None:
            if not rows:
                return BrainActionResult(answer="Sertifikat proqramı yoxdur.", spoken_text="Proqram yoxdur.")
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı proqramı sinxronlaşdıraq?", "Hansı proqram?", [f"{r.name} №{r.id}" for r in rows[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} sertifikatları sinxronlaşsın?", "Sinxron edim?", ["Bəli, sinxron et", "Ləğv et"])


async def _write_cert_sync(db, user, draft: RestDraft):
    from app.routers.certificates import run_sync

    try:
        await run_sync(int(draft.program_id), user, db)
    except HTTPException as exc:
        return _fail(exc, "Sinxron alınmadı.")
    return _done(f"{draft.name} sinxronlaşdı.", "/certificates", "Sertifikatlar")


async def try_storage_command(db, user, text):
    prefix = "storage:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    start = re.search(r"saxlama", norm) and re.search(r"muddet|ay", norm)
    if pending is None and not start:
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if _stop(pending, norm):
        return BrainActionResult(answer="Saxlama müddəti dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_storage(db, pending)
    draft = pending or RestDraft()
    from app.services.scan_storage_cleanup import get_retention_settings

    current = await get_retention_settings(db)
    if draft.body is None:
        hit = re.search(r"\b(\d{1,2})\b", text) if pending is not None and draft.stage == "value" else None
        if hit and 0 <= int(hit.group(1)) <= 60:
            draft.body = hit.group(1)
        else:
            draft.stage = "value"
            return _ask(prefix, draft, f"İndiki saxlama müddəti {current['retention_months']} ay. Yeni ay sayını yazın.", "Ay?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Saxlama müddəti {draft.body} ay olsun?", "Dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_storage(db, draft: RestDraft):
    from app.routers.admin_storage import StorageSettingsUpdate, update_storage_settings

    months = int(draft.body or 0)
    await update_storage_settings(StorageSettingsUpdate(retention_enabled=months > 0, retention_months=months), None, db)
    return _done(f"Saxlama müddəti {months} ay oldu.", "/admin/settings", "Ayarlar")


async def try_more_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    from app.services.brain_remain_commands import try_remain_commands

    remain = await try_remain_commands(db, user, text)
    if remain is not None:
        return remain
    for fn in (
        try_storage_command,
        try_cert_sync_command,
        try_sheet_assign_command,
        try_ticket_edit_command,
        try_booklet_entry_command,
        try_session_course_command,
        try_course_grant_command,
        try_bank_to_exam_command,
        try_grading_assign_command,
        try_apply_profile_command,
        try_formula_command,
        try_subject_edit_command,
        try_exam_type_edit_command,
        try_course_booklet_command,
        try_booklet_grant_command,
        try_booklet_refund_command,
        try_catalog_delete_command,
        try_stock_edit_command,
        try_subject_command,
        try_essay_operator_edit_command,
        try_reassign_command,
        try_bulk_approve_command,
        try_session_child_command,
        try_session_format_command,
        try_place_command,
        try_exam_type_command,
        try_free_quota_command,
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
