"""Kod qaydası (score_rule) dəyişəndə köhnə imtahanlar özü yenilənir.

Qaydanın sahib olduğu sahələr (fənn aralıqları, kitabça bölmələri, sual növləri)
koddakından fərqlidirsə imtahana yenidən yazılır və nəticələr yenidən hesablanır.
Müəllim fənn sırasını və ya sual növlərini əl ilə dəyişibsə imtahana toxunulmur.
Kilidsiz qaydalar (sərbəst) sinxronlaşdırılmır — struktur müəllimindir.
Sual növlərinin nömrələri dəyişirsə açarı, çap kartı və ya skanı olan imtahan köhnə düzülüşdə qalır.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AnswerKey, AnswerSheetTemplate, Exam, ScanSession
from app.services.exam_score_rules import get_rule
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.subject_order import same_kind_layout

logger = logging.getLogger(__name__)

RULE_OWNED_KEYS = ("subjects", "question_blocks", "booklet_sections", "kind_runs")
_LOCK_KEY = 0x45584D53  # "EXMS"


def refreshed_grading_config(exam: Exam) -> dict[str, Any] | None:
    """Yeni grading_config qaytarır; dəyişiklik lazım deyilsə və ya toxunmaq olmazsa None."""
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else None
    if not gc or gc.get("subject_order_custom"):
        return None
    rule = get_rule(gc.get("score_rule"))
    if rule is None or not rule.scoring_locked or int(exam.question_count or 0) != rule.question_count:
        return None
    fresh = exam_updates_from_rule(rule, grading_policy=dict(exam.grading_policy or {}), grading_config=gc)[
        "grading_config"
    ]
    if gc.get("question_kinds_custom"):
        # Köhnə forma yazanda bal işarələri itib «custom» qoyulmuş ola bilər — tiplər eynidirsə yenilə.
        if not same_kind_layout(gc.get("kind_runs"), fresh.get("kind_runs")):
            return None
        fresh.pop("question_kinds_custom", None)
    titles = {str(s.get("code")): s.get("title") for s in gc.get("subjects") or [] if isinstance(s, dict)}
    for s in fresh.get("subjects") or []:
        if titles.get(str(s.get("code"))):
            s["title"] = titles[str(s["code"])]
    if all(gc.get(k) == fresh.get(k) for k in RULE_OWNED_KEYS):
        return None
    return fresh


def refreshed_options(exam: Exam) -> int | None:
    """Qayda daha çox variant (məs. A–E) tələb edirsə yeni say; kart onsuz da A–E-dir, azaldılmır."""
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    rule = get_rule(gc.get("score_rule"))
    if rule is None or int(exam.question_count or 0) != rule.question_count:
        return None
    want = int(rule.options_per_question or 0)
    return want if want > int(exam.options_per_question or 0) else None


async def _kinds_locked(db: AsyncSession, exam: Exam, fresh: dict[str, Any]) -> bool:
    """Sual nömrələri dəyişirsə açarı, çap kartı və ya skanı olan imtahan köhnə düzülüşdə qalır."""
    gc = exam.grading_config if isinstance(exam.grading_config, dict) else {}
    if same_kind_layout(gc.get("kind_runs"), fresh.get("kind_runs")):
        return False
    for model in (AnswerKey, AnswerSheetTemplate, ScanSession):
        if await db.scalar(select(model.id).where(model.exam_id == exam.id).limit(1)) is not None:
            return True
    return False


async def sync_exams_to_rules(db: AsyncSession) -> list[int]:
    from app.services.essay_grading import rescore_exam_all

    changed: list[int] = []
    for exam in (await db.scalars(select(Exam).where(Exam.grading_config.is_not(None)))).all():
        opts = refreshed_options(exam)
        if opts is not None:
            exam.options_per_question = opts
        fresh = refreshed_grading_config(exam)
        if fresh is not None and await _kinds_locked(db, exam, fresh):
            fresh = None
        if fresh is None:
            if opts is not None:
                changed.append(int(exam.id))
            continue
        exam.grading_config = fresh
        await db.flush()
        await rescore_exam_all(db, exam)
        changed.append(int(exam.id))
    return changed


async def run_startup_sync() -> None:
    """Bir neçə API prosesi eyni anda başlasa da sinxronlaşdırmanı yalnız biri edir."""
    from app.database import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as db:
            if db.bind.dialect.name != "postgresql":
                return
            got = await db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
            if not got:
                return
            ids = await sync_exams_to_rules(db)
            await db.commit()
            if ids:
                logger.info("score_rule sync: %d imtahan yeniləndi: %s", len(ids), ids)
    except Exception:  # noqa: BLE001
        logger.exception("score_rule sync alınmadı")
