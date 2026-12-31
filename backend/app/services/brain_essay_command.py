"""Ümumi beyin: «açıq sualları yoxla» — imtahan seçilir, yoxlama səhifəsi açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CourseOperator, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.essay_grading import (
    ESSAY_STATUS_NOT_REQUIRED,
    queue_exams_for_user,
    sync_exam_essay_grading_status,
)
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "essay:"
_OPEN_RE = re.compile(r"\b(aciq\s+sual|esse)\w*")
_ACT_RE = re.compile(r"\b(yoxla|ac|goster)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}


@dataclass
class EssayDraft:
    stage: str = "exam"


def looks_like_essay(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbilet", norm) or re.search(r"\bsualini\b", norm):
        return False
    return bool(_OPEN_RE.search(norm) and _ACT_RE.search(norm))


def _ask(draft: EssayDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> EssayDraft | None:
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
                return EssayDraft(stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _essay_exams(db: AsyncSession, user: User) -> list[Exam]:
    seen: dict[int, Exam] = {}
    if user.role == UserRole.OPERATOR:
        cids = select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
        rows = list((await db.scalars(select(Exam).where(Exam.course_id.in_(cids)).order_by(Exam.id.desc()).limit(40))).all())
        for exam in rows:
            status = (await sync_exam_essay_grading_status(db, exam) or "").strip().lower()
            if status and status != ESSAY_STATUS_NOT_REQUIRED:
                seen[exam.id] = exam
    else:
        for status in ("pending", "done"):
            for exam in await queue_exams_for_user(db, user, status_filter=status):
                seen.setdefault(exam.id, exam)
    return sorted(seen.values(), key=lambda ex: ex.id, reverse=True)[:40]


def _open(exam: Exam) -> BrainActionResult:
    path = f"/yoxlama/{exam.id}"
    msg = f"{exam.title} açıq sualları açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Açıq suallar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Açıq suallar", "to": path}],
    )


async def try_essay_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_essay(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR, UserRole.TEACHER):
        return BrainActionResult(answer="Açıq sualları yoxlama işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "essay_grading" not in menus:
        return BrainActionResult(answer="Açıq sual menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Açıq suallar açılmadı.", spoken_text="Dayandırıldı.")

    exams = await _essay_exams(db, user)
    if not exams:
        return BrainActionResult(answer="Açıq suallı imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        return _open(hits[0])
    draft = pending or EssayDraft()
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın açıq suallarını yoxlayaq?", "Hansı imtahan?", names)
