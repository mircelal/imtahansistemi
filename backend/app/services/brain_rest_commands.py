"""Ümumi beyin: otaq, operator, quruluş, nəticə, sertifikat, kurs və admin yazıları — təsdiqdən sonra."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime

from fastapi import HTTPException
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import (
    BonusReward,
    Certificate,
    CertificateProgram,
    ContentPost,
    Course,
    CourseOperator,
    CourseRoom,
    Exam,
    PushCampaign,
    Student,
    User,
    UserRole,
)
from app.services.brain_exam_command import _match_exams
from app.services.course_menu import MENU_KEYS, staff_allowed_courses
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)
_EMAIL = TypeAdapter(EmailStr)
_CONFIRM = {"beli", "tesdiq", "he", "ok"}


@dataclass
class RestDraft:
    course_id: int | None = None
    exam_id: int | None = None
    room_id: int | None = None
    order_id: int | None = None
    user_id: int | None = None
    program_id: int | None = None
    student_id: int | None = None
    capacity: int | None = None
    seat: int | None = None
    from_q: int | None = None
    to_q: int | None = None
    name: str | None = None
    email: str | None = None
    password: str | None = None
    role: str | None = None
    body: str | None = None
    extra: str | None = None
    stage: str = "course"


def _ask(prefix: str, draft: RestDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": prefix + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


def _done(msg: str, path: str, label: str) -> BrainActionResult:
    return BrainActionResult(answer=msg, spoken_text=msg, navigate_to=path, navigate_label=label, cards=[{"kind": "exam", "title": label, "subtitle": msg, "to": path}])


def _fail(exc: HTTPException, fallback: str) -> BrainActionResult:
    detail = exc.detail if isinstance(exc.detail, str) else fallback
    return BrainActionResult(answer=str(detail), spoken_text=str(detail))


def _yes(norm: str, *extra: str) -> bool:
    return norm in _CONFIRM or norm in extra


async def _last(db: AsyncSession, user: User, prefix: str) -> RestDraft | None:
    from app.models.entities import SystemBrainMessage
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(prefix):
            try:
                data = json.loads(to[len(prefix) :])
                fields = RestDraft.__dataclass_fields__
                clean = {}
                for key in fields:
                    if key not in data or data[key] in (None, ""):
                        continue
                    clean[key] = data[key]
                return RestDraft(**clean)
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _menu(db: AsyncSession, user: User, key: str) -> bool:
    menus = await allowed_menu_keys(db, user)
    return menus is None or key in menus


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


def _pick_course(courses: list[Course], text: str) -> Course | None:
    named = [c for c in courses if f"{c.name} №{c.id}" == text.strip()]
    if len(named) == 1:
        return named[0]
    norm = norm_az(text)
    hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
    if len(hits) == 1:
        return hits[0]
    if len(courses) == 1:
        return courses[0]
    return None


def _num(text: str) -> int | None:
    hit = re.search(r"\b(\d{1,4})\b", norm_az(text))
    return int(hit.group(1)) if hit else None


def _range(text: str) -> tuple[int, int] | None:
    hit = re.search(r"(\d{1,3})\s*[-–]\s*(\d{1,3})", text)
    if not hit:
        return None
    a, b = int(hit.group(1)), int(hit.group(2))
    return (min(a, b), max(a, b))


async def _need_course(db, user, draft, text, prefix, question) -> BrainActionResult | None:
    courses = await _courses(db, user)
    if not courses:
        return BrainActionResult(answer="Kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        picked = _pick_course(courses, text)
        if picked is None:
            draft.stage = "course"
            return _ask(prefix, draft, question, "Hansı kurs?", [f"{c.name} №{c.id}" for c in courses[:6]])
        draft.course_id = picked.id
    return None


def _flag_off() -> BrainActionResult | None:
    if get_settings().course_exam_b2c_sales_enabled:
        return None
    return BrainActionResult(answer="Kurs imtahan satışı aktiv deyil.", spoken_text="Satış bağlıdır.")


async def try_room_capacity_command(db, user, text):
    prefix = "roomcap:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"ota[qg]", norm) and re.search(r"tutum", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Otaq tutumunu satış işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Otaq tutumu dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_room_cap(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun otaq tutumunu dəyişək?")
    if ask:
        return ask
    rooms = list((await db.scalars(select(CourseRoom).where(CourseRoom.course_id == int(draft.course_id)).order_by(CourseRoom.id))).all())
    if not rooms:
        return BrainActionResult(answer="Bu kursda otaq yoxdur.", spoken_text="Otaq yoxdur.")
    if draft.room_id is None:
        hits = [r for r in rooms if r.name == str(_num(text) or "") or f"otaq {r.name}" in norm or f"{r.name} №{r.id}" == text.strip()]
        if len(hits) == 1:
            draft.room_id = hits[0].id
        elif len(rooms) == 1 and pending is None:
            draft.room_id = rooms[0].id
        else:
            draft.stage = "room"
            return _ask(prefix, draft, "Hansı otağın tutumunu dəyişək?", "Hansı otaq?", [f"Otaq {r.name}" for r in rooms[:6]])
    room = await db.get(CourseRoom, int(draft.room_id))
    if room is None:
        return BrainActionResult(answer="Otaq tapılmadı.", spoken_text="Otaq tapılmadı.")
    if draft.capacity is None:
        cap = _num(text) if pending is not None and draft.stage == "capacity" else None
        if cap and 1 <= cap <= 1000:
            draft.capacity = cap
        else:
            draft.stage = "capacity"
            return _ask(prefix, draft, f"Otaq {room.name}: indiki tutum {room.capacity}. Yeni tutum neçə olsun?", "Yeni tutum?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Otaq {room.name}: tutum {room.capacity} → {draft.capacity}. Dəyişim?", "Tutumu dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_room_cap(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        room = await db.get(CourseRoom, int(draft.room_id))
        if room is None:
            return BrainActionResult(answer="Otaq tapılmadı.", spoken_text="Otaq tapılmadı.")
        await seating.update_room(db, int(draft.course_id), room.id, room.name, int(draft.capacity))
        await db.flush()
        await seating.auto_assign(db, int(draft.course_id), strict=False)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Tutum yazılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    return _done(f"Otaq tutumu {draft.capacity} oldu.", path, "Oturacaq")


async def try_room_delete_command(db, user, text):
    prefix = "roomdel:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"ota[qg]", norm) and re.search(r"\bsil", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Otağı satış işçisi silə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Otaq silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli sil", "sil"):
        return await _write_room_del(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun otağını silək?")
    if ask:
        return ask
    rooms = list((await db.scalars(select(CourseRoom).where(CourseRoom.course_id == int(draft.course_id)).order_by(CourseRoom.id))).all())
    if not rooms:
        return BrainActionResult(answer="Silinəcək otaq yoxdur.", spoken_text="Otaq yoxdur.")
    if draft.room_id is None:
        hits = [r for r in rooms if r.name == str(_num(text) or "") or f"otaq {r.name}" == norm or f"Otaq {r.name}" == text.strip()]
        if len(hits) == 1:
            draft.room_id = hits[0].id
        elif len(rooms) == 1:
            draft.room_id = rooms[0].id
        else:
            draft.stage = "room"
            return _ask(prefix, draft, "Hansı otağı silək?", "Hansı otaq?", [f"Otaq {r.name}" for r in rooms[:6]])
    room = await db.get(CourseRoom, int(draft.room_id))
    if room is None:
        return BrainActionResult(answer="Otaq tapılmadı.", spoken_text="Otaq tapılmadı.")
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Otaq {room.name} silinsin? Buradakı yerlər boşalacaq.", "Otağı silim?", ["Bəli, sil", "Ləğv et"])


async def _write_room_del(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        await seating.delete_room(db, int(draft.course_id), int(draft.room_id))
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Otaq silinmedi.")
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    return _done("Otaq silindi.", path, "Oturacaq")


async def try_seat_command(db, user, text):
    prefix = "seatmv:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\byer", norm) and re.search(r"\bdeyis", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "sales"):
        return BrainActionResult(answer="Yeri satış işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    blocked = _flag_off()
    if blocked:
        return blocked
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Yer dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_seat(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursda yeri dəyişək?")
    if ask:
        return ask
    from app.services import seating

    people = (await seating.overview(db, int(draft.course_id))).get("participants") or []
    if not people:
        return BrainActionResult(answer="Yeri dəyişəcək təsdiqlənmiş bilet yoxdur.", spoken_text="Bilet yoxdur.")
    if draft.order_id is None:
        hits = [p for p in people if norm_az(p.get("student_name") or "") and norm_az(p.get("student_name") or "") in norm]
        if len(hits) == 1:
            draft.order_id = int(hits[0]["order_id"])
            draft.name = hits[0].get("student_name")
        elif pending is not None and draft.stage == "student":
            hits = [p for p in people if norm_az(text) and norm_az(text) in norm_az(p.get("student_name") or "")]
            if len(hits) == 1:
                draft.order_id = int(hits[0]["order_id"])
                draft.name = hits[0].get("student_name")
        if draft.order_id is None:
            draft.stage = "student"
            return _ask(prefix, draft, "Hansı şagirdin yerini dəyişək?", "Hansı şagird?", [str(p.get("student_name")) for p in people[:6]])
    rooms = list((await db.scalars(select(CourseRoom).where(CourseRoom.course_id == int(draft.course_id)))).all())
    if not rooms:
        return BrainActionResult(answer="Otaq yoxdur.", spoken_text="Otaq yoxdur.")
    if draft.room_id is None:
        if len(rooms) == 1:
            draft.room_id = rooms[0].id
        else:
            hits = [r for r in rooms if f"Otaq {r.name}" == text.strip() or r.name == str(_num(text) or "")]
            if len(hits) == 1:
                draft.room_id = hits[0].id
            else:
                draft.stage = "room"
                return _ask(prefix, draft, "Hansı otağa keçirək?", "Hansı otaq?", [f"Otaq {r.name}" for r in rooms[:6]])
    if draft.seat is None:
        seat = _num(text) if pending is not None and draft.stage == "seat" else None
        if seat:
            draft.seat = seat
        else:
            draft.stage = "seat"
            return _ask(prefix, draft, "Yeni yer nömrəsi neçədir?", "Yer nömrəsi?", ["Ləğv et"])
    room = await db.get(CourseRoom, int(draft.room_id))
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}: Otaq {room.name if room else ''}, yer {draft.seat}. Dəyişim?", "Yeri dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_seat(db, user, draft: RestDraft):
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        await seating.move_seat(db, int(draft.course_id), int(draft.order_id), int(draft.room_id), int(draft.seat))
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Yer yazılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    return _done(f"{draft.name} yer {draft.seat}-ə keçdi.", path, "Oturacaq")


async def _operators(db, course_id: int) -> list[User]:
    ids = list((await db.scalars(select(CourseOperator.operator_user_id).where(CourseOperator.course_id == course_id))).all())
    if not ids:
        return []
    return list((await db.scalars(select(User).where(User.id.in_(ids)).order_by(User.full_name))).all())


async def try_operator_detach_command(db, user, text):
    prefix = "opoff:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\boperator", norm) and re.search(r"\b(cixar|sil)", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operatoru menecer çıxara bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Operator çıxarılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli cixar", "cixar"):
        return await _write_detach(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursdan operatoru çıxaraq?")
    if ask:
        return ask
    ops = await _operators(db, int(draft.course_id))
    if not ops:
        return BrainActionResult(answer="Bu kursda operator yoxdur.", spoken_text="Operator yoxdur.")
    if draft.user_id is None:
        hits = [o for o in ops if norm_az(o.full_name) and norm_az(o.full_name) in norm]
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(ops) == 1 and pending is None:
            draft.user_id = ops[0].id
            draft.name = ops[0].full_name
        elif pending is not None and draft.stage == "who":
            hits = [o for o in ops if norm_az(text) in norm_az(o.full_name)]
            if len(hits) == 1:
                draft.user_id = hits[0].id
                draft.name = hits[0].full_name
        if draft.user_id is None:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı operatoru çıxaraq?", "Hansı operator?", [o.full_name for o in ops[:6]])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kursdan çıxarılsın?", "Operatoru çıxarım?", ["Bəli, çıxar", "Ləğv et"])


async def _write_detach(db, user, draft: RestDraft):
    from app.deps import ensure_course_manager_or_admin

    try:
        await ensure_course_manager_or_admin(int(draft.course_id), user, db)
        row = await db.scalar(
            select(CourseOperator).where(CourseOperator.course_id == int(draft.course_id), CourseOperator.operator_user_id == int(draft.user_id))
        )
        if row is None:
            return BrainActionResult(answer="Təyinat tapılmadı.", spoken_text="Təyinat yoxdur.")
        await db.delete(row)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Operator çıxarılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=operators"
    return _done(f"{draft.name} kursdan çıxarıldı.", path, "Operatorlar")


async def try_operator_password_command(db, user, text):
    prefix = "oppw:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsifre", norm) and re.search(r"\b(sifirla|deyis)", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Şifrəni menecer sıfırlaya bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Şifrə dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_password(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun operator şifrəsini sıfırlayaq?")
    if ask:
        return ask
    ops = await _operators(db, int(draft.course_id))
    if not ops:
        return BrainActionResult(answer="Bu kursda operator yoxdur.", spoken_text="Operator yoxdur.")
    if draft.user_id is None:
        hits = [o for o in ops if norm_az(o.full_name) and norm_az(o.full_name) in norm]
        if len(hits) == 1:
            draft.user_id = hits[0].id
            draft.name = hits[0].full_name
        elif len(ops) == 1:
            draft.user_id = ops[0].id
            draft.name = ops[0].full_name
        else:
            draft.stage = "who"
            return _ask(prefix, draft, "Hansı operatorun şifrəsini sıfırlayaq?", "Hansı operator?", [o.full_name for o in ops[:6]])
    raw = text.strip()
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
        else:
            retry = pending is not None and draft.stage == "password"
            draft.stage = "password"
            hint = "Şifrə ən azı 6 simvol olmalıdır." if retry else "Yeni şifrəni yazın. Ən azı 6 simvol."
            return _ask(prefix, draft, hint, "Yeni şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} üçün yeni şifrə yazılsın?", "Şifrəni dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_password(db, user, draft: RestDraft):
    from app.deps import ensure_course_manager_or_admin
    from app.routers.courses import _resolve_course_staff_user
    from app.security import hash_password

    try:
        await ensure_course_manager_or_admin(int(draft.course_id), user, db)
        target, _kind = await _resolve_course_staff_user(db, int(draft.course_id), int(draft.user_id))
        target.password_hash = hash_password(draft.password or "")
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Şifrə yazılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=operators"
    return _done(f"{draft.name} şifrəsi dəyişdi.", path, "Operatorlar")


async def _course_exams(db, user, course_id: int) -> list[Exam]:
    rows = list((await db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all())
    out = []
    for exam in rows:
        if exam.course_id == course_id or exam.course_id is None:
            out.append(exam)
    return out


async def try_structure_command(db, user, text):
    prefix = "struct:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bqurulus", norm) and re.search(r"\b(fenn|elave|saxla)", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "exam_structure"):
        return BrainActionResult(answer="Quruluşu icazəsi olan işçi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Quruluş dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli saxla", "saxla"):
        return await _write_structure(db, user, pending)
    draft = pending or RestDraft()
    ask = await _need_course(db, user, draft, text, prefix, "Hansı kursun imtahan quruluşunu dəyişək?")
    if ask:
        return ask
    exams = await _course_exams(db, user, int(draft.course_id))
    if not exams:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return _ask(prefix, draft, "Hansı imtahanın quruluşuna fənn əlavə edək?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in exams[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:80]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"{exam.title}: fənnin adını yazın.", "Fənn adı?", ["Ləğv et"])
    if draft.from_q is None or draft.to_q is None:
        span = _range(text) if pending is not None and draft.stage == "range" else None
        if span:
            draft.from_q, draft.to_q = span
        else:
            draft.stage = "range"
            return _ask(prefix, draft, f"Suallar hansı aralıqdadır? Məsələn 1-{exam.question_count or 10}.", "Sual aralığı?", ["Ləğv et"])
    if draft.to_q > int(exam.question_count or 0):
        draft.from_q = draft.to_q = None
        draft.stage = "range"
        return _ask(prefix, draft, f"Aralıq imtahanın {exam.question_count} sualından böyük ola bilməz.", "Aralıq uyğun deyil.", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(
        prefix,
        draft,
        f"{exam.title}: {draft.name}, suallar {draft.from_q}–{draft.to_q}. Quruluşa yazım?",
        "Quruluşu saxlayım?",
        ["Bəli, saxla", "Ləğv et"],
    )


async def _write_structure(db, user, draft: RestDraft):
    from app.deps import ensure_exam_write
    from app.services.exam_lifecycle import assert_exam_content_editable
    from app.services.grading_config import validate_grading_config

    try:
        exam = await ensure_exam_write(int(draft.exam_id), user, db)
        assert_exam_content_editable(exam)
        cfg = dict(exam.grading_config or {}) if isinstance(exam.grading_config, dict) else {}
        subjects = list(cfg.get("subjects") or [])
        blocks = list(cfg.get("question_blocks") or [])
        code = re.sub(r"[^a-z0-9]+", "", norm_az(draft.name or "fenn"))[:16] or "fenn"
        if any(str(s.get("code")) == code for s in subjects if isinstance(s, dict)):
            code = f"{code}{len(subjects) + 1}"
        subjects.append({"code": code, "title": draft.name, "weight": 1, "formula": "raw_sum"})
        blocks.append({"subject_code": code, "from_q": int(draft.from_q), "to_q": int(draft.to_q)})
        cfg["subjects"] = subjects
        cfg["question_blocks"] = blocks
        validate_grading_config(cfg, int(exam.question_count or 0))
        exam.grading_config = cfg
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Quruluş yazılmadı.")
    path = f"/exams/yarat?exam={int(draft.exam_id)}&wizardStep=1"
    return _done(f"{draft.name} quruluşa yazıldı.", path, "Quruluş")


async def try_publish_command(db, user, text):
    prefix = "publish:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and (re.search(r"aciq sual|yoxlama", norm) or not (re.search(r"\bnetic", norm) and re.search(r"\b(yayim|yayimla)", norm))):
        return None
    if user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Onlayn nəticəni administrator yayımlayır.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Nəticə yayımlanmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yayimla", "yayimla"):
        return await _write_publish(db, user, pending)
    draft = pending or RestDraft()
    from app.services.online_exam import is_online_exam

    exams = [ex for ex in (await db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all() if is_online_exam(ex)]
    if not exams:
        return BrainActionResult(answer="Yayımlanacaq onlayn imtahan yoxdur.", spoken_text="Onlayn imtahan yoxdur.")
    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return _ask(prefix, draft, "Hansı onlayn imtahanın nəticəsini yayımlayaq?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in exams[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None or not is_online_exam(exam):
        return BrainActionResult(answer="Bu imtahan onlayn rejimdə deyil.", spoken_text="Onlayn deyil.")
    if exam.results_published_at is not None:
        return BrainActionResult(answer=f"{exam.title}: nəticə artıq yayımlanıb.", spoken_text="Artıq yayımlanıb.")
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{exam.title} nəticələri şagirdlərə açılsın?", "Nəticəni yayımlayım?", ["Bəli, yayımla", "Ləğv et"])


async def _write_publish(db, user, draft: RestDraft):
    from app.deps import ensure_exam_write
    from app.services.online_exam import is_online_exam

    try:
        exam = await ensure_exam_write(int(draft.exam_id), user, db)
        if not is_online_exam(exam):
            return BrainActionResult(answer="Bu imtahan onlayn rejimdə deyil.", spoken_text="Onlayn deyil.")
        exam.results_published_at = datetime.utcnow()
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Nəticə yayımlanmadı.")
    path = f"/reports?exam={exam.id}"
    return _done(f"{exam.title} nəticələri yayımlandı.", path, "Nəticələr")


async def try_cert_issue_command(db, user, text):
    prefix = "certgive:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bsertifikat", norm) and re.search(r"\bver", norm)):
        return None
    if user.role not in _STAFF or not await _menu(db, user, "certificates"):
        return BrainActionResult(answer="Sertifikatı icazəsi olan işçi verə bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sertifikat verilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli ver", "ver"):
        return await _write_cert(db, user, pending)
    draft = pending or RestDraft()
    stmt = select(CertificateProgram).where(CertificateProgram.is_active.is_(True)).order_by(CertificateProgram.id.desc())
    if user.role != UserRole.ADMIN:
        courses = await staff_allowed_courses(db, user, "certificates")
        ids = [c.id for c in courses]
        if not ids:
            return BrainActionResult(answer="Sertifikat menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
        stmt = stmt.where(CertificateProgram.course_id.in_(ids))
    programs = list((await db.scalars(stmt.limit(20))).all())
    if not programs:
        return BrainActionResult(answer="Sertifikat proqramı yoxdur.", spoken_text="Proqram yoxdur.")
    if draft.program_id is None:
        if len(programs) == 1:
            draft.program_id = programs[0].id
        else:
            draft.stage = "program"
            return _ask(prefix, draft, "Hansı sertifikat proqramından verək?", "Hansı proqram?", [f"{p.name} №{p.id}" for p in programs[:6]])
    if draft.exam_id is None:
        exams = list((await db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(20))).all())
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return _ask(prefix, draft, "Hansı imtahan üzrə sertifikat verək?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in exams[:6]])
    if draft.student_id is None:
        if pending is not None and draft.stage == "student":
            students = list((await db.scalars(select(Student).where(Student.full_name.ilike(f"%{text.strip()}%")).limit(6))).all())
            if len(students) == 1:
                draft.student_id = students[0].id
                draft.name = students[0].full_name
        if draft.student_id is None:
            draft.stage = "student"
            return _ask(prefix, draft, "Hansı şagirdə sertifikat verək? Adını yazın.", "Şagird adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} üçün sertifikat verilsin?", "Sertifikatı verim?", ["Bəli, ver", "Ləğv et"])


async def _write_cert(db, user, draft: RestDraft):
    from app.routers.certificates import _placed_for_exam, _program
    from app.services import certificates as svc

    try:
        program = await _program(db, user, int(draft.program_id))
        placed = next((x for x in await _placed_for_exam(db, program, int(draft.exam_id)) if x.best.student_id == int(draft.student_id)), None)
        if placed is None:
            return BrainActionResult(answer="Şagirdin bu imtahan üzrə nəticəsi bu proqramın əhatəsində deyil.", spoken_text="Nəticə yoxdur.")
        existing = await db.scalar(
            select(Certificate).where(
                Certificate.program_id == program.id,
                Certificate.student_id == int(draft.student_id),
                Certificate.exam_id == int(draft.exam_id),
            )
        )
        if existing is not None and existing.status == svc.STATUS_ACTIVE:
            return BrainActionResult(answer="Bu sertifikat artıq verilib.", spoken_text="Artıq verilib.")
        student = await db.get(Student, int(draft.student_id))
        tier = svc.TIERS.get(placed.rank) if program.rule_type == "medals" else None
        if existing is not None:
            svc._apply_numbers(existing, placed, tier)
            existing.status, existing.revoked_at, existing.revoked_reason, existing.revoked_by_id = svc.STATUS_ACTIVE, None, None, None
            existing.is_auto, existing.issued_by_id = False, user.id
        else:
            await svc.create_certificate(db, program=program, student=student, exam=placed.best.exam, placed=placed, tier=tier, is_auto=False, issued_by_id=user.id)
        await db.commit()
    except HTTPException as exc:
        return _fail(exc, "Sertifikat verilmədi.")
    return _done(f"{draft.name} üçün sertifikat verildi.", "/certificates", "Sertifikatlar")


async def try_course_create_command(db, user, text):
    prefix = "courseadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bkurs", norm) and re.search(r"\b(yarat|elave)", norm)):
        return None
    if user.role != UserRole.ADMIN:
        return BrainActionResult(answer="Kursu yalnız administrator yarada bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Kurs yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_course(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Yeni kursun adını yazın.", "Kurs adı?", ["Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "mgr" and raw:
            draft.body = raw[:255]
        else:
            draft.stage = "mgr"
            return _ask(prefix, draft, "Menecerin adını yazın.", "Menecer adı?", ["Ləğv et"])
    if draft.email is None:
        hit = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw)
        if hit and pending is not None and draft.stage == "email":
            try:
                draft.email = str(_EMAIL.validate_python(hit.group(0)))
            except Exception:
                draft.email = None
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "Menecerin e-poçtunu yazın.", "E-poçt?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
        else:
            draft.stage = "password"
            return _ask(prefix, draft, "Menecer üçün şifrə yazın. Ən azı 6 simvol.", "Şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} kursu, menecer {draft.body} ({draft.email}) yaradılsın?", "Kursu yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_course(db, user, draft: RestDraft):
    from app.security import hash_password
    from app.services.course_wallet import ensure_course_wallet

    try:
        dup = await db.scalar(select(User).where(User.email == draft.email))
        if dup is not None:
            return BrainActionResult(answer="Bu e-poçt artıq qeydiyyatdadır.", spoken_text="E-poçt məşğuldur.")
        mgr = User(email=draft.email, full_name=(draft.body or "").strip(), password_hash=hash_password(draft.password or ""), role=UserRole.MANAGER)
        db.add(mgr)
        await db.flush()
        course = Course(name=(draft.name or "").strip(), manager_id=mgr.id, is_active=True, menu_permissions=list(MENU_KEYS))
        db.add(course)
        await db.flush()
        await ensure_course_wallet(db, course.id)
        await db.commit()
        await db.refresh(course)
    except HTTPException as exc:
        return _fail(exc, "Kurs yazılmadı.")
    return _done(f"{course.name} kursu yaradıldı.", f"/courses/{course.id}", "Kurs")


def _admin_only(user: User) -> BrainActionResult | None:
    if user.role == UserRole.ADMIN:
        return None
    return BrainActionResult(answer="Bu əmri administrator verə bilər.", spoken_text="İcazə yoxdur.")


async def try_user_create_command(db, user, text):
    prefix = "useradd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bistifadeci", norm) and re.search(r"\b(elave|yarat)", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="İstifadəçi yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_user(db, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.role is None:
        roles = {"muellim": "teacher", "teacher": "teacher", "operator": "operator", "admin": "admin", "administrator": "admin"}
        if pending is not None and draft.stage == "role" and norm in roles:
            draft.role = roles[norm]
        if draft.role is None:
            draft.stage = "role"
            return _ask(prefix, draft, "Rol nədir: müəllim, operator, yoxsa admin?", "Rol?", ["Müəllim", "Operator", "Admin", "Ləğv et"])
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "İstifadəçinin adını yazın.", "Ad?", ["Ləğv et"])
    if draft.email is None:
        hit = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw)
        if hit and pending is not None and draft.stage == "email":
            try:
                draft.email = str(_EMAIL.validate_python(hit.group(0)))
            except Exception:
                draft.email = None
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "E-poçtu yazın.", "E-poçt?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
        else:
            draft.stage = "password"
            return _ask(prefix, draft, "Şifrə yazın. Ən azı 6 simvol.", "Şifrə?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name}, {draft.email}, rol {draft.role} yaradılsın?", "İstifadəçini yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_user(db, draft: RestDraft):
    from app.security import hash_password

    role_map = {"admin": UserRole.ADMIN, "operator": UserRole.OPERATOR, "teacher": UserRole.TEACHER}
    exists = await db.scalar(select(User).where(User.email == draft.email))
    if exists is not None:
        return BrainActionResult(answer="Bu e-poçt artıq qeydiyyatdadır.", spoken_text="E-poçt məşğuldur.")
    row = User(email=draft.email, full_name=(draft.name or "").strip(), password_hash=hash_password(draft.password or ""), role=role_map[draft.role or "teacher"])
    db.add(row)
    await db.commit()
    return _done(f"{row.full_name} yaradıldı.", "/admin/users", "İstifadəçilər")


async def try_news_command(db, user, text):
    prefix = "newsadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\b(xeber|elan)", norm) and re.search(r"\b(yaz|elave|yarat)", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Xəbər yazılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yaz", "yaz"):
        return await _write_news(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Xəbərin başlığını yazın.", "Başlıq?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» qaralama kimi saxlanılsın?", "Xəbəri yazım?", ["Bəli, yaz", "Ləğv et"])


async def _write_news(db, user, draft: RestDraft):
    row = ContentPost(kind="blog", title=(draft.name or "").strip(), body="", is_published=False, created_by_id=user.id, created_at=datetime.utcnow())
    db.add(row)
    await db.commit()
    return _done(f"{row.title} qaralama kimi saxlanıldı.", "/admin/content", "Xəbərlər")


async def try_notify_command(db, user, text):
    prefix = "notify:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bbildiris", norm) and re.search(r"\b(gonder|yaz)", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Bildiriş göndərilmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli gonder", "gonder"):
        return await _write_notify(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Bildirişin başlığını yazın.", "Başlıq?", ["Ləğv et"])
    if draft.body is None:
        if pending is not None and draft.stage == "body" and raw:
            draft.body = raw[:4000]
        else:
            draft.stage = "body"
            return _ask(prefix, draft, "Bildirişin mətnini yazın.", "Mətn?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» bildirişi göndərilsin?", "Bildirişi göndərim?", ["Bəli, göndər", "Ləğv et"])


async def _write_notify(db, user, draft: RestDraft):
    from app.services.notify import enqueue_broadcast

    camp = PushCampaign(title=(draft.name or "").strip(), body=(draft.body or "").strip(), kind="broadcast", audience="pref_filter", status="pending", data={}, created_by_id=user.id, created_at=datetime.utcnow())
    db.add(camp)
    await db.commit()
    await db.refresh(camp)
    enqueue_broadcast(camp.id)
    return _done(f"{camp.title} bildirişi növbəyə düşdü.", "/admin/notifications", "Bildirişlər")


async def try_bonus_command(db, user, text):
    prefix = "bonusadd:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\bbonus", norm) and re.search(r"\b(elave|yarat)", norm)):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Bonusu administrator və ya menecer yarada bilər.", spoken_text="İcazə yoxdur.")
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Bonus yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli yarat", "yarat"):
        return await _write_bonus(db, user, pending)
    draft = pending or RestDraft()
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Bonusun adını yazın.", "Bonus adı?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"«{draft.name}» bonusu yaradılsın?", "Bonusu yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_bonus(db, user, draft: RestDraft):
    row = BonusReward(title=(draft.name or "").strip(), reward_type="other", payload_json={}, is_active=True, created_by_id=user.id)
    db.add(row)
    await db.commit()
    return _done(f"{row.title} bonusu yaradıldı.", "/admin/bonuses", "Bonuslar")


async def try_settings_command(db, user, text):
    prefix = "sysname:"
    pending = await _last(db, user, prefix)
    norm = norm_az(text)
    if pending is None and not (re.search(r"\b(sistem|ayar)", norm) and re.search(r"\bad", norm) and re.search(r"\bdeyis", norm)):
        return None
    denied = _admin_only(user)
    if denied:
        return denied
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sistem adı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and _yes(norm, "beli deyis", "deyis"):
        return await _write_settings(db, pending)
    draft = pending or RestDraft()
    from app.routers.settings import DEFAULT_SYSTEM_NAME, KEY_SYSTEM_NAME, _get_setting

    current = await _get_setting(db, KEY_SYSTEM_NAME) or DEFAULT_SYSTEM_NAME
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, f"İndiki sistem adı: {current}. Yeni adı yazın.", "Yeni ad?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Sistem adı {current} → {draft.name}. Dəyişim?", "Adı dəyişim?", ["Bəli, dəyiş", "Ləğv et"])


async def _write_settings(db, draft: RestDraft):
    from app.routers.settings import KEY_SYSTEM_NAME, _set_setting

    await _set_setting(db, KEY_SYSTEM_NAME, (draft.name or "").strip())
    await db.commit()
    return _done(f"Sistem adı {draft.name} oldu.", "/admin/settings", "Ayarlar")


async def try_rest_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_room_capacity_command,
        try_room_delete_command,
        try_seat_command,
        try_operator_detach_command,
        try_operator_password_command,
        try_structure_command,
        try_publish_command,
        try_cert_issue_command,
        try_course_create_command,
        try_user_create_command,
        try_news_command,
        try_notify_command,
        try_bonus_command,
        try_settings_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
