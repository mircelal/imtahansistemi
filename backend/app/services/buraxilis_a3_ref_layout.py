"""Buraxılış A3 landşaft CK (VIII–X) — istinad open_blocks + preset konfiqi.

Koordinatlar `docs/reference_ck/ck_p*.png` (100 dpi ≈ 3.94 px/mm) əsasında
təxmini mm; dizaynerdən dəqiqləşdirilə bilər. OMR MCQ zonaları ayrıca şablonla
bağlanır; buradakı məqsəd açıq/esse crop + Sonnet AI boru xəttidir.
"""

from __future__ import annotations

from typing import Any

from app.services.sheet_format_profiles import BURAXILIS_A3_DUPLEX_REF

PROFILE_ID = BURAXILIS_A3_DUPLEX_REF["id"]
PRESET_NAME = "Buraxılış CK — A3 landşaft (VIII–X, açıq+esse)"


def buraxilis_a3_ref_open_blocks() -> list[dict[str, Any]]:
    """Esse / açıq yazı zonaları (mm, səhifə yuxarısından)."""
    return [
        # Üz 1 — 78..81 (sol/orta, riyaziyyat grid-in altında)
        {"kind": "essay", "question_number": 78, "page": 1, "x_mm": 16.0, "y_mm": 98.0, "box_w_mm": 88.0, "box_h_mm": 36.0, "max_lines": 6},
        {"kind": "essay", "question_number": 79, "page": 1, "x_mm": 16.0, "y_mm": 138.0, "box_w_mm": 88.0, "box_h_mm": 48.0, "max_lines": 8},
        {"kind": "essay", "question_number": 80, "page": 1, "x_mm": 16.0, "y_mm": 192.0, "box_w_mm": 88.0, "box_h_mm": 42.0, "max_lines": 7},
        {"kind": "essay", "question_number": 81, "page": 1, "x_mm": 16.0, "y_mm": 238.0, "box_w_mm": 88.0, "box_h_mm": 36.0, "max_lines": 6},
        # Üz 2 — esse 26 (sol), açıq 45–46 / 55–56 (sağ)
        {"kind": "essay", "question_number": 26, "page": 2, "x_mm": 14.0, "y_mm": 26.0, "box_w_mm": 188.0, "box_h_mm": 118.0, "max_lines": 28},
        {"kind": "essay", "question_number": 45, "page": 2, "x_mm": 220.0, "y_mm": 158.0, "box_w_mm": 88.0, "box_h_mm": 48.0, "max_lines": 8},
        {"kind": "essay", "question_number": 46, "page": 2, "x_mm": 316.0, "y_mm": 158.0, "box_w_mm": 88.0, "box_h_mm": 48.0, "max_lines": 8},
        {"kind": "essay", "question_number": 55, "page": 2, "x_mm": 220.0, "y_mm": 220.0, "box_w_mm": 88.0, "box_h_mm": 52.0, "max_lines": 8},
        {"kind": "essay", "question_number": 56, "page": 2, "x_mm": 316.0, "y_mm": 220.0, "box_w_mm": 88.0, "box_h_mm": 52.0, "max_lines": 8},
    ]


def buraxilis_a3_ref_template_config() -> dict[str, Any]:
    """Global preset üçün baza template_config."""
    return {
        "title": "CAVAB KARTI — VIII–IX–X SİNİF BURAXILIŞ",
        "paper_size": "A3L",
        "sheet_format": "a4_duplex",
        "sheet_format_profile": PROFILE_ID,
        "orientation": "landscape",
        "question_count": 81,
        "options_per_question": 5,
        "columns_count": 3,
        "bubble_labels": ["A", "B", "C", "D", "E"],
        "open_blocks": buraxilis_a3_ref_open_blocks(),
        "timing_track": True,
        "layout_notes": BURAXILIS_A3_DUPLEX_REF.get("notes"),
    }


async def ensure_buraxilis_a3_ref_preset(db: Any) -> Any:
    """Ümumi (course_id=None) layout preset — yoxdursa yaradır, varsa open_blocks yeniləyir."""
    from sqlalchemy import select

    from app.models.entities import AnswerSheetLayoutPreset

    cfg = buraxilis_a3_ref_template_config()
    rows = list(
        (
            await db.scalars(
                select(AnswerSheetLayoutPreset).where(
                    AnswerSheetLayoutPreset.course_id.is_(None),
                    AnswerSheetLayoutPreset.is_active.is_(True),
                )
            )
        ).all()
    )
    match = None
    for row in rows:
        tc = row.template_config if isinstance(row.template_config, dict) else {}
        if tc.get("sheet_format_profile") == PROFILE_ID or row.name == PRESET_NAME:
            match = row
            break
    if match is None:
        match = AnswerSheetLayoutPreset(
            course_id=None,
            name=PRESET_NAME,
            description=(
                "İstinad buraxılış CK: A3 landşaft 2 üz, açıq/esse zonaları Sonnet AI ilə yoxlanır. "
                "MCQ OMR zonalarını dizaynerdən tamamlayın və ya skan şablonuna bağlayın."
            ),
            template_config=cfg,
            is_active=True,
        )
        db.add(match)
    else:
        merged = dict(match.template_config or {})
        merged.update(
            {
                "paper_size": cfg["paper_size"],
                "sheet_format": cfg["sheet_format"],
                "sheet_format_profile": PROFILE_ID,
                "open_blocks": cfg["open_blocks"],
                "question_count": merged.get("question_count") or cfg["question_count"],
                "options_per_question": merged.get("options_per_question") or 5,
            }
        )
        match.template_config = merged
        match.name = PRESET_NAME
        match.is_active = True
    await db.flush()
    return match
