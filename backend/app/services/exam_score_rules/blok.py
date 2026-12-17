"""Blok imtahanı — 3 fənn × 30, kartın 23 qapalı + 4 kod + 3 yazılı quruluşu.

Kart: «Universal · A3 · 90 sual · Blok imtahanı (3 fənn, esse + açıq)».
Hər fənndə: 1–22 qapalı, 23–26 kod, 27 qapalı, 28–30 yazılı
(fənn II və III eyni naxış, +30 / +60).

Yazılı 2 vahid sayılır, təxmin düzəlişi açıqdır (qəbul II ilə eyni əmsal: 100/33 və 200/33).
Fənn adları qrupdan asılı deyil — çəki 1, ümumi maks 300.
İxtisas qrupu çəkiləri (1.5/1.5/1, maks 400) ``qebul_i`` … ``qebul_iv`` profillərində qalır.
"""

from __future__ import annotations

from app.models.entities import ExamCategory

from app.services.exam_score_rules.common import ScoreRule


def _offset(base: int) -> list:
    # 27/57/87 nümunə kartda 3 bənd × A–E uyğunluq blokudur.
    return [
        (base + 1, base + 22, "mcq"),
        (base + 23, base + 26, "grid_in"),
        {
            "from_q": base + 27,
            "to_q": base + 27,
            "qtype": "choice_group",
            "parts": 3,
            "choices": 5,
        },
        (base + 28, base + 30, "essay"),
    ]


_KIND_RUNS = _offset(0) + _offset(30) + _offset(60)

RULE = ScoreRule(
    slug="blok",
    name="Blok imtahanı (3 fənn)",
    category=ExamCategory.BLOK.value,
    description=(
        "Blok kartı: 90 tapşırıq, hər fənn 30 (23 qapalı + 4 kod + 3 yazılı). "
        "Fənn I 1–30, II 31–60, III 61–90. Hər fənn 100, ümumi 300. "
        "Qapalı suallarda təxmin düzəlişi var (5 variant)."
    ),
    grades=(10, 11),
    question_count=90,
    options_per_question=5,
    max_total=300.0,
    version=1,
    formula_style="dim_double_written",
    guess_correction=True,
    options_k=5,
    answer_card="Universal · A3 · 90 sual · Blok imtahanı (3 fənn, esse + açıq)",
    subjects=[
        {"code": "fenn_1", "title": "Fənn I", "weight": 1.0, "priority": 1, "from_q": 1, "to_q": 30},
        {"code": "fenn_2", "title": "Fənn II", "weight": 1.0, "priority": 2, "from_q": 31, "to_q": 60},
        {"code": "fenn_3", "title": "Fənn III", "weight": 1.0, "priority": 3, "from_q": 61, "to_q": 90},
    ],
    kind_runs=_KIND_RUNS,
)
