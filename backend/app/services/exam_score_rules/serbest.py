"""Sərbəst-1…4 — 100 qapalı sual, 1–8 sinif CK tipli universal kart.

Hər düzgün cavab 1 bal, səhv mənfi vermir. Qayda kilidli deyil: müəllim fənnləri və balı özü dəyişə bilər.
"""

from __future__ import annotations

from app.models.entities import ExamCategory
from app.services.exam_score_rules.common import ScoreRule


def _rule(n: int) -> ScoreRule:
    return ScoreRule(
        slug=f"serbest_{n}",
        name=f"Sərbəst {n}",
        category=ExamCategory.SINIF.value,
        description="Sərbəst imtahan: 100 qapalı sual (A–E), hər düzgün cavab 1 bal, səhv mənfi vermir.",
        grades=tuple(range(1, 12)),
        question_count=100,
        options_per_question=5,
        max_total=100.0,
        version=1,
        formula_style="raw_point",
        options_k=5,
        answer_card="Universal · 100 sual · A4",
        scoring_locked=False,
        subjects=[{"code": "umumi", "title": "Ümumi", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 100}],
        kind_runs=[(1, 100, "mcq")],
    )


RULES: tuple[ScoreRule, ...] = tuple(_rule(n) for n in range(1, 5))
