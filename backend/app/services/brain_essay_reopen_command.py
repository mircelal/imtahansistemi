"""Ümumi beyin: «açıq sualları yenidən aç» — bağlı yoxlama təsdiqdən sonra açılır."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, User, UserRole
from app.services.brain_essay_command import _essay_exams
from app.services.brain_exam_command import _match_exams
from app.services.essay_grading import reopen_essay_results
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "essayre:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli ac", "ac", "he", "ok"}


@dataclass
class ReopenDraft:
    exam_id: int | None = None
    stage: str = "exam"


def looks_like_essay_reopen(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbilet", norm):
        return False
    return bool(re.search(r"\b(aciq\s+sual|esse)", norm) and re.search(r"\byeniden\b", norm) and re.search(r"\bac", norm))


def _ask(draft: ReopenDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> ReopenDraft | None:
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
                return ReopenDraft(
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    stage=str(data.get("stage") or "exam"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _page(exam: Exam) -> str:
    return f"/yoxlama/{exam.id}"


def _prompt(exam: Exam) -> BrainActionResult:
    if not exam.essay_results_submitted_at:
        msg = f"{exam.title}: açıq suallar artıq açıqdır."
        return BrainActionResult(
            answer=msg,
            spoken_text=msg,
            navigate_to=_page(exam),
            navigate_label="Açıq suallar",
            cards=[{"kind": "exam", "title": exam.title, "subtitle": "Artıq açıqdır", "to": _page(exam)}],
        )
    draft = ReopenDraft(exam_id=exam.id, stage="confirm")
    return _ask(
        draft,
        f"{exam.title}: açıq suallar bağlıdır. Yenidən açandan sonra bal dəyişmək olur. Açım?",
        "Açıq sualları yenidən açım?",
        ["Bəli, aç", "Ləğv et"],
    )


async def _write(db: AsyncSession, user: User, draft: ReopenDraft) -> BrainActionResult:
    if draft.exam_id is None:
        return BrainActionResult(answer="Açılacaq imtahan seçilməyib.", spoken_text="İmtahan seçilməyib.")
    from app.deps import ensure_exam_write

    try:
        exam = await ensure_exam_write(int(draft.exam_id), user, db)
        await reopen_essay_results(db, exam)
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Açıq suallar açılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    msg = f"{exam.title}: açıq suallar yenidən açıldı. Bal yenidən dəyişə bilər."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=_page(exam),
        navigate_label="Açıq suallar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Yenidən açıldı", "to": _page(exam)}],
    )


async def try_essay_reopen_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_essay_reopen(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        return BrainActionResult(answer="Açıq sualları administrator və ya menecer yenidən aça bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "essay_grading" not in menus:
        return BrainActionResult(answer="Açıq sual menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Açıq suallar açılmadı.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    exams = await _essay_exams(db, user)
    if not exams:
        return BrainActionResult(answer="Açıq suallı imtahan tapılmadı.", spoken_text="İmtahan yoxdur.")
    chosen = None
    if pending is not None and pending.exam_id:
        chosen = next((ex for ex in exams if ex.id == pending.exam_id), None)
    if chosen is None:
        hits = [ex for ex in exams if f"{ex.title} №{ex.id}" == text.strip()] or _match_exams(exams, text)
        if len(hits) == 1:
            chosen = hits[0]
        elif len(exams) == 1 and pending is None and not hits:
            chosen = exams[0]
        else:
            draft = ReopenDraft(stage="exam")
            names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
            return _ask(draft, "Hansı imtahanın açıq suallarını yenidən açaq?", "Hansı imtahan?", names)
    return _prompt(chosen)
