"""Cavab kartı dizayneri — istifadəçi istəyini Sonnet ilə kart konfiqinə çevirir."""

from __future__ import annotations

import json
import math
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ai_question_generate import _chat_completions, _extract_json_object

MAX_PROMPT_CHARS = 4000
MAX_FIX_ROUNDS = 3

_PAPER = {"A4": (210.0, 297.0), "A4L": (297.0, 210.0), "A3": (297.0, 420.0), "A3L": (420.0, 297.0)}
_FORMATS = {"standard", "a3_duplex_fold", "a4_duplex"}
_KINDS = {
    "digit_groups",
    "mcq_groups",
    "horizontal_letters",
    "vertical_letters",
    "digits",
    "mcq",
    "note",
    "declaration",
}
_OPEN = {"grid_in", "essay", "choice_group"}

_SYSTEM = """Sən OMR cavab kartı dizaynerisən. İstifadəçinin Azərbaycan dilindəki istəyini oxu və YALNIZ bir JSON obyekti qaytar. Markdown, izah, kod bloku yazma.

Kağız və format:
- paper_size: "A4" (210×297 şaquli), "A4L" (297×210 üfüqi), "A3" (297×420), "A3L" (420×297 üfüqi).
- sheet_format:
  - "standard" — tək vərəq, suallar sütunlarda.
  - "a4_duplex" — A4 ön+arxa (2 səhifə). "iki üz", "ön arxa" deyəndə bunu seç.
  - "a3_duplex_fold" — A3 landscape ortadan qatlanır, 4 A4 panel. "qatlanır", "A3", çox sual (təxminən 60+) və ya buraxılış kartı deyəndə bunu seç. paper_size mütləq "A3L".
- A3 qatında hər panel A4-dür (210×297). Koordinatlar panelin içinədir, 420 mm-lik tam vərəqə yox. Şəxsiyyət panel 1-də olur (qatlananda üstdə oxunan səhifə).
- fold_panels açarları "1".."4". Hər biri question_from, question_to (1-dən başlayaraq, boşluqsuz, ardıcıl). identity_section yalnız "1"-də true.

Sual şəbəkəsi:
- question_count: 1–300.
- options_per_question: 2–5. DİM/buraxılış üçün adətən 5 (A–E). Variant A–D deyibsə 4.
- columns_count: 1–6. Çox sualda 4 və ya 5.
- mcq_options_layout: "vertical" (DİM qüllə, susmaya görə) və ya "horizontal" (sətirdə variantlar).
- mcq_sections: fənn deyilibsə [{title, from_q, to_q, columns_count?}]. Aralıqlar kəsişməsin, qapalı sualları örtsün.
- two_page_layout: a4_duplex üçün true. standard tək səhifədə false.
- single_page_layout: standard tək səhifədə true.
- mcq_grid: {top_mm, left_mm}. left_mm adətən 12–16. top_mm şəxsiyyət bloklarının altından aşağıda olsun.
- title: magenta lent mətni, ən çoxu 72 simvol. Boşdursa "CAVAB KARTI".
- header_subtitle: lentin alt sətri, ən çoxu 120 simvol, istəyə bağlı.

Şəxsiyyət blokları (identity_fields). Hər blokda kind, id, label, x_mm, y_mm. y_mm ≥ 22, x_mm ≥ 12, sağ kənar panel enindən 10 mm içəridə. Bloklar üst-üstə düşməsin; ad/soyad/ata adı yan-yana.
- vertical_letters: DİM şaquli A–Z. columns 4–12 (ad uzunluğu). ADINIZ ~7, SOYADINIZ ~8, ATA ADI ~6. bubble_pitch_mm təxminən 3.
- horizontal_letters: üfüqi sətirlər. rows 1–8. row_layout "handwrite_coding". Eni ~170 mm, yan-yana qoyma.
- digits: rəqəm baloncuqları. count 1–12. Şagird kodu 6, məktəb 3, sinif 2, əlaqə 10.
- mcq: bir seçim sətri. options 2–8 qısa mətn. Qrup ["1","2","3","4","5"], Variant ["A","B","C","D"] və ya ["A","B"], Bölmə ["Az","RU","GÜ"], xarici dil qısa etiket.
- note: lines 1–6, text qısa təlimat.
- declaration: text, box_w_mm, box_h_mm, signature_label. Təsdiq/imza istənəndə.
- digit_groups: groups [{id, label, count}], layout "two_rows" ola bilər. Ayrı digits blokları daha yaxşıdır.
- mcq_groups: groups [{id, label, options}]. Ayrı mcq blokları daha yaxşıdır.
İstifadəçi sahə deməyibsə, kartı boş şəxsiyyətlə doldurma. Standart şagird kartı istəyəndə: ADINIZ, SOYADINIZ, ATA ADI (vertical_letters), şagird kodu, məktəb, sinif (digits), qrup və variant (mcq).

Açıq suallar (open_blocks) — qapalı şəbəkəyə düşməsin, mcq_sections aralığından kənar nömrə olsun:
- grid_in: rəqəm cavabı. answer_length 1–8, alphabet "digits" | "digits_dot" | "digits_letters_az".
- essay: yazılı sətir. max_lines 2–40, box_w_mm, box_h_mm.
- choice_group: bir sualın bəndləri. choices 2–5, answer_length = bənd sayı, cell_mm ~4.3, bubble_d_mm ~3.7.
Hər açıq blokda question_number. a3_duplex_fold-da panel 1–4, əks halda page 1 və ya 2. x_mm, y_mm ver.

info_boxes: yalnız əlyazma qutusu istənəndə [{x_mm, y_mm, w_mm, row_mm, page}].

Qaydalar:
- İstək mövcud kartı dəyişirsə, deyilməyən hissəni saxla. Yeni kart təsviridirsə, köhnəni əvəz et.
- identity_* millimetr incəliklərini (balon diametri və s.) qaytarma — sistem özü hesablayır.
- omr_template və cavab açarı qaytarma.
- summary: 1–2 cümlə, Azərbaycan dilində, nə hazırlandığı.
- warnings: anlaşılmayan yerlər, boş massiv ola bilər.

JSON forması:
{"summary":"...","warnings":[],"template_config":{paper_size,sheet_format,question_count,options_per_question,columns_count,mcq_options_layout,title,header_subtitle,mcq_sections,identity_fields,open_blocks,fold_panels,mcq_grid,info_boxes,single_page_layout,two_page_layout}}
"""


def _num(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(n):
        return default
    return max(lo, min(hi, n))


def _int(value: Any, default: int, lo: int, hi: int) -> int:
    return int(round(_num(value, float(default), float(lo), float(hi))))


def _page_mm(paper: str, fmt: str) -> tuple[float, float]:
    if fmt == "a3_duplex_fold":
        return 210.0, 297.0
    return _PAPER.get(paper, (210.0, 297.0))


def _block_size(field: dict[str, Any]) -> tuple[float, float]:
    kind = field.get("kind")
    if kind == "vertical_letters":
        return float(field.get("columns") or 8) * 4.2 + 6.0, 108.0
    if kind == "digits":
        return float(field.get("count") or 6) * 6.0 + 8.0, 62.0
    if kind == "mcq":
        return max(28.0, len(field.get("options") or []) * 7.0 + 8.0), 22.0
    if kind == "horizontal_letters":
        return 170.0, 18.0 + float(field.get("rows") or 4) * 12.0
    if kind == "note":
        return 90.0, 12.0 + float(field.get("lines") or 2) * 5.0
    if kind == "declaration":
        return float(field.get("box_w_mm") or 160), float(field.get("box_h_mm") or 28) + 8.0
    if kind == "digit_groups":
        groups = field.get("groups") or []
        return 40.0 + sum(float(g.get("count") or 4) * 6.0 for g in groups), 70.0
    if kind == "mcq_groups":
        groups = field.get("groups") or []
        return 40.0 + sum(len(g.get("options") or []) * 7.0 for g in groups), 24.0
    return 40.0, 20.0


def _clean_field(raw: Any, index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip()
    if kind not in _KINDS:
        return None
    field: dict[str, Any] = {
        "kind": kind,
        "id": str(raw.get("id") or f"{kind}_{index}")[:32],
        "label": str(raw.get("label") or kind)[:40],
    }
    if isinstance(raw.get("x_mm"), (int, float)):
        field["x_mm"] = float(raw["x_mm"])
    if isinstance(raw.get("y_mm"), (int, float)):
        field["y_mm"] = float(raw["y_mm"])
    if kind == "vertical_letters":
        field["columns"] = _int(raw.get("columns"), 8, 3, 14)
        if raw.get("bubble_pitch_mm") is not None:
            field["bubble_pitch_mm"] = round(_num(raw.get("bubble_pitch_mm"), 3.0, 2.2, 5.0), 2)
    elif kind == "digits":
        field["count"] = _int(raw.get("count"), 6, 1, 12)
    elif kind == "horizontal_letters":
        field["rows"] = _int(raw.get("rows"), 4, 1, 10)
        field["row_layout"] = "bubbles" if raw.get("row_layout") == "bubbles" else "handwrite_coding"
    elif kind == "mcq":
        opts = raw.get("options")
        if not isinstance(opts, list) or len(opts) < 2:
            opts = ["A", "B", "C", "D"]
        field["options"] = [str(o)[:8] for o in opts[:8]]
    elif kind == "note":
        field["lines"] = _int(raw.get("lines"), 2, 1, 8)
        if raw.get("text"):
            field["text"] = str(raw.get("text"))[:240]
    elif kind == "declaration":
        field["text"] = str(raw.get("text") or "Mən məlumatların düzgünlüyünü təsdiq edirəm.")[:300]
        field["box_w_mm"] = round(_num(raw.get("box_w_mm"), 160, 40, 190), 1)
        field["box_h_mm"] = round(_num(raw.get("box_h_mm"), 28, 16, 80), 1)
        field["signature_label"] = str(raw.get("signature_label") or "İmza")[:24]
    elif kind == "digit_groups":
        groups = []
        for g in raw.get("groups") or []:
            if not isinstance(g, dict):
                continue
            groups.append(
                {
                    "id": str(g.get("id") or "g")[:16],
                    "label": str(g.get("label") or "Kod")[:24],
                    "count": _int(g.get("count"), 4, 1, 12),
                }
            )
        if not groups:
            return None
        field["groups"] = groups[:8]
        if raw.get("layout") == "two_rows":
            field["layout"] = "two_rows"
    elif kind == "mcq_groups":
        groups = []
        for g in raw.get("groups") or []:
            if not isinstance(g, dict):
                continue
            opts = g.get("options") if isinstance(g.get("options"), list) else ["A", "B"]
            cleaned = [str(o)[:8] for o in opts[:8]]
            if len(cleaned) < 2:
                cleaned = ["A", "B"]
            groups.append(
                {
                    "id": str(g.get("id") or "g")[:16],
                    "label": str(g.get("label") or "Seçim")[:24],
                    "options": cleaned,
                }
            )
        if not groups:
            return None
        field["groups"] = groups[:6]
    return field


def _positions_distinct(fields: list[dict[str, Any]], pw: float, ph: float) -> bool:
    if not fields:
        return True
    seen: set[tuple[int, int]] = set()
    for field in fields:
        x, y = field.get("x_mm"), field.get("y_mm")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return False
        if not (8 <= float(x) <= pw - 16 and 16 <= float(y) <= ph - 16):
            return False
        key = (round(float(x)), round(float(y)))
        if key in seen:
            return False
        seen.add(key)
    return True


def _pack_fields(fields: list[dict[str, Any]], pw: float, ph: float) -> tuple[list[dict[str, Any]], bool]:
    x0 = 12.0
    right = pw - 10.0
    x = x0
    y = 22.0
    row_h = 0.0
    overflow = False
    out: list[dict[str, Any]] = []
    for field in fields:
        w, h = _block_size(field)
        w = min(w, right - x0)
        if x > x0 and x + w > right:
            x = x0
            y += row_h + 3.0
            row_h = 0.0
        if y + 12 > ph:
            overflow = True
        placed = dict(field)
        placed["x_mm"] = round(x, 1)
        placed["y_mm"] = round(min(y, ph - 18), 1)
        out.append(placed)
        x += w + 3.0
        row_h = max(row_h, h)
    return out, overflow


def _clamp_kept(fields: list[dict[str, Any]], pw: float) -> list[dict[str, Any]]:
    out = []
    right = pw - 10.0
    for field in fields:
        w, _h = _block_size(field)
        placed = dict(field)
        x = float(field.get("x_mm") or 12)
        placed["x_mm"] = round(min(max(x, 12.0), max(12.0, right - min(w, 40.0))), 1)
        placed["y_mm"] = round(max(18.0, float(field.get("y_mm") or 22)), 1)
        out.append(placed)
    return out


def _identity_bottom(fields: list[dict[str, Any]]) -> float:
    bottom = 22.0
    for field in fields:
        y = float(field.get("y_mm") or 22)
        _w, h = _block_size(field)
        bottom = max(bottom, y + h)
    return bottom


def _split_panels(question_count: int) -> dict[str, dict[str, int]]:
    n = max(0, int(question_count))
    out: dict[str, dict[str, int]] = {}
    if n < 1:
        return out
    base, rem = divmod(n, 4)
    start = 1
    for panel in range(1, 5):
        size = base + (1 if panel <= rem else 0)
        if size < 1:
            continue
        end = start + size - 1
        out[str(panel)] = {"question_from": start, "question_to": end}
        start = end + 1
    return out


def _sections(raw: Any, question_count: int) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    sections: list[dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        start = _int(row.get("from_q"), 0, 1, question_count)
        end = _int(row.get("to_q"), 0, 1, question_count)
        if start < 1 or end < start:
            continue
        item: dict[str, Any] = {
            "title": str(row.get("title") or "Fənn")[:40],
            "from_q": start,
            "to_q": end,
        }
        if row.get("columns_count") is not None:
            item["columns_count"] = _int(row.get("columns_count"), 4, 1, 6)
        sections.append(item)
    sections.sort(key=lambda s: (s["from_q"], s["to_q"]))
    return sections[:16]


def _open_blocks(raw: Any, question_count: int, fmt: str, pw: float, ph: float) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    blocks: list[dict[str, Any]] = []
    for index, row in enumerate(raw):
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "").strip()
        if kind not in _OPEN:
            continue
        number = _int(row.get("question_number"), 0, 1, question_count)
        if number < 1:
            continue
        block: dict[str, Any] = {"kind": kind, "question_number": number}
        if fmt == "a3_duplex_fold":
            block["panel"] = _int(row.get("panel") or row.get("page"), 1, 1, 4)
        else:
            block["page"] = _int(row.get("page"), 1, 1, 2)
        if kind == "grid_in":
            block["answer_length"] = _int(row.get("answer_length"), 4, 1, 8)
            alphabet = str(row.get("alphabet") or "digits")
            block["alphabet"] = alphabet if alphabet in ("digits", "digits_dot", "digits_letters_az") else "digits"
        elif kind == "essay":
            block["max_lines"] = _int(row.get("max_lines"), 8, 2, 40)
            block["box_w_mm"] = round(_num(row.get("box_w_mm"), 80, 30, 180), 1)
            block["box_h_mm"] = round(_num(row.get("box_h_mm"), 40, 16, 160), 1)
        else:
            block["choices"] = _int(row.get("choices"), 5, 2, 5)
            block["answer_length"] = _int(row.get("answer_length"), 2, 1, 8)
            block["cell_mm"] = round(_num(row.get("cell_mm"), 4.275, 3.2, 8), 2)
            block["bubble_d_mm"] = round(_num(row.get("bubble_d_mm"), 3.7, 2.4, 6), 2)
        x, y = row.get("x_mm"), row.get("y_mm")
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            block["x_mm"] = round(_num(x, 12, 8, pw - 20), 1)
            block["y_mm"] = round(_num(y, 150, 18, ph - 16), 1)
        else:
            block["x_mm"] = 12.0
            block["y_mm"] = round(min(ph - 24, 150.0 + index * 18), 1)
        blocks.append(block)
    return blocks[:80]


def _info_boxes(raw: Any, pw: float, ph: float) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    boxes = []
    for row in raw[:12]:
        if not isinstance(row, dict):
            continue
        boxes.append(
            {
                "x_mm": round(_num(row.get("x_mm"), 12, 8, pw - 30), 1),
                "y_mm": round(_num(row.get("y_mm"), 40, 18, ph - 20), 1),
                "w_mm": round(_num(row.get("w_mm"), 70, 24, pw - 20), 1),
                "row_mm": round(_num(row.get("row_mm"), 8, 5, 16), 1),
                "page": _int(row.get("page"), 1, 1, 2),
            }
        )
    return boxes


def _fold_panels(raw: Any, question_count: int) -> dict[str, Any]:
    split = _split_panels(question_count)
    given: dict[str, Any] = raw if isinstance(raw, dict) else {}
    covered = 0
    usable = True
    prev_end = 0
    for panel in range(1, 5):
        row = given.get(str(panel)) or given.get(panel)
        if not isinstance(row, dict):
            usable = False
            break
        start = _int(row.get("question_from"), 0, 1, question_count)
        end = _int(row.get("question_to"), 0, 1, question_count)
        if start != prev_end + 1 or end < start:
            usable = False
            break
        covered = end
        prev_end = end
    source = given if usable and covered == question_count else {}
    out: dict[str, Any] = {}
    for panel in range(1, 5):
        key = str(panel)
        base = split.get(key)
        row = source.get(key) if isinstance(source.get(key), dict) else None
        if row is None and key not in source and isinstance(source.get(panel), dict):
            row = source.get(panel)
        item: dict[str, Any] = {
            "identity_section": panel == 1,
        }
        if isinstance(row, dict) and row.get("identity_section") is False and panel != 1:
            item["identity_section"] = False
        if isinstance(row, dict) and row.get("identity_section") is True:
            item["identity_section"] = True
        if base:
            item["question_from"] = int(base["question_from"] if not usable else _int(row.get("question_from"), base["question_from"], 1, question_count))
            item["question_to"] = int(base["question_to"] if not usable else _int(row.get("question_to"), base["question_to"], 1, question_count))
        elif isinstance(row, dict):
            item["question_from"] = _int(row.get("question_from"), 0, 1, question_count)
            item["question_to"] = _int(row.get("question_to"), 0, 1, question_count)
        out[key] = item
    return out


def compact_current_sheet(current: dict[str, Any] | None) -> dict[str, Any]:
    cur = current if isinstance(current, dict) else {}
    fields = []
    for row in (cur.get("identity_fields") or [])[:24]:
        if isinstance(row, dict):
            fields.append({"kind": row.get("kind"), "label": row.get("label"), "id": row.get("id")})
    sections = []
    for row in (cur.get("mcq_sections") or [])[:12]:
        if isinstance(row, dict):
            sections.append({"title": row.get("title"), "from_q": row.get("from_q"), "to_q": row.get("to_q")})
    opens = []
    for row in (cur.get("open_blocks") or [])[:40]:
        if isinstance(row, dict):
            opens.append({"kind": row.get("kind"), "question_number": row.get("question_number")})
    return {
        "paper_size": cur.get("paper_size"),
        "sheet_format": cur.get("sheet_format"),
        "question_count": cur.get("question_count"),
        "options_per_question": cur.get("options_per_question"),
        "columns_count": cur.get("columns_count"),
        "title": cur.get("title"),
        "header_subtitle": cur.get("header_subtitle"),
        "mcq_options_layout": cur.get("mcq_options_layout"),
        "mcq_sections": sections,
        "identity_blocks": fields,
        "open_blocks": opens,
    }


def normalize_sheet_design(model: dict[str, Any], current: dict[str, Any] | None = None) -> dict[str, Any]:
    """Model JSON-unu dizaynerin qəbul etdiyi template_config-ə sıx."""
    warnings: list[str] = []
    cur = current if isinstance(current, dict) else {}
    incoming = model.get("template_config") if isinstance(model.get("template_config"), dict) else model
    if not isinstance(incoming, dict):
        incoming = {}

    paper = str(incoming.get("paper_size") or cur.get("paper_size") or "A4").upper()
    if paper not in _PAPER:
        paper = "A4"
        warnings.append("Kağız ölçüsü tanınmadı, A4 seçildi.")
    fmt = str(incoming.get("sheet_format") or cur.get("sheet_format") or "standard").lower()
    if fmt in ("a3_fold", "a3_duplex"):
        fmt = "a3_duplex_fold"
    if fmt in ("a4_two_sided", "a4_duplex_print"):
        fmt = "a4_duplex"
    if fmt not in _FORMATS:
        fmt = "standard"
        warnings.append("Format tanınmadı, standart vərəq seçildi.")
    if fmt == "a3_duplex_fold":
        paper = "A3L"

    question_count = _int(
        incoming.get("question_count") if incoming.get("question_count") is not None else cur.get("question_count"),
        30,
        1,
        300,
    )
    options = _int(
        incoming.get("options_per_question")
        if incoming.get("options_per_question") is not None
        else cur.get("options_per_question"),
        5,
        2,
        5,
    )
    columns = _int(
        incoming.get("columns_count") if incoming.get("columns_count") is not None else cur.get("columns_count"),
        4,
        1,
        6,
    )
    layout = str(incoming.get("mcq_options_layout") or cur.get("mcq_options_layout") or "vertical")
    if layout not in ("vertical", "horizontal"):
        layout = "vertical"

    pw, ph = _page_mm(paper, fmt)
    fields: list[dict[str, Any]] = []
    raw_fields = incoming.get("identity_fields")
    if isinstance(raw_fields, list):
        for index, row in enumerate(raw_fields[:30]):
            cleaned = _clean_field(row, index)
            if cleaned:
                fields.append(cleaned)
    if fields:
        if _positions_distinct(fields, pw, ph):
            fields = _clamp_kept(fields, pw)
        else:
            fields, overflow = _pack_fields(fields, pw, ph)
            warnings.append("Şəxsiyyət blokları səhifəyə səliqə ilə yığıldı.")
            if overflow:
                warnings.append("Bəzi şəxsiyyət blokları səhifənin altına yaxın düşdü.")

    sections = _sections(incoming.get("mcq_sections"), question_count)
    opens = _open_blocks(incoming.get("open_blocks"), question_count, fmt, pw, ph)
    if any(not isinstance((row or {}).get("x_mm"), (int, float)) for row in (incoming.get("open_blocks") or []) if isinstance(row, dict)):
        if opens:
            warnings.append("Açıq blokların bir qisminin yeri təxmini qoyuldu.")

    title = str(incoming.get("title") if incoming.get("title") is not None else cur.get("title") or "CAVAB KARTI").strip()
    title = (title or "CAVAB KARTI")[:72]
    subtitle = str(
        incoming.get("header_subtitle") if incoming.get("header_subtitle") is not None else cur.get("header_subtitle") or ""
    ).strip()[:120]

    grid_raw = incoming.get("mcq_grid") if isinstance(incoming.get("mcq_grid"), dict) else {}
    ident_bottom = _identity_bottom(fields) if fields else 22.0
    top = _num(grid_raw.get("top_mm"), 0, 0, ph - 30)
    if top < ident_bottom + 4:
        top = min(ph - 36, ident_bottom + 6)
    left = _num(grid_raw.get("left_mm"), 14, 8, max(8, pw - 40))

    two_page = fmt == "a4_duplex" or bool(incoming.get("two_page_layout"))
    single_page = False if two_page or fmt == "a3_duplex_fold" else bool(incoming.get("single_page_layout", True))

    config: dict[str, Any] = {
        "paper_size": paper,
        "sheet_format": fmt,
        "question_count": question_count,
        "options_per_question": options,
        "columns_count": columns,
        "mcq_options_layout": layout,
        "title": title,
        "header_subtitle": subtitle,
        "single_page_layout": single_page,
        "two_page_layout": two_page,
        "layout_mode": "freeform",
        "identity_section": bool(fields),
        "identity_fields": fields,
        "mcq_grid": {"top_mm": round(top, 1), "left_mm": round(left, 1)},
        "mcq_auto_fit": True,
    }
    # Boş massiv də göndərilir ki, köhnə fənn/açıq bloklar kartda qalmasın.
    config["mcq_sections"] = sections
    config["open_blocks"] = opens
    config["info_boxes"] = _info_boxes(incoming.get("info_boxes"), pw, ph)
    if fmt == "a3_duplex_fold":
        config["fold_panels"] = _fold_panels(incoming.get("fold_panels"), question_count)
        config["two_page_layout"] = True
        config["single_page_layout"] = False
    else:
        config["fold_panels"] = None
    label = incoming.get("mcq_grid_label")
    if isinstance(label, str) and label.strip():
        config["mcq_grid_label"] = label.strip()[:40]

    summary = str(model.get("summary") or "").strip()
    if not summary:
        summary = f"{paper} {fmt} kart: {question_count} sual, {len(fields)} şəxsiyyət bloku."
    extra = model.get("warnings")
    if isinstance(extra, list):
        for item in extra[:8]:
            text = str(item).strip()
            if text and text not in warnings:
                warnings.append(text[:180])
    return {"summary": summary[:400], "warnings": warnings[:12], "template_config": config}


def _panel_audit_config(config: dict[str, Any]) -> dict[str, Any]:
    """A3 qatında ölçünü bir A4 panel üzrə apar — tam 420 mm vərəq yox."""
    cfg = dict(config)
    if str(cfg.get("sheet_format") or "") != "a3_duplex_fold":
        return cfg
    panel = (cfg.get("fold_panels") or {}).get("1") or {}
    start = int(panel.get("question_from") or 1)
    end = int(panel.get("question_to") or start)
    cfg.update(
        {
            "paper_size": "A4",
            "sheet_format": "standard",
            "question_count": max(1, end - start + 1),
            "single_page_layout": True,
            "two_page_layout": False,
            "fold_panels": None,
            "mcq_sections": [],
        }
    )
    return cfg


def _actionable_issues(warnings: list[str]) -> list[str]:
    out: list[str] = []
    for item in warnings:
        text = str(item).strip()
        low = text.lower()
        if not text or "helvetica" in low or "şrift" in low or "ttf" in low:
            continue
        if text not in out:
            out.append(text)
    return out


def review_sheet_layout(config: dict[str, Any]) -> dict[str, Any]:
    """PDF ilə eyni millimetrlə blokları ölç və kəsişmə/daşma siyahısı qaytar."""
    from app.services.dim_identity import identity_field_audit_boxes, resolve_identity_fields
    from app.services.dim_sheet_layout import effective_layout_config, identity_left_min_mm, identity_zone_top_mm
    from app.services.layout_audit import audit_answer_sheet_layout

    audit_cfg = _panel_audit_config(config)
    audit = audit_answer_sheet_layout(audit_cfg)
    page = audit.get("page_mm") or [210, 297]
    pw, ph = float(page[0]), float(page[1])
    measured = effective_layout_config(audit_cfg, pw, ph)
    left = float(identity_left_min_mm())
    top = float(identity_zone_top_mm())
    boxes: list[dict[str, Any]] = []
    for field in resolve_identity_fields(measured):
        for box in identity_field_audit_boxes(field, measured, left_min=left, default_y=top + 8):
            boxes.append(
                {
                    "id": box.get("tag"),
                    "label": box.get("label"),
                    "kind": box.get("kind"),
                    "x_mm": round(float(box["x"]), 1),
                    "y_mm": round(float(box["y"]), 1),
                    "w_mm": round(float(box["w"]), 1),
                    "h_mm": round(float(box["h"]), 1),
                }
            )
    return {
        "issues": _actionable_issues(list(audit.get("layout_warnings") or [])),
        "boxes": boxes,
        "limits": {
            "page_w_mm": round(pw, 1),
            "page_h_mm": round(ph, 1),
            "left_mm": round(left, 1),
            "right_mm": audit.get("content_right_mm"),
            "top_mm": round(top, 1),
            "bottom_mm": audit.get("safe_bottom_mm"),
            "min_gap_mm": 2.0,
        },
    }


def _reflow_measured(config: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    """Ölçülmüş en/hündürlüklə blokları səhifəyə sığdır. AI-nin seçdiyi sahələr qalır."""
    limits = review["limits"]
    by_id = {str(box.get("id")): box for box in review["boxes"]}
    fields = [dict(field) for field in (config.get("identity_fields") or [])]
    if not fields:
        return config
    left = float(limits["left_mm"])
    right = float(limits["right_mm"])
    top = float(limits["top_mm"]) + 1.0
    gap = 3.0
    x = left
    y = top
    row_h = 0.0
    for field in fields:
        box = by_id.get(str(field.get("id"))) or by_id.get(str(field.get("label")))
        w = float(box["w_mm"]) if box else 36.0
        h = float(box["h_mm"]) if box else 40.0
        w = min(w, max(20.0, right - left))
        if x > left + 0.1 and x + w > right:
            x = left
            y += row_h + gap
            row_h = 0.0
        field["x_mm"] = round(x, 1)
        field["y_mm"] = round(y, 1)
        x += w + gap
        row_h = max(row_h, h)
    out = dict(config)
    out["identity_fields"] = fields
    grid = dict(out.get("mcq_grid") or {})
    grid["left_mm"] = round(left, 1)
    grid["top_mm"] = round(y + row_h + 6.0, 1)
    out["mcq_grid"] = grid
    return out


def _fix_message(prompt: str, design: dict[str, Any], review: dict[str, Any]) -> str:
    limits = review["limits"]
    lines = [
        "Bu sənin indicə hazırladığın kartdır. Sistem onu real millimetrlə ölçdü və problemlər qaldı.",
        "Eyni kartı yenidən qaytar: istifadəçinin istədiyi blokları silmə, koordinatları, sütun sayını və ya səhifə rejimini düzəlt.",
        "Bloklar ölçülmüş en və hündürlükdədir. Aralarında ən azı 2 mm boşluq olsun, sağ və aşağı limitdən daşmasın.",
        "MCQ şəbəkəsinin top_mm dəyəri ən aşağı şəxsiyyət blokundan ən azı 6 mm aşağıda olsun.",
        "Suallar sığmırsa sütun sayını artır və ya formatı a4_duplex / a3_duplex_fold et. Yalnız JSON qaytar.",
        "",
        f"İstifadəçi istəyi: {prompt}",
        (
            "Limitlər (mm): "
            f"səhifə {limits['page_w_mm']}×{limits['page_h_mm']}, "
            f"sol {limits['left_mm']}, sağ {limits['right_mm']}, "
            f"yuxarı {limits['top_mm']}, aşağı {limits['bottom_mm']}."
        ),
        "Ölçülmüş bloklar:",
        json.dumps(review["boxes"], ensure_ascii=False),
        "Problemlər:",
        "\n".join(f"- {item}" for item in review["issues"]),
        "Cari template_config:",
        json.dumps(design["template_config"], ensure_ascii=False),
    ]
    return "\n".join(lines)


async def design_answer_sheet(
    db: AsyncSession,
    prompt: str,
    current: dict[str, Any] | None = None,
    exam_hint: str | None = None,
) -> dict[str, Any]:
    text = (prompt or "").strip()
    if len(text) < 8:
        raise HTTPException(status_code=400, detail="İstəyi bir az ətraflı yazın — format, sual sayı və lazım olan sahələr.")
    if len(text) > MAX_PROMPT_CHARS:
        text = text[:MAX_PROMPT_CHARS]
    context = compact_current_sheet(current)
    user = "İstifadəçi istəyi:\n" + text
    if exam_hint and exam_hint.strip():
        user += "\n\nİmtahan qeydi:\n" + exam_hint.strip()[:500]
    if any(context.values()):
        user += "\n\nCari kart (dəyişmədiyi hissəni saxla, yeni kart təsviridirsə əvəz et):\n" + json.dumps(
            context, ensure_ascii=False
        )
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": user},
    ]
    reply = await _chat_completions(db, messages=messages, max_tokens=8000)
    parsed = _extract_json_object(reply)
    if not parsed:
        raise HTTPException(status_code=502, detail="AI kartı JSON kimi qaytarmadı. İstəyi bir az konkret yazıb yenidən yoxlayın.")
    best = normalize_sheet_design(parsed, current)
    review = review_sheet_layout(best["template_config"])
    passes = 1
    messages.append({"role": "assistant", "content": reply})
    while review["issues"] and passes <= MAX_FIX_ROUNDS:
        messages.append({"role": "user", "content": _fix_message(text, best, review)})
        reply = await _chat_completions(db, messages=messages, max_tokens=8000)
        messages.append({"role": "assistant", "content": reply})
        parsed = _extract_json_object(reply)
        passes += 1
        if not parsed:
            break
        candidate = normalize_sheet_design(parsed, current)
        candidate_review = review_sheet_layout(candidate["template_config"])
        if len(candidate_review["issues"]) <= len(review["issues"]):
            best = candidate
            review = candidate_review
        if not review["issues"]:
            break
    if review["issues"]:
        repaired = _reflow_measured(best["template_config"], review)
        repaired_review = review_sheet_layout(repaired)
        if len(repaired_review["issues"]) < len(review["issues"]):
            best["template_config"] = repaired
            review = repaired_review
            best["warnings"] = list(best.get("warnings") or [])
            best["warnings"].append("Son ölçüdə bloklar real eninə görə aralandı.")
    if review["issues"]:
        best["warnings"] = _actionable_issues(list(best.get("warnings") or []) + review["issues"])
    elif passes > 1:
        best["summary"] = (best.get("summary") or "Kart hazırlandı.").rstrip() + f" Məsafələr {passes} yoxlamada düzəldildi."
    best["passes"] = passes
    best["layout_issues"] = review["issues"]
    return best
