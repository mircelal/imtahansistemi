"""İmtahan hesabatı PDF — Azərbaycan latını (DejaVu / AzSans)."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.services.pdf_fonts import register_pdf_fonts

_MARGIN_X = 18 * mm
_TOP = 18 * mm
_BOTTOM = 16 * mm
_LINE = 5.2 * mm


def _clip(text: str, max_chars: int) -> str:
    t = (text or "").replace("\n", " ").strip()
    if len(t) <= max_chars:
        return t
    return t[: max_chars - 1] + "…"


def _fmt(n: float | int | None, digits: int = 2) -> str:
    if n is None:
        return "—"
    try:
        v = float(n)
    except (TypeError, ValueError):
        return "—"
    if digits == 0:
        return str(int(round(v)))
    return f"{v:.{digits}f}"


def _pct(n: float | None) -> str:
    if n is None:
        return "—"
    return f"{float(n):.1f}%"


def build_exam_report_pdf(detail: dict[str, Any], *, include_correct_answer: bool = True) -> bytes:
    """`build_exam_report_detail` çıxışından çap üçün PDF."""
    font, font_b = register_pdf_fonts()
    exam = detail.get("exam") or {}
    summary = detail.get("summary") or {}
    items = (detail.get("item_analysis") or {}).get("items") or []
    leaderboard = detail.get("leaderboard") or []
    insights = detail.get("insights") or []
    status = detail.get("status_breakdown") or {}

    buf = BytesIO()
    page = A4
    width, height = page
    c = canvas.Canvas(buf, pagesize=page)
    y = height - _TOP

    page_no = 1

    def draw_footer() -> None:
        c.setFont(font, 8)
        c.setFillColorRGB(0.45, 0.48, 0.5)
        c.drawString(_MARGIN_X, 10 * mm, "bilgi — imtahan hesabatı")
        c.drawRightString(width - _MARGIN_X, 10 * mm, f"Səhifə {page_no}")

    def new_page() -> None:
        nonlocal y, page_no
        draw_footer()
        c.showPage()
        page_no += 1
        y = height - _TOP

    def ensure(space: float) -> None:
        nonlocal y
        if y < _BOTTOM + space:
            new_page()

    # Header
    c.setFillColorRGB(0.05, 0.37, 0.36)
    c.setFont(font_b, 16)
    c.drawString(_MARGIN_X, y, "İmtahan hesabatı")
    y -= 7 * mm
    c.setFillColorRGB(0.08, 0.09, 0.09)
    c.setFont(font_b, 12)
    title = str(exam.get("title") or f"İmtahan #{exam.get('id', '')}")
    c.drawString(_MARGIN_X, y, _clip(title, 70))
    y -= 5.5 * mm
    c.setFont(font, 9)
    c.setFillColorRGB(0.35, 0.4, 0.38)
    meta_bits = [
        f"İmtahan № {exam.get('id', '—')}",
        f"Sual: {exam.get('question_count', '—')}",
    ]
    course = exam.get("course_name")
    if course:
        meta_bits.append(str(course))
    scheduled = exam.get("scheduled_at")
    if scheduled:
        meta_bits.append(str(scheduled)[:16].replace("T", " "))
    c.drawString(_MARGIN_X, y, " · ".join(meta_bits))
    y -= 4 * mm
    c.setStrokeColorRGB(0.85, 0.88, 0.87)
    c.setLineWidth(0.6)
    c.line(_MARGIN_X, y, width - _MARGIN_X, y)
    y -= 8 * mm

    # Summary block
    c.setFillColorRGB(0.08, 0.09, 0.09)
    c.setFont(font_b, 11)
    c.drawString(_MARGIN_X, y, "Ümumi göstəricilər")
    y -= 6 * mm
    c.setFont(font, 9)
    rows = [
        ("İştirakçı", str(summary.get("participation", 0))),
        ("Skan sətri", str(summary.get("scan_rows", 0))),
        ("Orta bal", _fmt(summary.get("average"))),
        ("Median", _fmt(summary.get("median_score"))),
        ("Min / Max", f"{_fmt(summary.get('minimum'))} / {_fmt(summary.get('maximum'))}"),
        ("Std. sapma", _fmt(summary.get("std_dev"))),
        ("Orta faiz", _pct(summary.get("average_percent"))),
        ("Keçid faizi", _pct(summary.get("pass_rate"))),
    ]
    col_w = (width - 2 * _MARGIN_X) / 2
    for i in range(0, len(rows), 2):
        ensure(6 * mm)
        left = rows[i]
        c.setFillColorRGB(0.35, 0.4, 0.38)
        c.drawString(_MARGIN_X, y, f"{left[0]}:")
        c.setFillColorRGB(0.08, 0.09, 0.09)
        c.drawString(_MARGIN_X + 32 * mm, y, left[1])
        if i + 1 < len(rows):
            right = rows[i + 1]
            c.setFillColorRGB(0.35, 0.4, 0.38)
            c.drawString(_MARGIN_X + col_w, y, f"{right[0]}:")
            c.setFillColorRGB(0.08, 0.09, 0.09)
            c.drawString(_MARGIN_X + col_w + 32 * mm, y, right[1])
        y -= _LINE

    if status:
        y -= 2 * mm
        ensure(8 * mm)
        c.setFillColorRGB(0.35, 0.4, 0.38)
        c.setFont(font, 9)
        status_line = "Status: " + ", ".join(f"{k}={v}" for k, v in sorted(status.items()))
        c.drawString(_MARGIN_X, y, _clip(status_line, 95))
        y -= 7 * mm

    # Insights
    if insights:
        ensure(12 * mm)
        c.setFillColorRGB(0.08, 0.09, 0.09)
        c.setFont(font_b, 11)
        c.drawString(_MARGIN_X, y, "Qeydlər")
        y -= 5.5 * mm
        c.setFont(font, 9)
        for ins in insights[:8]:
            ensure(10 * mm)
            title_i = str(ins.get("title") or "")
            msg = str(ins.get("message") or "")
            c.setFillColorRGB(0.05, 0.37, 0.36)
            c.drawString(_MARGIN_X, y, _clip(f"• {title_i}", 90))
            y -= 4.5 * mm
            c.setFillColorRGB(0.25, 0.28, 0.3)
            c.drawString(_MARGIN_X + 3 * mm, y, _clip(msg, 95))
            y -= 5.5 * mm

    # Leaderboard
    if leaderboard:
        ensure(16 * mm)
        c.setFillColorRGB(0.08, 0.09, 0.09)
        c.setFont(font_b, 11)
        c.drawString(_MARGIN_X, y, "Ən yaxşı nəticələr (ilk 20)")
        y -= 5.5 * mm
        c.setFont(font_b, 8)
        c.setFillColorRGB(0.35, 0.4, 0.38)
        headers = [("№", 0), ("Şagird", 12 * mm), ("Kod", 95 * mm), ("Bal", 130 * mm), ("%", 155 * mm)]
        for label, dx in headers:
            c.drawString(_MARGIN_X + dx, y, label)
        y -= 1.5 * mm
        c.setStrokeColorRGB(0.85, 0.88, 0.87)
        c.line(_MARGIN_X, y, width - _MARGIN_X, y)
        y -= 4.5 * mm
        c.setFont(font, 8)
        for row in leaderboard[:20]:
            ensure(5.5 * mm)
            c.setFillColorRGB(0.08, 0.09, 0.09)
            rank = row.get("rank") or "—"
            name = _clip(str(row.get("student_full_name") or "—"), 36)
            code = _clip(str(row.get("student_number") or "—"), 14)
            score = f"{_fmt(row.get('score'))}/{_fmt(row.get('max_score'))}"
            pct = _pct(row.get("percent"))
            c.drawString(_MARGIN_X, y, str(rank))
            c.drawString(_MARGIN_X + 12 * mm, y, name)
            c.drawString(_MARGIN_X + 95 * mm, y, code)
            c.drawString(_MARGIN_X + 130 * mm, y, score)
            c.drawString(_MARGIN_X + 155 * mm, y, pct)
            y -= 4.8 * mm

    # Item analysis
    ensure(16 * mm)
    c.setFillColorRGB(0.08, 0.09, 0.09)
    c.setFont(font_b, 11)
    c.drawString(_MARGIN_X, y, "Sual analizi")
    y -= 5.5 * mm
    c.setFont(font_b, 8)
    c.setFillColorRGB(0.35, 0.4, 0.38)
    ih = [("Sual", 0), ("Düzgün", 22 * mm), ("Cəhd", 48 * mm), ("p", 72 * mm)]
    if include_correct_answer:
        ih.append(("Açar", 95 * mm))
    for label, dx in ih:
        c.drawString(_MARGIN_X + dx, y, label)
    y -= 1.5 * mm
    c.setStrokeColorRGB(0.85, 0.88, 0.87)
    c.line(_MARGIN_X, y, width - _MARGIN_X, y)
    y -= 4.5 * mm
    c.setFont(font, 8)
    for it in items:
        ensure(5.2 * mm)
        c.setFillColorRGB(0.08, 0.09, 0.09)
        qn = it.get("question_number", "—")
        c.drawString(_MARGIN_X, y, str(qn))
        c.drawString(_MARGIN_X + 22 * mm, y, str(it.get("correct_count", 0)))
        c.drawString(_MARGIN_X + 48 * mm, y, str(it.get("attempted_count", 0)))
        c.drawString(_MARGIN_X + 72 * mm, y, _fmt(it.get("difficulty_p"), 3))
        if include_correct_answer and it.get("correct_answer") is not None:
            c.drawString(_MARGIN_X + 95 * mm, y, _clip(str(it.get("correct_answer") or ""), 20))
        y -= 4.6 * mm

    draw_footer()
    c.save()
    buf.seek(0)
    return buf.read()
