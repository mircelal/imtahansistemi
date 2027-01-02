"""Açıq sual AI yoxlaması — nümunə həll ilə şagird cavabını tutuşdurur; kağızda vision OCR."""

from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    EssayGrade,
    ExamAttempt,
    OnlineEssayGrade,
    Question,
    QuestionType,
    ScanResult,
)
from app.services.ai_settings_store import resolve_ai_settings
from app.services.datetime_utils import utc_now_naive

logger = logging.getLogger(__name__)

AI_CONFIRMED = "confirmed"
AI_DOUBTFUL = "doubtful"
AI_MISMATCH = "mismatch"
AI_PENDING = "pending"
AI_ERROR = "error"
AI_SKIPPED = "skipped"

DEFAULT_CONFIRM_THRESHOLD = 0.85

# DİM: yazılı tapşırıq markerlər tərəfindən 0, 1/3, 1/2, 2/3 və ya 1 balla qiymətləndirilir.
ESSAY_STEPS = (0.0, 1 / 3, 1 / 2, 2 / 3, 1.0)


def essay_steps(scale: int | None = None) -> tuple[float, ...]:
    """N ballıq şkala → 0, 1/N, …, 1; yoxsa DİM pillələri."""
    if scale and scale >= 1:
        return tuple(k / scale for k in range(scale + 1))
    return ESSAY_STEPS


def snap_essay_points(points: float, max_points: float, scale: int | None = None) -> float:
    """Balı ən yaxın DİM pilləsinə (maksimumun payı kimi) yuvarlaqlaşdırır."""
    mx = float(max_points or 0)
    if mx <= 0:
        return 0.0
    share = max(0.0, min(1.0, float(points) / mx))
    return min(essay_steps(scale), key=lambda s: abs(s - share)) * mx


@dataclass
class AICompareResult:
    match: bool
    confidence: float
    score_hint: float
    reason: str
    status: str
    ocr_text: str | None = None


_DASH_ANSWERS = {"-", "—", "–"}


def model_answer_from_options(options: dict | None) -> str:
    if not isinstance(options, dict):
        return ""
    return str(options.get("model_answer") or "").strip()


def best_model_answer(*parts: object) -> str:
    """Ən uzun nümunə mətni. Qısa correct_answer uzun accepted/model_answer-i əvəz etməsin."""
    best = ""
    for part in parts:
        if isinstance(part, (list, tuple)):
            for item in part:
                best = _prefer_longer(best, item)
            continue
        best = _prefer_longer(best, part)
    return best


def _prefer_longer(best: str, part: object) -> str:
    text = str(part or "").strip()
    if not text or text in _DASH_ANSWERS:
        return best
    return text if len(text) > len(best) else best


def rubric_from_options(options: dict | None) -> str:
    if not isinstance(options, dict):
        return ""
    return str(options.get("rubric") or "").strip()


def grade_is_final(grade: EssayGrade | OnlineEssayGrade | None) -> bool:
    """Yekun bal hesabına düşür: insan və ya AI confirmed."""
    if grade is None:
        return False
    if grade.graded_by is not None:
        return True
    return (grade.ai_status or "").strip().lower() == AI_CONFIRMED


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _decide_status(*, match: bool, confidence: float, threshold: float) -> str:
    if match and confidence >= threshold:
        return AI_CONFIRMED
    if match and confidence < threshold:
        return AI_DOUBTFUL
    if not match and confidence >= threshold:
        return AI_MISMATCH
    return AI_DOUBTFUL


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


async def _chat_completions(
    db: AsyncSession,
    *,
    messages: list[dict[str, Any]],
    temperature: float = 0.1,
    max_tokens: int = 600,
) -> str:
    ai = await resolve_ai_settings(db)
    if not ai.enabled or not (ai.api_key or "").strip():
        raise RuntimeError("AI deaktivdir və ya API açarı yoxdur")
    url = f"{ai.base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {ai.api_key}",
        "Content-Type": "application/json",
    }
    body: dict = {
        "model": ai.model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if ai.provider != "anthropic":
        body["temperature"] = temperature
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, headers=headers, content=json.dumps(body))
    if resp.status_code >= 400 and "response_format" in body:
        # bəzi modellər response_format dəstəkləmir — retry
        body.pop("response_format", None)
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers=headers, content=json.dumps(body))
        if resp.status_code >= 400:
            raise RuntimeError(f"AI xətası {resp.status_code}: {resp.text[:300]}")
    elif resp.status_code >= 400:
        raise RuntimeError(f"AI xətası {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return str(data["choices"][0]["message"]["content"]).strip()


def _word_count(text: str) -> int:
    return len([w for w in re.split(r"\s+", (text or "").strip()) if w])


async def compare_answers(
    db: AsyncSession,
    *,
    model_answer: str,
    student_text: str,
    rubric: str = "",
    max_points: float = 1.0,
    threshold: float = DEFAULT_CONFIRM_THRESHOLD,
    max_words: int = 0,
    scale: int | None = None,
) -> AICompareResult:
    model_answer = (model_answer or "").strip()
    student_text = (student_text or "").strip()
    if not model_answer:
        return AICompareResult(
            match=False,
            confidence=0.0,
            score_hint=0.0,
            reason="Nümunə həll (model_answer) yazılmayıb",
            status=AI_SKIPPED,
        )
    if not student_text:
        return AICompareResult(
            match=False,
            confidence=1.0,
            score_hint=0.0,
            reason="Şagird cavabı boşdur",
            status=AI_MISMATCH,
        )

    words = _word_count(student_text)
    over_words = max_words > 0 and words > max_words
    steps_text = (
        "maksimumun bu paylarından biri: " + ", ".join(f"{s:g}" for s in essay_steps(scale))
        if scale
        else "maksimumun 0, 1/3, 1/2, 2/3 və ya 1 payı (DİM meyarı)"
    )

    system = (
        "Sən DİM açıq (yazılı) sual yoxlayıcısısan. "
        "Yalnız JSON: "
        '{"match": bool, "confidence": 0..1, "score_hint": number, "reason": "qısa azərbaycanca izah"}. '
        "Sözbəsöz eynilik tələb olunmur. Şagirdin yazısını müəllimin nümunə cavabı ilə "
        "məna, fakt və məntiqi əlaqəyə görə tutuşdur. "
        f"score_hint 0 ilə {max_points} arasındadır və yalnız {steps_text} ola bilər. "
        "Nümunədəki əsas tezislərin bir hissəsi varsa, həmin paya ən yaxın pilləni ver. "
        "Düzgün yanaşma, natamam və ya başqa sözlərlə ifadə olunmuş nəticə qismən baldır. "
        "Mövzudan kənar, zidd və ya boş məzmun balı azaldır və ya 0 edir. "
        "Orfoqrafiya və üslub mənanı pozmursa balı kəsmə. "
        "Tam bal yalnız əsas məzmun örtüləndə verilir. "
        "match=true yalnız score_hint barədə əminsənsə (0 bal da daxil, qismən bal da daxil). "
        "Şübhəli olanda match=false və confidence aşağı olsun. "
        "confidence bal hökmünün əminliyidir."
    )
    if over_words:
        system += (
            f" Şagird söz limiti aşmışdır ({words}/{max_words}) — "
            "məzmun düzgün olsa belə score_hint-i bir qədər azalt və səbəbdə qeyd et."
        )
    user_parts = [
        f"Nümunə həll:\n{model_answer}",
        f"Şagird cavabı:\n{student_text}",
        f"Maksimum bal: {max_points}",
        f"Şagird söz sayı: {words}" + (f" (limit: {max_words})" if max_words > 0 else ""),
    ]
    if rubric:
        user_parts.insert(
            1,
            f"Rubrika (qismən bal üçün istifadə et):\n{rubric}",
        )

    try:
        reply = await _chat_completions(
            db,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": "\n\n".join(user_parts)},
            ],
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("essay AI compare failed: %s", exc)
        return AICompareResult(
            match=False,
            confidence=0.0,
            score_hint=0.0,
            reason=str(exc)[:500],
            status=AI_ERROR,
        )

    parsed = _extract_json_object(reply)
    match = bool(parsed.get("match"))
    try:
        confidence = _clamp01(float(parsed.get("confidence", 0)))
    except (TypeError, ValueError):
        confidence = 0.0
    try:
        score_hint = float(parsed.get("score_hint", max_points if match else 0))
    except (TypeError, ValueError):
        score_hint = float(max_points if match else 0)
    score_hint = snap_essay_points(score_hint, max_points, scale)
    reason = str(parsed.get("reason") or "").strip()[:2000] or "AI cavabı"
    status = _decide_status(match=match, confidence=confidence, threshold=threshold)
    return AICompareResult(
        match=match,
        confidence=confidence,
        score_hint=score_hint,
        reason=reason,
        status=status,
    )


async def ocr_essay_image(
    db: AsyncSession,
    *,
    image_bytes: bytes,
    content_type: str = "image/jpeg",
) -> str:
    """Vision model ilə əl yazısı / çap mətnini oxu."""
    b64 = base64.b64encode(image_bytes).decode("ascii")
    mime = content_type.split(";")[0].strip() or "image/jpeg"
    data_url = f"data:{mime};base64,{b64}"
    system = (
        "Şəkildəki imtahan açıq sual cavabını oxu. Yalnız JSON: "
        '{"text": "oxunan mətn"}. Mətn yoxdursa text boş olsun.'
    )
    messages = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Bu şəkildəki cavabı oxu."},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]
    reply = await _chat_completions(db, messages=messages, max_tokens=1200)
    parsed = _extract_json_object(reply)
    text = str(parsed.get("text") or "").strip()
    if text:
        return text
    # fallback: raw reply
    return reply.strip()[:8000]


def _apply_ai_to_grade(
    grade: EssayGrade | OnlineEssayGrade,
    result: AICompareResult,
    *,
    max_points: float,
) -> None:
    grade.ai_status = result.status
    grade.ai_confidence = result.confidence
    grade.ai_reason = result.reason
    grade.ai_suggested_points = result.score_hint
    if result.ocr_text is not None:
        grade.ai_ocr_text = result.ocr_text
    grade.max_points = float(max_points)
    grade.graded_at = utc_now_naive()
    confident_partial = (
        result.status == AI_MISMATCH
        and result.confidence >= DEFAULT_CONFIRM_THRESHOLD
        and result.score_hint > 0
    )
    if result.status == AI_CONFIRMED or confident_partial:
        grade.awarded_points = float(result.score_hint)
        if not grade.notes:
            grade.notes = f"AI təsdiq: {result.reason}"[:4000]
    elif grade.graded_by is None:
        # şübhəli/uyğunsuz — yekun bal sayılmır
        grade.awarded_points = 0.0


async def grade_online_attempt_essays(db: AsyncSession, attempt: ExamAttempt) -> int:
    """Submit olunmuş onlayn cəhd üçün essay AI yoxlaması. Qaytarır: işlənən sayı."""
    questions = list(
        (
            await db.scalars(
                select(Question).where(Question.exam_id == attempt.exam_id).order_by(Question.order_index.asc())
            )
        ).all()
    )
    essays = [q for q in questions if (q.qtype.value if hasattr(q.qtype, "value") else str(q.qtype)).lower() == "essay"]
    if not essays:
        return 0

    existing = {
        g.question_id: g
        for g in (
            await db.scalars(select(OnlineEssayGrade).where(OnlineEssayGrade.attempt_id == attempt.id))
        ).all()
    }
    done = 0
    answers = dict(attempt.answers or {})
    from app.models.entities import AnswerKey, Exam
    from app.services.exam_score_rules.common import essay_scale_for

    exam_row = await db.get(Exam, attempt.exam_id)
    exam_gc = exam_row.grading_config if exam_row is not None else None

    ak_by_qn: dict[int, AnswerKey] = {}
    for key in (
        await db.scalars(select(AnswerKey).where(AnswerKey.exam_id == attempt.exam_id))
    ).all():
        qn = int(key.question_number)
        if qn not in ak_by_qn:
            ak_by_qn[qn] = key
    for q in essays:
        prev = existing.get(q.id)
        if prev and prev.graded_by is not None:
            continue
        opts = q.options if isinstance(q.options, dict) else {}
        ak = ak_by_qn.get(int(q.order_index))
        acc = ak.accepted_answers if ak is not None and isinstance(ak.accepted_answers, list) else []
        model = best_model_answer(
            model_answer_from_options(opts),
            acc,
            ak.correct_answer if ak is not None else "",
        )
        entry = answers.get(str(q.id)) or answers.get(q.id) or {}
        if isinstance(entry, dict):
            student_text = str(entry.get("value") or "")
        else:
            student_text = "" if entry is None else str(entry)
        try:
            max_words = int(opts.get("max_words") or 0)
        except (TypeError, ValueError):
            max_words = 0
        result = await compare_answers(
            db,
            model_answer=model,
            student_text=student_text,
            rubric=rubric_from_options(opts),
            max_points=float(q.points or 1.0),
            max_words=max_words,
            scale=essay_scale_for(exam_gc, int(q.order_index)),
        )
        grade = prev or OnlineEssayGrade(
            attempt_id=attempt.id,
            question_id=q.id,
            question_number=int(q.order_index),
            awarded_points=0.0,
            max_points=float(q.points or 1.0),
        )
        if prev is None:
            db.add(grade)
        _apply_ai_to_grade(grade, result, max_points=float(q.points or 1.0))
        done += 1
    await db.flush()
    return done


async def grade_paper_result_essays(db: AsyncSession, result: ScanResult, exam_id: int) -> int:
    """Skan crop-ları OCR + Sonnet AI — essay və digər açıq yazılı zonalar (AKO daxil)."""
    crops = result.essay_crops if isinstance(result.essay_crops, dict) else {}
    if not crops:
        return 0

    questions = list(
        (
            await db.scalars(
                select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc())
            )
        ).all()
    )
    q_by_order = {int(q.order_index): q for q in questions}
    # AKO: sual sətri olmaya bilər — AnswerKey-dən xal / model
    from app.models.entities import AnswerKey, Exam
    from app.services.exam_score_rules.common import essay_scale_for

    exam_row = await db.get(Exam, exam_id)
    exam_gc = exam_row.grading_config if exam_row is not None else None

    ak_rows = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam_id).order_by(AnswerKey.question_number.asc())
            )
        ).all()
    )
    ak_by_qn: dict[int, AnswerKey] = {}
    for k in ak_rows:
        qn = int(k.question_number)
        if qn not in ak_by_qn:
            ak_by_qn[qn] = k

    existing = {
        int(g.question_number): g
        for g in (
            await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result.id))
        ).all()
    }

    from app.config import get_settings
    from app.services.storage import StorageService

    settings = get_settings()
    storage = StorageService()
    done = 0

    crop_qnums: list[int] = []
    for raw_k in crops.keys():
        try:
            crop_qnums.append(int(raw_k))
        except (TypeError, ValueError):
            continue
    crop_qnums = sorted(set(crop_qnums))

    for qn in crop_qnums:
        crop_key = crops.get(str(qn)) or crops.get(qn)
        if not crop_key:
            continue
        prev = existing.get(qn)
        if prev and prev.graded_by is not None:
            continue

        q = q_by_order.get(qn)
        ak = ak_by_qn.get(qn)
        # Crop varsa yazılı açıq zona sayılır (MCQ/grid/essay / AKO) — Sonnet OCR+yoxlama
        opts = q.options if q is not None and isinstance(q.options, dict) else {}
        rubric = rubric_from_options(opts)
        acc = ak.accepted_answers if ak is not None and isinstance(ak.accepted_answers, list) else []
        model = best_model_answer(
            model_answer_from_options(opts),
            acc,
            ak.correct_answer if ak is not None else "",
        )
        max_pts = float(q.points if q is not None else (ak.points if ak is not None else 1.0))

        try:
            raw = storage.get_bytes(settings.minio_bucket_uploads, str(crop_key))
            ocr_text = await ocr_essay_image(db, image_bytes=raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("essay OCR failed result=%s q=%s: %s", result.id, qn, exc)
            compare = AICompareResult(
                match=False,
                confidence=0.0,
                score_hint=0.0,
                reason=f"OCR xətası: {exc}"[:500],
                status=AI_ERROR,
                ocr_text="",
            )
        else:
            if not model:
                # Nümunə yoxdur — OCR-i saxla, müəllim / AI yalnız mətn çıxarsın
                compare = AICompareResult(
                    match=False,
                    confidence=0.0,
                    score_hint=0.0,
                    reason="Nümunə həll yoxdur — OCR saxlanıldı",
                    status=AI_SKIPPED,
                    ocr_text=ocr_text,
                )
            else:
                try:
                    max_words = int(opts.get("max_words") or 0)
                except (TypeError, ValueError):
                    max_words = 0
                compare = await compare_answers(
                    db,
                    model_answer=model,
                    student_text=ocr_text,
                    rubric=rubric,
                    max_points=max_pts,
                    max_words=max_words,
                    scale=essay_scale_for(exam_gc, qn),
                )
                compare.ocr_text = ocr_text

        grade = prev or EssayGrade(
            scan_result_id=result.id,
            question_id=q.id if q is not None else None,
            question_number=qn,
            awarded_points=0.0,
            max_points=max_pts,
        )
        if prev is None:
            db.add(grade)
        _apply_ai_to_grade(grade, compare, max_points=max_pts)
        done += 1
    await db.flush()
    return done


async def refresh_scan_score_after_essay_ai(db: AsyncSession, result: ScanResult, exam_id: int) -> None:
    """AI/insan essay ballarından sonra xal + review_codes yenilə."""
    from app.models.entities import AnswerKey, AnswerSheetStock, AnswerSheetTemplate, Exam, Question, ResultStatus
    from app.services.scan_scoring import (
        blok_pick_for_student,
        essay_question_numbers_for_scan,
        question_types_from_questions,
        score_exam,
    )
    from app.services.sheet_format_profiles import REVIEW_OPEN_PENDING

    exam = await db.get(Exam, exam_id)
    if exam is None:
        return

    q_rows = list(
        (
            await db.scalars(
                select(Question).where(Question.exam_id == exam_id).order_by(Question.order_index.asc())
            )
        ).all()
    )
    keys = list(
        (
            await db.scalars(
                select(AnswerKey).where(AnswerKey.exam_id == exam_id).order_by(AnswerKey.question_number.asc())
            )
        ).all()
    )

    tpl_cfg: dict[str, Any] | None = None
    stock_id = getattr(exam, "stock_sheet_id", None)
    if stock_id:
        stock = await db.get(AnswerSheetStock, int(stock_id))
        if stock and isinstance(stock.template_config, dict):
            tpl_cfg = dict(stock.template_config)
    if tpl_cfg is None:
        su = (result.detected_answers or {}).get("__sheet_uuid__") if isinstance(result.detected_answers, dict) else None
        if su:
            sheet = await db.scalar(
                select(AnswerSheetTemplate).where(
                    AnswerSheetTemplate.exam_id == exam_id,
                    AnswerSheetTemplate.sheet_uuid == str(su),
                    AnswerSheetTemplate.is_draft.is_(False),
                )
            )
            if sheet and isinstance(sheet.template_config, dict):
                tpl_cfg = dict(sheet.template_config)
            else:
                from app.services.card_registry import card_cfg_for_uuid

                tpl_cfg = await card_cfg_for_uuid(db, exam_id, str(su))

    essay_qnums = essay_question_numbers_for_scan(q_rows, tpl_cfg)
    essay_max = {
        int(q.order_index): float(q.points or 1.0) for q in q_rows if int(q.order_index) in essay_qnums
    }
    for k in keys:
        qn = int(k.question_number)
        if qn in essay_qnums and qn not in essay_max:
            essay_max[qn] = float(k.points or 1.0)

    grades = list(
        (await db.scalars(select(EssayGrade).where(EssayGrade.scan_result_id == result.id))).all()
    )
    grade_map: dict[int, float] = {}
    for g in grades:
        if grade_is_final(g):
            grade_map[int(g.question_number)] = float(g.awarded_points)

    from app.services.answer_edits import key_overrides_for_result

    score_v, max_v, breakdown = score_exam(
        result.detected_answers or {},
        keys,
        exam,
        essay_grades=grade_map,
        essay_question_numbers=essay_qnums,
        essay_max_points=essay_max,
        question_types=question_types_from_questions(q_rows),
        blok_pick=await blok_pick_for_student(db, exam.id, result.student_id),
        key_overrides=await key_overrides_for_result(db, exam.id, result.student_id) or None,
    )
    result.score = score_v
    result.max_score = max_v
    codes: list[str] = []
    if isinstance(result.score_breakdown, dict):
        raw = result.score_breakdown.get("review_codes")
        if isinstance(raw, list):
            codes = [str(c) for c in raw if c and str(c) != REVIEW_OPEN_PENDING]
    pending = int((breakdown or {}).get("pending_manual_count") or 0)
    if pending > 0:
        codes.append(REVIEW_OPEN_PENDING)
    # uniq preserve order
    seen: set[str] = set()
    uniq: list[str] = []
    for c in codes:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    breakdown = {**(breakdown or {}), "review_codes": uniq}
    result.score_breakdown = breakdown
    if pending == 0 and result.status == ResultStatus.MANUAL_REVIEW:
        # digər review səbəbi yoxdursa OK
        blocking = [c for c in uniq if c != REVIEW_OPEN_PENDING]
        if not blocking and result.student_id is not None:
            result.status = ResultStatus.OK
            if result.error_message and "Açıq cavab" in (result.error_message or ""):
                result.error_message = None
    elif pending > 0 and result.status != ResultStatus.ERROR:
        result.status = ResultStatus.MANUAL_REVIEW
    await db.flush()


def run_paper_essay_ai_sync(scan_result_id: int, exam_id: int) -> int:
    """Skan worker (sync) üçün: AI essay OCR + compare + xal yeniləmə.

    Celery fork-da qlobal async engine + asyncio.run() loop bağlanması
    «Future attached to a different loop» verir — hər çağırışda ayrıca engine.
    """
    import asyncio

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.config import get_settings

    settings = get_settings()

    async def _run() -> int:
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        Session = async_sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        try:
            async with Session() as db:
                row = await db.get(ScanResult, scan_result_id)
                if row is None:
                    return 0
                n = await grade_paper_result_essays(db, row, exam_id)
                if n > 0:
                    await refresh_scan_score_after_essay_ai(db, row, exam_id)
                await db.commit()
                return n
        finally:
            await engine.dispose()

    try:
        return asyncio.run(_run())
    except Exception as exc:  # noqa: BLE001
        logger.warning("paper essay AI sync failed: %s", exc)
        return 0
