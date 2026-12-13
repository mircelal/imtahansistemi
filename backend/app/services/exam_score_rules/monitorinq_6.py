"""Kurs / çoxfənnli 5–8 sinif sınağı — 6 fənn × 10 = 60.

Qiymətləndirmə ARTİ monitorinq prinsipi ilə eynidir: hər düzgün 1 bal,
səhv mənfi vermir (maks 60). Sual növləri 60-suallıq kartla eynidir;
yalnız fənn sərhədləri 10-dur.
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule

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
    slug="monitorinq_6",
    name="5–8-ci sinif (6 fənn)",
    category=ExamCategory.SINIF.value,
    description=(
        "5–8-ci sinif çoxfənnli sınaq, 6 fənn × 10 = 60 tapşırıq. "
        "Qiymətləndirmə: hər düzgün 1 bal, səhv mənfi vermir (maks 60) — "
        "ARTİ monitorinq prinsipi. Fənlər yaradarkən dəyişilə bilər."
    ),
    grades=(5, 6, 7, 8),
    question_count=60,
    options_per_question=5,
    max_total=60.0,
    version=3,
    formula_style="raw_point",
    options_k=5,
    answer_card="Universal · A4 · 60 sual · Monitorinq 3–4 sinif (açıq suallı)",
    subjects=[
        {"code": "az_dil", "title": "Azərbaycan dili", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 10},
        {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 2, "from_q": 11, "to_q": 20},
        {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 3, "from_q": 21, "to_q": 30},
        {"code": "tarix", "title": "Tarix", "weight": 1.0, "priority": 4, "from_q": 31, "to_q": 40},
        {"code": "cografiya", "title": "Coğrafiya", "weight": 1.0, "priority": 5, "from_q": 41, "to_q": 50},
        {"code": "tebiet", "title": "Təbiət", "weight": 1.0, "priority": 6, "from_q": 51, "to_q": 60},
    ],
    kind_runs=_KIND_RUNS,
)
