"""DİM (Dövlət İmtahan Mərkəzi) imtahan modelləri — AI sual generasiyası üçün kanonik qaydalar.

Mənbə (2026 elanları / dim.gov.az və eservices.dim.gov.az PDF-ləri):
- 9 illik (ümumi orta) buraxılış / kollece qəbul: 81 tapşırıq, 3 saat, 300 bal
- 11 illik (tam orta) buraxılış / qəbul I: 85 tapşırıq, 3 saat, 300 bal
- Səhv cavab bal azaltmır

Qeyd: Bu katalog «sual hazırlama» üçün üslub/strukturdur; tam 81/85-lik paket
bir dəfəyə generasiya olunmur — fənn bloku + tip seçilir.
"""

from __future__ import annotations

import copy
from typing import Any, Literal

from fastapi import HTTPException

from app.models.entities import QuestionType

ItemKind = Literal["qapali", "kod", "yazili", "tf", "mixed"]

# DİM qapalı testlərdə adətən A–E (5 variant)
DIM_CLOSED_OPTIONS = 5


def _block(
    *,
    id: str,
    title: str,
    count: int,
    item_kind: ItemKind,
    qtype: str,
    prompt_hint: str,
) -> dict[str, Any]:
    return {
        "id": id,
        "title": title,
        "count": count,
        "item_kind": item_kind,
        "qtype": qtype,
        "prompt_hint": prompt_hint,
    }


DIM_MODELS: dict[str, dict[str, Any]] = {
    "buraxilis_9_2026": {
        "id": "buraxilis_9_2026",
        "title": "9-cu sinif buraxılış (2026)",
        "short_title": "9-buraxılış",
        "year": 2026,
        "level": "9",
        "total_items": 81,
        "duration_minutes": 180,
        "max_score": 300,
        "negative_marking": False,
        "closed_options": DIM_CLOSED_OPTIONS,
        "source_note": "DİM 2026 — ümumi orta (9 illik) buraxılış / kollece qəbul modeli",
        "global_rules": (
            "Azərbaycan DİM buraxılış üslubu: aydın, qısa tapşırıq; bir doğru cavab; "
            "səhv cavab bal azaltmır. Qapalı tiplərdə 5 variant (A–E). "
            "Dil: Azərbaycan (latın). Uşaq/şagird səviyyəsinə uyğun olsun (9-cu sinif)."
        ),
        "subjects": [
            {
                "id": "tedris_dili",
                "title": "Tədris dili (Azərbaycan)",
                "item_count": 30,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="dil_qaydalari",
                        title="Dil qaydaları",
                        count=10,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "Orfoqrafiya, punktuasiya, morfologiya, sintaksis — "
                            "DİM qapalı tip; 5 variant (A–E); yalnız bir doğru."
                        ),
                    ),
                    _block(
                        id="oxu_qapali",
                        title="Oxuyub-anlama (qapalı)",
                        count=16,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "Bədii/publisistik mətnə əsaslanan oxu sualları (qapalı). "
                            "Əgər mətn verilməyibsə, qısa 120–180 sözlük mətn də stem-ə daxil et, "
                            "sonra mətnə aid sual yaz. 5 variant."
                        ),
                    ),
                    _block(
                        id="oxu_yazili",
                        title="Oxuyub-anlama (yazılı açıq)",
                        count=4,
                        item_kind="yazili",
                        qtype="essay",
                        prompt_hint=(
                            "Mətnə aid qısa yazılı cavab (1–3 cümlə / qısa paraqraf). "
                            "essay tipində rubrik və nümunə cavab ver."
                        ),
                    ),
                ],
            },
            {
                "id": "riyaziyyat",
                "title": "Riyaziyyat",
                "item_count": 25,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="qapali",
                        title="Qapalı tip",
                        count=15,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "9-cu sinif riyaziyyatı: cəbr, həndəsə, ehtimal/statistika. "
                            "Lazım gələrsə SVG diaqram. Qapalı: 5 variant (A–E). "
                            "Düsturlar LaTeX $...$ ilə."
                        ),
                    ),
                    _block(
                        id="kod",
                        title="Açıq — kodlaşdırılan",
                        count=6,
                        item_kind="kod",
                        qtype="grid_in",
                        prompt_hint=(
                            "Cavab rəqəm/kod kimi daxil olunur (grid_in). "
                            "options.correct_key rəqəmli cavab olsun (məs. 042 və ya 15)."
                        ),
                    ),
                    _block(
                        id="yazili",
                        title="Açıq — ətraflı həll",
                        count=4,
                        item_kind="yazili",
                        qtype="essay",
                        prompt_hint=(
                            "Həllin addım-addım yazılması tələb olunur. "
                            "rubric + model_answer (nümunə həll) ver."
                        ),
                    ),
                ],
            },
            {
                "id": "xarici_dil",
                "title": "Xarici dil",
                "item_count": 26,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="dinleme_qapali",
                        title="Dinləyib-anlama (qapalı)",
                        count=3,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "Dinləmə mətni əvəzinə qısa dialoq/monoloq mətni stem-ə yaz, "
                            "sonra mətnə aid qapalı sual (5 variant)."
                        ),
                    ),
                    _block(
                        id="dinleme_tf",
                        title="Dinləyib-anlama (doğru/yanlış)",
                        count=1,
                        item_kind="tf",
                        qtype="tf",
                        prompt_hint="Qısa mətn + doğru/yanlış (T/F) iddia.",
                    ),
                    _block(
                        id="oxu_qapali",
                        title="Oxu / qrammatika (qapalı)",
                        count=19,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "Qrammatika, leksika və ya oxu — DİM üslubu, 5 variant. "
                            "İngilis dili (məktəb səviyyəsi) və ya istifadəçi dilini izlə."
                        ),
                    ),
                    _block(
                        id="kod",
                        title="Açıq — kodlaşdırılan",
                        count=2,
                        item_kind="kod",
                        qtype="grid_in",
                        prompt_hint="Kodlaşdırılan qısa cavab (grid_in).",
                    ),
                    _block(
                        id="esse",
                        title="Şəkillər əsasında yazı",
                        count=1,
                        item_kind="yazili",
                        qtype="essay",
                        prompt_hint=(
                            "Şəkil əsasında hekayə/yazı. Stem-də sadə SVG «şəkil» və tapşırıq; "
                            "rubric + nümunə paraqraf."
                        ),
                    ),
                ],
            },
        ],
    },
    "buraxilis_11_2026": {
        "id": "buraxilis_11_2026",
        "title": "11-ci sinif buraxılış / qəbul I (2026)",
        "short_title": "11-buraxılış",
        "year": 2026,
        "level": "11",
        "total_items": 85,
        "duration_minutes": 180,
        "max_score": 300,
        "negative_marking": False,
        "closed_options": DIM_CLOSED_OPTIONS,
        "source_note": "DİM 2026 — tam orta (11 illik) buraxılış / qəbul I mərhələ modeli",
        "global_rules": (
            "Azərbaycan DİM 11-ci sinif buraxılış/qəbul üslubu. "
            "Qapalı tiplərdə 5 variant (A–E). Səhv cavab bal azaltmır. "
            "Səviyyə: 11-ci sinif / abituriyent. Dil: Azərbaycan (latın), xarici dil blokunda seçilmiş dil."
        ),
        "subjects": [
            {
                "id": "tedris_dili",
                "title": "Tədris dili (Azərbaycan)",
                "item_count": 30,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="dil_qaydalari",
                        title="Dil qaydaları",
                        count=10,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint="Dil qaydaları — qapalı, 5 variant (A–E), abituriyent səviyyəsi.",
                    ),
                    _block(
                        id="oxu_qapali",
                        title="Oxuyub-anlama (qapalı)",
                        count=10,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "2 mətn modelindən qapalı oxu sualları. Lazım olsa qısa mətn + sual. 5 variant."
                        ),
                    ),
                    _block(
                        id="oxu_yazili",
                        title="Oxuyub-anlama (yazılı)",
                        count=10,
                        item_kind="yazili",
                        qtype="essay",
                        prompt_hint="Mətnə aid yazılı açıq cavab; rubric + model_answer.",
                    ),
                ],
            },
            {
                "id": "riyaziyyat",
                "title": "Riyaziyyat",
                "item_count": 25,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="qapali",
                        title="Qapalı tip",
                        count=13,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=(
                            "11-ci sinif / qəbul riyaziyyatı. Lazım gələrsə SVG. "
                            "Qapalı: 5 variant (A–E). LaTeX düsturlar."
                        ),
                    ),
                    _block(
                        id="kod",
                        title="Açıq — kodlaşdırılan",
                        count=5,
                        item_kind="kod",
                        qtype="grid_in",
                        prompt_hint="Kodlaşdırılan ədədi/simvol cavab (grid_in + correct_key).",
                    ),
                    _block(
                        id="yazili",
                        title="Açıq — ətraflı həll",
                        count=7,
                        item_kind="yazili",
                        qtype="essay",
                        prompt_hint="Ətraflı həll; rubric və nümunə həll (model_answer).",
                    ),
                ],
            },
            {
                "id": "xarici_dil",
                "title": "Xarici dil",
                "item_count": 30,
                "max_score": 100,
                "blocks": [
                    _block(
                        id="dinleme",
                        title="Dinləyib-anlama",
                        count=6,
                        item_kind="mixed",
                        qtype="mcq",
                        prompt_hint=(
                            "Qısa dialoq/monoloq mətni + qapalı sual (və ya yazılı). "
                            "Default: qapalı mcq, 5 variant."
                        ),
                    ),
                    _block(
                        id="qapali",
                        title="Qrammatika / leksika (qapalı)",
                        count=16,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint="Qrammatika və leksika — qapalı, 5 variant.",
                    ),
                    _block(
                        id="oxu",
                        title="Oxuyub-anlama",
                        count=8,
                        item_kind="mixed",
                        qtype="mcq",
                        prompt_hint="Oxu mətni + qapalı/yazılı qarışıq; bu generasiyada qapalı mcq üstünlük.",
                    ),
                ],
            },
        ],
    },
    "fenn_omr_30": {
        "id": "fenn_omr_30",
        "title": "Tək fənn OMR (DİM xal cədvəli)",
        "short_title": "Fənn 30",
        "year": 2026,
        "level": "omr30",
        "total_items": 30,
        "duration_minutes": 90,
        "max_score": None,
        "negative_marking": False,
        "closed_options": 4,
        "source_note": "Platformanın DİM xal şablonu: 1–20=1 xal, 21–30=2 xal (MCQ)",
        "global_rules": (
            "Tək fənn sınağı, 30 qapalı sual. Variantlar A–D (4). "
            "1–20 suallar 1 xal, 21–30 suallar 2 xal dəyərində düşünülür. "
            "DİM üslubunda, səhv cavab bal azaltmır."
        ),
        "subjects": [
            {
                "id": "umumi",
                "title": "Seçilmiş fənn",
                "item_count": 30,
                "max_score": None,
                "blocks": [
                    _block(
                        id="qapali_1_20",
                        title="Qapalı (1–20, 1 xal)",
                        count=20,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint="Qapalı MCQ, 4 variant (A–D), 1 xallıq tipik sual.",
                    ),
                    _block(
                        id="qapali_21_30",
                        title="Qapalı (21–30, 2 xal)",
                        count=10,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint="Bir qədər çətin qapalı MCQ, 4 variant (A–D), 2 xallıq.",
                    ),
                ],
            }
        ],
    },
}


def _grade10_from_11() -> dict[str, Any]:
    model = copy.deepcopy(DIM_MODELS["buraxilis_11_2026"])
    model["id"] = "buraxilis_10_2026"
    model["title"] = "10-cu sinif buraxılış (2026)"
    model["short_title"] = "10-buraxılış"
    model["level"] = "10"
    model["source_note"] = "10-cu sinif buraxılış modeli"
    model["global_rules"] = str(model["global_rules"]).replace("11-ci sinif", "10-cu sinif")
    for subject in model["subjects"]:
        for block in subject["blocks"]:
            block["prompt_hint"] = str(block["prompt_hint"]).replace("11-ci sinif", "10-cu sinif")
    return model


def _monitor_model(grade: int) -> dict[str, Any]:
    label = f"{grade}-monitorinq"
    level = f"{grade}-cü sinif" if grade == 4 else f"{grade}-cı sinif"
    hint = f"{level} monitorinq səviyyəsi. Qapalı: 5 variant (A–E). Səhv cavab bal azaltmır."
    return {
        "id": f"monitorinq_{grade}",
        "title": f"{level} monitorinq",
        "short_title": label,
        "year": 2026,
        "level": str(grade),
        "total_items": 40,
        "duration_minutes": 90,
        "max_score": 100,
        "negative_marking": False,
        "closed_options": DIM_CLOSED_OPTIONS,
        "source_note": f"{level} monitorinq imtahanı",
        "global_rules": (
            f"{level} monitorinq üslubu: aydın, qısa tapşırıq; bir doğru cavab. {hint} Dil: Azərbaycan (latın)."
        ),
        "subjects": [
            {
                "id": "tedris_dili",
                "title": "Azərbaycan dili",
                "item_count": 20,
                "max_score": 50,
                "blocks": [
                    _block(
                        id="qapali",
                        title="Qapalı tip",
                        count=20,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=f"{level} Azərbaycan dili: oxu, qrammatika, leksika. {hint}",
                    )
                ],
            },
            {
                "id": "riyaziyyat",
                "title": "Riyaziyyat",
                "item_count": 20,
                "max_score": 50,
                "blocks": [
                    _block(
                        id="qapali",
                        title="Qapalı tip",
                        count=20,
                        item_kind="qapali",
                        qtype="mcq",
                        prompt_hint=f"{level} riyaziyyatı. Lazım gələrsə SVG. {hint}",
                    )
                ],
            },
        ],
    }


def _blok_subject(sid: str, title: str, hint: str) -> dict[str, Any]:
    return {
        "id": sid,
        "title": title,
        "item_count": 30,
        "max_score": 100,
        "blocks": [
            _block(
                id="qapali",
                title="Qapalı tip",
                count=22,
                item_kind="qapali",
                qtype="mcq",
                prompt_hint=hint + " Qapalı: 5 variant (A–E).",
            ),
            _block(
                id="yazili",
                title="Açıq tip",
                count=8,
                item_kind="yazili",
                qtype="essay",
                prompt_hint=hint + " Açıq yazılı həll; rubric və nümunə cavab.",
            ),
        ],
    }


DIM_MODELS["buraxilis_10_2026"] = _grade10_from_11()
DIM_MODELS["blok"] = {
    "id": "blok",
    "title": "Blok imtahanı",
    "short_title": "BLOK",
    "year": 2026,
    "level": "blok",
    "total_items": 90,
    "duration_minutes": 180,
    "max_score": 400,
    "negative_marking": False,
    "closed_options": DIM_CLOSED_OPTIONS,
    "source_note": "Blok imtahanı — 1–4-cü bloklar",
    "global_rules": (
        "Blok imtahanı üslubu. Qapalı tiplərdə 5 variant (A–E). "
        "Səviyyə: 8–11-ci sinif. Dil: Azərbaycan (latın)."
    ),
    "subjects": [
        _blok_subject("blok_1", "1-ci blok", "1-ci blok: riyaziyyat, fizika, kimya."),
        _blok_subject("blok_1_informatika", "1-ci blok — İnformatika", "1-ci blok, informatika istiqaməti."),
        _blok_subject("blok_2", "2-ci blok", "2-ci blok: riyaziyyat, coğrafiya, tarix."),
        _blok_subject("blok_3", "3-cü blok", "3-cü blok: Azərbaycan dili, tarix, ədəbiyyat."),
        _blok_subject("blok_3_cografiya", "3-cü blok — Coğrafiya", "3-cü blok, coğrafiya istiqaməti."),
        _blok_subject("blok_4", "4-cü blok", "4-cü blok fənləri."),
    ],
}
DIM_MODELS["monitorinq_4"] = _monitor_model(4)
DIM_MODELS["monitorinq_6"] = _monitor_model(6)

_PUBLIC_MODEL_ORDER = (
    "buraxilis_9_2026",
    "buraxilis_10_2026",
    "buraxilis_11_2026",
    "blok",
    "monitorinq_4",
    "monitorinq_6",
)


def list_dim_models() -> list[dict[str, Any]]:
    """UI üçün yüngül kataloq."""
    out: list[dict[str, Any]] = []
    for mid in _PUBLIC_MODEL_ORDER:
        m = DIM_MODELS[mid]
        subjects = []
        for s in m["subjects"]:
            subjects.append(
                {
                    "id": s["id"],
                    "title": s["title"],
                    "item_count": s["item_count"],
                    "blocks": [
                        {
                            "id": b["id"],
                            "title": b["title"],
                            "count": b["count"],
                            "item_kind": b["item_kind"],
                            "qtype": b["qtype"],
                        }
                        for b in s["blocks"]
                    ],
                }
            )
        out.append(
            {
                "id": m["id"],
                "title": m["title"],
                "short_title": m["short_title"],
                "year": m["year"],
                "level": m["level"],
                "total_items": m["total_items"],
                "duration_minutes": m["duration_minutes"],
                "max_score": m["max_score"],
                "negative_marking": m["negative_marking"],
                "closed_options": m["closed_options"],
                "source_note": m["source_note"],
                "subjects": subjects,
            }
        )
    return out


def resolve_dim_context(
    model_id: str | None,
    subject_id: str | None = None,
    block_id: str | None = None,
) -> dict[str, Any] | None:
    """Seçilmiş model/fənn/blok — AI prompt + default qtype üçün."""
    if not model_id:
        return None
    mid = str(model_id).strip()
    model = DIM_MODELS.get(mid)
    if model is None:
        raise HTTPException(status_code=400, detail=f"Naməlum DİM modeli: {mid}")

    subject = None
    if subject_id:
        sid = str(subject_id).strip()
        subject = next((s for s in model["subjects"] if s["id"] == sid), None)
        if subject is None:
            raise HTTPException(status_code=400, detail=f"Naməlum DİM fənni: {sid}")

    block = None
    if block_id:
        if subject is None:
            raise HTTPException(status_code=400, detail="DİM bloku üçün fənn seçilməlidir")
        bid = str(block_id).strip()
        block = next((b for b in subject["blocks"] if b["id"] == bid), None)
        if block is None:
            raise HTTPException(status_code=400, detail=f"Naməlum DİM bloku: {bid}")

    closed_n = int(model.get("closed_options") or DIM_CLOSED_OPTIONS)
    qtype = QuestionType.MCQ
    if block and block.get("qtype"):
        try:
            qtype = QuestionType(str(block["qtype"]))
        except ValueError:
            qtype = QuestionType.MCQ

    points = 1.0
    if mid == "fenn_omr_30" and block and block["id"] == "qapali_21_30":
        points = 2.0

    return {
        "model": model,
        "subject": subject,
        "block": block,
        "qtype": qtype,
        "closed_options": closed_n,
        "default_points": points,
        "metadata": {
            "dim_model": mid,
            "dim_subject": subject["id"] if subject else None,
            "dim_block": block["id"] if block else None,
            "dim_item_kind": block["item_kind"] if block else None,
            "source": "dim_catalog",
        },
    }


def build_dim_system_addon(ctx: dict[str, Any]) -> str:
    """System prompt-a əlavə olunan DİM qaydaları."""
    model = ctx["model"]
    subject = ctx.get("subject")
    block = ctx.get("block")
    closed_n = int(ctx.get("closed_options") or DIM_CLOSED_OPTIONS)
    keys = "".join(chr(ord("A") + i) for i in range(closed_n))

    lines = [
        "",
        "=== DİM MODELİ (məcburi riayət et) ===",
        f"Model: {model['title']} ({model.get('source_note', '')})",
        f"Ümumi struktur: {model['total_items']} tapşırıq"
        + (f", {model['duration_minutes']} dəq" if model.get("duration_minutes") else "")
        + (f", maks. {model['max_score']} bal" if model.get("max_score") else "")
        + f", mənfi bal: {'var' if model.get('negative_marking') else 'yox'}.",
        str(model.get("global_rules") or ""),
    ]
    if subject:
        lines.append(
            f"Fənn bloku: {subject['title']} "
            f"({subject['item_count']} tapşırıq"
            + (f", maks. {subject['max_score']} bal" if subject.get("max_score") else "")
            + ")."
        )
    if block:
        lines.append(
            f"Hazırlanacaq tip: {block['title']} "
            f"[kind={block['item_kind']}, qtype={block['qtype']}, blokda ~{block['count']} ədəd]."
        )
        lines.append(f"Tip qaydası: {block['prompt_hint']}")
    if ctx["qtype"] == QuestionType.MCQ:
        lines.append(
            f"MCQ variantları dəqiq {closed_n} ədəd olsun: {', '.join(keys)} "
            f'(options.choices key-ləri və correct_key bu dəstdən).'
        )
    lines.append(
        "DİM üslubu: şərtlər dəqiq, distraktorlar inandırıcı, izahat qısa. "
        "«Şəkildə» deyirsənsə SVG mütləqdir."
    )
    lines.append("=== /DİM MODELİ ===")
    return "\n".join(lines)
