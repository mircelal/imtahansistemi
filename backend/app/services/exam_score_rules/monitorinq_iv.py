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
_KIND_RUNS: list = [
    (1, 28, "mcq"),
    {"from_q": 29, "to_q": 30, "qtype": "essay", "scale": 1},
    (31, 55, "mcq"),
    (56, 58, "grid_in"),
    {"from_q": 59, "to_q": 60, "qtype": "essay", "scale": 1},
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
    answer_card="Universal · A4 · 60 sual · Monitorinq 3–4 sinif (açıq suallı)",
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
