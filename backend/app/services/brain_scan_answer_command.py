"""Ümumi beyin: şagirdin skan cavabını dəyiş — təsdiqdən sonra əl düzəlişi."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Exam, ManualCorrection, ScanResult, ScanSession, Student, User, UserRole
from app.services.brain_exam_command import _patch_answers
from app.services.brain_student_answer_command import _answer_of, _results, _students
from app.services.voice_brain_tools import BrainActionResult, allowed_menu_keys, norm_az

_PENDING = "scanfix:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_CONFIRM = {"beli", "beli deyis", "beli yaz", "deyis", "yaz", "tesdiq", "tesdiqle", "he", "ok"}
_STOP = {
    "cavab", "cavabi", "cavabini", "cavablar", "cavablari", "deyis", "deyisin", "skan", "skani",
    "sagird", "sagirdin", "is", "nomre", "nomresi", "ucun", "ve", "ile", "sual", "suali",
}


@dataclass
class FixDraft:
    student_id: int | None = None
    exam_id: int | None = None
    result_id: int | None = None
    session_id: int | None = None
    patch: dict[str, str] = field(default_factory=dict)
    stage: str = "student"


def looks_like_scan_fix(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bacar", norm):
        return False
    if not (re.search(r"\bcavab", norm) and re.search(r"\bdeyis", norm)):
        return False
    if re.search(r"\b(skan|sagird)\b", norm):
        return True
    return any(w not in _STOP and not w.isdigit() for w in norm.split())


def _ask(draft: FixDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> FixDraft | None:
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
                return FixDraft(
                    student_id=int(data["student_id"]) if data.get("student_id") else None,
                    exam_id=int(data["exam_id"]) if data.get("exam_id") else None,
                    result_id=int(data["result_id"]) if data.get("result_id") else None,
                    session_id=int(data["session_id"]) if data.get("session_id") else None,
                    patch={str(k): str(v) for k, v in (data.get("patch") or {}).items()},
                    stage=str(data.get("stage") or "student"),
                )
            except (TypeError, ValueError, KeyError, json.JSONDecodeError):
                return None
    return None


def _lookup_text(text: str) -> str:
    keep = [w for w in norm_az(text).split() if w.isdigit() or w not in _STOP]
    return " ".join(keep) or text


def _patch(text: str, count: int) -> dict[int, str]:
    out = dict(_patch_answers(text, count))
    norm = norm_az(text)
    for m in re.finditer(r"(\d{1,3})\s*(?:ci|cu|nci|ncu|uncu)?\s*sual\w*.{0,24}\b(bos|sil)\b", norm):
        n = int(m.group(1))
        if 1 <= n <= count:
            out[n] = "-"
    return out


async def _marked(db: AsyncSession, result: ScanResult) -> dict:
    corr = await db.scalar(
        select(ManualCorrection).where(ManualCorrection.scan_result_id == result.id).order_by(ManualCorrection.id.desc()).limit(1)
    )
    raw = dict(result.detected_answers or {})
    if corr and isinstance(corr.corrected_answers, dict):
        raw.update(corr.corrected_answers)
    return raw


def _show(value: str) -> str:
    return value if value else "boş"


async def _write(db: AsyncSession, user: User, draft: FixDraft) -> BrainActionResult:
    from app.routers.scans import save_correction
    from app.schemas.scans import ManualCorrectionRequest

    if draft.result_id is None or not draft.patch:
        return BrainActionResult(answer="Dəyişəcək cavab seçilməyib.", spoken_text="Cavab seçilməyib.")
    payload = {f"Q{n}": "" if ans in {"-", ""} else ans for n, ans in draft.patch.items()}
    try:
        row = await save_correction(int(draft.result_id), ManualCorrectionRequest(corrected_answers=payload), db, user)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else "Skan cavabı yazılmadı."
        return BrainActionResult(answer=str(detail), spoken_text=str(detail))
    student = await db.get(Student, int(draft.student_id)) if draft.student_id else None
    exam = await db.get(Exam, int(draft.exam_id)) if draft.exam_id else None
    bits = ", ".join(f"{n} → {_show('' if a in {'-', ''} else a)}" for n, a in sorted(draft.patch.items(), key=lambda kv: int(kv[0])))
    score = float(row.score or 0)
    max_score = float(row.max_score or 0)
    name = student.full_name if student else "Şagird"
    title = exam.title if exam else "imtahan"
    msg = f"{name}, {title}: {bits}. Yeni bal {score:g}"
    if max_score:
        msg += f" / {max_score:g}"
    msg += "."
    path = f"/scan?exam={draft.exam_id}&session={draft.session_id}&step=3&result={draft.result_id}"
    return BrainActionResult(
        answer=msg,
        spoken_text=msg,
        navigate_to=path,
        navigate_label="Nəticə vərəqi",
        cards=[{"kind": "exam", "title": name, "subtitle": title, "to": path, "metric": f"{score:g} bal"}],
    )


async def try_scan_answer_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_scan_fix(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Skan cavabını kassa işçisi dəyişə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "scan" not in menus:
        return BrainActionResult(answer="Skan menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Skan cavabı dəyişmədi.", spoken_text="Dayandırıldı.")
    draft = pending or FixDraft()
    if pending is not None and pending.stage == "confirm" and norm in _CONFIRM:
        return await _write(db, user, pending)

    student: Student | None = None
    if draft.student_id:
        student = await db.get(Student, int(draft.student_id))
    if student is None:
        hits = await _students(db, user, _lookup_text(text))
        if len(hits) == 1:
            student = hits[0]
            draft.student_id = student.id
        elif hits:
            draft.stage = "student"
            names = [f"{st.full_name} №{st.student_number}" for st in hits[:6]]
            return _ask(draft, "Hansı şagirdin skan cavabını dəyişək?", "Hansı şagird?", names)
        elif pending is None:
            return BrainActionResult(answer="Bu ad və ya iş nömrəsi ilə şagird tapılmadı.", spoken_text="Şagird tapılmadı.")
        else:
            return _ask(draft, "Hansı şagirdin skan cavabını dəyişək?", "Hansı şagird?", [])

    rows = await _results(db, user, student.id)
    if not rows:
        return BrainActionResult(answer=f"{student.full_name} üçün skan olunmuş vərəq yoxdur.", spoken_text="Skan yoxdur.")

    chosen = None
    if draft.result_id:
        chosen = next(((r, s, e) for r, s, e in rows if r.id == draft.result_id), None)
    if chosen is None:
        for result, session, exam in rows:
            label = f"{exam.title} №{exam.id}"
            if text.strip() == label or (draft.stage == "exam" and (norm_az(exam.title) in norm or str(exam.id) == text.strip())):
                chosen = (result, session, exam)
                break
    exams: list[tuple[ScanResult, ScanSession, Exam]] = []
    seen: set[int] = set()
    for result, session, exam in rows:
        if exam.id in seen:
            continue
        seen.add(exam.id)
        exams.append((result, session, exam))
    if chosen is None and len(exams) == 1:
        chosen = exams[0]
    if chosen is None:
        draft.student_id = student.id
        draft.stage = "exam"
        names = [f"{exam.title} №{exam.id}" for _, _, exam in exams[:6]]
        return _ask(draft, f"{student.full_name}: hansı imtahanın skan cavabını dəyişək?", "Hansı imtahan?", names)

    result, session, exam = chosen
    draft.student_id = student.id
    draft.exam_id = exam.id
    draft.result_id = result.id
    draft.session_id = session.id
    patch = _patch(text, int(exam.question_count or 0))
    if patch:
        draft.patch.update({str(k): v for k, v in patch.items()})
    if not draft.patch:
        draft.stage = "answers"
        return _ask(
            draft,
            f"{student.full_name}, {exam.title}: hansı sualın skan cavabı dəyişsin? Məsələn: 12-ci sual C.",
            "Hansı sual dəyişsin?",
            ["Ləğv et"],
        )

    marked = await _marked(db, result)
    bits = []
    for n in sorted(draft.patch, key=int):
        old = _answer_of(marked, int(n))
        new = draft.patch[n]
        bits.append(f"{n}-ci sual {_show(old)} → {_show('' if new in {'-', ''} else new)}")
    draft.stage = "confirm"
    return _ask(
        draft,
        f"{student.full_name}, {exam.title}: {', '.join(bits)}. Dəyişim?",
        "Skan cavabını dəyişim?",
        ["Bəli, dəyiş", "Ləğv et"],
    )
