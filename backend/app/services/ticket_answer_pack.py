"""Satılmış bilet: kitabça üz qabığı, sonra doldurulmuş cavab kartı."""

from __future__ import annotations

import uuid
from typing import Any

import fitz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AnswerSheetLayoutPreset,
    AnswerSheetStock,
    AnswerSheetTemplate,
    Exam,
    ExamTicket,
    TicketOrder,
)
from app.services.admit_card import AdmitCard
from app.services.answer_sheet_preset_merge import merge_answer_sheet_with_exam
from app.services.dim_identity import resolve_identity_fields
from app.services.dim_sheet_layout import AZ_LATIN, PX_PER_MM
from app.services.exam_booklet_face import load_cover_backgrounds, render_covers_pdf
from app.services.omr_fill_card import _values, bubble_center
from app.services.pdf_generator import PRINT_INSET_MM, generate_answer_sheet_pdf, get_omr_template

_A3_TYPES = {"buraxilis", "blok"}
_MM = 72.0 / 25.4


def _az_upper(text: str) -> str:
    return (text or "").replace("i", "İ").replace("ı", "I").upper()


def _letters(text: str) -> list[str]:
    return [ch for ch in _az_upper(text) if ch in AZ_LATIN]


def _name_parts(full: str) -> tuple[str, str]:
    bits = [b for b in (full or "").split() if b]
    if not bits:
        return "", ""
    if len(bits) == 1:
        return bits[0], ""
    return bits[0], " ".join(bits[1:])


def _norm(text: str) -> str:
    return "".join(_az_upper(text).split())


def _section_wants(label: str | None) -> list[str]:
    n = _norm(label or "")
    if "RUS" in n or n in {"R", "RU"}:
        return ["R", "RU", "Rus", label or ""]
    return ["A", "Az", "AZ", "Azərbaycan", label or ""]


def _language_wants(label: str | None) -> list[str]:
    n = _norm(label or "")
    aliases = {
        "İNGİLİS": ["En", "İngilis", "Ingilis"],
        "INGILIS": ["En", "İngilis"],
        "ALMAN": ["De", "Alman"],
        "FRANSIZ": ["Fr", "Fransız", "Fransiz"],
        "RUS": ["Ru", "Rus"],
    }
    return aliases.get(n, []) + [label or ""]


def _pick_option(options: list[str], wanted: list[str]) -> str | None:
    norms = [_norm(o) for o in options]
    for want in wanted:
        w = _norm(want)
        if not w:
            continue
        for opt, n in zip(options, norms):
            if n == w or w in n or n in w:
                return opt
    return None


def _field_role(field: dict[str, Any]) -> str:
    blob = _norm(f"{field.get('id') or ''} {field.get('label') or ''} {field.get('tag') or ''}")
    if any(k in blob for k in ("SOYAD", "SURNAME", "SN")) and "AD" not in blob.replace("SOYAD", ""):
        return "surname"
    if blob in {"SN"} or blob.startswith("SN"):
        return "surname"
    if any(k in blob for k in ("ATAADI", "FATHER", "FN")):
        return "father"
    if any(k in blob for k in ("SOYAD",)):
        return "surname"
    if any(k in blob for k in ("AD", "NAME")) and "SOYAD" not in blob:
        return "given"
    if any(k in blob for k in ("ISNOMRE", "İŞNÖMR", "İŞNOMRE", "ŞAGİRDKODU", "ŞAGIRDKODU", "SAGIRDKODU", "STUDENTCODE", "ISNOM")):
        return "code"
    if blob in {"CODE"} or fid_is_code(field):
        return "code"
    if "SINIF" in blob or blob in {"CL", "GRADE"}:
        return "grade"
    if "BOLME" in blob or "BÖLMƏ" in blob or blob in {"SEC", "SECTION"}:
        return "section"
    if "DIL" in blob or "DİL" in blob or "XARICI" in blob:
        return "language"
    if "BLOK" in blob:
        return "block"
    if "VARIANT" in blob or blob in {"VAR"}:
        return "variant"
    return ""


def fid_is_code(field: dict[str, Any]) -> bool:
    return _norm(str(field.get("id") or "")) in {"CODE", "STUDENTCODE"}


def _role_of(field: dict[str, Any]) -> str:
    role = _field_role(field)
    if role:
        return role
    fid = _norm(str(field.get("id") or ""))
    return {"AD": "given", "SN": "surname", "FN": "father", "CL": "grade", "SEC": "section"}.get(fid, "")


_FALLBACK_CARDS = {
    "monitorinq_6": "Universal · A4 · 75 sual · V–VI sinif monitorinq (ARTİ)",
    "monitorinq_vi": "Universal · A4 · 75 sual · V–VI sinif monitorinq (ARTİ)",
    "monitorinq_4": "Universal · A4 · 60 sual · III–IV sinif monitorinq (ARTİ)",
    "monitorinq_iv": "Universal · A4 · 60 sual · III–IV sinif monitorinq (ARTİ)",
    "blok": "Universal · A3 · 90 sual · Blok imtahanı (3 fənn, esse + açıq)",
}


def _fallback_card_name(kind: str, grade: int | None, question_count: int, title: str) -> str | None:
    blob = f"{kind} {title}".lower()
    key = (kind or "").strip().lower()
    if key in _FALLBACK_CARDS:
        return _FALLBACK_CARDS[key]
    if "monitor" in blob or "monitorinq" in blob:
        if grade in (5, 6) or "6" in blob:
            return _FALLBACK_CARDS["monitorinq_6"]
        if grade in (3, 4) or "4" in blob:
            return _FALLBACK_CARDS["monitorinq_4"]
    if key == "buraxilis" or "burax" in blob:
        if grade is not None and grade >= 10:
            return "Universal · A3 · 81 sual · 10–11-ci sinif buraxılış (esse + açıq)"
        return "Universal · A3 · 81 sual · 9-cu sinif buraxılış (esse + açıq)"
    if key == "blok" or "blok" in blob:
        return _FALLBACK_CARDS["blok"]
    caps = (
        (30, "Universal · 30 sual · A4"),
        (50, "Universal · 50 sual · A4"),
        (75, "Universal · 75 sual · A4 (monitorinq)"),
        (100, "Universal · 100 sual · A4"),
        (125, "Universal · 125 sual · A4"),
    )
    need = max(1, int(question_count or 0))
    for cap, name in caps:
        if cap >= need:
            return name
    return caps[-1][1]


async def _fallback_config(db: AsyncSession, exam: Exam, sale_type: str | None, grade_label: str | None) -> dict[str, Any] | None:
    from app.services.universal_stock_catalog import catalog_template_config_by_name

    grade_digits = "".join(ch for ch in (grade_label or "") if ch.isdigit())
    grade = int(grade_digits) if grade_digits else None
    kind = (sale_type or exam.exam_category or "").strip()
    name = _fallback_card_name(kind, grade, int(exam.question_count or 0), exam.title or "")
    if not name:
        return None
    stock = await db.scalar(
        select(AnswerSheetStock)
        .where(AnswerSheetStock.name == name, AnswerSheetStock.is_active.is_(True))
        .order_by(AnswerSheetStock.id.desc())
    )
    if stock and isinstance(stock.template_config, dict) and stock.template_config:
        return dict(stock.template_config)
    built = catalog_template_config_by_name(name)
    if built:
        return dict(built[0])
    return None


async def _sheet_config(
    db: AsyncSession, exam: Exam, sale_type: str | None, grade_label: str | None = None
) -> dict[str, Any]:
    cfg: dict[str, Any] | None = None
    assigned = False
    tpl = await db.scalar(
        select(AnswerSheetTemplate)
        .where(AnswerSheetTemplate.exam_id == exam.id, AnswerSheetTemplate.is_draft.is_(False))
        .order_by(AnswerSheetTemplate.id.desc())
    )
    if tpl and isinstance(tpl.template_config, dict):
        cfg = dict(tpl.template_config)
        assigned = True
    elif exam.answer_sheet_preset_id:
        preset = await db.get(AnswerSheetLayoutPreset, int(exam.answer_sheet_preset_id))
        if preset and isinstance(preset.template_config, dict):
            cfg = dict(preset.template_config)
            assigned = True
    elif exam.stock_sheet_id:
        stock = await db.get(AnswerSheetStock, int(exam.stock_sheet_id))
        if stock and isinstance(stock.template_config, dict):
            cfg = dict(stock.template_config)
            assigned = True
    if not cfg:
        cfg = await _fallback_config(db, exam, sale_type, grade_label)
    if not cfg:
        raise ValueError(f"«{exam.title}» imtahanının cavab kartı yoxdur")
    if assigned:
        cfg = merge_answer_sheet_with_exam(cfg, exam)
    kind = (sale_type or exam.exam_category or "").strip()
    if kind in _A3_TYPES and str(cfg.get("paper_size") or "A4") not in {"A3", "A3L"}:
        cfg["paper_size"] = "A3"
    return cfg


def _marks_for_card(cfg: dict[str, Any], card: AdmitCard) -> dict[str, str]:
    given, surname = _name_parts(card.student_name)
    grade_n = "".join(ch for ch in (card.grade_label or "") if ch.isdigit())
    code = "".join(ch for ch in (card.work_number or "") if ch.isdigit())
    fields = resolve_identity_fields(cfg)
    letter_fields = [f for f in fields if f.get("kind") in {"vertical_letters", "horizontal_letters"}]
    marks: dict[str, str] = {}
    letter_i = 0
    for field in fields:
        kind = field.get("kind")
        role = _role_of(field)
        fid = str(field.get("id") or "")
        if kind in {"vertical_letters", "horizontal_letters"}:
            if role == "surname":
                text = surname
            elif role == "father":
                text = ""
            elif role == "given":
                text = given
            elif len(letter_fields) == 1:
                text = card.student_name
            else:
                text = given if letter_i == 0 else surname
            letter_i += 1
            letters = _letters(text)
            ncol = int(field.get("columns") or field.get("rows") or len(letters) or 1)
            for i, ch in enumerate(letters[:ncol]):
                marks[f"id_{fid}{i + 1:02d}"] = ch
        elif kind == "digits" and role in {"code", "grade"}:
            raw = code if role == "code" else grade_n
            n = int(field.get("count") or len(raw) or 1)
            use = raw[-n:]
            start = n - len(use)
            for i, ch in enumerate(use):
                marks[f"id_{fid}{start + i + 1}"] = ch
        elif kind in {"mcq", "mcq_groups"}:
            groups = field.get("groups") if kind == "mcq_groups" else [field]
            for g in groups or []:
                if not isinstance(g, dict):
                    continue
                gid = str(g.get("id") or fid)
                opts = [str(x) for x in (g.get("options") or [])]
                grole = _role_of(g) or role
                choice = None
                if grole == "grade" and grade_n:
                    choice = _pick_option(opts, [grade_n, card.grade_label or ""])
                elif grole == "section":
                    choice = _pick_option(opts, _section_wants(card.section_label))
                elif grole == "language":
                    choice = _pick_option(opts, _language_wants(card.foreign_language_label))
                elif grole == "block":
                    digit = "".join(ch for ch in (card.block_label or "") if ch.isdigit())
                    choice = _pick_option(opts, [card.block_label or "", digit])
                if choice:
                    marks[f"id_{gid}"] = choice
    return marks


def _draw_marks(doc: fitz.Document, tpl: dict[str, Any], marks: dict[str, str], inset: float, *, page_i: int, x_off_mm: float) -> None:
    bd = float((tpl.get("bubbleDimensions") or [28, 28])[0])
    page_h_px = float(doc[min(page_i, doc.page_count - 1)].rect.height) / _MM * PX_PER_MM
    for block in (tpl.get("fieldBlocks") or {}).values():
        if not isinstance(block, dict):
            continue
        labels = [str(x) for x in (block.get("fieldLabels") or [])]
        values = _values(block)
        if not labels or not values:
            continue
        for i, lab in enumerate(labels):
            want = marks.get(lab)
            if not want:
                continue
            values_u = [_az_upper(v) for v in values]
            key = _az_upper(want)
            if key not in values_u and want not in values:
                continue
            idx = values_u.index(key) if key in values_u else values.index(want)
            cx, cy = bubble_center(block, i, idx, bd)
            use_page = page_i
            local_y = cy
            if doc.page_count > 1 and cy > page_h_px and page_i == 0:
                use_page = min(doc.page_count - 1, int(cy // max(page_h_px, 1)))
                local_y = cy - use_page * page_h_px
            page = doc[use_page]
            scale = 1.0
            dx = dy = 0.0
            if inset > 0:
                scale = (page.rect.width - 2 * inset * _MM) / page.rect.width
                dx = page.rect.width * (1 - scale) / 2
                dy = page.rect.height * (1 - scale) / 2
            x = dx + ((cx / PX_PER_MM) + x_off_mm) * _MM * scale
            y = dy + (local_y / PX_PER_MM) * _MM * scale
            gap = float(block.get("bubblesGap") or bd)
            r = max(1.1, (min(bd, gap) / PX_PER_MM) * _MM * 0.38 * scale)
            page.draw_circle(fitz.Point(x, y), r, color=(0, 0, 0), fill=(0, 0, 0), width=0)


def _fill_pdf(pdf: bytes, cfg: dict[str, Any], marks: dict[str, str]) -> bytes:
    if not marks:
        return pdf
    from app.services.a3_fold_imposition import is_a3_duplex_fold, panel_origin_on_face_mm

    tpl = get_omr_template(cfg)
    inset = float(cfg.get("print_inset_mm", PRINT_INSET_MM) or 0)
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        if is_a3_duplex_fold(cfg):
            panels = tpl.get("fold_panel_templates") or {}
            for panel in (1, 2, 3, 4):
                pt = panels.get(str(panel))
                if not isinstance(pt, dict):
                    continue
                face, x_off, _y = panel_origin_on_face_mm(panel)
                _draw_marks(doc, pt, marks, inset, page_i=face - 1, x_off_mm=x_off)
        else:
            _draw_marks(doc, tpl, marks, inset, page_i=0, x_off_mm=0.0)
        return doc.tobytes()
    finally:
        doc.close()


async def filled_answer_sheet_pdf(db: AsyncSession, card: AdmitCard) -> bytes:
    order = await db.get(TicketOrder, card.order_id)
    if order is None:
        raise ValueError("Bilet tapılmadı")
    ticket = await db.get(ExamTicket, order.ticket_id)
    exam = await db.get(Exam, ticket.exam_id) if ticket and ticket.exam_id else None
    if exam is None:
        raise ValueError("Biletin imtahanı yoxdur")
    cfg = await _sheet_config(db, exam, order.sale_exam_type, card.grade_label)
    sheet_uuid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"ticket-sheet:{order.id}"))
    marks = _marks_for_card(cfg, card)
    pdf, _ = generate_answer_sheet_pdf({**cfg, "_prefill_letters": marks}, exam.id, sheet_uuid=sheet_uuid)
    return _fill_pdf(pdf, cfg, marks)


async def render_ticket_packs_pdf(db: AsyncSession, cards: list[AdmitCard], parts: str = "both") -> bytes:
    if not cards:
        raise ValueError("Bu filtrə uyğun bilet tapılmadı")
    want = parts if parts in {"cover", "sheet", "both"} else "both"
    if want == "cover":
        return render_covers_pdf(cards, await load_cover_backgrounds(db, cards))
    backgrounds = await load_cover_backgrounds(db, cards) if want == "both" else {}
    out = fitz.open()
    try:
        for card in cards:
            if want == "both":
                cover = fitz.open(stream=render_covers_pdf([card], backgrounds), filetype="pdf")
                try:
                    out.insert_pdf(cover)
                finally:
                    cover.close()
            sheet = fitz.open(stream=await filled_answer_sheet_pdf(db, card), filetype="pdf")
            try:
                out.insert_pdf(sheet)
            finally:
                sheet.close()
        return out.tobytes()
    finally:
        out.close()
