"""BLOK cavab açarı: ixtisas qrupu və altqrup üzrə ayrı siyahı."""

from __future__ import annotations

from typing import Any

# Sabit sıra — UI və Excel eyni kodları istifadə edir.
BLOK_ANSWER_SCOPES: tuple[tuple[str, str], ...] = (
    ("I-RK", "I · RK"),
    ("I-RI", "I · Rİ"),
    ("II", "II"),
    ("III-DT", "III · DT"),
    ("III-TC", "III · TC"),
    ("III-DT+TC", "III · DT+TC"),
    ("IV", "IV"),
)

_SCOPE_IDS = {code for code, _label in BLOK_ANSWER_SCOPES}

_SLUG_TO_SCOPE = {
    "qebul_i": "I-RK",
    "qebul_i_ri": "I-RI",
    "qebul_ii": "II",
    "qebul_iii_dt": "III-DT",
    "qebul_iii_tc": "III-TC",
    "qebul_iii_dt_tc": "III-DT+TC",
    "qebul_iv": "IV",
}


def normalize_block_scope(raw: Any) -> str:
    """Excel və ya UI dəyərini sabit koda çevir. Tanınmasa boş."""
    text = str(raw or "").strip().upper().replace("İ", "I").replace(" ", "")
    text = text.replace("·", "-").replace("_", "-")
    aliases = {
        "I-RK": "I-RK",
        "IRK": "I-RK",
        "1-RK": "I-RK",
        "1RK": "I-RK",
        "RK": "I-RK",
        "I-RI": "I-RI",
        "IRI": "I-RI",
        "1-RI": "I-RI",
        "1RI": "I-RI",
        "RI": "I-RI",
        "II": "II",
        "2": "II",
        "III-DT": "III-DT",
        "IIIDT": "III-DT",
        "3-DT": "III-DT",
        "DT": "III-DT",
        "III-TC": "III-TC",
        "IIITC": "III-TC",
        "3-TC": "III-TC",
        "TC": "III-TC",
        "III-DT+TC": "III-DT+TC",
        "IIIDT+TC": "III-DT+TC",
        "3-DT+TC": "III-DT+TC",
        "DT+TC": "III-DT+TC",
        "IV": "IV",
        "4": "IV",
    }
    return aliases.get(text, "")


def scope_from_pick(group: Any, alt: Any = None) -> str:
    from app.services.scan_scoring import qebul_slug_for_pick

    slug = qebul_slug_for_pick(group, alt)
    return _SLUG_TO_SCOPE.get(slug or "", "")


def exam_uses_blok_scopes(exam: Any) -> bool:
    cat = getattr(exam, "exam_category", None)
    return str(getattr(cat, "value", cat) or "").strip().lower() == "blok"


def key_scope(key: Any) -> str:
    return str(getattr(key, "block_scope", None) or "").strip()


def pick_for_exam(exam: Any, detected: dict[str, Any] | None, blok_pick: dict[str, Any] | None) -> dict[str, Any] | None:
    from app.services.scan_scoring import blok_pick_from_card

    card = blok_pick_from_card(detected)
    if card:
        return card
    if isinstance(blok_pick, dict) and blok_pick.get("group"):
        return blok_pick
    gc = getattr(exam, "grading_config", None)
    if not isinstance(gc, dict):
        return None
    picks = gc.get("qebul_by_grade")
    if not isinstance(picks, dict) or not picks:
        return None
    grade = getattr(exam, "grade_level", None)
    row = picks.get(str(grade)) if grade is not None else None
    if row is None and len(picks) == 1:
        row = next(iter(picks.values()))
    return row if isinstance(row, dict) else None


def filter_keys_for_blok(
    keys: list[Any],
    exam: Any,
    *,
    detected: dict[str, Any] | None = None,
    blok_pick: dict[str, Any] | None = None,
) -> list[Any]:
    """Şagirdin qrupuna uyğun açar. Köhnə tək siyahı (boş scope) ehtiyatdır."""
    if not exam_uses_blok_scopes(exam):
        return keys
    scoped = [k for k in keys if key_scope(k)]
    if not scoped:
        return [k for k in keys if not key_scope(k)] or list(keys)
    pick = pick_for_exam(exam, detected, blok_pick)
    scope = scope_from_pick(pick.get("group"), pick.get("altqrup")) if isinstance(pick, dict) else ""
    if scope:
        matched = [k for k in keys if key_scope(k) == scope]
        if matched:
            return matched
    legacy = [k for k in keys if not key_scope(k)]
    return legacy


def require_scope_for_exam(exam: Any, raw: Any) -> str:
    if not exam_uses_blok_scopes(exam):
        return ""
    scope = normalize_block_scope(raw)
    if scope not in _SCOPE_IDS:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=400,
            detail="BLOK cavabı üçün blok seçin: I-RK, I-RI, II, III-DT, III-TC, III-DT+TC, IV",
        )
    return scope
