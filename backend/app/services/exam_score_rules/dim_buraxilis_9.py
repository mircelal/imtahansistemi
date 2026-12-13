"""9-cu sinif DİM buraxılış — 81 sual, hər fənn 100, cəmi 300.

Cavab kartı: «Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)».
Səhv cavab balı azaltmır. Yazılı tapşırıq qapalı/kod tapşırığından 2 dəfə ağırdır.

Kartın növləri (qapalı / uyğunluq / rəqəm / yazılı) fənn aralığına belə düşür:
- Tədris dili 1–30: 27 qapalı + 2 kod + 1 yazılı (vahid 31)
- Riyaziyyat 31–55: 22 qapalı + 3 yazılı (vahid 28)
- Xarici dil 56–81: 15 qapalı + 6 kod + 5 yazılı (vahid 31)
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule

# Kartla eyni nömrələmə (universal_stock_catalog TWO_FACE_CARDS, 9-cu sinif).
_KIND_RUNS: list[tuple[int, int, str]] = [
    (1, 3, "mcq"),
    (4, 4, "choice_group"),
    (5, 11, "mcq"),
    (12, 12, "grid_in"),
    (13, 24, "mcq"),
    (25, 25, "grid_in"),
    (26, 26, "essay"),
    (27, 44, "mcq"),
    (45, 46, "essay"),
    (47, 54, "mcq"),
    (55, 56, "essay"),
    (57, 71, "mcq"),
    (72, 77, "grid_in"),
    (78, 81, "essay"),
]

RULE = ScoreRule(
    slug="buraxilis_9",
    name="Buraxılış imtahanı (9-cu sinif)",
    category=ExamCategory.BURAXILIS.value,
    description=(
        "DİM 9-cu sinif buraxılış kartı: 81 tapşırıq. "
        "Tədris dili 1–30, Riyaziyyat 31–55, Xarici dil 56–81. "
        "Hər fənn 100, ümumi 300. Səhv cavab bal azaltmır."
    ),
    grades=(9,),
    question_count=81,
    options_per_question=5,
    max_total=300.0,
    version=2,
    formula_style="dim_double_written",
    guess_correction=False,
    options_k=5,
    answer_card="Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)",
    subjects=[
        {"code": "az_dil", "title": "Tədris dili (Azərbaycan)", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 30},
        {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 2, "from_q": 31, "to_q": 55},
        {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 3, "from_q": 56, "to_q": 81},
    ],
    kind_runs=_KIND_RUNS,
)
