"""Ümumi beyin: açıq sual balını təsdiqdən sonra dəyiş."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import EssayGrade, Exam, Student, User, UserRole
from app.services.brain_essay_answer_command import _items_for
from app.services.brain_student_answer_command import _students
from app.services.essay_grading import save_item_grade
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "essaybal:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli deyis", "beli yaz", "deyis", "yaz", "tesdiq", "tesdiqle", "he", "ok"}
_STOP = {
    "aciq", "sual", "suali", "sualinin", "sualini", "suallar", "esse", "bal", "bali", "balini",
    "deyis", "deyisin", "sagird", "sagirdin", "is", "nomre", "nomresi", "ucun", "ve", "ile",
}


@dataclass
class GradeDraft:
    student_id: int | None = None
    exam_id: int | None = None
    question_number: int | None = None
    item_id: str | None = None
    points: float | None = None
    stage: str = "student"


def looks_like_essay_grade(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bbilet", norm) or re.search(r"\bacar", norm):
        return False
    return bool(re.search(r"\b(aciq\s+sual|esse)", norm) and re.search(r"\bbal", norm) and re.search(r"\bdeyis", norm))


def _ask(draft: GradeDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> GradeDraft | None:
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
                pts = data.get("points")
                return GradeDraft(
                    student_id=int(data["student_id"]) if data.get("student_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    question_number=int(data["question_number"]) if data.get("question_number") else None,
                    item_id=str(data["item_id"]) if data.get("item_id") else None,
                    points=float(pts) if pts is not None else None,
                    stage=str(data.get("stage") or "student"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _lookup_text(text: str) -> str:
    keep = [w for w in norm_az(text).split() if w not in _STOP and not re.fullmatch(r"\d+(?:[.,]\d+)?", w)]
    digits = re.findall(r"\d{4,}", norm_az(text))
    return " ".join(digits + keep) or text


def _points_of(text: str, stage: str) -> float | None:
    norm = norm_az(text).replace(",", ".")
    hit = re.search(r"(\d+(?:\.\d+)?)\s*bal", norm) or re.search(r"\bbal\w*\s*(?:olsun|et|ver)?\s*(\d+(?:\.\d+)?)", norm)
    if hit:
        return float(hit.group(1))
    if stage == "points" and re.fullmatch(r"\d+(?:\.\d+)?", norm):
        return float(norm)
    return None


def _path(exam_id: int, item_id: str) -> str:
    return f"/yoxlama/{exam_id}/cavab/{quote(item_id, safe='')}"


async def _write(db: AsyncSession, user: User, draft: GradeDraft) -> BrainActionResult:
    if draft.exam_id is None or not draft.item_id or draft.points is None:
        return BrainActionResult(answer="Dəyişəcək bal seçilməyib.", spoken_text="Bal seçilməyib.")
    exam = await db.get(Exam, int(draft.exam_id))
    if exam is None:
        return BrainActionResult(answer="İmtahan tapılmadı.", spoken_text="İmtahan tapılmadı.")
    from app.deps import ensure_grading_access

    try:
        exam = await ensure_grading_access(exam.id, user, db)
        current = None
        if draft.item_id.startswith("p-"):
            parts = draft.item_id.split("-")
            if len(parts) == 3:
                current = await db.scalar(
                    select(EssayGrade).where(
                        EssayGrade.scan_result_id == int(parts[1]),
                        EssayGrade.question_number == int(parts[2]),
                    )
                )
        saved = await save_item_grade(
            db,
            exam,
            draft.item_id,
            awarded_points=float(draft.points),
            notes=current.notes if current else None,
            graded_by=user.id,
        )
        await db.commit()
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Bal yazılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    student = await db.get(Student, int(draft.student_id)) if draft.student_id else None
    name = student.full_name if student else "Şagird"
    pts = float(saved.get("awarded_points") or 0)
    max_pts = float(saved.get("max_points") or 0)
    qn = int(saved.get("question_number") or draft.question_number or 0)
    msg = f"{name}, {qn}-ci açıq sual: bal {pts:g} / {max_pts:g} yazıldı."
    path = _path(exam.id, str(saved.get("item_id") or draft.item_id))
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Açıq sual",
        cards=[{"kind": "exam", "title": name, "subtitle": f"{qn}-ci sual", "to": path, "metric": f"{pts:g} bal"}],
    )


async def try_essay_grade_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_essay_grade(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.TEACHER):
        return BrainActionResult(answer="Açıq sual balını menecer və ya müəllim dəyişə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "essay_grading" not in menus:
        return BrainActionResult(answer="Açıq sual menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Açıq sual balı dəyişmədi.", spoken_text="Dayandırıldı.")
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    draft = pending or GradeDraft()
    student = await db.get(Student, int(draft.student_id)) if draft.student_id else None
    if student is None:
        hits = await _students(db, user, _lookup_text(text))
        if len(hits) == 1:
            student = hits[0]
            draft.student_id = student.id
        elif hits:
            draft.stage = "student"
            names = [f"{st.full_name} №{st.student_number}" for st in hits[:6]]
            return _ask(draft, "Hansı şagirdin açıq sual balını dəyişək?", "Hansı şagird?", names)
        elif pending is None:
            return BrainActionResult(answer="Bu ad və ya iş nömrəsi ilə şagird tapılmadı.", spoken_text="Şagird tapılmadı.")
        else:
            return _ask(draft, "Hansı şagirdin açıq sual balını dəyişək?", "Hansı şagird?", [])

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
            return _ask(draft, f"{student.full_name}: hansı imtahanın açıq sual balını dəyişək?", "Hansı imtahan?", names)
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
        return _ask(draft, f"{student.full_name}, {exam.title}: hansı açıq sualın balı dəyişsin?", "Hansı sual?", names)

    picked = next((it for _exam, it in exam_items if int(it["question_number"]) == draft.question_number), None)
    if picked is None:
        draft.stage = "question"
        names = [f"{int(it['question_number'])}-ci sual" for _exam, it in exam_items[:8]]
        return _ask(draft, "Bu nömrədə açıq sual yoxdur. Hansı sual?", "Hansı sual?", names)
    draft.item_id = str(picked["item_id"])
    draft.exam_id = exam.id

    pts = _points_of(text, draft.stage if pending is not None else "")
    if pts is None and pending is not None and draft.stage == "points":
        pts = _points_of(text, "points")
    if pts is not None:
        draft.points = pts
    if draft.points is None:
        draft.stage = "points"
        max_pts = float(picked.get("max_points") or 0)
        return _ask(
            draft,
            f"{student.full_name}, {draft.question_number}-ci sual: yeni bal neçə olsun? Maksimum {max_pts:g}.",
            "Yeni bal neçədir?",
            ["Ləğv et"],
        )

    max_pts = float(picked.get("max_points") or 0)
    if draft.points < 0 or draft.points > max_pts + 1e-6:
        draft.stage = "points"
        draft.points = None
        return _ask(draft, f"Bal 0 ilə {max_pts:g} arasında olmalıdır. Yeni bal neçədir?", "Bal uyğun deyil.", ["Ləğv et"])

    old = picked.get("awarded_points") if picked.get("is_graded") else None
    old_txt = f"{float(old):g}" if old is not None else "verilməyib"
    draft.stage = "confirm"
    return _ask(
        draft,
        f"{student.full_name}, {exam.title}, {draft.question_number}-ci sual: bal {old_txt} → {draft.points:g}. Dəyişim?",
        "Açıq sual balını dəyişim?",
        ["Bəli, dəyiş", "Ləğv et"],
    )
