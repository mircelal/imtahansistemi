"""ARTİ / ETN — IV sinif mərkəzləşdirilmiş monitorinq.

Mənbə (2025–2026):
- edu.gov.az / arti.edu.az FAQ: hər düzgün cavab 1 bal; səhv mənfi vermir; maks 60.
- 2026 Bakı Təhsil İdarəsi: tədris dili 28 qapalı + 2 yazılı;
  riyaziyyat 25 qapalı + 3 kod + 2 yazılı.
"""

from __future__ import annotations

from app.models.entities import ExamCategory
from app.services.exam_score_rules.common import ScoreRule

# ARTİ 2026: tədris dili yazılı — 0 və ya 1; riyaziyyat həlli — 0 və ya 1 (əsas şkala); qapalı 4 və ya 5 variant.
# Nömrələmə nümunə karta görədir (4 MON.pdf): yazılı 16, 30, 40, 57; kod 58–60.
_KIND_RUNS: list = [
    (1, 15, "mcq"),
    {"from_q": 16, "to_q": 16, "qtype": "essay", "scale": 1},
    (17, 29, "mcq"),
    {"from_q": 30, "to_q": 30, "qtype": "essay", "scale": 1},
    (31, 39, "mcq"),
    {"from_q": 40, "to_q": 40, "qtype": "essay", "scale": 1},
    (41, 56, "mcq"),
    {"from_q": 57, "to_q": 57, "qtype": "essay", "scale": 1},
    (58, 60, "grid_in"),
]

RULE = ScoreRule(
    slug="monitorinq_iv",
    name="IV sinif monitorinq (ARTİ)",
    category=ExamCategory.SINIF.value,
    description=(
        "ARTİ/ETN IV sinif monitorinqi: tədris dili + riyaziyyat, 60 tapşırıq. "
        "Hər düzgün cavab 1 bal, səhv mənfi vermir (maks 60). "
        "Mənbə: arti.edu.az / edu.gov.az monitorinq FAQ."
    ),
    grades=(4,),
    question_count=60,
    options_per_question=5,
    max_total=60.0,
    version=1,
    formula_style="raw_point",
    options_k=5,
    answer_card="Universal · A4 · 60 sual · III–IV sinif monitorinq (ARTİ)",
    subjects=[
        {
            "code": "tedris_dili",
            "title": "Tədris dili",
            "weight": 1.0,
            "priority": 1,
            "from_q": 1,
            "to_q": 30,
        },
        {
            "code": "riyaz",
            "title": "Riyaziyyat",
            "weight": 1.0,
            "priority": 2,
            "from_q": 31,
            "to_q": 60,
        },
    ],
    kind_runs=_KIND_RUNS,
)
