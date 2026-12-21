"""ARTİ / ETN — VI sinif mərkəzləşdirilmiş monitorinq.

Mənbə (2025–2026):
- arti.edu.az FAQ: hər düzgün 1 bal; səhv mənfi vermir; maks 75.
- 2026 Bakı Təhsil İdarəsi: tədris dili 23 qapalı + 2 yazılı;
  təbiət 25 qapalı; riyaziyyat 20 qapalı + 3 kod + 2 yazılı.
"""

from __future__ import annotations

from app.models.entities import ExamCategory
from app.services.exam_score_rules.common import ScoreRule

# ARTİ 2026: tədris dili yazılı — 0 və ya 1; riyaziyyat həlli — 0 və ya 1 (əsas şkala); qapalı 4 və ya 5 variant;
# təbiətdə bir neçə düzgün fikir seçilən tapşırıq — hamısı tam seçiləndə 1, əks halda 0.
# Nömrələmə nümunə karta görədir (6 MON.pdf): yazılı 13, 25, 60, 72; kod 73–75.
_KIND_RUNS: list = [
    (1, 12, "mcq"),
    {"from_q": 13, "to_q": 13, "qtype": "essay", "scale": 1},
    (14, 24, "mcq"),
    {"from_q": 25, "to_q": 25, "qtype": "essay", "scale": 1},
    {"from_q": 26, "to_q": 50, "qtype": "mcq", "multi": True},
    (51, 59, "mcq"),
    {"from_q": 60, "to_q": 60, "qtype": "essay", "scale": 1},
    (61, 71, "mcq"),
    {"from_q": 72, "to_q": 72, "qtype": "essay", "scale": 1},
    (73, 75, "grid_in"),
]

RULE = ScoreRule(
    slug="monitorinq_vi",
    name="VI sinif monitorinq (ARTİ)",
    category=ExamCategory.SINIF.value,
    description=(
        "ARTİ/ETN VI sinif monitorinqi: tədris dili + təbiət + riyaziyyat, 75 tapşırıq. "
        "Hər düzgün cavab 1 bal, səhv mənfi vermir (maks 75). "
        "Mənbə: arti.edu.az / edu.gov.az monitorinq FAQ."
    ),
    grades=(6,),
    question_count=75,
    options_per_question=5,
    max_total=75.0,
    version=1,
    formula_style="raw_point",
    options_k=5,
    answer_card="Universal · A4 · 75 sual · V–VI sinif monitorinq (ARTİ)",
    subjects=[
        {
            "code": "tedris_dili",
            "title": "Tədris dili",
            "weight": 1.0,
            "priority": 1,
            "from_q": 1,
            "to_q": 25,
        },
        {
            "code": "tebiet",
            "title": "Təbiət",
            "weight": 1.0,
            "priority": 2,
            "from_q": 26,
            "to_q": 50,
        },
        {
            "code": "riyaz",
            "title": "Riyaziyyat",
            "weight": 1.0,
            "priority": 3,
            "from_q": 51,
            "to_q": 75,
        },
    ],
    kind_runs=_KIND_RUNS,
)
