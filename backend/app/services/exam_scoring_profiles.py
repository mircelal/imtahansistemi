"""DİM / imtahan növü hesablama profilləri — seed data və grading_config tətbiqi."""

from __future__ import annotations

import copy
from typing import Any

from app.models.entities import ExamCategory

# Qəbul II mərhələ: hər fənn 22 qapalı + 5 kod + 3 yazılı → NB=NBq+NBa, maks 100
_QEBUL_SUBJECT_FORMULA: dict[str, Any] = {
    "formula": "weighted_linear",
    "formula_params": {
        "closed_coeff": round(100.0 / 33.0, 8),
        "open_coded_coeff": round(100.0 / 33.0, 8),
        "open_written_coeff": round(200.0 / 33.0, 8),
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": True,
        "options_k": 4,
    },
}

_BURAX_XARICI: dict[str, Any] = {
    "formula": "weighted_linear",
    "formula_params": {
        "closed_coeff": round(100.0 / 37.0, 8),
        "open_coded_coeff": 0.0,
        "open_written_coeff": round(200.0 / 37.0, 8),
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": False,
        "options_k": 4,
    },
}

_BURAX_AZ: dict[str, Any] = {
    "formula": "weighted_linear",
    "formula_params": {
        "closed_coeff": 2.5,  # (5/2) * 1
        "open_coded_coeff": 0.0,
        "open_written_coeff": 5.0,  # (5/2) * 2
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": False,
        "options_k": 4,
    },
}

_BURAX_RIYAZ: dict[str, Any] = {
    "formula": "weighted_linear",
    "formula_params": {
        "closed_coeff": round(25.0 / 8.0, 8),
        "open_coded_coeff": round(25.0 / 8.0, 8),
        "open_written_coeff": round(50.0 / 8.0, 8),
        "relative_max": 100.0,
        "round_step": 0.1,
        "guess_correction": False,
        "options_k": 4,
    },
}


def _subj(
    code: str,
    title: str,
    *,
    weight: float,
    priority: int,
    formula: str = "raw_sum",
    formula_params: dict[str, Any] | None = None,
    from_q: int | None = None,
    to_q: int | None = None,
    is_extra: bool = False,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "code": code,
        "title": title,
        "weight": float(weight),
        "priority": int(priority),
        "formula": formula,
    }
    if formula_params is not None:
        out["formula_params"] = dict(formula_params)
    if from_q is not None and to_q is not None:
        out["from_q"] = int(from_q)
        out["to_q"] = int(to_q)
    if is_extra:
        out["is_extra"] = True
    return out


def _qebul_subj(
    code: str,
    title: str,
    *,
    weight: float,
    priority: int,
    from_q: int,
    to_q: int,
    is_extra: bool = False,
) -> dict[str, Any]:
    return _subj(
        code,
        title,
        weight=weight,
        priority=priority,
        formula=_QEBUL_SUBJECT_FORMULA["formula"],
        formula_params=_QEBUL_SUBJECT_FORMULA["formula_params"],
        from_q=from_q,
        to_q=to_q,
        is_extra=is_extra,
    )


# 9-cu sinif cədvəli exam_score_rules.dim_buraxilis_9-dadır (kart quruluşu).
# Seed: (slug_key, name, category, description, formula_config)
BUILTIN_SCORING_PROFILES: list[dict[str, Any]] = [
    {
        "slug": "buraxilis_11",
        "name": "Buraxılış imtahanı (11-illik / qəbul I mərhələ)",
        "category": ExamCategory.BURAXILIS.value,
        "description": (
            "DİM buraxılış / qəbul I mərhələ: Xarici dil, Azərbaycan (rus) dili, Riyaziyyat. "
            "Hər fənn nisbi balı 100-ə normallaşdırılır; ümumi maks 300."
        ),
        "formula_config": {
            "version": 1,
            "slug": "buraxilis_11",
            "question_count": 85,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 300.0,
            "subjects": [
                _subj(
                    "xarici",
                    "Xarici dil",
                    weight=1.0,
                    priority=1,
                    formula=_BURAX_XARICI["formula"],
                    formula_params=_BURAX_XARICI["formula_params"],
                    from_q=1,
                    to_q=30,
                ),
                _subj(
                    "az_dil",
                    "Azərbaycan (rus) dili",
                    weight=1.0,
                    priority=2,
                    formula=_BURAX_AZ["formula"],
                    formula_params=_BURAX_AZ["formula_params"],
                    from_q=31,
                    to_q=60,
                ),
                _subj(
                    "riyaz",
                    "Riyaziyyat",
                    weight=1.0,
                    priority=3,
                    formula=_BURAX_RIYAZ["formula"],
                    formula_params=_BURAX_RIYAZ["formula_params"],
                    from_q=61,
                    to_q=85,
                ),
            ],
        },
    },
    {
        "slug": "qebul_i",
        "name": "Qəbul imtahanı — I qrup (RK altqrupu)",
        "category": ExamCategory.QEBUL.value,
        "description": (
            "DİM I ixtisas qrupu RK: Riyaziyyat (1.5), Fizika (1.5), Kimya (1). "
            "Qeydiyyatda RK və Rİ-dən yalnız biri seçilir. Maks 400."
        ),
        "formula_config": {
            "version": 2,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "I",
            "altqrup": "RK",
            "subjects": [
                _qebul_subj("riyaz", "Riyaziyyat", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("fizika", "Fizika", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("kimya", "Kimya", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
    {
        "slug": "qebul_i_ri",
        "name": "Qəbul imtahanı — I qrup (Rİ altqrupu)",
        "category": ExamCategory.QEBUL.value,
        "description": (
            "DİM I ixtisas qrupu Rİ: Riyaziyyat (1.5), Fizika (1.5), İnformatika (1). "
            "Qeydiyyatda RK və Rİ-dən yalnız biri seçilir. Maks 400."
        ),
        "formula_config": {
            "version": 1,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "I",
            "altqrup": "RI",
            "subjects": [
                _qebul_subj("riyaz", "Riyaziyyat", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("fizika", "Fizika", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("informatika", "İnformatika", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
    {
        "slug": "qebul_ii",
        "name": "Qəbul imtahanı — II ixtisas qrupu",
        "category": ExamCategory.QEBUL.value,
        "description": "Riyaziyyat (1.5), Coğrafiya (1.5), Tarix (1). Altqrup yoxdur. Maks 400.",
        "formula_config": {
            "version": 2,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "II",
            "altqrup": None,
            "subjects": [
                _qebul_subj("riyaz", "Riyaziyyat", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("cografiya", "Coğrafiya", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("tarix", "Tarix", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
    {
        "slug": "qebul_iii_dt",
        "name": "Qəbul imtahanı — III qrup (DT altqrupu)",
        "category": ExamCategory.QEBUL.value,
        "description": "Azərbaycan (rus) dili (1.5), Tarix (1.5), Ədəbiyyat (1). Maks 400.",
        "formula_config": {
            "version": 2,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "III",
            "altqrup": "DT",
            "subjects": [
                _qebul_subj("az_dil", "Azərbaycan (rus) dili", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("tarix", "Tarix", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("edebiyyat", "Ədəbiyyat", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
    {
        "slug": "qebul_iii_tc",
        "name": "Qəbul imtahanı — III qrup (TC altqrupu)",
        "category": ExamCategory.QEBUL.value,
        "description": "Azərbaycan (rus) dili (1.5), Tarix (1.5), Coğrafiya (1). Maks 400.",
        "formula_config": {
            "version": 2,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "III",
            "altqrup": "TC",
            "subjects": [
                _qebul_subj("az_dil", "Azərbaycan (rus) dili", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("tarix", "Tarix", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("cografiya", "Coğrafiya", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
    {
        "slug": "qebul_iii_dt_tc",
        "name": "Qəbul imtahanı — III qrup (DT+TC, əlavə Coğrafiya)",
        "category": ExamCategory.QEBUL.value,
        "description": (
            "DİM: III qrupda DT və TC birlikdə seçiləndə əlavə Coğrafiya imtahanı verilir. "
            "Kurs sınağı üçün 4 fənn × 30 (120). Əsas: Dil, Tarix, Ədəbiyyat; əlavə: Coğrafiya."
        ),
        "formula_config": {
            "version": 1,
            "question_count": 120,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 500.0,
            "ixtisas_qrup": "III",
            "altqrup": "DT+TC",
            "extra_subject_codes": ["cografiya"],
            "subjects": [
                _qebul_subj("az_dil", "Azərbaycan (rus) dili", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("tarix", "Tarix", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("edebiyyat", "Ədəbiyyat", weight=1.0, priority=3, from_q=61, to_q=90),
                _qebul_subj(
                    "cografiya",
                    "Coğrafiya",
                    weight=1.0,
                    priority=4,
                    from_q=91,
                    to_q=120,
                    is_extra=True,
                ),
            ],
        },
    },
    {
        "slug": "qebul_iv",
        "name": "Qəbul imtahanı — IV ixtisas qrupu",
        "category": ExamCategory.QEBUL.value,
        "description": "Biologiya (1.5), Kimya (1.5), Fizika (1). Altqrup yoxdur. Maks 400.",
        "formula_config": {
            "version": 2,
            "question_count": 90,
            "options_per_question": 4,
            "negative_marking": False,
            "max_total": 400.0,
            "ixtisas_qrup": "IV",
            "altqrup": None,
            "subjects": [
                _qebul_subj("biologiya", "Biologiya", weight=1.5, priority=1, from_q=1, to_q=30),
                _qebul_subj("kimya", "Kimya", weight=1.5, priority=2, from_q=31, to_q=60),
                _qebul_subj("fizika", "Fizika", weight=1.0, priority=3, from_q=61, to_q=90),
            ],
        },
    },
]


def iter_builtin_scoring_specs() -> list[dict[str, Any]]:
    """Kod qaydaları (kart cədvəlləri) + qəbul/85 buraxılış seed-i. Eyni slug təkrarlanmır."""
    from app.services.exam_score_rules import builtin_specs_from_rules

    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for spec in list(builtin_specs_from_rules()) + list(BUILTIN_SCORING_PROFILES):
        slug = str(spec["slug"])
        if slug in seen:
            continue
        seen.add(slug)
        out.append(spec)
    return out


def builtin_profile_by_slug(slug: str) -> dict[str, Any] | None:
    for p in iter_builtin_scoring_specs():
        if p["slug"] == slug:
            return copy.deepcopy(p)
    return None


def canonical_formula_config(formula_config: dict[str, Any] | None) -> dict[str, Any]:
    """Builtin slug kodda qaydası varsa, DB-dəki köhnə əmsalın əvəzinə onu qaytar."""
    fc = dict(formula_config or {})
    from app.services.exam_score_rules import get_rule

    rule = get_rule(str(fc.get("slug") or ""))
    if rule is None:
        return fc
    return rule.formula_config()


async def scoring_profile_id_by_slug(db: Any, slug: str) -> int | None:
    from sqlalchemy import select

    from app.models.entities import ExamScoringProfile

    await ensure_builtin_scoring_profiles(db)
    rows = list((await db.scalars(select(ExamScoringProfile).where(ExamScoringProfile.is_builtin.is_(True)))).all())
    for row in rows:
        fc = row.formula_config if isinstance(row.formula_config, dict) else {}
        if str(fc.get("slug") or "").strip() == slug:
            return int(row.id)
    return None


def exam_updates_from_rule(
    rule: Any,
    *,
    grading_policy: dict[str, Any] | None = None,
    grading_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Qaydanı imtahan sütunlarına və grading_config-ə yazılacaq sahələrə çevir."""
    fc = rule.formula_config()
    gc = apply_scoring_profile_to_grading_config(fc, grading_config, replace_blocks=True)
    gp = merge_profile_into_grading_policy(grading_policy, fc, gc)
    if rule.scoring_locked:
        # Qayda öz əmsalını işlədir; köhnə 1–20/21–30 xal cədvəli ilə qarışmasın.
        for key in ("dim_preset", "dim_mcq_point_ranges", "dim_essay_point_ranges"):
            gp.pop(key, None)
    fields = exam_fields_from_formula_config(fc)
    fields["grading_config"] = gc
    fields["grading_policy"] = gp
    fields["exam_category"] = rule.category
    return fields


async def ensure_builtin_scoring_profiles(db: Any) -> int:
    """Əskik builtin profilləri DB-yə yaz; versiyası köhnə olanı kod qaydası ilə yenilə."""
    from sqlalchemy import select

    from app.models.entities import ExamScoringProfile

    changed = 0
    existing = list((await db.scalars(select(ExamScoringProfile))).all())
    by_slug: dict[str, ExamScoringProfile] = {}
    for row in existing:
        fc = row.formula_config if isinstance(row.formula_config, dict) else {}
        slug = str(fc.get("slug") or "").strip()
        if slug:
            by_slug[slug] = row
        # Köhnə seed: buraxilis_11 id=1 kimi slug olmadan
        if not slug and row.is_builtin and "11" in (row.name or ""):
            by_slug.setdefault("buraxilis_11", row)

    for spec in iter_builtin_scoring_specs():
        slug = str(spec["slug"])
        fc = copy.deepcopy(spec["formula_config"])
        fc["slug"] = slug
        row = by_slug.get(slug)
        if row is None:
            db.add(
                ExamScoringProfile(
                    name=str(spec["name"]),
                    category=str(spec["category"]),
                    description=str(spec.get("description") or "") or None,
                    formula_config=fc,
                    is_builtin=True,
                    is_active=True,
                )
            )
            changed += 1
            continue
        if not row.is_builtin:
            continue
        prev = row.formula_config if isinstance(row.formula_config, dict) else {}
        try:
            prev_version = int(prev.get("version") or 1)
        except (TypeError, ValueError):
            prev_version = 1
        try:
            next_version = int(fc.get("version") or 1)
        except (TypeError, ValueError):
            next_version = 1
        # Yeni qayda (bölmələr) və ya versiya artımı — köhnə seed sətirini kodla eyniləşdir.
        needs_sections = bool(fc.get("booklet_sections")) and not prev.get("booklet_sections")
        if next_version > prev_version or needs_sections:
            row.name = str(spec["name"])
            row.category = str(spec["category"])
            row.description = str(spec.get("description") or "") or None
            row.formula_config = fc
            row.is_active = True
            changed += 1
    if changed:
        await db.flush()
    return changed


def apply_scoring_profile_to_grading_config(
    formula_config: dict[str, Any],
    existing_grading_config: dict[str, Any] | None = None,
    *,
    replace_blocks: bool = True,
) -> dict[str, Any]:
    """
    Profilin fənn/çəki/üstünlük/formula məlumatını grading_config-ə yazır.

    replace_blocks=True — question_blocks profilin from_q/to_q-sindən yenilənir.
    replace_blocks=False — mövcud bloklar saxlanır; yalnız subjects metadata yenilənir (kod uyğunluğu ilə).
    """
    out = copy.deepcopy(existing_grading_config) if isinstance(existing_grading_config, dict) else {}
    profile_subjects = formula_config.get("subjects") or []
    if not isinstance(profile_subjects, list):
        return out

    new_subjects: list[dict[str, Any]] = []
    new_blocks: list[dict[str, Any]] = []
    existing_subjects = out.get("subjects") if isinstance(out.get("subjects"), list) else []
    existing_by_code = {
        str(s.get("code", "")).strip(): s
        for s in existing_subjects
        if isinstance(s, dict) and str(s.get("code", "")).strip()
    }

    for ps in profile_subjects:
        if not isinstance(ps, dict):
            continue
        code = str(ps.get("code", "")).strip()
        if not code:
            continue
        prev = existing_by_code.get(code) or {}
        row = {
            "code": code,
            "title": str(ps.get("title") or prev.get("title") or code),
            "weight": float(ps.get("weight", 1.0) or 1.0),
            "priority": int(ps.get("priority", 0) or 0),
            "formula": str(ps.get("formula") or "raw_sum"),
        }
        fp = ps.get("formula_params")
        if isinstance(fp, dict):
            row["formula_params"] = dict(fp)
        if ps.get("is_extra") or prev.get("is_extra"):
            row["is_extra"] = True
        new_subjects.append(row)
        fq = ps.get("from_q")
        tq = ps.get("to_q")
        if fq is not None and tq is not None:
            new_blocks.append(
                {
                    "subject_code": code,
                    "from_q": int(fq),
                    "to_q": int(tq),
                }
            )

    out["subjects"] = new_subjects
    if replace_blocks and new_blocks:
        out["question_blocks"] = new_blocks
        out.pop("subject_order_custom", None)
        out.pop("subject_order_origin_blocks", None)
        out.pop("kind_runs", None)
        out.pop("question_kinds_custom", None)
    elif not out.get("question_blocks") and new_blocks:
        out["question_blocks"] = new_blocks
    sections = formula_config.get("booklet_sections")
    if isinstance(sections, list) and sections and (replace_blocks or not out.get("booklet_sections")):
        out["booklet_sections"] = copy.deepcopy(sections)
    runs = formula_config.get("kind_runs")
    if isinstance(runs, list) and runs and (replace_blocks or not out.get("kind_runs")):
        out["kind_runs"] = copy.deepcopy(runs)
    slug = str(formula_config.get("slug") or "").strip()
    if slug:
        out["score_rule"] = slug
    if formula_config.get("answer_card"):
        out["answer_card"] = str(formula_config["answer_card"])
    if "scoring_locked" in formula_config:
        out["scoring_locked"] = bool(formula_config["scoring_locked"])
    ixtisas = formula_config.get("ixtisas_qrup")
    if ixtisas is not None and str(ixtisas).strip():
        out["ixtisas_qrup"] = str(ixtisas).strip()
    altqrup = formula_config.get("altqrup")
    if altqrup is None:
        out.pop("altqrup", None)
    elif str(altqrup).strip():
        out["altqrup"] = str(altqrup).strip()
    extras = formula_config.get("extra_subject_codes")
    if isinstance(extras, list):
        out["extra_subject_codes"] = [str(x).strip() for x in extras if str(x).strip()]
    return out


def subject_weights_from_grading_config(grading_config: dict[str, Any] | None) -> dict[str, float]:
    weights: dict[str, float] = {}
    if not isinstance(grading_config, dict):
        return weights
    for s in grading_config.get("subjects") or []:
        if not isinstance(s, dict):
            continue
        code = str(s.get("code", "")).strip()
        if not code:
            continue
        try:
            weights[code] = float(s.get("weight", 1.0) or 1.0)
        except (TypeError, ValueError):
            weights[code] = 1.0
    return weights


def merge_profile_into_grading_policy(
    grading_policy: dict[str, Any] | None,
    formula_config: dict[str, Any],
    grading_config: dict[str, Any],
) -> dict[str, Any]:
    out = dict(grading_policy or {})
    locked = bool(formula_config.get("scoring_locked", True))
    out["scoring_profile"] = {
        "version": formula_config.get("version", 1),
        "max_total": formula_config.get("max_total"),
        "slug": formula_config.get("slug"),
    }
    out["scoring_mode"] = "rule" if locked else "manual"
    out["scoring_locked"] = locked
    if formula_config.get("slug"):
        out["score_rule"] = str(formula_config["slug"])
    weights = subject_weights_from_grading_config(grading_config)
    if weights:
        out["subject_weights"] = weights
    return out


def exam_fields_from_formula_config(formula_config: dict[str, Any]) -> dict[str, Any]:
    """İmtahan yaradılarkən/profil tətbiqində Exam sütunlarına yazılacaq sahələr."""
    out: dict[str, Any] = {}
    if formula_config.get("question_count") is not None:
        out["question_count"] = int(formula_config["question_count"])
    if formula_config.get("options_per_question") is not None:
        out["options_per_question"] = int(formula_config["options_per_question"])
    if "negative_marking" in formula_config:
        out["negative_marking"] = bool(formula_config["negative_marking"])
        if not out["negative_marking"]:
            out["negative_ratio"] = 0.0
    return out
