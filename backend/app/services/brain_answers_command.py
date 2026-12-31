"""Ümumi beyin: «cavabları göstər» — imtahan seçilir, cavab səhifəsi açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, CourseOperator, Exam, User, UserRole
from app.services.brain_exam_command import _match_exams
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "answers:"
_ANSWER_RE = re.compile(r"\bcavab\w*\b")
_SHOW_RE = re.compile(r"\b(goster|ac)\b")
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STOP = {"cavab", "cavabi", "cavablar", "cavablari", "goster", "ac", "sehife", "sehifesi", "imtahan", "imtahanin"}


@dataclass
class AnswersDraft:
    stage: str = "exam"


def looks_like_answers(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bacar", norm) or re.search(r"\d{4,}", norm) or re.search(r"\bis\s*nomre", norm):
        return False
    if not (_ANSWER_RE.search(norm) and _SHOW_RE.search(norm)):
        return False
    rest = [w for w in norm.split() if w not in _STOP and not w.startswith("cavab")]
    return not rest


def _ask(draft: AnswersDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> AnswersDraft | None:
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
                return AnswersDraft(stage=str(data.get("stage") or "exam"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


async def _answer_exams(db: AsyncSession, user: User) -> list[Exam]:
    query = select(Exam)
    if user.role == UserRole.MANAGER:
        managed = select(Course.id).where(Course.manager_id == user.id)
        query = query.where(
            or_(
                Exam.course_id.in_(managed),
                (Exam.course_id.is_(None)) & (Exam.created_by_id == user.id),
                (Exam.course_id.is_(None))
                & (Exam.resale_enabled.is_(True))
                & (Exam.is_active.is_(True))
                & ((Exam.list_price_amount > 0) | (Exam.session_id.is_not(None))),
            )
        )
    elif user.role == UserRole.OPERATOR:
        assigned = select(CourseOperator.course_id).where(CourseOperator.operator_user_id == user.id)
        query = query.where(
            or_(
                Exam.course_id.in_(assigned),
                (Exam.course_id.is_(None))
                & (Exam.resale_enabled.is_(True))
                & (Exam.is_active.is_(True))
                & ((Exam.list_price_amount > 0) | (Exam.session_id.is_not(None))),
            )
        )
    elif user.role != UserRole.ADMIN:
        return []
    else:
        query = query.where(Exam.is_active.is_(True))
    return list((await db.scalars(query.order_by(Exam.id.desc()).limit(40))).all())


def _open(exam: Exam) -> BrainActionResult:
    path = f"/exams?exam={exam.id}&wizardStep=2"
    msg = f"{exam.title} cavabları açılır."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Cavablar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Cavablar", "to": path}],
    )


async def try_answers_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_answers(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Cavabları kassa işçisi aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "answers" not in menus:
        return BrainActionResult(answer="Cavablar menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Cavablar açılmadı.", spoken_text="Dayandırıldı.")

    exams = await _answer_exams(db, user)
    if not exams:
        return BrainActionResult(answer="Cavab üçün imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
    if len(hits) == 1:
        return _open(hits[0])
    draft = pending or AnswersDraft()
    draft.stage = "exam"
    names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
    return _ask(draft, "Hansı imtahanın cavablarını göstərək?", "Hansı imtahan?", names)
