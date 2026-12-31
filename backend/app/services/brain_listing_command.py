"""Ümumi beyin: «satışa çıxar» — imtahan göstərilir, təsdiqdən sonra listing açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_exam_listings import create_listing, get_listing_for_course_exam, list_eligible_exams
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_PENDING = "listing:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli satisa cixar", "satisa cixar", "cixar", "tesdiq", "he", "ok"}


@dataclass
class ListingDraft:
    course_id: int | None = None
    exam_id: int | None = None
    price: float | None = None
    stage: str = "course"


def looks_like_listing(text: str) -> bool:
    norm = norm_az(text)
    return bool(re.search(r"\bsatis", norm) and re.search(r"\bcixar", norm))


def _ask(draft: ListingDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> ListingDraft | None:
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
                return ListingDraft(
                    course_id=int(data["course_id"]) if data.get("course_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    price=float(price) if price is not None else None,
                    stage=str(data.get("stage") or "course"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _sale_price(list_price: float) -> float:
    return float(list_price) if float(list_price or 0) > 0 else 5.0


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


async def _write(db: AsyncSession, user: User, draft: ListingDraft) -> BrainActionResult:
    if draft.course_id is None or draft.exam_id is None or draft.price is None:
        return BrainActionResult(answer="Satışa çıxarılacaq imtahan seçilməyib.", spoken_text="İmtahan seçilməyib.")
    from app.deps import ensure_course_write

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        exam = await db.get(Exam, int(draft.exam_id))
        if exam is None:
            return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
        listing = await create_listing(
            db,
            course_id=int(draft.course_id),
            exam_id=exam.id,
            default_price_amount=float(draft.price),
            currency=exam.list_price_currency or "AZN",
            created_by_id=user.id,
            is_active=True,
        )
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Satışa çıxarılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    price = float(listing.default_price_amount or 0)
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    msg = f"{exam.title}: satışa çıxarıldı, qiymət {price:g} AZN."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Satış",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Satışa çıxarıldı", "metric": f"{price:g} AZN", "to": path}],
    )


async def try_listing_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_listing(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="İmtahanı satış işçisi satışa çıxara bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "sales" not in menus:
        return BrainActionResult(answer="Satış menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Satışa çıxarılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    draft = pending or ListingDraft()
    courses = await _courses(db, user)
    if not courses:
        return BrainActionResult(answer="Satış üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    if draft.course_id is None:
        hits = [c for c in courses if norm_az(c.name) and norm_az(c.name) in norm]
        if len(hits) == 1:
            draft.course_id = hits[0].id
        elif len(courses) == 1:
            draft.course_id = courses[0].id
        else:
            draft.stage = "course"
            names = [f"{c.name} №{c.id}" for c in (hits or courses)[:6]]
            return _ask(draft, "Hansı kursda imtahanı satışa çıxaraq?", "Hansı kurs?", names)

    rows = await list_eligible_exams(db, int(draft.course_id))
    open_rows = [row for row in rows if not row.get("listed")]
    exams = []
    prices: dict[int, float] = {}
    for row in open_rows:
        exam = await db.get(Exam, int(row["exam_id"]))
        if exam is None:
            continue
        exams.append(exam)
        prices[exam.id] = _sale_price(float(row.get("list_price_amount") or 0))
    if draft.exam_id is None:
        named = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if not named:
            listed_hits = []
            for row in rows:
                exam = await db.get(Exam, int(row["exam_id"]))
                if exam is not None and row.get("listed"):
                    listed_hits.append(exam)
            matched_listed = _match_exams(listed_hits, text) if listed_hits else []
            if len(matched_listed) == 1:
                return BrainActionResult(
                    answer=f"{matched_listed[0].title}: artıq satışdadır.",
                    spoken_text="Artıq satışdadır.",
                )
        if len(named) == 1:
            draft.exam_id = named[0].id
        elif len(exams) == 1 and not named:
            draft.exam_id = exams[0].id
        elif not exams:
            return BrainActionResult(answer="Satışa çıxarılacaq imtahan yoxdur.", spoken_text="İmtahan yoxdur.")
        else:
            draft.stage = "exam"
            names = [f"{ex.title} №{ex.id}" for ex in (named or exams)[:6]]
            return _ask(draft, "Hansı imtahanı satışa çıxaraq?", "Hansı imtahan?", names)

    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    existing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=exam.id)
    if existing is not None:
        return BrainActionResult(answer=f"{exam.title}: artıq satışdadır.", spoken_text="Artıq satışdadır.")
    draft.price = prices.get(exam.id, _sale_price(float(exam.list_price_amount or 0)))
    draft.stage = "confirm"
    return _ask(
        draft,
        f"{exam.title}: satışda deyil. Satışa çıxarılanda qiymət {draft.price:g} AZN olacaq. Satışa çıxarım?",
        "Satışa çıxarım?",
        ["Bəli, satışa çıxar", "Ləğv et"],
    )
