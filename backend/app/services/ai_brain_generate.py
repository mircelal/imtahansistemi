"""AI Beyni — bilik bazası + mövzular əsasında sual generasiyası."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import QuestionType
from app.schemas.ai_brain import (
    BrainGeneratedItem,
    BrainGenerateRequest,
    BrainGenerateResult,
)
from app.services.ai_brain_process import search_chunks
from app.services.ai_question_generate import generate_questions


def _qtype(raw: str) -> QuestionType:
    s = (raw or "mcq").strip().lower()
    try:
        return QuestionType(s)
    except ValueError:
        return QuestionType.MCQ


async def generate_from_brain(
    db: AsyncSession,
    body: BrainGenerateRequest,
) -> BrainGenerateResult:
    kind = (body.exam_kind or "").strip()
    warnings: list[str] = []
    all_items: list[BrainGeneratedItem] = []
    chunks_used = 0
    default_qtype = _qtype(body.qtype)

    for spec in body.subjects:
        subject = spec.subject_name.strip()
        topics = [t.strip() for t in spec.topic_titles if t and t.strip()]
        qtype = _qtype(spec.qtype) if spec.qtype else default_qtype
        search_q = " ".join([subject, *topics[:8]]) or subject
        chunks = await search_chunks(db, exam_kind=kind, query=search_q, limit=10)
        chunks_used += len(chunks)
        context_parts = [c.content for c in chunks]
        if not context_parts:
            warnings.append(
                f"«{subject}» üçün bilik bazasında uyğun material azdır — ümumi AI köməkçi kimi işləyəcək."
            )

        topic_line = ", ".join(topics) if topics else "ümumi mövzular"
        grade_line = ""
        if spec.grade_level is not None:
            grade_line = f"{spec.grade_level}-ci sinif. "
        elif body.grades:
            grade_line = f"Siniflər: {', '.join(str(g) for g in body.grades)}. "
        qtype_label = qtype.value if hasattr(qtype, "value") else str(qtype)

        prompt = (
            f"İmtahan növü: {kind}. {grade_line}"
            f"Fənn: {subject}. Mövzular: {topic_line}. "
            f"Sual tipi: {qtype_label}.\n"
            f"Yalnız bu fənn və mövzular çərçivəsində orijinal test sualları yaz. "
            f"Mənbə suallarını olduğu kimi köçürmə. "
            f"Çətinlik: {spec.difficulty}. "
            f"Hər sualın düzgün cavabı olsun."
        )
        text_block = prompt
        if context_parts:
            joined = "\n\n---\n\n".join(context_parts)[:35_000]
            text_block = (
                f"{prompt}\n\n"
                f"Aşağıdakı bilik bazası materiallarından metodologiya və üslub götür "
                f"(sualı eynilə təkrarlama):\n\n{joined}"
            )

        result = await generate_questions(
            db,
            source_type="text" if context_parts else "prompt",
            prompt=prompt if not context_parts else None,
            text=text_block if context_parts else None,
            count=spec.count,
            qtype=qtype,
            difficulty=spec.difficulty,
            subject_name=subject,
        )
        warnings.extend(result.warnings)
        for d in result.questions:
            meta: dict[str, Any] = dict(d.metadata or {})
            meta.update(
                {
                    "exam_kind": kind,
                    "subject_name": subject,
                    "topics": topics,
                    "grade_level": spec.grade_level,
                    "from_ai_brain": True,
                }
            )
            all_items.append(
                BrainGeneratedItem(
                    qtype=d.qtype.value if hasattr(d.qtype, "value") else str(d.qtype),
                    difficulty=d.difficulty,
                    stem=d.stem,
                    options=d.options,
                    points=d.points,
                    explanation_text=d.explanation_text,
                    subject_name=subject,
                    topic_title=topics[0] if topics else None,
                    grade_level=spec.grade_level,
                    metadata=meta,
                )
            )

    if not all_items:
        warnings.append("Heç bir sual yaradılmadı — bilik bazası və ya AI cavabını yoxlayın.")

    return BrainGenerateResult(
        questions=all_items,
        warnings=warnings,
        context_chunks_used=chunks_used,
    )
