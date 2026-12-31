"""Ümumi beyin: «sinif qiymətini dəyiş» — indiki sinif qiyməti göstərilir, təsdiqdən sonra yazılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_exam_listings import (
    create_listing,
    get_listing_for_course_exam,
    list_eligible_exams,
    list_grade_prices,
    resolve_listing_price,
    upsert_grade_price,
)
from app.services.session_courses import course_list_price
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_PENDING = "gradeprice:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli deyis", "beli yaz", "deyis", "yaz", "tesdiq", "he", "ok"}


@dataclass
class GradePriceDraft:
    course_id: int | None = None
    exam_id: int | None = None
    grade: int | None = None
    price: float | None = None
    stage: str = "course"


def looks_like_grade_price(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbal\b", norm):
        return False
    return bool(re.search(r"\bsinif", norm) and re.search(r"\bqiymet", norm) and re.search(r"\bdeyis", norm))


def _ask(draft: GradePriceDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> GradePriceDraft | None:
    from app.models.entities import SystemBrainMessage
    from app.services.system_brain import unpack_message_content

    row = await db.scalar(
        select(SystemBrainMessage).where(SystemBrainMessage.user_id == user.id).order_by(SystemBrainMessage.id.desc()).limit(1)
    )
    if row is None or "assistant" not in row.role:
        return None
    for card in unpack_message_content(row.content)[1]:
        to = str(card.get("to") or "")
        if card.get("kind") == "pending" and to.startswith(_PENDING):
            try:
                data = json.loads(to[len(_PENDING) :])
                price = data.get("price")
                return GradePriceDraft(
                    course_id=int(data["course_id"]) if data.get("course_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    grade=int(data["grade"]) if data.get("grade") else None,
                    price=float(price) if price is not None else None,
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


def _price_of(text: str, stage: str) -> float | None:
    norm = norm_az(text).replace(",", ".")
    if stage != "price" and not re.search(r"\b(azn|manat)\b", norm):
        return None
    hit = re.search(r"(\d+(?:\.\d+)?)\s*(?:azn|manat)?", norm)
    if hit and (stage == "price" or re.search(r"\b(azn|manat)\b", norm)):
        value = float(hit.group(1))
        if stage != "price" and _grade_of(text) == int(value) and "." not in hit.group(1):
            return None
        return value
    if stage == "price" and re.fullmatch(r"\d+(?:\.\d+)?", norm):
        return float(norm)
    return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


async def _default_price(db: AsyncSession, course_id: int, exam: Exam) -> float:
    listing = await get_listing_for_course_exam(db, course_id=course_id, exam_id=exam.id)
    if listing is not None:
        return float(listing.default_price_amount or 0)
    ticket = await db.scalar(
        select(ExamTicket)
        .where(ExamTicket.course_id == course_id, ExamTicket.exam_id == exam.id)
        .order_by(ExamTicket.is_active.desc(), ExamTicket.id.desc())
        .limit(1)
    )
    if ticket is not None and ticket.price_amount is not None:
        return float(ticket.price_amount)
    return await course_list_price(db, exam, course_id)


async def _current(db: AsyncSession, course_id: int, exam: Exam, grade: int) -> float:
    listing = await get_listing_for_course_exam(db, course_id=course_id, exam_id=exam.id)
    default = await _default_price(db, course_id, exam)
    if listing is None:
        return default
    rows = await list_grade_prices(db, int(listing.id))
    price, _src = resolve_listing_price(float(listing.default_price_amount or 0), rows, grade)
    return price


async def _write(db: AsyncSession, user: User, draft: GradePriceDraft) -> BrainActionResult:
    if draft.course_id is None or draft.exam_id is None or draft.grade is None or draft.price is None:
        return BrainActionResult(answer="Dəyişəcək sinif qiyməti seçilməyib.", spoken_text="Qiymət seçilməyib.")
    from app.deps import ensure_course_write

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        exam = await db.get(Exam, int(draft.exam_id))
        if exam is None:
            return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
        listing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=exam.id)
        if listing is None:
            listing = await create_listing(
                db,
                course_id=int(draft.course_id),
                exam_id=exam.id,
                default_price_amount=await _default_price(db, int(draft.course_id), exam),
                currency=exam.list_price_currency or "AZN",
                created_by_id=user.id,
                is_active=True,
            )
        await upsert_grade_price(db, listing, grade_level=int(draft.grade), price_amount=float(draft.price))
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Sinif qiyməti yazılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    price = float(draft.price)
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    msg = f"{exam.title}: {int(draft.grade)}-ci sinif qiyməti {price:g} AZN yazıldı."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Satış",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": f"{int(draft.grade)}-ci sinif", "metric": f"{price:g} AZN", "to": path}],
    )


async def try_grade_price_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_grade_price(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Sinif qiymətini satış işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "sales" not in menus:
        return BrainActionResult(answer="Satış menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Sinif qiyməti dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    draft = pending or GradePriceDraft()
    courses = await _courses(db, user)
    if not courses:
        return BrainActionResult(answer="Qiymət üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
        if len(hits) == 1:
            draft.course_id = hits[0].id
        elif len(courses) == 1:
            draft.course_id = courses[0].id
        else:
            draft.stage = "course"
            names = [f"{c.name} №{c.id}" for c in (hits or courses)[:6]]
            return _ask(draft, "Hansı kursun sinif qiymətini dəyişək?", "Hansı kurs?", names)

    rows = await list_eligible_exams(db, int(draft.course_id))
    exams = []
    for row in rows:
        exam = await db.get(Exam, int(row["exam_id"]))
        if exam is not None:
            exams.append(exam)
    if not exams:
        return BrainActionResult(answer="Satışa yayımlanmış imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")

    if draft.grade is None and (pending is None or draft.stage != "price"):
        grade = _grade_of(text)
        if grade is not None:
            draft.grade = grade

    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1 and not picked:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            names = [f"{ex.title} №{ex.id}" for ex in (picked or exams)[:6]]
            return _ask(draft, "Hansı imtahanın sinif qiymətini dəyişək?", "Hansı imtahan?", names)

    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")

    stage = draft.stage if pending is not None else ""
    if draft.grade is None:
        grade = _grade_of(text) if stage in ("", "grade", "exam", "course") else None
        if grade is None and stage == "grade":
            grade = _grade_of(text)
        if grade is not None:
            draft.grade = grade
    if draft.grade is None:
        draft.stage = "grade"
        hint = f" Bu imtahan {exam.grade_level}-ci sinifdir." if exam.grade_level else ""
        return _ask(draft, f"{exam.title}: hansı sinfin qiymətini dəyişək?{hint}", "Hansı sinif?", ["Ləğv et"])

    price = _price_of(text, stage if pending is not None else "")
    if price is None and pending is not None and draft.stage == "price":
        price = _price_of(text, "price")
    if price is not None:
        draft.price = price
    if draft.price is None:
        draft.stage = "price"
        old = await _current(db, int(draft.course_id), exam, int(draft.grade))
        return _ask(
            draft,
            f"{exam.title}: {int(draft.grade)}-ci sinifin indiki qiyməti {old:g} AZN. Yeni qiymət neçə olsun?",
            "Yeni sinif qiyməti neçədir?",
            ["Ləğv et"],
        )
    if draft.price < 0:
        draft.stage = "price"
        draft.price = None
        return _ask(draft, "Qiymət mənfi ola bilməz. Yeni qiymət neçədir?", "Qiymət uyğun deyil.", ["Ləğv et"])

    old = await _current(db, int(draft.course_id), exam, int(draft.grade))
    draft.stage = "confirm"
    return _ask(
        draft,
        f"{exam.title}: {int(draft.grade)}-ci sinif qiyməti {old:g} → {draft.price:g} AZN. Dəyişim?",
        "Sinif qiymətini dəyişim?",
        ["Bəli, dəyiş", "Ləğv et"],
    )
