"""Ümumi beyin: qalan satış, otaq, operator, şablon, sual və hesablama yazıları — təsdiqdən sonra."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import (
    AnswerSheetLayoutPreset,
    BankQuestion,
    Course,
    CourseExamListing,
    CourseOperator,
    CourseRoom,
    Exam,
    ExamScoringProfile,
    QuestionType,
    User,
    UserRole,
)
from app.services.brain_exam_command import _match_exams
from app.services.course_exam_listings import delete_grade_price, get_listing_for_course_exam, list_grade_prices
from app.services.course_menu import staff_allowed_courses
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STAFF = (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR)
_EMAIL = TypeAdapter(EmailStr)
_SHEET_SEED = {
    "identity_section": True,
    "layout_mode": "freeform",
    "paper_size": "A4",
    "title": "CAVAB KARTI",
    "question_count": 30,
    "options_per_question": 5,
    "columns_count": 4,
}


@dataclass
class Draft:
    kind: str = ""
    course_id: int | None = None
    exam_id: int | None = None
    grade: int | None = None
    price: float | None = None
    name: str | None = None
    email: str | None = None
    password: str | None = None
    capacity: int | None = None
    stem: str | None = None
    answer: str | None = None
    stage: str = "course"


def _ask(prefix: str, draft: Draft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": prefix + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


def _done(msg: str, path: str, label: str, card: dict) -> BrainActionResult:
    return BrainActionResult(answer=msg, spoken_text=msg, navigate_to=path, navigate_label=label, cards=[card])


def _err(exc: HTTPException, fallback: str) -> BrainActionResult:
    detail = exc.detail if isinstance(exc.detail, str) else fallback
    return BrainActionResult(answer=str(detail), spoken_text=str(detail))


async def _last(db: AsyncSession, user: User, prefix: str) -> Draft | None:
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
                return Draft(
                    kind=str(data.get("kind") or ""),
                    course_id=int(data["course_id"]) if data.get("course_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    grade=int(data["grade"]) if data.get("grade") else None,
                    price=float(data["price"]) if data.get("price") is not None else None,
                    name=str(data["name"]) if data.get("name") else None,
                    email=str(data["email"]) if data.get("email") else None,
                    password=str(data["password"]) if data.get("password") else None,
                    capacity=int(data["capacity"]) if data.get("capacity") else None,
                    stem=str(data["stem"]) if data.get("stem") else None,
                    answer=str(data["answer"]) if data.get("answer") else None,
                    stage=str(data.get("stage") or "course"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _grade_of(text: str) -> int | None:
    norm = norm_az(text)
    hit = re.search(r"\b(\d{1,2})\s*(?:ci|cu)?\s*sinif\b", norm) or re.search(r"\bsinif\s*(\d{1,2})\b", norm)
    if hit:
        grade = int(hit.group(1))
        return grade if 1 <= grade <= 11 else None
    if re.fullmatch(r"\d{1,2}", norm):
        grade = int(norm)
        return grade if 1 <= grade <= 11 else None
    return None


def _cap_of(text: str) -> int | None:
    norm = norm_az(text)
    hit = re.search(r"\b(\d{1,4})\b", norm)
    if not hit:
        return None
    value = int(hit.group(1))
    return value if 1 <= value <= 1000 else None


def _letter_of(text: str) -> str | None:
    norm = norm_az(text)
    words = {"a": "A", "be": "B", "b": "B", "ce": "C", "c": "C", "de": "D", "d": "D", "e": "E"}
    if norm in words:
        return words[norm]
    hit = re.search(r"\b([a-e])\b", norm)
    return hit.group(1).upper() if hit else None


async def _menu_ok(db: AsyncSession, user: User, key: str) -> bool:
    menus = await allowed_menu_keys(db, user)
    return menus is None or key in menus


async def _sales_courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


def _pick_course(courses: list[Course], text: str) -> Course | None:
    norm = norm_az(text)
    hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
    if len(hits) == 1:
        return hits[0]
    named = [c for c in courses if f"{c.name} №{c.id}" == text.strip()]
    if len(named) == 1:
        return named[0]
    if len(courses) == 1:
        return courses[0]
    return None


def looks_like_grade_delete(text: str) -> bool:
    norm = norm_az(text)
    return bool(re.search(r"\bsinif", norm) and re.search(r"\bqiymet", norm) and re.search(r"\bsil", norm))


def looks_like_room(text: str) -> bool:
    norm = norm_az(text)
    return bool(re.search(r"\botaq", norm) and re.search(r"\b(elave|yarat)", norm))


def looks_like_operator(text: str) -> bool:
    norm = norm_az(text)
    return bool(re.search(r"\boperator", norm) and re.search(r"\b(elave|yarat|devet)", norm) and not re.search(r"aciq\s+sual|yoxlama", norm))


def looks_like_sheet(text: str) -> bool:
    norm = norm_az(text)
    sheet = re.search(r"\b(sablon|kagiz|vereq)", norm)
    return bool(sheet and re.search(r"\b(yarat|elave)", norm) and (re.search(r"\bcavab", norm) or re.search(r"\bsablon", norm)) and not re.search(r"\bstok", norm))


def looks_like_bank(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bimtahan", norm) or re.search(r"\boperator", norm) or re.search(r"\bfenn", norm) or re.search(r"\bai\b", norm) or re.search(r"\bdest", norm):
        return False
    return bool(re.search(r"\bsual", norm) and re.search(r"\b(elave|yarat)", norm))


def looks_like_score(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\b(deyis|duzelt|sil|formul|tetbiq|imtahan|klon)", norm):
        return False
    return bool(re.search(r"\bhesablama", norm) and re.search(r"\b(profil|elave|yarat)", norm))


async def try_grade_delete_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "gradedel:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_grade_delete(text):
        return None
    if user.role not in _STAFF or not await _menu_ok(db, user, "sales"):
        return BrainActionResult(answer="Sinif qiymətini satış işçisi silə bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sinif qiyməti silinmedi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli sil", "sil", "tesdiq", "he", "ok"}:
        return await _write_grade_delete(db, user, pending)

    draft = pending or Draft(kind="gradedel")
    courses = await _sales_courses(db, user)
    if not courses:
        return BrainActionResult(answer="Qiymət üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        picked = _pick_course(courses, text)
        if picked is None:
            draft.stage = "course"
            return _ask(prefix, draft, "Hansı kursun sinif qiymətini silək?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in courses[:6]])
        draft.course_id = picked.id
    if draft.grade is None:
        grade = _grade_of(text)
        if grade is not None:
            draft.grade = grade
    listings = list((await db.scalars(select(CourseExamListing).where(CourseExamListing.course_id == int(draft.course_id)))).all())
    exams: list[Exam] = []
    for listing in listings:
        rows = await list_grade_prices(db, int(listing.id))
        if draft.grade is not None and not any(int(r.grade_level) == int(draft.grade) for r in rows):
            continue
        if not rows:
            continue
        exam = await db.get(Exam, int(listing.exam_id)) if listing.exam_id else None
        if exam is not None:
            exams.append(exam)
    if not exams:
        return BrainActionResult(answer="Silinəcək sinif qiyməti tapılmadı.", spoken_text="Sinif qiyməti yoxdur.")
    if draft.exam_id is None:
        picked_ex = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked_ex) == 1:
            draft.exam_id = picked_ex[0].id
        elif len(exams) == 1 and not picked_ex:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            return _ask(prefix, draft, "Hansı imtahanın sinif qiymətini silək?", "Hansı imtahan?", [f"{ex.title} №{ex.id}" for ex in (picked_ex or exams)[:6]])
    exam = await db.get(Exam, int(draft.exam_id))
    listing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=int(draft.exam_id))
    if exam is None or listing is None:
        return BrainActionResult(answer="Satış tapılmadı.", spoken_text="Satış tapılmadı.")
    rows = await list_grade_prices(db, int(listing.id))
    if draft.grade is None:
        if len(rows) == 1:
            draft.grade = int(rows[0].grade_level)
        else:
            draft.stage = "grade"
            return _ask(prefix, draft, f"{exam.title}: hansı sinfin qiymətini silək?", "Hansı sinif?", [f"{int(r.grade_level)}-ci sinif" for r in rows[:6]])
    row = next((r for r in rows if int(r.grade_level) == int(draft.grade)), None)
    if row is None:
        return BrainActionResult(answer="Bu sinif üçün ayrıca qiymət yoxdur.", spoken_text="Sinif qiyməti yoxdur.")
    draft.price = float(row.price_amount or 0)
    draft.stage = "confirm"
    return _ask(
        prefix,
        draft,
        f"{exam.title}: {int(draft.grade)}-ci sinif qiyməti {draft.price:g} AZN silinsin? Ümumi qiymət qalacaq.",
        "Sinif qiymətini silim?",
        ["Bəli, sil", "Ləğv et"],
    )


async def _write_grade_delete(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if draft.course_id is None or draft.exam_id is None or draft.grade is None:
        return BrainActionResult(answer="Silinəcək sinif qiyməti seçilməyib.", spoken_text="Qiymət seçilməyib.")
    from app.deps import ensure_course_write

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        exam = await db.get(Exam, int(draft.exam_id))
        listing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=int(draft.exam_id))
        if exam is None or listing is None:
            return BrainActionResult(answer="Satış tapılmadı.", spoken_text="Satış tapılmadı.")
        await delete_grade_price(db, listing, grade_level=int(draft.grade))
        await db.commit()
    except HTTPException as exc:
        return _err(exc, "Sinif qiyməti silinmedi.")
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    msg = f"{exam.title}: {int(draft.grade)}-ci sinif qiyməti silindi."
    return _done(msg, path, "Satış", {"kind": "exam", "title": exam.title, "subtitle": f"{int(draft.grade)}-ci sinif", "metric": "Silindi", "to": path})


async def try_room_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "roomadd:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_room(text):
        return None
    if user.role not in _STAFF or not await _menu_ok(db, user, "sales"):
        return BrainActionResult(answer="Otağı satış işçisi əlavə edə bilər.", spoken_text="İcazə yoxdur.")
    if not get_settings().course_exam_b2c_sales_enabled:
        return BrainActionResult(answer="Kurs imtahan satışı aktiv deyil.", spoken_text="Satış bağlıdır.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Otaq əlavə olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli elave et", "elave et", "tesdiq", "he", "ok"}:
        return await _write_room(db, user, pending)

    draft = pending or Draft(kind="roomadd")
    courses = await _sales_courses(db, user)
    if not courses:
        return BrainActionResult(answer="Otaq üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        picked = _pick_course(courses, text)
        if picked is None:
            draft.stage = "course"
            return _ask(prefix, draft, "Hansı kursa otaq əlavə edək?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in courses[:6]])
        draft.course_id = picked.id
    if draft.capacity is None and (pending is None or draft.stage in {"course", "capacity"}):
        cap = _cap_of(text) if pending is not None or re.search(r"\botaq", norm) else None
        if pending is not None and draft.stage == "capacity":
            cap = _cap_of(text)
        if cap is not None and not (pending is None and cap <= 11 and re.search(r"\bsinif", norm)):
            draft.capacity = cap
    if draft.capacity is None:
        draft.stage = "capacity"
        return _ask(prefix, draft, "Otağın tutumu neçə nəfər olsun?", "Tutum neçədir?", ["Ləğv et"])
    rooms = list((await db.scalars(select(CourseRoom).where(CourseRoom.course_id == int(draft.course_id)))).all())
    draft.name = str(max([int(r.name) for r in rooms if re.fullmatch(r"\d+", r.name)] or [0]) + 1)
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Otaq {draft.name}, tutum {draft.capacity}. Əlavə edim?", "Otağı əlavə edim?", ["Bəli, əlavə et", "Ləğv et"])


async def _write_room(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if draft.course_id is None or not draft.name or draft.capacity is None:
        return BrainActionResult(answer="Otaq seçilməyib.", spoken_text="Otaq seçilməyib.")
    from app.deps import ensure_course_write
    from app.services import seating

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        db.add(CourseRoom(course_id=int(draft.course_id), name=draft.name, capacity=int(draft.capacity)))
        await db.flush()
        await seating.auto_assign(db, int(draft.course_id), strict=False)
        await db.commit()
    except HTTPException as exc:
        return _err(exc, "Otaq yazılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    msg = f"Otaq {draft.name}, tutum {draft.capacity} əlavə olundu."
    return _done(msg, path, "Oturacaq", {"kind": "exam", "title": f"Otaq {draft.name}", "subtitle": "Tutum", "metric": str(draft.capacity), "to": path})


async def try_operator_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "opadd:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_operator(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Operatoru menecer və ya administrator əlavə edə bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Operator əlavə olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli elave et", "elave et", "tesdiq", "he", "ok"}:
        return await _write_operator(db, user, pending)

    draft = pending or Draft(kind="opadd")
    courses = await _sales_courses(db, user)
    if user.role == UserRole.MANAGER:
        courses = [c for c in courses if c.manager_id == user.id]
    if not courses:
        return BrainActionResult(answer="Operator üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        picked = _pick_course(courses, text)
        if picked is None:
            draft.stage = "course"
            return _ask(prefix, draft, "Hansı kursa operator əlavə edək?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in courses[:6]])
        draft.course_id = picked.id
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw and norm not in _CANCEL:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Operatorun adını yazın.", "Ad nədir?", ["Ləğv et"])
    if draft.email is None:
        hit = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw)
        if hit and (pending is None or draft.stage == "email" or draft.stage == "name"):
            try:
                draft.email = str(_EMAIL.validate_python(hit.group(0)))
            except Exception:
                draft.email = None
        if draft.email is None:
            draft.stage = "email"
            return _ask(prefix, draft, "Operatorun e-poçtunu yazın.", "E-poçt nədir?", ["Ləğv et"])
    if draft.password is None:
        if pending is not None and draft.stage == "password" and len(raw) >= 6:
            draft.password = raw[:128]
        else:
            retry = pending is not None and draft.stage == "password"
            draft.stage = "password"
            hint = "Şifrə ən azı 6 simvol olmalıdır." if retry else "Operator üçün şifrə yazın. Ən azı 6 simvol."
            return _ask(prefix, draft, hint, "Şifrə nədir?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(
        prefix,
        draft,
        f"{draft.name}, {draft.email} operator kimi əlavə olunsun?",
        "Operatoru əlavə edim?",
        ["Bəli, əlavə et", "Ləğv et"],
    )


async def _write_operator(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if draft.course_id is None or not draft.name or not draft.email or not draft.password:
        return BrainActionResult(answer="Operator məlumatı tam deyil.", spoken_text="Məlumat çatışmır.")
    from app.deps import ensure_course_manager_or_admin
    from app.security import hash_password
    from app.services.course_menu import effective_operator_menu

    try:
        course = await ensure_course_manager_or_admin(int(draft.course_id), user, db)
        dup = await db.scalar(select(User).where(User.email == draft.email))
        if dup is not None:
            return BrainActionResult(answer="Bu e-poçt artıq sistemdə qeydiyyatdadır.", spoken_text="E-poçt məşğuldur.")
        op_user = User(email=draft.email, full_name=draft.name.strip(), password_hash=hash_password(draft.password), role=UserRole.OPERATOR)
        db.add(op_user)
        await db.flush()
        db.add(CourseOperator(course_id=course.id, operator_user_id=op_user.id, menu_permissions=None))
        await db.commit()
    except HTTPException as exc:
        return _err(exc, "Operator yazılmadı.")
    path = f"/courses/{int(draft.course_id)}?tab=operators"
    menus = ", ".join(effective_operator_menu(course.menu_permissions, None)[:4])
    msg = f"{draft.name} operator kimi əlavə olundu."
    return _done(msg, path, "Operatorlar", {"kind": "exam", "title": draft.name, "subtitle": draft.email, "metric": menus or "Operator", "to": path})


async def _scoped(db: AsyncSession, user: User, key: str) -> list[Course] | None:
    if user.role == UserRole.ADMIN:
        return None
    return await staff_allowed_courses(db, user, key)


async def try_sheet_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "sheetadd:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_sheet(text):
        return None
    if user.role not in _STAFF or not await _menu_ok(db, user, "answer_sheet"):
        return BrainActionResult(answer="Cavab kağızı şablonunu icazəsi olan işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Şablon yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli yarat", "yarat", "tesdiq", "he", "ok"}:
        return await _write_sheet(db, user, pending)

    draft = pending or Draft(kind="sheetadd")
    scoped = await _scoped(db, user, "answer_sheet")
    if scoped is not None:
        if not scoped:
            return BrainActionResult(answer="Cavab vərəqi menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
        if draft.course_id is None:
            picked = _pick_course(scoped, text)
            if picked is None:
                draft.stage = "course"
                return _ask(prefix, draft, "Hansı kurs üçün şablon yaradaq?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in scoped[:6]])
            draft.course_id = picked.id
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Şablonun adını yazın.", "Şablon adı nədir?", ["Ləğv et"])
    where = "ümumi şablon" if draft.course_id is None else "kurs şablonu"
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} adlı {where} yaradılsın?", "Şablonu yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_sheet(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if not draft.name:
        return BrainActionResult(answer="Şablon adı yazılmayıb.", spoken_text="Ad yoxdur.")
    from app.deps import ensure_course_write
    from app.routers.answer_sheet_presets import _strip_volatile_from_preset_config
    from app.services.course_caps import assert_course_can_design
    from app.services.layout_normalize import apply_layout_publish_guards

    try:
        if draft.course_id is None:
            if user.role != UserRole.ADMIN:
                return BrainActionResult(answer="Ümumi şablon yalnız administrator yarada bilər.", spoken_text="İcazə yoxdur.")
        else:
            await ensure_course_write(int(draft.course_id), user, db)
            await assert_course_can_design(db, int(draft.course_id), user)
        clean = apply_layout_publish_guards(_strip_volatile_from_preset_config(dict(_SHEET_SEED)), preserve_identity_positions=True)
        row = AnswerSheetLayoutPreset(course_id=draft.course_id, name=draft.name.strip(), template_config=clean, is_active=True)
        db.add(row)
        await db.commit()
        await db.refresh(row)
    except HTTPException as exc:
        return _err(exc, "Şablon yazılmadı.")
    except Exception:
        return BrainActionResult(answer="Şablon yazılmadı.", spoken_text="Şablon yazılmadı.")
    path = f"/designer?presetId={row.id}"
    msg = f"{row.name} şablonu yaradıldı."
    return _done(msg, path, "Dizayner", {"kind": "exam", "title": row.name, "subtitle": "Cavab kağızı", "metric": "Şablon", "to": path})


async def try_bank_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "bankadd:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_bank(text):
        return None
    if user.role not in _STAFF or not await _menu_ok(db, user, "question_bank"):
        return BrainActionResult(answer="Sualı sual bazası icazəsi olan işçi əlavə edə bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sual əlavə olunmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli elave et", "elave et", "tesdiq", "he", "ok"}:
        return await _write_bank(db, user, pending)

    draft = pending or Draft(kind="bankadd")
    scoped = await _scoped(db, user, "question_bank")
    if scoped is not None:
        if not scoped:
            return BrainActionResult(answer="Sual bazası menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
        if draft.course_id is None:
            picked = _pick_course(scoped, text)
            if picked is None:
                draft.stage = "course"
                return _ask(prefix, draft, "Hansı kursun sual bazasına əlavə edək?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in scoped[:6]])
            draft.course_id = picked.id
    raw = text.strip()
    if draft.stem is None:
        if pending is not None and draft.stage == "stem" and raw:
            draft.stem = raw[:4000]
        else:
            draft.stage = "stem"
            return _ask(prefix, draft, "Sualın mətnini yazın.", "Sual mətni nədir?", ["Ləğv et"])
    if draft.answer is None:
        letter = _letter_of(text) if pending is not None and draft.stage == "answer" else None
        if letter:
            draft.answer = letter
        else:
            draft.stage = "answer"
            return _ask(prefix, draft, "Düzgün cavab A, B, C, D və ya E?", "Düzgün cavab hansıdır?", ["A", "B", "C", "D", "E", "Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"Sual: {draft.stem}. Düzgün cavab {draft.answer}. Əlavə edim?", "Sualı əlavə edim?", ["Bəli, əlavə et", "Ləğv et"])


async def _write_bank(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if not draft.stem or not draft.answer:
        return BrainActionResult(answer="Sual tam deyil.", spoken_text="Sual çatışmır.")
    from app.routers.question_bank import _bank_scope
    from app.services.bank_question_options import normalize_bank_options
    from app.services.html_sanitize import sanitize_question_html

    try:
        scope = await _bank_scope(db, user, draft.course_id)
        options = normalize_bank_options(
            QuestionType.MCQ,
            {"choices": [{"key": k, "html": k} for k in "ABCDE"], "correct_key": draft.answer},
        )
        row = BankQuestion(
            course_id=scope,
            qtype=QuestionType.MCQ,
            stem=sanitize_question_html(draft.stem),
            options=options,
            points=1.0,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    except HTTPException as exc:
        return _err(exc, "Sual yazılmadı.")
    path = "/question-bank"
    msg = f"Sual bazaya əlavə olundu. Düzgün cavab {draft.answer}."
    return _done(msg, path, "Sual bazası", {"kind": "exam", "title": draft.stem[:80], "subtitle": "Sual bazası", "metric": draft.answer, "to": path})


async def try_score_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    prefix = "scoreadd:"
    pending = await _last(db, user, prefix)
    if pending is None and not looks_like_score(text):
        return None
    if user.role not in _STAFF or not await _menu_ok(db, user, "scoring"):
        return BrainActionResult(answer="Hesablama profilini icazəsi olan işçi yarada bilər.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Profil yaradılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in {"beli", "beli yarat", "yarat", "tesdiq", "he", "ok"}:
        return await _write_score(db, user, pending)

    draft = pending or Draft(kind="scoreadd")
    scoped = await _scoped(db, user, "scoring")
    if scoped is not None:
        if not scoped:
            return BrainActionResult(answer="Hesablama menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
        if draft.course_id is None:
            picked = _pick_course(scoped, text)
            if picked is None:
                draft.stage = "course"
                return _ask(prefix, draft, "Hansı kurs üçün profil yaradaq?", "Hansı kurs?", [f"{c.name} №{c.id}" for c in scoped[:6]])
            draft.course_id = picked.id
    raw = text.strip()
    if draft.name is None:
        if pending is not None and draft.stage == "name" and raw:
            draft.name = raw[:255]
        else:
            draft.stage = "name"
            return _ask(prefix, draft, "Hesablama profilinin adını yazın.", "Profil adı nədir?", ["Ləğv et"])
    draft.stage = "confirm"
    return _ask(prefix, draft, f"{draft.name} adlı hesablama profili yaradılsın?", "Profili yaradım?", ["Bəli, yarat", "Ləğv et"])


async def _write_score(db: AsyncSession, user: User, draft: Draft) -> BrainActionResult:
    if not draft.name:
        return BrainActionResult(answer="Profil adı yazılmayıb.", spoken_text="Ad yoxdur.")
    from app.routers.exam_scoring_profiles import _write_scope
    from app.services.exam_types import normalize_exam_category

    try:
        scope = await _write_scope(db, user, draft.course_id)
        row = ExamScoringProfile(
            course_id=scope,
            name=draft.name.strip(),
            category=await normalize_exam_category(db, "custom"),
            formula_config={},
            is_builtin=False,
            is_active=True,
            created_by_id=user.id,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    except HTTPException as exc:
        return _err(exc, "Profil yazılmadı.")
    path = "/scoring-profiles"
    msg = f"{row.name} hesablama profili yaradıldı."
    return _done(msg, path, "Hesablama", {"kind": "exam", "title": row.name, "subtitle": "Hesablama", "metric": "Profil", "to": path})


async def try_batch_commands(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    for fn in (
        try_grade_delete_command,
        try_room_command,
        try_operator_command,
        try_sheet_command,
        try_bank_command,
        try_score_command,
    ):
        res = await fn(db, user, text)
        if res is not None:
            return res
    return None
