"""Ümumi beyin: şagird adı və ya iş nömrəsi — cavab, səhv, bal, kart və nəticə vərəqi."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerKey,
    Exam,
    ManualCorrection,
    ResultStatus,
    ScanResult,
    ScanSession,
    Student,
    User,
    UserRole,
)
from app.services.scan_reading_payload import compose_card_identity, split_detected_answers
from app.services.student_course import result_of, students_of
from app.services.voice_brain_tools import BrainActionResult, _fuzzy_name, allowed_menu_keys, norm_az, scoped_course_ids, strip_az_suffix

_PENDING = "stans:"
_CANCEL = {"legv", "legv et", "imtina", "dayandir", "yox", "xeyr"}
_STOP = {
    "cavab", "cavabi", "cavabini", "cavablar", "cavablari", "de", "goster", "ac", "ver", "nece",
    "sehv", "sehvi", "sehvleri", "bal", "bali", "kart", "karti", "netice", "vereq", "vereqi",
    "is", "nomre", "nomresi", "sagird", "sagirdin", "ucun", "ve", "ile",
}


@dataclass
class AnswerDraft:
    student_id: int | None = None
    stage: str = "student"


def looks_like_student_answer(text: str) -> bool:
    norm = norm_az(text)
    if re.search(r"\bacar", norm):
        return False
    if re.search(r"\bcavab\w*\b", norm) and re.search(r"\b(de|goster|ac)\b", norm):
        return True
    if re.search(r"\bnetice\s+vereq", norm) and re.search(r"\b(goster|ac)\b", norm):
        return True
    return bool(re.search(r"\bis\s*nomre", norm) and re.search(r"\d{4,}", norm) and re.search(r"\bcavab", norm))


def _ask(draft: AnswerDraft, msg: str, spoken: str, options: list[str]) -> BrainActionResult:
    cards = [{"kind": "reply", "title": o, "subtitle": o} for o in options]
    cards.append({"kind": "pending", "title": "", "to": _PENDING + json.dumps(asdict(draft), ensure_ascii=False)})
    return BrainActionResult(answer=msg, spoken_text=spoken, cards=cards)


async def _last(db: AsyncSession, user: User) -> AnswerDraft | None:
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
                sid = data.get("student_id")
                return AnswerDraft(student_id=int(sid) if sid else None, stage=str(data.get("stage") or "student"))
            except (TypeError, ValueError, json.JSONDecodeError):
                return None
    return None


def _tokens(text: str) -> list[str]:
    out = []
    for raw in norm_az(text).split():
        if raw.isdigit() and len(raw) >= 4:
            out.append(raw)
            continue
        word = strip_az_suffix(raw)
        if len(word) >= 2 and word not in _STOP and not word.isdigit():
            out.append(_fuzzy_name(word))
    return out


async def _students(db: AsyncSession, user: User, text: str) -> list[Student]:
    cids = await scoped_course_ids(db, user)
    stmt = select(Student)
    if cids is not None:
        if not cids:
            return []
        stmt = stmt.where(students_of(cids))
    rows = list((await db.scalars(stmt.order_by(Student.id.desc()).limit(3000))).all())
    digits = re.findall(r"\d{4,}", norm_az(text))
    if digits:
        hits = [st for st in rows if any(d in (st.student_number or "") for d in digits)]
        if hits:
            return hits
    tokens = _tokens(text)
    if not tokens:
        return []
    hits = []
    for st in rows:
        hay = _fuzzy_name(f"{st.full_name} {st.student_number}").split()
        if all(any(hw.startswith(tok) or tok in hw for hw in hay) for tok in tokens):
            hits.append(st)
    return hits


async def _results(db: AsyncSession, user: User, student_id: int) -> list[tuple[ScanResult, ScanSession, Exam]]:
    cids = await scoped_course_ids(db, user)
    stmt = (
        select(ScanResult, ScanSession, Exam)
        .join(ScanSession, ScanSession.id == ScanResult.session_id)
        .join(Exam, Exam.id == ScanSession.exam_id)
        .where(ScanResult.student_id == student_id, ScanResult.status != ResultStatus.ERROR)
        .order_by(ScanResult.id.desc())
    )
    if cids is not None:
        stmt = stmt.where(result_of(cids, ScanResult.student_id, Exam.id))
    return list((await db.execute(stmt.limit(20))).all())


def _answer_of(answers: dict, num: int) -> str:
    for key in (f"Q{num}", str(num), f"q{num}"):
        if key in answers and answers[key] not in (None, ""):
            return str(answers[key]).strip().upper()
    return ""


async def _report(db: AsyncSession, user: User, student: Student, result: ScanResult, session: ScanSession, exam: Exam) -> BrainActionResult:
    corr = await db.scalar(
        select(ManualCorrection).where(ManualCorrection.scan_result_id == result.id).order_by(ManualCorrection.id.desc()).limit(1)
    )
    raw = dict(result.detected_answers or {})
    if corr and isinstance(corr.corrected_answers, dict):
        raw.update(corr.corrected_answers)
    _, _, mcq = split_detected_answers(raw)
    answers = {**raw, **mcq}
    card = compose_card_identity(raw)
    variant = (card.get("variant") or "A").strip().upper()[:1] or "A"
    keys = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.variant == variant).order_by(AnswerKey.question_number)
            )
        ).all()
    )
    if not keys and variant != "A":
        keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.variant == "A").order_by(AnswerKey.question_number))).all())
    breakdown = result.score_breakdown if isinstance(result.score_breakdown, dict) else {}
    by_q = breakdown.get("by_question") if isinstance(breakdown.get("by_question"), dict) else {}
    show_key = user.role != UserRole.OPERATOR
    wrong: list[str] = []
    blank = multi = ok_n = pending = 0
    for key in keys:
        num = int(key.question_number)
        given = _answer_of(answers, num)
        correct = str(key.correct_answer or "").strip().upper()
        cell = by_q.get(str(num)) if isinstance(by_q.get(str(num)), dict) else {}
        status = str(cell.get("status") or "")
        lost = None
        if cell:
            lost = round(float(cell.get("max") or 0) - float(cell.get("earned") or 0), 2)
        if status == "pending_manual":
            pending += 1
            wrong.append(f"{num}-ci sual: açıq sual gözləyir")
            continue
        if given in {"MULTI", "M"}:
            multi += 1
            bit = f"{num}-ci sual: ikiqat işarə"
        elif not given:
            blank += 1
            bit = f"{num}-ci sual: boş"
        elif correct and given == correct:
            ok_n += 1
            continue
        elif status == "ok":
            ok_n += 1
            continue
        else:
            bit = f"{num}-ci sual: şagird {given or '—'}"
        if show_key and correct:
            bit += f", düzgün {correct}"
        if lost:
            bit += f", {lost} bal itdi"
        wrong.append(bit)

    score = float(result.score or 0)
    max_score = float(result.max_score or 0)
    lost_total = round(max_score - score, 2) if max_score else None
    pct = round(score / max_score * 100, 1) if max_score else None
    bits = [
        student.full_name,
        f"iş № {student.student_number}",
    ]
    if student.grade_level:
        bits.append(f"{student.grade_level}-ci sinif")
    if student.language_section:
        bits.append(student.language_section.upper())
    if card.get("variant"):
        bits.append(f"variant {card['variant']}")
    if card.get("section"):
        bits.append(f"bölmə {card['section']}")
    head = " · ".join(bits)
    score_line = f"{exam.title}: {score:g}"
    if max_score:
        score_line += f" / {max_score:g} bal"
    if pct is not None:
        score_line += f" ({pct}%)"
    if lost_total is not None:
        score_line += f", itirilən {lost_total:g} bal"
    counts = f"Düz {ok_n}, səhv {max(0, len(wrong) - blank - multi - pending)}, boş {blank}, ikiqat {multi}"
    if pending:
        counts += f", gözləyən {pending}"
    lines = [head, score_line, counts]
    titles = breakdown.get("subject_titles") if isinstance(breakdown.get("subject_titles"), dict) else {}
    weighted = breakdown.get("by_subject_weighted") if isinstance(breakdown.get("by_subject_weighted"), dict) else {}
    for code, row in weighted.items():
        if code == "__default__" or not isinstance(row, dict):
            continue
        title = titles.get(code) or code
        lines.append(f"{title}: {float(row.get('earned') or 0):g} / {float(row.get('max') or 0):g}")
    if corr:
        lines.append("Bu vərəqdə əl ilə düzəliş var.")
    if result.error_message:
        lines.append(result.error_message)
    if wrong:
        lines.append("Səhvlər:")
        lines.extend(wrong[:20])
        if len(wrong) > 20:
            lines.append(f"və daha {len(wrong) - 20} sual.")
    else:
        lines.append("Səhv tapılmadı.")
    lines.append("Cavab kartı və nəticə vərəqi açılır.")
    path = f"/scan?exam={exam.id}&session={session.id}&step=3&result={result.id}"
    msg = "\n".join(lines)
    spoken = f"{student.full_name}, {exam.title}, {score:g} bal."
    if lost_total is not None:
        spoken += f" {lost_total:g} bal itirib."
    return BrainActionResult(
        answer=msg,
        spoken_text=spoken,
        navigate_to=path,
        navigate_label="Nəticə vərəqi",
        cards=[{"kind": "exam", "title": student.full_name, "subtitle": exam.title, "to": path, "metric": f"{score:g} bal"}],
    )


async def try_student_answer_command(db: AsyncSession, user: User, text: str) -> BrainActionResult | None:
    pending = await _last(db, user)
    if pending is None and not looks_like_student_answer(text):
        return None
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER, UserRole.OPERATOR):
        return BrainActionResult(answer="Şagird cavabını kassa işçisi görə bilər.", spoken_text="İcazə yoxdur.")
    menus = await allowed_menu_keys(db, user)
    if menus is not None and "scan" not in menus:
        return BrainActionResult(answer="Skan menyusu bağlıdır.", spoken_text="İcazə yoxdur.")
    norm = norm_az(text)
    if pending is not None and (norm in _CANCEL or norm.startswith("legv")):
        return BrainActionResult(answer="Cavab açılmadı.", spoken_text="Dayandırıldı.")

    draft = pending or AnswerDraft()
    student: Student | None = None
    if draft.student_id:
        student = await db.get(Student, int(draft.student_id))
    if student is None:
        hits = await _students(db, user, text)
        if len(hits) == 1:
            student = hits[0]
        elif hits:
            draft.stage = "student"
            names = [f"{st.full_name} №{st.student_number}" for st in hits[:6]]
            return _ask(draft, "Hansı şagirdin cavabını deyək?", "Hansı şagird?", names)
        else:
            if pending is None:
                return BrainActionResult(answer="Bu ad və ya iş nömrəsi ilə şagird tapılmadı.", spoken_text="Şagird tapılmadı.")
            return _ask(draft, "Hansı şagirdin cavabını deyək?", "Hansı şagird?", [])

    rows = await _results(db, user, student.id)
    if not rows:
        return BrainActionResult(
            answer=f"{student.full_name} üçün skan olunmuş vərəq yoxdur.",
            spoken_text="Skan yoxdur.",
        )
    chosen = None
    for result, session, exam in rows:
        label = f"{exam.title} №{exam.id}"
        if text.strip() == label or norm_az(exam.title) in norm or str(exam.id) == text.strip():
            chosen = (result, session, exam)
            break
    exams = []
    seen = set()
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
        return _ask(draft, f"{student.full_name}: hansı imtahanın cavabını deyək?", "Hansı imtahan?", names)
    result, session, exam = chosen
    return await _report(db, user, student, result, session, exam)
