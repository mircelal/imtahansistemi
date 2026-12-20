"""Tətbiqdəki «Yoxlama»: şagird kitabçasındakı cavablara görə ilkin nəticə (rəsmi deyil)."""

from __future__ import annotations

import base64
import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerKey,
    Exam,
    ExamTicket,
    Question,
    Student,
    StudentSelfCheck,
    TicketOrder,
    TicketOrderStatus,
)
from app.services.essay_ai_grading import (
    _chat_completions,
    _extract_json_object,
    best_model_answer,
    compare_answers,
    model_answer_from_options,
    rubric_from_options,
)
from app.services.exam_readiness import exam_booklet_variants
from app.services.scan_reading_payload import group_answer_keys_by_variant
from app.services.scan_scoring import question_types_from_grading_config, score_exam
from app.services.ticket_event import ticket_sitting

logger = logging.getLogger(__name__)

ESSAY_AI_LIMIT = 2
DEFAULT_EXAM_HOURS = 3
MAX_IMAGES = 8

NOTE_AZ = (
    "Bu nəticə sizin kitabçanıza uyğun olaraq yoxlanılır. Tam dəqiq nəticə administrator "
    "tərəfindən yoxlanıb Cavablar bölməsinə yüklənəcək."
)


def _exam_over_at(exam: Exam, sittings: list[datetime]) -> datetime | None:
    """Ən son sitting bitəndən sonra açar açılır ki, sonrakı qrupa cavab sızmasın."""
    starts = [s for s in [*sittings, exam.scheduled_at] if s is not None]
    if not starts:
        return None
    last = max(starts)
    minutes = int(exam.duration_minutes or 0) or DEFAULT_EXAM_HOURS * 60
    end = last + timedelta(minutes=minutes)
    if exam.ends_at is not None and exam.ends_at > end:
        end = exam.ends_at
    return end


async def question_types(db: AsyncSession, exam: Exam) -> dict[int, str]:
    types = {n: "mcq" for n in range(1, int(exam.question_count or 0) + 1)}
    for q in (await db.scalars(select(Question).where(Question.exam_id == exam.id))).all():
        raw = getattr(q.qtype, "value", q.qtype)
        types[int(q.order_index)] = str(raw or "mcq").lower()
    types.update(question_types_from_grading_config(exam.grading_config))
    return types


async def essay_ai_used_count(db: AsyncSession, student_id: int, exam_id: int) -> int:
    return int(
        await db.scalar(
            select(func.count(StudentSelfCheck.id)).where(
                StudentSelfCheck.student_id == student_id,
                StudentSelfCheck.exam_id == exam_id,
                StudentSelfCheck.essay_ai_used.is_(True),
            )
        )
        or 0
    )


async def eligible_exams(db: AsyncSession, student: Student, *, now: datetime) -> list[dict[str, Any]]:
    """Şagirdin təsdiqlənmiş biletli, bitmiş imtahanları; sonuncu alınan birinci."""
    rows = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam)
            .join(ExamTicket, TicketOrder.ticket_id == ExamTicket.id)
            .join(Exam, ExamTicket.exam_id == Exam.id)
            .where(
                TicketOrder.student_id == student.id,
                TicketOrder.status == TicketOrderStatus.CONFIRMED,
                Exam.is_active.is_(True),
            )
            .order_by(TicketOrder.created_at.desc())
        )
    ).all()
    out: list[dict[str, Any]] = []
    seen: set[int] = set()
    for order, ticket, exam in rows:
        if exam.id in seen:
            continue
        seen.add(exam.id)
        sittings = [
            s
            for s in (
                await db.scalars(select(ExamTicket.event_starts_at).where(ExamTicket.exam_id == exam.id))
            ).all()
            if s is not None
        ]
        over_at = _exam_over_at(exam, sittings)
        has_keys = await db.scalar(select(AnswerKey.id).where(AnswerKey.exam_id == exam.id).limit(1))
        sitting_at, _, _ = ticket_sitting(ticket, exam)
        out.append(
            {
                "exam_id": int(exam.id),
                "title": exam.title,
                "sitting_at": sitting_at,
                "ordered_at": order.created_at,
                "available": bool(has_keys) and over_at is not None and now >= over_at,
                "available_from": over_at,
                "has_answer_key": bool(has_keys),
            }
        )
    return out


async def exam_form(db: AsyncSession, student: Student, exam: Exam) -> dict[str, Any]:
    types = await question_types(db, exam)
    keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all())
    variants = sorted(group_answer_keys_by_variant(keys).keys()) or exam_booklet_variants(exam)
    used = await essay_ai_used_count(db, student.id, exam.id)
    letters = "ABCDEFGH"[: max(2, min(8, int(exam.options_per_question or 5)))]
    return {
        "exam_id": int(exam.id),
        "title": exam.title,
        "variants": variants,
        "options": list(letters),
        "questions": [{"n": n, "type": types[n]} for n in sorted(types)],
        "essay_ai_left": max(0, ESSAY_AI_LIMIT - used),
        "note": NOTE_AZ,
    }


async def read_answers_from_images(
    db: AsyncSession, exam: Exam, images: list[tuple[bytes, str]]
) -> dict[str, Any]:
    """Vision: kitabçada işarələnmiş/yazılmış cavabları sual nömrəsinə görə oxu."""
    types = await question_types(db, exam)
    plan = ", ".join(f"{n}:{t}" for n, t in sorted(types.items()))
    system = (
        "Sən imtahan kitabçasının şəkillərindən şagirdin cavablarını oxuyursan. "
        "Şagird test suallarında variantı dairəyə alır, xətt çəkir və ya yanında yazır; "
        "açıq suallarda cavabı əl ilə yazır. Yalnız JSON qaytar: "
        '{"variant": "A" və ya null, "answers": {"1": "B", "2": "", ...}, '
        '"essays": {"5": "oxunan mətn"}}. '
        "mcq üçün yalnız böyük hərf (A, B, C...). grid_in üçün yazılan rəqəm/ədəd. "
        "Bir neçə variant işarələnibsə \"MULTI\". Görünmürsə boş sətir. Uydurma."
    )
    content: list[dict[str, Any]] = [
        {"type": "text", "text": f"Sual sayı: {len(types)}. Sual növləri (nömrə:növ): {plan}"}
    ]
    for raw, ctype in images[:MAX_IMAGES]:
        mime = (ctype or "image/jpeg").split(";")[0].strip() or "image/jpeg"
        b64 = base64.b64encode(raw).decode("ascii")
        content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
    reply = await _chat_completions(
        db,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
        max_tokens=6000,
    )
    parsed = _extract_json_object(reply)
    answers: dict[str, str] = {}
    raw_answers = parsed.get("answers") if isinstance(parsed.get("answers"), dict) else {}
    raw_essays = parsed.get("essays") if isinstance(parsed.get("essays"), dict) else {}
    for n, t in types.items():
        src = raw_essays if t == "essay" else raw_answers
        val = str(src.get(str(n)) or src.get(n) or "").strip()  # type: ignore[call-overload]
        answers[str(n)] = val if t == "essay" else val.upper()
    variant = str(parsed.get("variant") or "").strip().upper()[:8] or None
    return {"variant": variant, "answers": answers}


async def _grade_essays(
    db: AsyncSession, exam: Exam, essay_nums: list[int], answers: dict[int, str], keys_by_n: dict[int, AnswerKey]
) -> tuple[dict[str, float], dict[str, str]]:
    questions = {
        int(q.order_index): q
        for q in (await db.scalars(select(Question).where(Question.exam_id == exam.id))).all()
    }
    scores: dict[str, float] = {}
    reasons: dict[str, str] = {}
    for n in essay_nums:
        q = questions.get(n)
        k = keys_by_n.get(n)
        opts = q.options if q is not None and isinstance(q.options, dict) else {}
        acc = k.accepted_answers if k is not None and isinstance(k.accepted_answers, list) else []
        model = best_model_answer(model_answer_from_options(opts), acc, k.correct_answer if k else "")
        max_pts = float(k.points if k is not None else (q.points if q is not None else 1.0))
        res = await compare_answers(
            db,
            model_answer=model,
            student_text=answers.get(n, ""),
            rubric=rubric_from_options(opts),
            max_points=max_pts,
        )
        scores[str(n)] = float(res.score_hint)
        reasons[str(n)] = res.reason
    return scores, reasons


async def run_check(
    db: AsyncSession,
    student: Student,
    exam: Exam,
    *,
    variant: str | None,
    answers: dict[str, str],
) -> dict[str, Any]:
    types = await question_types(db, exam)
    all_keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all())
    by_v = group_answer_keys_by_variant(all_keys)
    v = (variant or "").strip().upper()[:8]
    if v not in by_v:
        v = "A" if "A" in by_v else (sorted(by_v)[0] if by_v else "A")
    keys = by_v.get(v, [])
    keys_by_n = {int(k.question_number): k for k in keys}

    clean: dict[int, str] = {}
    for raw_n, val in (answers or {}).items():
        try:
            n = int(raw_n)
        except (TypeError, ValueError):
            continue
        if n in types:
            text = str(val or "").strip()
            clean[n] = text if types[n] == "essay" else text.upper()

    essay_nums = sorted(n for n, t in types.items() if t == "essay")
    used = await essay_ai_used_count(db, student.id, exam.id)
    essay_ai_used = False
    reasons: dict[str, str] = {}
    if essay_nums and used < ESSAY_AI_LIMIT and any(clean.get(n) for n in essay_nums):
        essay_scores, reasons = await _grade_essays(db, exam, essay_nums, clean, keys_by_n)
        essay_ai_used = True
    else:
        last = await db.scalar(
            select(StudentSelfCheck)
            .where(
                StudentSelfCheck.student_id == student.id,
                StudentSelfCheck.exam_id == exam.id,
                StudentSelfCheck.essay_ai_used.is_(True),
            )
            .order_by(StudentSelfCheck.id.desc())
        )
        essay_scores = dict(last.essay_scores or {}) if last is not None else {}

    detected = {f"Q{n}": a for n, a in clean.items() if types.get(n) != "essay"}
    score, max_score, breakdown = score_exam(
        detected,
        keys,
        exam,
        essay_grades={int(k): float(v) for k, v in essay_scores.items()},
        essay_question_numbers=set(essay_nums),
        question_types=types,
    )
    row = StudentSelfCheck(
        student_id=student.id,
        exam_id=exam.id,
        variant=v,
        answers={str(n): a for n, a in clean.items()},
        essay_ai_used=essay_ai_used,
        essay_scores=essay_scores,
        score=float(score),
        max_score=float(max_score),
        breakdown=breakdown,
        created_at=datetime.utcnow(),
    )
    db.add(row)
    await db.flush()

    by_q = breakdown.get("by_question") or {}
    questions = []
    for n in sorted(types):
        item = by_q.get(str(n)) or {}
        essay = types[n] == "essay"
        questions.append(
            {
                "n": n,
                "type": types[n],
                "answer": clean.get(n, ""),
                "status": "essay" if essay else str(item.get("status") or "blank"),
                "earned": float(item.get("earned") or 0.0),
                "max": float(item.get("max") or 0.0),
                "note": reasons.get(str(n))
                or ("Əvvəlki yoxlamanın balı" if essay and not essay_ai_used and str(n) in essay_scores else None),
            }
        )
    titles = {
        str(s.get("code")): str(s.get("title") or s.get("code"))
        for s in (exam.grading_config or {}).get("subjects") or []
        if isinstance(s, dict)
    }
    subjects = [
        {
            "code": titles.get(code, code),
            "earned": float(r.get("earned") or 0.0),
            "max": float(r.get("max") or 0.0),
        }
        for code, r in (breakdown.get("by_subject_relative") or {}).items()
        if code != "__default__"
    ]
    return {
        "check_id": int(row.id),
        "variant": v,
        "score": round(float(score), 2),
        "max_score": round(float(max_score), 2),
        "subjects": subjects,
        "questions": questions,
        "essay_ai_used": essay_ai_used,
        "essay_ai_left": max(0, ESSAY_AI_LIMIT - used - (1 if essay_ai_used else 0)),
        "note": NOTE_AZ,
    }
