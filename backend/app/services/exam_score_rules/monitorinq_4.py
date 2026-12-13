"""Kurs / çoxfənnli 3–4 sinif sınağı — 4 fənn × 15 = 60.

Qiymətləndirmə ARTİ monitorinq prinsipi ilə eynidir: hər düzgün 1 bal,
səhv mənfi vermir (maks 60). Fənn adları yaradarkən dəyişilə bilər.
Kart: «Universal · A4 · 60 sual · Monitorinq 3–4 sinif (açıq suallı)».
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule

# Kart nömrələri: qapalı 1–15, 17–29, 31–39, 41–56; esse 16, 30, 40, 57; kod 58–60.
_KIND_RUNS: list[tuple[int, int, str]] = [
    (1, 15, "mcq"),
    (16, 16, "essay"),
    (17, 29, "mcq"),
    (30, 30, "essay"),
    (31, 39, "mcq"),
    (40, 40, "essay"),
    (41, 56, "mcq"),
    (57, 57, "essay"),
    (58, 60, "grid_in"),
]

RULE = ScoreRule(
    slug="monitorinq_4",
    name="3–4-cü sinif (4 fənn)",
    category=ExamCategory.SINIF.value,
    description=(
        "3–4-cü sinif çoxfənnli sınaq, 4 fənn × 15 = 60 tapşırıq. "
        "Qiymətləndirmə: hər düzgün 1 bal, səhv mənfi vermir (maks 60) — "
        "ARTİ monitorinq prinsipi. Fənlər yaradarkən dəyişilə bilər."
    ),
    grades=(3, 4),
    question_count=60,
    options_per_question=5,
    max_total=60.0,
    version=3,
    formula_style="raw_point",
    options_k=5,
    answer_card="Universal · A4 · 60 sual · Monitorinq 3–4 sinif (açıq suallı)",
    subjects=[
        {"code": "az_dil", "title": "Azərbaycan dili", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 15},
        {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 2, "from_q": 16, "to_q": 30},
        {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 3, "from_q": 31, "to_q": 45},
        {"code": "heyat", "title": "Həyat bilgisi", "weight": 1.0, "priority": 4, "from_q": 46, "to_q": 60},
    ],
    kind_runs=_KIND_RUNS,
)
