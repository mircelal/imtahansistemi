"""Ümumi beyin: satış listing-ini deaktiv və ya aktiv et — təsdiqdən sonra yazılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_exam_listings import get_listing_for_course_exam, list_eligible_exams, patch_listing
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az, scoped_course_ids

_PENDING = "liststate:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli deaktiv et", "beli aktiv et", "deaktiv et", "aktiv et", "tesdiq", "he", "ok"}


@dataclass
class StateDraft:
    course_id: int | None = None
    exam_id: int | None = None
    active: bool | None = None
    stage: str = "course"


def looks_like_listing_state(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"onlayn|platform", norm):
        return False
    if re.search(r"\bdeaktiv", norm):
        return True
    return bool(re.search(r"\bsatis", norm) and re.search(r"\baktiv", norm))


def _want_active(text: str) -> bool | None:
    norm = norm_az(text)
    if re.search(r"\bdeaktiv", norm):
        return False
    if re.search(r"\bsatis", norm) and re.search(r"\baktiv", norm):
        return True
    return None


def _ask(draft: StateDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> StateDraft | None:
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
                active = data.get("active")
                return StateDraft(
                    course_id=int(data["course_id"]) if data.get("course_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    active=bool(active) if active is not None else None,
                    stage=str(data.get("stage") or "course"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Course).where(Course.is_active.is_(True)).order_by(Course.id.desc())
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(Course.id.in_(cids))
    return list((await db.scalars(stmt.limit(40))).all())


async def _write(db: AsyncSession, user: User, draft: StateDraft) -> BrainActionResult:
    if draft.course_id is None or draft.exam_id is None or draft.active is None:
        return BrainActionResult(answer="Dəyişəcək satış seçilməyib.", spoken_text="Satış seçilməyib.")
    from app.deps import ensure_course_write

    try:
        await ensure_course_write(int(draft.course_id), user, db)
        exam = await db.get(Exam, int(draft.exam_id))
        listing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=int(draft.exam_id))
        if exam is None or listing is None:
            return BrainActionResult(answer="Satış tapılmadı.", spoken_text="Satış tapılmadı.")
        await patch_listing(db, listing, is_active=bool(draft.active))
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Satış dəyişmədi."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    state = "aktiv" if listing.is_active else "deaktiv"
    path = f"/courses/{int(draft.course_id)}?tab=exam-sales"
    msg = f"{exam.title}: satış {state} edildi."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Satış",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Satış", "metric": state, "to": path}],
    )


async def try_listing_state_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_listing_state(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Satışı satış işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "sales" not in menus:
        return BrainActionResult(answer="Satış menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Satış dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    draft = pending or StateDraft()
    if draft.active is None:
        draft.active = _want_active(text)
    if draft.active is None:
        return BrainActionResult(answer="Satışı deaktiv və ya aktiv etmək lazımdır.", spoken_text="Əmr aydın deyil.")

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
            return _ask(draft, "Hansı kursun satışını dəyişək?", "Hansı kurs?", names)

    rows = [row for row in await list_eligible_exams(db, int(draft.course_id)) if row.get("listed")]
    exams = []
    for row in rows:
        exam = await db.get(Exam, int(row["exam_id"]))
        if exam is not None:
            exams.append(exam)
    if not exams:
        return BrainActionResult(answer="Satışda imtahan yoxdur.", spoken_text="Satış yoxdur.")

    if draft.exam_id is None:
        picked = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(picked) == 1:
            draft.exam_id = picked[0].id
        elif len(exams) == 1 and not picked:
            draft.exam_id = exams[0].id
        else:
            draft.stage = "exam"
            names = [f"{ex.title} №{ex.id}" for ex in (picked or exams)[:6]]
            verb = "aktiv" if draft.active else "deaktiv"
            return _ask(draft, f"Hansı imtahanın satışını {verb} edək?", "Hansı imtahan?", names)

    exam = await db.get(Exam, int(draft.exam_id))
    listing = await get_listing_for_course_exam(db, course_id=int(draft.course_id), exam_id=int(draft.exam_id))
    if exam is None or listing is None:
        return BrainActionResult(answer="Satış tapılmadı.", spoken_text="Satış tapılmadı.")
    if bool(listing.is_active) == bool(draft.active):
        state = "aktivdir" if listing.is_active else "deaktivdir"
        return BrainActionResult(answer=f"{exam.title}: satış artıq {state}.", spoken_text=state)

    draft.stage = "confirm"
    if draft.active:
        return _ask(draft, f"{exam.title}: satış deaktivdir. Aktiv edim?", "Aktiv edim?", ["Bəli, aktiv et", "Ləğv et"])
    return _ask(draft, f"{exam.title}: satış aktivdir. Deaktiv edim?", "Deaktiv edim?", ["Bəli, deaktiv et", "Ləğv et"])
