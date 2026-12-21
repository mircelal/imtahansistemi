"""10-cu və 11-ci sinif DİM formatı — göndərilmiş 81 suallıq cavab kartı.

Kart: «Universal · A3 · 81 sual · 10–11-ci sinif buraxılış (esse + açıq)».
Hər iki sinif eyni kitabça/cavab ardıcıllığını işlədir. Bal cədvəli sinfə görə
ayrılır: 10-cu sinifdə üstünlük tədris dili → riyaziyyat → xarici dildir;
11-ci sinifdə (qəbul I ilə eyni ruhda) xarici dil → tədris dili → riyaziyyat.

85 tapşırıqlıq rəsmi qəbul I cədvəli ayrıca slug-dadır: ``buraxilis_11``.
Bu fayl kartın 81 nömrəsinə uyğundur və onu əvəz etmir.

Kart növləri (nümunə PDF ilə eyni): qapalı A–E, uyğunluq 4/21/25 (4×A/B),
rəqəm-açıq 70–74 (0–9 + nöqtə), yazılı 26, 42–46, 52–56, 75–81.
Fənn aralıqları DİM qəbul I cədvəlinin tərkibinə görə (hər iki sinif):
- Xarici dil 1–26: 22 qapalı + 3 uyğunluq + 1 yazılı (vahid 27; DİM-də 23 qapalı + 7 yazılı)
- Tədris dili 27–56: 20 qapalı + 10 yazılı (vahid 40 — DİM 5/2 əmsalı)
- Riyaziyyat 57–81: 13 qapalı + 5 kod + 7 yazılı (vahid 32 — DİM 25/8 əmsalı)
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule

ANSWER_CARD = "Universal · A3 · 81 sual · 10–11-ci sinif buraxılış (esse + açıq)"

# Kartla eyni nömrələmə. Fənn sərhədi (30 və 55) bölməni ikiyə bölür.
# Kart: 4, 21, 25 — uyğunluq (4 bənd × A/B); qalan qapalı/rəqəm/yazılı.
_KIND_RUNS: list = [
    (1, 3, "mcq"),
    (4, 4, "choice_group"),
    (5, 20, "mcq"),
    (21, 21, "choice_group"),
    (22, 24, "mcq"),
    (25, 25, "choice_group"),
    (26, 26, "essay"),
    (27, 41, "mcq"),
    (42, 46, "essay"),
    (47, 51, "mcq"),
    (52, 56, "essay"),
    (57, 69, "mcq"),
    (70, 74, "grid_in"),
    (75, 81, "essay"),
]

_SUBJECTS_10 = [
    {"code": "az_dil", "title": "Tədris dili (Azərbaycan)", "weight": 1.0, "priority": 1, "from_q": 27, "to_q": 56},
    {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 2, "from_q": 57, "to_q": 81},
    {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 3, "from_q": 1, "to_q": 26},
]

# Eyni aralıqlar; sıralama üstünlüyü 11-ci sinif / qəbul I istiqamətindədir.
_SUBJECTS_11 = [
    {"code": "xarici", "title": "Xarici dil", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 26},
    {"code": "az_dil", "title": "Tədris dili (Azərbaycan)", "weight": 1.0, "priority": 2, "from_q": 27, "to_q": 56},
    {"code": "riyaz", "title": "Riyaziyyat", "weight": 1.0, "priority": 3, "from_q": 57, "to_q": 81},
]


def _rule(*, slug: str, name: str, description: str, grades: tuple[int, ...], subjects: list[dict]) -> ScoreRule:
    return ScoreRule(
        slug=slug,
        name=name,
        category=ExamCategory.BURAXILIS.value,
        description=description,
        grades=grades,
        question_count=81,
        options_per_question=5,
        max_total=300.0,
        version=1,
        formula_style="dim_double_written",
        guess_correction=False,
        options_k=5,
        answer_card=ANSWER_CARD,
        subjects=subjects,
        kind_runs=_KIND_RUNS,
    )


RULE_GRADE_10 = _rule(
    slug="buraxilis_10",
    name="Buraxılış imtahanı (10-cu sinif, DİM formatı)",
    description=(
        "10-cu sinif DİM formatı, 81 tapşırıqlıq cavab kartı. "
        "Xarici dil 1–26, Tədris dili 27–56, Riyaziyyat 57–81. Hər fənn 100, ümumi 300."
    ),
    grades=(10,),
    subjects=_SUBJECTS_10,
)

RULE_GRADE_11 = _rule(
    slug="buraxilis_11_format",
    name="Buraxılış imtahanı (11-ci sinif, DİM kart formatı)",
    description=(
        "11-ci sinif DİM formatı — 10–11 cavab kartı (81 tapşırıq). "
        "Xarici dil 1–26, Tədris dili 27–56, Riyaziyyat 57–81. "
        "Üstünlük: xarici dil, tədris dili, riyaziyyat. Hər fənn 100, ümumi 300. "
        "85 tapşırıqlıq qəbul I cədvəli ayrıca profildir (buraxilis_11)."
    ),
    grades=(11,),
    subjects=_SUBJECTS_11,
)
