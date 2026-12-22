"""İmtahan növü və sinifə görə bal qaydasını seçir.

Aşağı siniflər (1–8) və sərbəst/sinif imtahanı qayda slug-u olmadan
avtomatik cədvəl almır — müəllim parametrləri əl ilə saxlayır.
"""

from __future__ import annotations

from app.services.exam_score_rules.blok import RULE as BLOK
from app.services.exam_score_rules.common import ScoreRule
from app.services.exam_score_rules.dim_buraxilis_9 import RULE as BURAXILIS_9
from app.services.exam_score_rules.dim_buraxilis_10_11 import RULE_GRADE_10, RULE_GRADE_11
from app.services.exam_score_rules.monitorinq_4 import RULE as MONITORINQ_4
from app.services.exam_score_rules.monitorinq_6 import RULE as MONITORINQ_6
from app.services.exam_score_rules.monitorinq_iv import RULE as MONITORINQ_IV
from app.services.exam_score_rules.monitorinq_vi import RULE as MONITORINQ_VI
from app.services.exam_score_rules.serbest import RULES as SERBEST

_RULES: tuple[ScoreRule, ...] = (
    BURAXILIS_9,
    RULE_GRADE_10,
    RULE_GRADE_11,
    MONITORINQ_IV,
    MONITORINQ_VI,
    MONITORINQ_4,
    MONITORINQ_6,
    BLOK,
    *SERBEST,
)

_BY_SLUG: dict[str, ScoreRule] = {r.slug: r for r in _RULES}

_BURAXILIS_BY_GRADE: dict[int, ScoreRule] = {
    9: BURAXILIS_9,
    10: RULE_GRADE_10,
    11: RULE_GRADE_11,
}

MANUAL_SCORING_MODES = frozenset({"manual", ""})
SESSION_SCORING_MODES = frozenset(
    {"manual", "buraxilis", "monitorinq_iv", "monitorinq_vi", "monitorinq_4", "monitorinq_6"}
)


def all_rules() -> list[ScoreRule]:
    return list(_RULES)


def get_rule(slug: str | None) -> ScoreRule | None:
    key = str(slug or "").strip()
    if not key:
        return None
    return _BY_SLUG.get(key)


def builtin_specs_from_rules() -> list[dict]:
    return [r.as_builtin_spec() for r in _RULES]


def is_lower_grade(grade_level: int | None) -> bool:
    """1–8: avtomatik DİM/monitorinq cədvəli məcburi deyil."""
    if grade_level is None:
        return False
    try:
        g = int(grade_level)
    except (TypeError, ValueError):
        return False
    return 1 <= g <= 8


def resolve_score_rule(
    *,
    score_rule_slug: str | None = None,
    exam_category: str | None = None,
    grade_level: int | None = None,
    scoring_mode: str | None = None,
) -> ScoreRule | None:
    """Slug üstündür. Yoxdursa növ + sinif (və ya sessiya rejimi) qaydanı seçir.

    ``scoring_mode=manual`` və ya boş: yalnız buraxılış/blok kateqoriyası
    açıq-aşkar seçilibsə və sinif 9–11-dirsə (blokda sinif şərt deyil) tətbiq olunur.
    1–8 heç vaxt bu yolla kilidlənmir.
    """
    explicit = get_rule(score_rule_slug)
    if score_rule_slug and str(score_rule_slug).strip():
        return explicit

    mode = str(scoring_mode or "manual").strip().lower()
    if mode == "buraxilis":
        if is_lower_grade(grade_level):
            return None
        try:
            return _BURAXILIS_BY_GRADE.get(int(grade_level)) if grade_level is not None else None
        except (TypeError, ValueError):
            return None
    if mode in ("monitorinq_iv", "monitorinq_vi", "monitorinq_4", "monitorinq_6"):
        return get_rule(mode)

    if is_lower_grade(grade_level):
        return None

    cat = str(exam_category or "").strip().lower()
    if cat == "buraxilis" and grade_level is not None:
        try:
            return _BURAXILIS_BY_GRADE.get(int(grade_level))
        except (TypeError, ValueError):
            return None
    if cat == "blok":
        return BLOK
    return None


def manual_grading_policy(existing: dict | None = None, *, session_scoring_mode: str | None = None) -> dict:
    """Aşağı sinif / sərbəst: cədvəl kilidi yoxdur, müəllim özü yazır."""
    out = dict(existing or {})
    out["scoring_mode"] = "manual"
    out["scoring_locked"] = False
    out.pop("score_rule", None)
    if session_scoring_mode:
        out["session_scoring_mode"] = session_scoring_mode
    return out
