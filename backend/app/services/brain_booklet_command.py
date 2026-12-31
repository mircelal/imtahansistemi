"""Ümumi beyin: «kitabçanı aç» — imtahan seçilir, sual kitabçası açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_sale_access import staff_menus
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "booklet:"
_BOOK_RE = re.compile(r"\bkitabca\w*\b")
_OPEN_RE = re.compile(r"\bac\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


@dataclass
class BookletDraft:
    course_id: int | None = None
    stage: str = "exam"


def looks_like_booklet(text: str) -> bool:
    norm = norm_az(text)
    return bool(_BOOK_RE.search(norm) and _OPEN_RE.search(norm))


def _ask(draft: BookletDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> BookletDraft | None:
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
                cid = data.get("course_id")
                return BookletDraft(course_id=int(cid) if cid else None, stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    if user.role == UserRole.ADMIN:
        return list((await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.id).limit(20))).all())
    menus = await staff_menus(db, user)
    ids = [cid for cid, menu in menus.items() if "question_booklets" in menu]
    if not ids:
        return []
    return list((await db.scalars(select(Course).where(Course.id.in_(ids)).order_by(Course.id))).all())


async def _booklet_exams(db: AsyncSession, user: User, course_id: int) -> list[Exam]:
    from app.routers.course_booklets import list_course_booklets

    try:
        rows = await list_course_booklets(course_id, db, user)
    except HTTPException:
        return []
    ids = [int(row.exam_id) for row in rows]
    if not ids:
        return []
    found = {ex.id: ex for ex in (await db.scalars(select(Exam).where(Exam.id.in_(ids)))).all()}
    return sorted((found[i] for i in ids if i in found), key=lambda ex: ex.id, reverse=True)


def _open(exam: Exam, course_id: int) -> BrainActionResult:
    path = f"/question-booklets?exam={exam.id}&course={course_id}"
    msg = f"{exam.title} kitabçası açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Kitabça",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Kitabça", "to": path}],
    )


async def try_booklet_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_booklet(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Kitabçanı kassa işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "question_booklets" not in menus:
        return BrainActionResult(answer="Kitabça menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Kitabça açılmadı.", spoken_text="Dayandırıldı.")

    draft = pending or BookletDraft()
    courses = await _courses(db, user)
    if draft.course_id is None:
        named = [c for c in courses if c.name == text.strip() or norm_az(c.name) in norm]
        if len(courses) == 1:
            draft.course_id = courses[0].id
        elif len(named) == 1:
            draft.course_id = named[0].id
        elif courses:
            draft.stage = "course"
            return _ask(draft, "Hansı kursun kitabçasını açaq?", "Hansı kurs?", [c.name for c in courses[:6]])
        else:
            return BrainActionResult(answer="Kitabça üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    elif draft.stage == "course":
        named = [c for c in courses if c.name == text.strip()]
        if len(named) == 1:
            draft.course_id = named[0].id
        else:
            return _ask(draft, "Hansı kursun kitabçasını açaq?", "Hansı kurs?", [c.name for c in courses[:6]])

    exams = await _booklet_exams(db, user, int(draft.course_id))
    if not exams:
        return BrainActionResult(answer="Bu kurs üçün kitabça tapılmadı.", spoken_text="Kitabça yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        return _open(hits[0], int(draft.course_id))
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın kitabçasını açaq?", "Hansı imtahan?", names)
