"""Ümumi beyin: «nəticələri göstər» — imtahan seçilir, nəticə səhifəsi açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "results:"
_RESULTS_RE = re.compile(r"\bneticeler\w*\b")
_SHOW_RE = re.compile(r"\b(goster|ac|gosterin)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


@dataclass
class ResultsDraft:
    stage: str = "exam"


def looks_like_results(text: str) -> bool:
    norm = norm_az(text)
    return bool(_RESULTS_RE.search(norm) and _SHOW_RE.search(norm))


def _ask(draft: ResultsDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> ResultsDraft | None:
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
                return ResultsDraft(stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _result_exams(db: AsyncSession, user: User) -> list[Exam]:
    if user.role == UserRole.ADMIN:
        return list((await db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.id.desc()).limit(40))).all())
    from app.routers.course_exams import list_checkable
    from app.services.report_analytics import _accessible_exams

    seen: dict[int, Exam] = {}
    for exam in await _accessible_exams(db, user):
        seen.setdefault(exam.id, exam)
    rows = await list_checkable(db, user)
    ids = [int(row.exam_id) for row in rows if int(row.exam_id) not in seen]
    if ids:
        for exam in (await db.scalars(select(Exam).where(Exam.id.in_(ids)))).all():
            seen.setdefault(exam.id, exam)
    return sorted(seen.values(), key=lambda ex: ex.id, reverse=True)[:40]


def _open(exam: Exam) -> BrainActionResult:
    path = f"/reports?exam={exam.id}"
    msg = f"{exam.title} nəticələri açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Nəticələr",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Nəticələr", "to": path}],
    )


async def try_results_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_results(text):
        return None
    if pending is None:
        from app.services.voice_brain_tools import _extract_student_query

        if _extract_student_query(text):
            return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Nəticələri kassa işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "reports" not in menus:
        return BrainActionResult(answer="Nəticələr menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Nəticə açılmadı.", spoken_text="Dayandırıldı.")

    exams = await _result_exams(db, user)
    if not exams:
        return BrainActionResult(answer="Nəticə üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        return _open(hits[0])
    draft = pending or ResultsDraft()
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın nəticələrini göstərək?", "Hansı imtahan?", names)
