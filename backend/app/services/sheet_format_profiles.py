"""Çoxformatlı cavab kartı profilləri — ölçü, OMR zonaları, açıq/essay.

Examine və DİM nümunələri kimi fərqli kağız/layout-lar eyni skan+AI boru xəttindən keçir.
Profil metadata-dır; faktiki pixel layout `template_config` / dim_sheet_layout / open_blocks-dadır.
"""

from __future__ import annotations

from typing import Any


# İstinad: docs/reference_ck (9-cu sinif A3 landşaft CK, 2 üz)
BURAXILIS_A3_DUPLEX_REF = {
    "id": "buraxilis_a3_duplex_viii_x",
    "title": "Buraxılış CK — A3 landşaft (2 üz)",
    "paper": "A3",
    "orientation": "landscape",
    "pages": 2,
    "page_size_mm": [420.0, 297.0],
    "sheet_format": "a4_duplex",  # 2 üz; A3 physical print of landscape faces
    "markers": "corner_fiducials",
    "timing_track": True,
    "identity": [
        "soyad_vertical_az",
        "ad_vertical_az",
        "is_nomresi_digits",
        "bolme",
        "sinif",
        "variant",
        "xarici_dil",
    ],
    "mcq_option_count": 5,
    # Üz 1 (nümunə CK): xarici dil + riyaziyyat MCQ/grid + açıq 78–81
    # Üz 2: esse 26 + tədris dili MCQ + açıq 45–46, 55–56
    "open_essay_questions": [26, 45, 46, 55, 56, 78, 79, 80, 81],
    "grid_in_questions": [12, 25, 72, 73, 74, 75, 76, 77],
    "notes": "Referans PDF: docs/reference_ck/ck_p*.png — fərqli imtahanlarda zonalar dəyişə bilər.",
}

STANDARD_A4 = {
    "id": "standard_a4",
    "title": "Standart A4 MCQ",
    "paper": "A4",
    "orientation": "portrait",
    "pages": 1,
    "page_size_mm": [210.0, 297.0],
    "sheet_format": "standard",
    "markers": "corner_fiducials",
    "timing_track": True,
    "mcq_option_count": 5,
    "open_essay_questions": [],
    "grid_in_questions": [],
}

A4_DUPLEX = {
    "id": "a4_duplex",
    "title": "A4 ikiüzlü",
    "paper": "A4",
    "orientation": "portrait",
    "pages": 2,
    "page_size_mm": [210.0, 297.0],
    "sheet_format": "a4_duplex",
    "markers": "corner_fiducials",
    "timing_track": True,
    "mcq_option_count": 5,
    "open_essay_questions": [],
    "grid_in_questions": [],
}

A3_DUPLEX_FOLD = {
    "id": "a3_duplex_fold",
    "title": "A3 duplex fold (4 panel)",
    "paper": "A3",
    "orientation": "landscape",
    "pages": 2,
    "sheet_format": "a3_duplex_fold",
    "markers": "corner_fiducials",
    "timing_track": True,
    "mcq_option_count": 5,
    "open_essay_questions": [],
    "grid_in_questions": [],
}

SHEET_FORMAT_PROFILES: dict[str, dict[str, Any]] = {
    BURAXILIS_A3_DUPLEX_REF["id"]: BURAXILIS_A3_DUPLEX_REF,
    STANDARD_A4["id"]: STANDARD_A4,
    A4_DUPLEX["id"]: A4_DUPLEX,
    A3_DUPLEX_FOLD["id"]: A3_DUPLEX_FOLD,
}


def list_sheet_format_profiles() -> list[dict[str, Any]]:
    return [dict(p) for p in SHEET_FORMAT_PROFILES.values()]


def get_sheet_format_profile(profile_id: str | None) -> dict[str, Any] | None:
    if not profile_id:
        return None
    return SHEET_FORMAT_PROFILES.get(str(profile_id).strip())


def open_zone_question_numbers(cfg: dict[str, Any] | None) -> set[int]:
    """template_config.open_blocks + profil metadata-dan açıq zona nömrələri (essay+grid_in)."""
    from app.services.open_question_layout import resolve_open_blocks

    out: set[int] = set()
    for b in resolve_open_blocks(cfg):
        if b.get("kind") in ("essay", "grid_in", "choice_group"):
            try:
                out.add(int(b["question_number"]))
            except (KeyError, TypeError, ValueError):
                continue
    pid = None
    if isinstance(cfg, dict):
        pid = cfg.get("sheet_format_profile") or cfg.get("format_profile_id")
    prof = get_sheet_format_profile(str(pid) if pid else None)
    if prof:
        for n in list(prof.get("open_essay_questions") or []) + list(prof.get("grid_in_questions") or []):
            try:
                out.add(int(n))
            except (TypeError, ValueError):
                pass
    return out


def essay_open_question_numbers(cfg: dict[str, Any] | None) -> set[int]:
    """Yalnız yazılı açıq/esse zonaları — Sonnet crop + AI yoxlama üçün."""
    from app.services.open_question_layout import resolve_open_blocks

    out: set[int] = set()
    for b in resolve_open_blocks(cfg):
        if b.get("kind") == "essay":
            try:
                out.add(int(b["question_number"]))
            except (KeyError, TypeError, ValueError):
                continue
    pid = None
    if isinstance(cfg, dict):
        pid = cfg.get("sheet_format_profile") or cfg.get("format_profile_id")
    prof = get_sheet_format_profile(str(pid) if pid else None)
    if prof:
        for n in prof.get("open_essay_questions") or []:
            try:
                out.add(int(n))
            except (TypeError, ValueError):
                pass
    return out


# Examine-üslubu skan review kodları (omr-service / UI)
REVIEW_MARKERS_NOT_FOUND = "markers_not_found"
REVIEW_MULTI_MARKED = "multi_marked"
REVIEW_LOW_CONFIDENCE = "low_confidence"
REVIEW_BLANK_SHEET = "blank_sheet"
REVIEW_ALIGNMENT_FAILED = "alignment_failed"
REVIEW_OPEN_PENDING = "open_answers_pending"
REVIEW_VARIANT_AMBIGUOUS = "variant_ambiguous"

REVIEW_LABEL_AZ: dict[str, str] = {
    REVIEW_MARKERS_NOT_FOUND: "Marker tapılmadı",
    REVIEW_MULTI_MARKED: "Çoxlu işarə",
    REVIEW_LOW_CONFIDENCE: "Aşağı əminlik",
    REVIEW_BLANK_SHEET: "Boş / oxunmayıb",
    REVIEW_ALIGNMENT_FAILED: "Hizalama uğursuz",
    REVIEW_OPEN_PENDING: "Açıq cavab gözləyir",
    REVIEW_VARIANT_AMBIGUOUS: "Variant qeyri-müəyyən",
}
