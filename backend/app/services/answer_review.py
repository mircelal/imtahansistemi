"""Şagird cavab baxışı — doğru cavab, variantlar və izah."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Exam, Question, ScanResult
from app.services.html_sanitize import sanitize_question_html
from app.services.online_exam import public_options_for_student, resolve_correct_answer


def explanation_payload(q: Question) -> dict[str, Any]:
    return {
        "text": q.explanation_text,
        "audio_url": q.explanation_audio_url,
        "video_url": q.explanation_video_url,
    }


def enrich_online_question_review(
    q: Question,
    breakdown_row: dict[str, Any] | None,
    *,
    option_order: list[str] | None = None,
) -> dict[str, Any]:
    row = dict(breakdown_row or {})
    return {
        "question_id": q.id,
        "display_no": row.get("display_no") or q.order_index,
        "order_index": q.order_index,
        "qtype": q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype),
        "stem": sanitize_question_html(q.stem or "") or (q.stem or ""),
        "options": public_options_for_student(q, rich_html=True, option_order=option_order),
        "points": float(q.points or 1.0),
        "verdict": row.get("verdict"),
        "student_answer": row.get("student_answer"),
        "correct_answer": row.get("correct_answer"),
        "awarded": row.get("awarded"),
        "max": row.get("max"),
        "subject_code": row.get("subject_code"),
        "subject_name": row.get("subject_name"),
        "explanation": explanation_payload(q),
    }


async def build_scan_attempt_review(
    db: AsyncSession,
    *,
    exam: Exam,
    scan_result: ScanResult,
) -> dict[str, Any]:
    questions = list(
        (
            await db.scalars(
                select(Question).where(Question.exam_id == exam.id).order_by(Question.order_index.asc())
            )
        ).all()
    )
    keys = list((await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == exam.id))).all())
    from app.services.blok_answer_scope import filter_keys_for_blok
    from app.services.scan_scoring import blok_pick_for_student

    detected = scan_result.detected_answers if isinstance(scan_result.detected_answers, dict) else {}
    keys = filter_keys_for_blok(
        keys,
        exam,
        detected=detected,
        blok_pick=await blok_pick_for_student(db, exam.id, scan_result.student_id),
    )
    key_by_qid = {k.question_id: k for k in keys if k.question_id}
    key_by_num = {k.question_number: k for k in keys}

    breakdown = scan_result.score_breakdown if isinstance(scan_result.score_breakdown, dict) else {}
    by_q = breakdown.get("by_question") if isinstance(breakdown.get("by_question"), dict) else {}
    detected = scan_result.detected_answers if isinstance(scan_result.detected_answers, dict) else {}

    items: list[dict[str, Any]] = []
    correct = wrong = blank = 0
    for q in questions:
        qkey = str(q.id)
        b = by_q.get(qkey) if isinstance(by_q.get(qkey), dict) else by_q.get(str(q.order_index))
        if not isinstance(b, dict):
            b = {}
        status = str(b.get("status") or "").lower()
        student_ans = None
        # detected_answers often keyed by question number
        for key in (str(q.order_index), q.order_index, str(q.id), q.id):
            if key in detected:
                student_ans = detected[key]
                break
            if isinstance(detected.get(str(key)), dict):
                student_ans = detected[str(key)].get("answer") or detected[str(key)].get("choice")
                break
        if isinstance(student_ans, dict):
            student_ans = student_ans.get("answer") or student_ans.get("choice") or student_ans.get("value")

        correct_ans = resolve_correct_answer(q, key_by_qid, key_by_num)
        if status in ("ok", "correct"):
            correct += 1
            verdict = "correct"
        elif status in ("wrong", "incorrect"):
            wrong += 1
            verdict = "wrong"
        elif status in ("blank", "empty"):
            blank += 1
            verdict = "blank"
        else:
            verdict = status or "unknown"

        items.append(
            {
                "question_id": q.id,
                "display_no": q.order_index,
                "order_index": q.order_index,
                "qtype": q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype),
                "stem": sanitize_question_html(q.stem or "") or (q.stem or ""),
                "options": public_options_for_student(q, rich_html=True),
                "points": float(q.points or 1.0),
                "verdict": verdict,
                "student_answer": student_ans,
                "correct_answer": correct_ans,
                "awarded": b.get("earned"),
                "max": b.get("max"),
                "explanation": explanation_payload(q),
            }
        )

    return {
        "exam_id": exam.id,
        "exam_title": exam.title,
        "scan_result_id": scan_result.id,
        "score": scan_result.score,
        "max_score": scan_result.max_score,
        "summary": {"correct": correct, "wrong": wrong, "blank": blank},
        "questions": items,
    }
