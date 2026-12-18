"""İmtahan yaratmada material + prompt → suallar, tip, açar, fənn aralıqları."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Question, QuestionType
from app.services.ai_question_generate import MAX_COUNT, generate_questions
from app.services.answer_key_from_question import ensure_answer_key_from_question
from app.services.bank_question_options import normalize_bank_options
from app.services.booklet_ai_analyze import parse_profile_subjects
from app.services.html_sanitize import sanitize_question_html

MAX_COMPOSE_COUNT = 60


def _correct_from_draft(draft: Any) -> tuple[str, list[str] | None]:
    opts = draft.options if isinstance(draft.options, dict) else {}
    qt = draft.qtype
    raw_qt = qt.value if isinstance(qt, QuestionType) else str(qt or "mcq").lower()
    if raw_qt == "essay":
        model = str(opts.get("model_answer") or draft.explanation_text or "").strip()
        return "", ([model] if model else None)
    for field in ("correct_key", "correct", "correct_answer", "answer"):
        val = opts.get(field)
        if val is not None and str(val).strip():
            return str(val).strip().upper()[:64], None
    if raw_qt == "tf":
        return "A", None
    if raw_qt == "grid_in":
        return "", None
    return "A", None


def _options_mode(drafts: list[Any]) -> int:
    counts: list[int] = []
    for draft in drafts:
        opts = draft.options if isinstance(draft.options, dict) else {}
        choices = opts.get("choices")
        if isinstance(choices, list) and len(choices) >= 2:
            counts.append(min(5, max(2, len(choices))))
    if not counts:
        return 5
    return max(set(counts), key=counts.count)


def _kind_runs(drafts: list[Any]) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for index, draft in enumerate(drafts, start=1):
        qt = draft.qtype
        raw = qt.value if isinstance(qt, QuestionType) else str(qt or "mcq").lower()
        if raw == "tf":
            raw = "mcq"
        if raw not in ("mcq", "choice_group", "grid_in", "essay"):
            raw = "mcq"
        if runs and runs[-1]["qtype"] == raw:
            runs[-1]["to_q"] = index
            continue
        row: dict[str, Any] = {"qtype": raw, "from_q": index, "to_q": index}
        opts = draft.options if isinstance(draft.options, dict) else {}
        if raw == "choice_group":
            row["parts"] = int(opts.get("answer_length") or 4)
            alphabet = str(opts.get("alphabet") or "choice_5")
            try:
                row["choices"] = int(alphabet.rsplit("_", 1)[-1])
            except ValueError:
                row["choices"] = 5
        if raw == "essay":
            row["lines"] = int(opts.get("max_lines") or 8)
        runs.append(row)
    return runs


def _subjects(drafts: list[Any], profile_subjects: list[dict[str, str]]) -> list[dict[str, Any]]:
    n = len(drafts)
    if n < 1:
        return []
    if profile_subjects:
        # Profil fənlərinə bərabər böl (artıq son fənnə)
        k = len(profile_subjects)
        base, rem = divmod(n, k)
        start = 1
        out: list[dict[str, Any]] = []
        for i, subj in enumerate(profile_subjects):
            size = base + (1 if i < rem else 0)
            if size < 1:
                continue
            end = start + size - 1
            out.append(
                {
                    "code": subj["code"],
                    "title": subj["title"],
                    "from_q": start,
                    "to_q": end,
                }
            )
            start = end + 1
        return out
    return [{"code": "umumi", "title": "Ümumi", "from_q": 1, "to_q": n}]


def build_compose_draft(
    drafts: list[Any],
    *,
    profile_subjects: list[dict[str, str]] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    questions: list[dict[str, Any]] = []
    answers: list[dict[str, Any]] = []
    answers_complete = True
    for index, draft in enumerate(drafts, start=1):
        qt = draft.qtype
        raw_qt = qt.value if isinstance(qt, QuestionType) else str(qt or "mcq").lower()
        if raw_qt == "tf":
            raw_qt = "mcq"
        stem = sanitize_question_html(str(draft.stem or ""))
        if not stem.replace("<p></p>", "").strip():
            answers_complete = False
            continue
        try:
            qtype_enum = QuestionType(raw_qt)
        except ValueError:
            qtype_enum = QuestionType.MCQ
            raw_qt = "mcq"
        try:
            opts = normalize_bank_options(qtype_enum, draft.options)
        except Exception:
            opts = draft.options if isinstance(draft.options, dict) else {}
        questions.append(
            {
                "order_index": index,
                "qtype": raw_qt,
                "stem": stem,
                "options": opts,
                "points": float(draft.points or 1),
                "explanation_text": draft.explanation_text,
                "difficulty": str(draft.difficulty or "medium"),
            }
        )
        correct, accepted = _correct_from_draft(draft)
        if raw_qt not in ("essay", "grid_in") and not correct:
            answers_complete = False
        answers.append(
            {
                "variant": "A",
                "question_number": index,
                "correct_answer": correct,
                "accepted_answers": accepted,
            }
        )
    if not questions:
        raise HTTPException(status_code=502, detail="AI heç bir oxunaqlı sual qaytarmadı")
    return {
        "question_count": len(questions),
        "options_per_question": _options_mode(drafts),
        "variants": ["A"],
        "subjects": _subjects(drafts[: len(questions)], profile_subjects or []),
        "kind_runs": _kind_runs(drafts[: len(questions)]),
        "answers": answers,
        "answers_complete": answers_complete and len(answers) == len(questions),
        "questions": questions,
        "warnings": list(warnings or []),
        "content_mode": "questions",
    }


async def compose_exam_from_materials(
    db: AsyncSession,
    *,
    prompt: str | None,
    text: str | None,
    file_bytes: bytes | None,
    file_content_type: str | None,
    source_type: str,
    count: int,
    qtype: str = "mcq",
    difficulty: str = "medium",
    profile_subjects_json: str = "",
) -> dict[str, Any]:
    total = max(1, min(MAX_COMPOSE_COUNT, int(count or 10)))
    try:
        qt = QuestionType(str(qtype or "mcq").strip().lower())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Naməlum sual tipi") from exc

    profile_subjects = parse_profile_subjects(profile_subjects_json)
    collected: list[Any] = []
    warnings: list[str] = []
    left = total
    while left > 0:
        batch = min(MAX_COUNT, left)
        result = await generate_questions(
            db,
            source_type=source_type,
            prompt=prompt,
            text=text,
            file_bytes=file_bytes,
            file_content_type=file_content_type,
            count=batch,
            qtype=qt,
            difficulty=difficulty,
            subject_name=None,
            dim_ctx=None,
        )
        collected.extend(result.questions)
        for w in result.warnings or []:
            if w not in warnings:
                warnings.append(w)
        got = len(result.questions)
        if got < 1:
            break
        left -= got
        # Bir material üçün eyni batch təkrarlanmasın — əlavə tapşırıqla davam
        if left > 0 and source_type in ("prompt", "text"):
            extra = (prompt or text or "").strip()
            prompt = f"{extra}\n\nƏvvəlkilərdən fərqli, növbəti {min(MAX_COUNT, left)} sual yaz."
            text = None
            source_type = "prompt"
        elif left > 0:
            # PDF/şəkil üçün eyni materialdan daha çox istə
            prompt = f"Eyni materialdan əvvəlkilərdən fərqli əlavə {min(MAX_COUNT, left)} sual yaz."
            source_type = "prompt" if not file_bytes else source_type

    draft = build_compose_draft(collected, profile_subjects=profile_subjects, warnings=warnings)
    if draft["question_count"] < total:
        draft["warnings"].append(
            f"İstənən {total} sualdan {draft['question_count']} hazırlandı — qalanını sonra əlavə edə bilərsiniz."
        )
    return draft


async def persist_initial_questions(
    db: AsyncSession,
    exam: Any,
    items: list[dict[str, Any]],
) -> int:
    """Yaratma anında Question + AnswerKey yaz."""
    from app.services.question_bank_norm import normalize_difficulty

    written = 0
    for raw in items[:MAX_COMPOSE_COUNT]:
        if not isinstance(raw, dict):
            continue
        order = int(raw.get("order_index") or (written + 1))
        qtype_raw = str(raw.get("qtype") or "mcq").strip().lower()
        if qtype_raw == "tf":
            qtype_raw = "mcq"
        try:
            qtype = QuestionType(qtype_raw)
        except ValueError:
            qtype = QuestionType.MCQ
        stem = sanitize_question_html(str(raw.get("stem") or ""))
        if not stem.replace("<p></p>", "").strip():
            continue
        try:
            opts = normalize_bank_options(qtype, raw.get("options"))
        except Exception:
            opts = raw.get("options") if isinstance(raw.get("options"), dict) else {}
        difficulty = normalize_difficulty(raw.get("difficulty"))
        row = Question(
            exam_id=exam.id,
            order_index=order,
            qtype=qtype,
            stem=stem,
            options=opts,
            points=float(raw.get("points") or 1),
            explanation_text=raw.get("explanation_text"),
            metadata_json={"source": "ai_compose", "difficulty": difficulty},
        )
        db.add(row)
        await db.flush()
        ak = await ensure_answer_key_from_question(db, row, overwrite=True)
        if qtype == QuestionType.ESSAY and isinstance(opts, dict):
            model = str(opts.get("model_answer") or "").strip()
            if model:
                ak.accepted_answers = [model[:20_000]]
        written += 1
    if written:
        exam.question_count = max(int(exam.question_count or 0), written)
    return written


async def store_ai_booklet_pdf(
    db: AsyncSession,
    exam: Any,
    *,
    pdf_bytes: bytes,
) -> str:
    """AI-dan yaranan sual kitabçası PDF-ini MinIO-ya yazır."""
    from app.config import get_settings
    from app.services.storage import StorageService

    if not pdf_bytes:
        raise HTTPException(status_code=500, detail="Kitabça PDF boşdur")
    settings = get_settings()
    key = f"booklets/exam-{exam.id}/external.pdf"
    StorageService().upload_bytes(settings.minio_bucket_uploads, key, pdf_bytes, "application/pdf")
    exam.external_booklet_object_key = key
    from app.services.booklet_catalog import sync_catalog_from_exam

    await sync_catalog_from_exam(db, exam, publish=True)
    return key
