"""Ümumi beyin: şagirdin açıq sual cavabı, nümunə həll və bal."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import ensure_grading_access
from app.models.entities import Exam, Student, User, UserRole
from app.services.brain_essay_command import _essay_exams
from app.services.brain_student_answer_command import _students
from app.services.essay_grading import list_grading_items
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "essayans:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STOP = {
    "aciq", "sual", "suali", "sualini", "suallar", "suallari", "esse", "goster", "de", "ac",
    "yoxla", "sagird", "sagirdin", "is", "nomre", "nomresi", "ucun", "ve", "ile", "cavab", "cavabini",
}


@dataclass
class EssayAnswerDraft:
    student_id: int | None = None
    exam_id: int | None = None
    question_number: int | None = None
    stage: str = "student"


def looks_like_essay_answer(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbilet", norm) or re.search(r"\byoxla\b", norm):
        return False
    if not (re.search(r"\b(aciq\s+sual|esse)", norm) and re.search(r"\b(goster|de|ac)\b", norm)):
        return False
    if re.search(r"\bsualini\b", norm) or re.search(r"\bsagird", norm) or re.search(r"\d{4,}", norm):
        return True
    return any(w not in _STOP and not w.isdigit() for w in norm.split())


def _ask(draft: EssayAnswerDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> EssayAnswerDraft | None:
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
                return EssayAnswerDraft(
                    student_id=int(data["student_id"]) if data.get("student_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    question_number=int(data["question_number"]) if data.get("question_number") else None,
                    stage=str(data.get("stage") or "student"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _lookup_text(text: str) -> str:
    keep = [w for w in norm_az(text).split() if w.isdigit() or w not in _STOP]
    return " ".join(keep) or text


def _clip(text: str | None, limit: int = 280) -> str:
    raw = " ".join(str(text or "").split())
    if not raw:
        return ""
    return raw if len(raw) <= limit else raw[: limit - 1] + "…"


async def _items_for(db: AsyncSession, user: User, student_id: int) -> list[tuple[Exam, dict]]:
    out: list[tuple[Exam, dict]] = []
    for exam in await _essay_exams(db, user):
        try:
            await ensure_grading_access(exam.id, user, db)
        except HTTPException:
            continue
        rows = [it for it in await list_grading_items(db, exam) if it.get("student_id") == student_id]
        latest: dict[int, dict] = {}
        for it in rows:
            latest[int(it["question_number"])] = it
        for qn in sorted(latest):
            out.append((exam, latest[qn]))
    return out


def _report(student: Student, exam: Exam, item: dict) -> BrainActionResult:
    qn = int(item["question_number"])
    lines = [
        f"{student.full_name} · iş № {student.student_number}",
        f"{exam.title} · {qn}-ci açıq sual",
        f"Sual: {_clip(item.get('stem')) or '—'}",
    ]
    written = _clip(item.get("student_answer") or item.get("ai_ocr_text"))
    if written:
        lines.append(f"Şagird: {written}")
    elif item.get("has_crop"):
        lines.append("Şagird: yazılı cavab şəkildədir.")
    else:
        lines.append("Şagird: cavab yoxdur.")
    model = _clip(item.get("model_answer"))
    lines.append(f"Nümunə həll: {model or 'yazılmayıb'}")
    rubric = _clip(item.get("rubric"))
    if rubric:
        lines.append(f"Rubrik: {rubric}")
    max_pts = float(item.get("max_points") or 0)
    if item.get("is_graded") and item.get("awarded_points") is not None:
        lines.append(f"Bal: {float(item['awarded_points']):g} / {max_pts:g}")
    else:
        lines.append(f"Bal: verilməyib, maksimum {max_pts:g}")
    if item.get("ai_suggested_points") is not None:
        bit = f"AI təklifi: {float(item['ai_suggested_points']):g}"
        if item.get("ai_reason"):
            bit += f". {_clip(item.get('ai_reason'), 160)}"
        lines.append(bit)
    if item.get("notes"):
        lines.append(f"Qeyd: {_clip(item.get('notes'), 160)}")
    path = f"/yoxlama/{exam.id}/cavab/{quote(str(item['item_id']), safe='')}"
    lines.append("Cavab kartı açılır.")
    msg = "\n".join(lines)
    spoken = f"{student.full_name}, {qn}-ci açıq sual."
    if item.get("is_graded") and item.get("awarded_points") is not None:
        spoken += f" Bal {float(item['awarded_points']):g}."
    return BrainActionResult(
        answer=msg,
        spoken_text=spoken,
        navigate_to=path,
        navigate_label="Açıq sual",
        cards=[{"kind": "exam", "title": student.full_name, "subtitle": f"{qn}-ci sual", "to": path}],
    )


async def try_essay_answer_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_essay_answer(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER):
        return BrainActionResult(answer="Açıq sual cavabını menecer və ya müəllim görə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "essay_grading" not in menus:
        return BrainActionResult(answer="Açıq sual menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Açıq sual açılmadı.", spoken_text="Dayandırıldı.")

    draft = pending or EssayAnswerDraft()
    student = await db.get(Student, int(draft.student_id)) if draft.student_id else None
    if student is None:
        hits = await _students(db, user, _lookup_text(text))
        if len(hits) == 1:
            student = hits[0]
            draft.student_id = student.id
        elif hits:
            draft.stage = "student"
            names = [f"{st.full_name} №{st.student_number}" for st in hits[:6]]
            return _ask(draft, "Hansı şagirdin açıq sualını göstərək?", "Hansı şagird?", names)
        elif pending is None and looks_like_essay_answer(text) and not re.search(r"\bsualini\b", norm) and not _lookup_text(text).strip():
            return None
        elif pending is None:
            return BrainActionResult(answer="Bu ad və ya iş nömrəsi ilə şagird tapılmadı.", spoken_text="Şagird tapılmadı.")
        else:
            return _ask(draft, "Hansı şagirdin açıq sualını göstərək?", "Hansı şagird?", [])

    pairs = await _items_for(db, user, student.id)
    if not pairs:
        return BrainActionResult(answer=f"{student.full_name} üçün açıq sual cavabı yoxdur.", spoken_text="Cavab yoxdur.")

    if draft.exam_id is None:
        exams = []
        seen = set()
        for exam, _item in pairs:
            if exam.id not in seen:
                seen.add(exam.id)
                exams.append(exam)
        chosen = None
        for exam in exams:
            label = f"{exam.title} №{exam.id}"
            if text.strip() == label or norm_az(exam.title) in norm or str(exam.id) == text.strip():
                chosen = exam
                break
        if chosen is None and len(exams) == 1:
            chosen = exams[0]
        if chosen is None:
            draft.student_id = student.id
            draft.stage = "exam"
            names = [f"{exam.title} №{exam.id}" for exam in exams[:6]]
            return _ask(draft, f"{student.full_name}: hansı imtahanın açıq sualını göstərək?", "Hansı imtahan?", names)
        draft.exam_id = chosen.id

    exam_items = [(exam, it) for exam, it in pairs if exam.id == draft.exam_id]
    if not exam_items:
        return BrainActionResult(answer="Bu imtahanda açıq sual cavabı yoxdur.", spoken_text="Cavab yoxdur.")
    exam = exam_items[0][0]

    q_hit = re.search(r"(\d{1,3})\s*(?:ci|cu)?\s*sual", norm)
    if q_hit:
        draft.question_number = int(q_hit.group(1))
    if draft.question_number is None and len(exam_items) == 1:
        draft.question_number = int(exam_items[0][1]["question_number"])
    if draft.question_number is None:
        draft.stage = "question"
        names = [f"{int(it['question_number'])}-ci sual" for _exam, it in exam_items[:8]]
        return _ask(draft, f"{student.full_name}, {exam.title}: hansı açıq sual?", "Hansı sual?", names)

    picked = next((it for _exam, it in exam_items if int(it["question_number"]) == draft.question_number), None)
    if picked is None:
        draft.stage = "question"
        names = [f"{int(it['question_number'])}-ci sual" for _exam, it in exam_items[:8]]
        return _ask(draft, "Bu nömrədə açıq sual yoxdur. Hansı sual?", "Hansı sual?", names)
    return _report(student, exam, picked)
