"""9-cu sinif DİM buraxılış — 81 sual, hər fənn 100, cəmi 300.

Cavab kartı: «Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)».
Səhv cavab balı azaltmır. Yazılı tapşırıq qapalı/kod tapşırığından 2 dəfə ağırdır.

Fənn aralıqları DİM ümumi orta təhsil cədvəlinə görə (kartın növləri ilə tam üst-üstə düşür):
- Xarici dil 1–26: 22 qapalı + 2 kod + doğru/yanlış (4) + esse (26, 5 ballıq şkala).
  NB = 100/30·(nesse + nd/y + nkod + nqapalı); d/y: 4 düz → 1, 3 düz → 0.5, qalan → 0.
- Tədris dili 27–56: 26 qapalı + 4 yazılı. NB = 100/34·(2·nyazılı + nqapalı).
- Riyaziyyat 57–81: 15 qapalı + 6 kod + 4 yazılı. NB = 100/29·(2·nyazılı + nkod + nqapalı).
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule

# Kartla eyni nömrələmə (universal_stock_catalog TWO_FACE_CARDS, 9-cu sinif).
_KIND_RUNS: list = [
    (1, 3, "mcq"),
    {"from_q": 4, "to_q": 4, "qtype": "choice_group", "parts": 4, "choices": 2, "partial": "dy"},
    (5, 11, "mcq"),
    (12, 12, "grid_in"),
    (13, 24, "mcq"),
    (25, 25, "grid_in"),
    {"from_q": 26, "to_q": 26, "qtype": "essay", "scale": 5},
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
        "Xarici dil 1–26, Tədris dili 27–56, Riyaziyyat 57–81. "
        "Hər fənn 100, ümumi 300. Səhv cavab bal azaltmır. "
        "Xarici dil essesi 5 ballıq şkalada, doğru/yanlış tapşırığı 1 / 0.5 / 0 bal."
    ),
    grades=(9,),
    question_count=81,
    options_per_question=5,
    max_total=300.0,
    version=3,
    formula_style="dim_double_written",
    guess_correction=False,
    options_k=5,
    answer_card="Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)",
    subjects=[
        {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 3, "from_q": 1, "to_q": 26},
        {"code": "az_dil", "title": "Tədris dili (Azərbaycan)", "weight": 1.0, "priority": 1, "from_q": 27, "to_q": 56},
        {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 2, "from_q": 57, "to_q": 81},
    ],
    kind_runs=_KIND_RUNS,
)
