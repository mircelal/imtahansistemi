"""Ümumi beyin: «satılanları göstər» — imtahan seçilir, satılan biletlər açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, TicketOrder, TicketOrderStatus, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.course_sale_access import staff_menus
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "sold:"
_SOLD_RE = re.compile(r"\bsatilan\w*\b")
_SHOW_RE = re.compile(r"\b(goster|ac)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


@dataclass
class SoldDraft:
    course_id: int | None = None
    stage: str = "exam"


def looks_like_sold(text: str) -> bool:
    norm = norm_az(text)
    return bool(_SOLD_RE.search(norm) and _SHOW_RE.search(norm))


def _ask(draft: SoldDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> SoldDraft | None:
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
                return SoldDraft(course_id=int(cid) if cid else None, stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _courses(db: AsyncSession, user: User) -> list[Course]:
    if user.role == UserRole.ADMIN:
        return list((await db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.id).limit(20))).all())
    menus = await staff_menus(db, user)
    ids = [cid for cid, menu in menus.items() if "courses" in menu]
    if not ids:
        return []
    return list((await db.scalars(select(Course).where(Course.id.in_(ids)).order_by(Course.id))).all())


async def _sold_exams(db: AsyncSession, user: User, course_id: int) -> list[Exam]:
    ids = [
        int(x)
        for x in (
            await db.scalars(
                select(ExamTicket.exam_id)
                .join(TicketOrder, TicketOrder.ticket_id == ExamTicket.id)
                .where(
                    ExamTicket.course_id == course_id,
                    ExamTicket.exam_id.is_not(None),
                    TicketOrder.status == TicketOrderStatus.CONFIRMED,
                )
                .distinct()
            )
        ).all()
        if x is not None
    ]
    if not ids:
        from app.services.ticket_pos import list_kassa_exams

        ids = [int(row.exam_id) for row in await list_kassa_exams(db, course_id)]
    if not ids and user.role != UserRole.ADMIN:
        from app.routers.course_exams import list_checkable

        ids = [int(row.exam_id) for row in await list_checkable(db, user)]
    if not ids and user.role == UserRole.ADMIN:
        ids = [int(x) for x in (await db.scalars(select(Exam.id).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all()]
    if not ids:
        return []
    found = {ex.id: ex for ex in (await db.scalars(select(Exam).where(Exam.id.in_(ids)))).all()}
    return sorted((found[i] for i in ids if i in found), key=lambda ex: ex.id, reverse=True)


def _open(exam: Exam, course_id: int) -> BrainActionResult:
    path = f"/courses/{course_id}?tab=sales&exam={exam.id}&period=all"
    msg = f"{exam.title} satılanları açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Satılanlar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Satılanlar", "to": path}],
    )


async def try_sold_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_sold(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Satılanları kassa işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "courses" not in menus:
        return BrainActionResult(answer="Kurs menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Satılanlar açılmadı.", spoken_text="Dayandırıldı.")

    draft = pending or SoldDraft()
    courses = await _courses(db, user)
    if draft.course_id is None:
        named = [c for c in courses if c.name == text.strip() or norm_az(c.name) in norm]
        if len(courses) == 1:
            draft.course_id = courses[0].id
        elif len(named) == 1:
            draft.course_id = named[0].id
        elif courses:
            draft.stage = "course"
            return _ask(draft, "Hansı kursun satılanlarını göstərək?", "Hansı kurs?", [c.name for c in courses[:6]])
        else:
            return BrainActionResult(answer="Satılanlar üçün kurs tapılmadı.", spoken_text="Kurs yoxdur.")
    elif draft.stage == "course":
        named = [c for c in courses if c.name == text.strip()]
        if len(named) == 1:
            draft.course_id = named[0].id
        else:
            return _ask(draft, "Hansı kursun satılanlarını göstərək?", "Hansı kurs?", [c.name for c in courses[:6]])

    exams = await _sold_exams(db, user, int(draft.course_id))
    if not exams:
        return BrainActionResult(answer="Satılanlar üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        return _open(hits[0], int(draft.course_id))
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın satılanlarını göstərək?", "Hansı imtahan?", names)
