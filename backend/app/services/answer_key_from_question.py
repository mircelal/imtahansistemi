"""Sual options.correct_key → AnswerKey (OMR / imtahan cavab açarı)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, Question, QuestionType


def _qtype(q: Question) -> QuestionType:
    qt = q.qtype
    if isinstance(qt, QuestionType):
        return qt
    raw = str(qt or "").strip().lower()
    for member in QuestionType:
        if member.value == raw or member.name.lower() == raw:
            return member
    return QuestionType.MCQ


def correct_answer_from_question(question: Question) -> str:
    """Sualdan OMR cavab açarı dəyəri (essay üçün boş)."""
    qt = _qtype(question)
    if qt == QuestionType.ESSAY:
        return ""
    opts = question.options if isinstance(question.options, dict) else {}
    for field in ("correct_key", "correct", "correct_answer", "answer"):
        raw = opts.get(field)
        if raw is not None and str(raw).strip() != "":
            return str(raw).strip().upper()
    if qt == QuestionType.TF:
        return "T"
    if qt == QuestionType.GRID_IN:
        return ""
    return "A"


async def ensure_answer_key_from_question(
    db: AsyncSession,
    question: Question,
    *,
    variant: str = "A",
    overwrite: bool = False,
) -> AnswerKey:
    """İmtahan sualı üçün variant A (və ya verilən) AnswerKey yaradır / yeniləyir."""
    variant_u = (variant or "A").strip().upper()[:8] or "A"
    correct = correct_answer_from_question(question)
    points = float(question.points if question.points is not None else 1.0)
    qn = int(question.order_index)

    existing = await db.scalar(
        select(AnswerKey).where(
            AnswerKey.exam_id == question.exam_id,
            AnswerKey.variant == variant_u,
            AnswerKey.question_number == qn,
        )
    )
    if existing is not None:
        if overwrite:
            existing.correct_answer = correct
            existing.points = points
            existing.question_id = question.id
        elif existing.question_id is None:
            existing.question_id = question.id
        return existing

    row = AnswerKey(
        exam_id=question.exam_id,
        question_id=question.id,
        question_number=qn,
        variant=variant_u,
        correct_answer=correct,
        points=points,
        accepted_answers=[],
        tolerance=None,
    )
    db.add(row)
    return row
