"""Ümumi beyin: «açıq sualları təsdiqlə» — say göstərilir, təsdiqdən sonra nəticə bağlanır."""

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
from app.services.essay_grading import grading_progress, submit_essay_results
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "essaysub:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli tesdiqle", "tesdiqle", "tesdiq", "he", "ok"}


@dataclass
class SubmitDraft:
    exam_id: int | None = None
    stage: str = "exam"


def looks_like_essay_submit(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbilet", norm) or re.search(r"\bbal", norm):
        return False
    return bool(re.search(r"\b(aciq\s+sual|esse)", norm) and re.search(r"\b(tesdiq|gonder)", norm))


def _ask(draft: SubmitDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> SubmitDraft | None:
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
                return SubmitDraft(
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    stage=str(data.get("stage") or "exam"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _page(exam: Exam) -> str:
    return f"/yoxlama/{exam.id}"


async def _prompt(db: AsyncSession, exam: Exam) -> BrainActionResult:
    if exam.essay_results_submitted_at:
        msg = f"{exam.title}: açıq suallar artıq təsdiqlənib."
        return BrainActionResult(
            answer=msg,
            spoken_text=msg,
            navigate_to=_page(exam),
            navigate_label="Açıq suallar",
            cards=[{"kind": "exam", "title": exam.title, "subtitle": "Artıq təsdiqlənib", "to": _page(exam)}],
        )
    counts = await grading_progress(db, exam)
    graded = int(counts.get("graded") or 0)
    pending = int(counts.get("pending") or 0)
    total = int(counts.get("total") or 0)
    if total == 0:
        return BrainActionResult(answer=f"{exam.title}: yoxlanacaq açıq sual yoxdur.", spoken_text="Cavab yoxdur.")
    if pending:
        msg = f"{exam.title}: {graded} / {total} cavaba bal verilib, {pending} cavab qalıb. Təsdiq üçün hamısı yoxlanmalıdır."
        return BrainActionResult(
            answer=msg,
            spoken_text=msg,
            navigate_to=_page(exam),
            navigate_label="Açıq suallar",
            cards=[{"kind": "exam", "title": exam.title, "subtitle": f"{pending} cavab qalıb", "to": _page(exam)}],
        )
    draft = SubmitDraft(exam_id=exam.id, stage="confirm")
    return _ask(
        draft,
        f"{exam.title}: {graded} / {total} açıq suala bal verilib. Təsdiqləyəndən sonra bal dəyişmək olmur. Təsdiqləyim?",
        "Açıq sualları təsdiqləyim?",
        ["Bəli, təsdiqlə", "Ləğv et"],
    )


async def _write(db: AsyncSession, user: User, draft: SubmitDraft) -> BrainActionResult:
    if draft.exam_id is None:
        return BrainActionResult(answer="Təsdiqlənəcək imtahan seçilməyib.", spoken_text="İmtahan seçilməyib.")
    from app.deps import ensure_grading_access

    try:
        exam = await ensure_grading_access(int(draft.exam_id), user, db)
        await submit_essay_results(db, exam, user.id)
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Açıq suallar təsdiqlənmədi."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    msg = f"{exam.title}: açıq suallar təsdiqləndi. Bal artıq dəyişmir."
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=_page(exam),
        navigate_label="Açıq suallar",
        cards=[{"kind": "exam", "title": exam.title, "subtitle": "Təsdiqləndi", "to": _page(exam)}],
    )


async def try_essay_submit_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_essay_submit(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER):
        return BrainActionResult(answer="Açıq sualları menecer və ya müəllim təsdiqləyə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "essay_grading" not in menus:
        return BrainActionResult(answer="Açıq sual menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Açıq suallar təsdiqlənmədi.", spoken_text="Dayandırıldı.")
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
            draft = SubmitDraft(stage="exam")
            names = [f"{ex.title} №{ex.id}" for ex in (hits or exams)[:6]]
            return _ask(draft, "Hansı imtahanın açıq suallarını təsdiqləyək?", "Hansı imtahan?", names)
    return await _prompt(db, chosen)
