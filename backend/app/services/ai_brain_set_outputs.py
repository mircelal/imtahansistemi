"""AI Beyni sual dəstinin hazır materialları: şagird kitabçası, müəllim nüsxəsi (Word), Excel və bank formatı."""

from __future__ import annotations

import html
from io import BytesIO

from app.models.entities import AiBrainSet, AiBrainSetItem, QuestionType
from app.services.ai_brain_tests import difficulty_level

KEYS = "ABCDE"
QTYPE_LABELS = {"mcq": "Qapalı", "multi": "Çoxseçimli", "tf": "Doğru/Yanlış", "grid_in": "Kodlu", "essay": "Yazılı"}
ORIGIN_LABELS = {"bank": "Bankdan", "variant": "Köhnə sualın variantı", "ai": "Yeni (AI)"}
LEVEL_LABELS = {"easy": "asan", "medium": "orta", "hard": "çətin"}
XLSX_HEAD = ["id", "№", "Fənn", "Tip", "Mövzu", "Səhifə", "Hədəf", "Çətinlik", "Bloom", "Mənbə", "Status", "Sual", *KEYS, "Cavab", "İzah"]


def output_items(items: list[AiBrainSetItem], only_approved: bool = False) -> list[AiBrainSetItem]:
    ok = ("approved",) if only_approved else ("approved", "draft", "flagged")
    return sorted((it for it in items if it.stem and it.status in ok), key=lambda it: it.number)


def qkind(it: AiBrainSetItem) -> str:
    return "multi" if it.qtype == "mcq" and it.multi else it.qtype


def answer_of(it: AiBrainSetItem) -> str:
    opts = it.options or {}
    if it.qtype == "essay":
        return str(opts.get("model_answer") or "")
    key = str(opts.get("correct_key") or "")
    return {"T": "Doğru", "F": "Yanlış"}.get(key, key) if it.qtype == "tf" else key


def section_titles(s: AiBrainSet) -> dict[str, str]:
    return {str(x["code"]): str(x.get("title") or x["code"]) for x in (s.config or {}).get("subjects") or []}


def _p(text: str) -> str:
    return "<p>" + html.escape(text or "").replace("\n", "<br/>") + "</p>"


def item_stem_html(it: AiBrainSetItem) -> str:
    parts = []
    if it.passage:
        parts.append(f'<div class="passage">{_p(it.passage)}</div>')
    parts.append(_p(it.stem or ""))
    if it.image_url:
        parts.append(f'<p><img src="{html.escape(it.image_url)}" alt=""/></p>')
    return "".join(parts)


def item_bank_options(it: AiBrainSetItem) -> dict | None:
    """Bank formatına; çoxseçimli sualda düzgün hərflər «AC» kimi saxlanır (cavab açarı belə oxuyur)."""
    from app.services.bank_question_options import normalize_bank_options

    opts = it.options or {}
    key = str(opts.get("correct_key") or "")
    if it.qtype == "mcq":
        choices = [{"key": c["key"], "html": _p(c.get("text", ""))} for c in opts.get("choices") or []]
        out = normalize_bank_options(QuestionType.MCQ, {"choices": choices, "correct_key": key[:1]})
        if it.multi:
            out["correct_key"] = key
        return out
    if it.qtype == "tf":
        return normalize_bank_options(QuestionType.TF, {"correct_key": key or "T"})
    if it.qtype == "grid_in":
        return normalize_bank_options(QuestionType.GRID_IN, {"answer_length": max(1, len(key or "0")), "alphabet": "digits", "correct_key": key})
    return normalize_bank_options(QuestionType.ESSAY, {"max_lines": 8, "rubric": it.explanation or "", "model_answer": str(opts.get("model_answer") or "")})


def build_docx(s: AiBrainSet, items: list[AiBrainSetItem], images: dict[str, bytes], *, teacher: bool) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Mm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.top_margin = sec.bottom_margin = Mm(16)
    sec.left_margin = sec.right_margin = Mm(16)
    doc.styles["Normal"].font.size = Pt(11)
    grey = RGBColor(0x55, 0x55, 0x55)

    head = doc.add_paragraph()
    head.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = head.add_run(s.title)
    r.bold, r.font.size = True, Pt(15)
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.add_run(f"{s.grade_level}-ci sinif · {len(items)} sual" + (" · MÜƏLLİM NÜSXƏSİ" if teacher else "")).font.size = Pt(10)

    titles = section_titles(s)
    last_head = last_group = None
    for it in items:
        h = f"{titles.get(it.section, it.section)} — {QTYPE_LABELS[qkind(it)]}"
        if h != last_head:
            doc.add_heading(h, level=2)
            last_head = h
        if it.group_no is not None and it.group_no != last_group and it.passage:
            box = doc.add_paragraph()
            box.paragraph_format.left_indent = Mm(4)
            box.add_run("Mətni oxuyun və suallara cavab verin.\n").italic = True
            box.add_run(it.passage)
        last_group = it.group_no
        qp = doc.add_paragraph()
        qp.add_run(f"{it.number}. ").bold = True
        qp.add_run(it.stem or "")
        if it.image_url and images.get(it.image_url):
            doc.add_picture(BytesIO(images[it.image_url]), width=Mm(80))
        if it.qtype == "mcq":
            for c in (it.options or {}).get("choices") or []:
                cp = doc.add_paragraph()
                cp.paragraph_format.left_indent = Mm(6)
                cp.paragraph_format.space_after = Pt(0)
                cp.add_run(f"{c['key']}) ").bold = True
                cp.add_run(c.get("text", ""))
        elif it.qtype == "tf":
            doc.add_paragraph("D) Doğru    Y) Yanlış")
        elif it.qtype == "grid_in":
            doc.add_paragraph("Cavab: ☐☐☐")
        elif not teacher:
            for _ in range(5):
                doc.add_paragraph("_" * 80)
        if teacher:
            lvl = difficulty_level(it.difficulty) if it.difficulty is not None else it.target
            meta = doc.add_paragraph()
            meta.add_run(f"Cavab: {answer_of(it) or '—'}").bold = True
            info = f"  ·  çətinlik: {LEVEL_LABELS.get(lvl, lvl)}"
            if it.difficulty is not None:
                info += f" ({it.difficulty:.0f})"
            if it.bloom:
                info += f"  ·  Bloom {it.bloom}"
            info += f"  ·  {ORIGIN_LABELS.get(it.origin, it.origin)}"
            if it.topic_title:
                info += f"  ·  {it.topic_title}" + (f", s. {it.source_page}" if it.source_page else "")
            run = meta.add_run(info)
            run.font.size, run.font.color.rgb = Pt(9), grey
            if it.explanation:
                ep = doc.add_paragraph()
                ep.paragraph_format.left_indent = Mm(4)
                lab = ep.add_run("Qiymətləndirmə: " if it.qtype == "essay" else "İzah: ")
                lab.bold = True
                ep.add_run(it.explanation).font.size = Pt(10)

    if teacher:
        doc.add_page_break()
        doc.add_heading("Cavab açarı", level=1)
        keyed = [it for it in items if it.qtype != "essay"]
        cols = 5
        rows = (len(keyed) + cols - 1) // cols
        if rows:
            table = doc.add_table(rows=rows, cols=cols)
            table.style = "Table Grid"
            for i, it in enumerate(keyed):
                table.cell(i % rows, i // rows).text = f"{it.number}. {answer_of(it)}"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_xlsx(s: AiBrainSet, items: list[AiBrainSetItem]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    ws = wb.active
    ws.title = "Suallar"
    ws.append(XLSX_HEAD)
    titles = section_titles(s)
    for it in items:
        choices = {c["key"]: c.get("text", "") for c in (it.options or {}).get("choices") or []}
        ws.append(
            [
                it.id, it.number, titles.get(it.section, it.section), QTYPE_LABELS[qkind(it)], it.topic_title or "", it.source_page,
                LEVEL_LABELS.get(it.target, it.target), round(it.difficulty) if it.difficulty is not None else None, it.bloom,
                ORIGIN_LABELS.get(it.origin, it.origin), it.status, it.stem or "", *(choices.get(k, "") for k in KEYS),
                answer_of(it) if it.qtype != "tf" else (it.options or {}).get("correct_key", ""), it.explanation or "",
            ]
        )
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = {"A": 6, "B": 5, "C": 16, "D": 11, "E": 28, "L": 60, "R": 10, "S": 50}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for col in "MNOPQ":
        ws.column_dimensions[col].width = 22
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "C2"

    key = wb.create_sheet("Cavab açarı")
    key.append(["№", "Cavab"])
    for it in items:
        if it.qtype != "essay":
            key.append([it.number, (it.options or {}).get("correct_key", "")])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def parse_xlsx(data: bytes) -> list[dict]:
    """«Suallar» vərəqindən id üzrə düzəlişlər: sual, variantlar, cavab, izah."""
    from openpyxl import load_workbook

    wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    ws = wb["Suallar"] if "Suallar" in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    head = [str(h or "").strip() for h in next(rows, [])]
    idx = {h: i for i, h in enumerate(head)}
    if "id" not in idx or "Sual" not in idx:
        raise ValueError("Bu fayl dəstin Excel ixracı deyil: «id» və «Sual» sütunları tapılmadı")
    out = []
    for row in rows:
        try:
            item_id = int(row[idx["id"]])
        except (TypeError, ValueError, IndexError):
            continue

        def cell(name: str) -> str | None:
            i = idx.get(name)
            if i is None or i >= len(row):
                return None
            v = row[i]
            return None if v is None else str(v).strip()

        out.append(
            {
                "id": item_id,
                "stem": cell("Sual"),
                "choices": {k: cell(k) for k in KEYS},
                "answer": cell("Cavab"),
                "explanation": cell("İzah"),
            }
        )
    return out
