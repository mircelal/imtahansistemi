"""Sertifikat PDF-i (A4 üfüqi). Proqramın seçdiyi sahələr; fon şəkli varsa çərçivə/başlıq çəkilmir."""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services.pdf_fonts import register_pdf_fonts

C_GREEN = colors.HexColor("#16855a")
C_GREEN_DK = colors.HexColor("#0f5e40")
C_GOLD = colors.HexColor("#c9a227")
C_INK = colors.HexColor("#1d1d1f")
C_MUTED = colors.HexColor("#6e6e73")
TIER_LABELS = {"gold": "I YER", "silver": "II YER", "bronze": "III YER"}
TIER_COLORS = {"gold": "#c9a227", "silver": "#8e9aa6", "bronze": "#b0703c"}


@dataclass
class CertificateView:
    code: str
    student_name: str
    grade_level: int | None
    exam_title: str
    score: float | None
    max_score: float | None
    percent: float | None
    issued_on: str
    verify_url: str
    rank: int | None = None
    participants: int | None = None
    tier: str | None = None
    revoked: bool = False
    title: str = "SERTİFİKAT"
    subtitle: str | None = None
    body_text: str | None = None
    signer_name: str | None = None
    signer_title: str | None = None
    fields: list[str] = field(default_factory=list)
    issuer_name: str = ""
    logo: bytes | None = None
    background: bytes | None = None


def _num(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:.0f}" if abs(v - round(v)) < 1e-6 else f"{v:.2f}".rstrip("0").rstrip(".")


def _qr(data: str) -> ImageReader:
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=1)
    q.add_data(data)
    q.make(fit=True)
    buf = BytesIO()
    q.make_image(fill_color="black", back_color="white").save(buf, "PNG")
    buf.seek(0)
    return ImageReader(buf)


def _fit(c: canvas.Canvas, text: str, font: str, size: float, max_w: float) -> float:
    while size > 9 and c.stringWidth(text, font, size) > max_w:
        size -= 1
    return size


def _frame(c: canvas.Canvas, pw: float, ph: float) -> None:
    c.setFillColor(colors.HexColor("#fbfaf5"))
    c.rect(0, 0, pw, ph, fill=1, stroke=0)
    c.setStrokeColor(C_GREEN)
    c.setLineWidth(6)
    c.rect(10 * mm, 10 * mm, pw - 20 * mm, ph - 20 * mm, fill=0, stroke=1)
    c.setStrokeColor(C_GOLD)
    c.setLineWidth(1.2)
    c.rect(14 * mm, 14 * mm, pw - 28 * mm, ph - 28 * mm, fill=0, stroke=1)
    c.setFillColor(C_GREEN)
    for x, y in ((14, 14), (pw / mm - 14, 14), (14, ph / mm - 14), (pw / mm - 14, ph / mm - 14)):
        c.circle(x * mm, y * mm, 2.2 * mm, fill=1, stroke=0)


def _result_line(v: CertificateView) -> str:
    f = set(v.fields)
    parts: list[str] = []
    if "score" in f and v.score is not None:
        parts.append(f"{_num(v.score)} / {_num(v.max_score)} bal")
    if "percent" in f and v.percent is not None:
        parts.append(f"{_num(v.percent)}%")
    if "rank" in f and v.rank is not None:
        parts.append(f"{v.rank}-ci yer" + (f" ({v.participants} iştirakçı arasında)" if v.participants else ""))
    return " · ".join(parts)


def render_certificate_pdf(v: CertificateView) -> bytes:
    font, font_b = register_pdf_fonts()
    f = set(v.fields)
    buf = BytesIO()
    pw, ph = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(pw, ph))
    c.setTitle(f"Sertifikat {v.code}")
    cx = pw / 2

    if v.background:
        c.drawImage(ImageReader(BytesIO(v.background)), 0, 0, pw, ph, preserveAspectRatio=False, mask="auto")
    else:
        _frame(c, pw, ph)
        top = ph - 30 * mm
        if v.logo:
            try:
                c.drawImage(ImageReader(BytesIO(v.logo)), cx - 9 * mm, top - 8 * mm, 18 * mm, 18 * mm,
                            preserveAspectRatio=True, mask="auto")
                top -= 14 * mm
            except Exception:  # noqa: BLE001
                pass
        if v.issuer_name:
            c.setFont(font_b, 12)
            c.setFillColor(C_GREEN_DK)
            c.drawCentredString(cx, top, v.issuer_name)
        c.setFont(font_b, _fit(c, v.title, font_b, 40, pw - 60 * mm))
        c.setFillColor(C_GREEN)
        c.drawCentredString(cx, ph - 68 * mm, v.title)
        sub = TIER_LABELS.get(v.tier or "") or v.subtitle
        if sub:
            c.setFont(font_b if v.tier else font, 14 if v.tier else 13)
            c.setFillColor(colors.HexColor(TIER_COLORS.get(v.tier or "", "#c9a227")))
            c.drawCentredString(cx, ph - 77 * mm, sub)
        c.setFont(font, 12)
        c.setFillColor(C_MUTED)
        c.drawCentredString(cx, ph - 92 * mm, "Bu sertifikat təqdim olunur:")

    name_y = ph - 108 * mm
    if "student_name" in f or not f:
        size = _fit(c, v.student_name, font_b, 30, pw - 70 * mm)
        c.setFont(font_b, size)
        c.setFillColor(C_INK)
        c.drawCentredString(cx, name_y, v.student_name)
        c.setStrokeColor(C_GOLD)
        c.setLineWidth(0.8)
        c.line(cx - 85 * mm, name_y - 4 * mm, cx + 85 * mm, name_y - 4 * mm)

    lines: list[str] = []
    if "exam" in f:
        lines.append(f"«{v.exam_title}» imtahanında")
    result = _result_line(v)
    if result:
        lines.append(result)
    lines.append(v.body_text.strip() if v.body_text and v.body_text.strip() else "uğurlu nəticə göstərdiyinə görə")
    c.setFillColor(C_INK)
    for i, t in enumerate(lines):
        c.setFont(font, _fit(c, t, font, 13, pw - 60 * mm))
        c.drawCentredString(cx, name_y - (16 + i * 7) * mm, t)

    info: list[str] = []
    if "grade" in f and v.grade_level:
        info.append(f"Sinif: {v.grade_level}")
    if "date" in f:
        info.append(f"Tarix: {v.issued_on}")
    if "code" in f:
        info.append(f"№ {v.code}")
    if info:
        c.setFont(font, 11)
        c.setFillColor(C_MUTED)
        c.drawCentredString(cx, name_y - (18 + len(lines) * 7 + 6) * mm, "     •     ".join(info))

    if v.signer_name or v.signer_title:
        sx = 50 * mm
        c.setStrokeColor(C_INK)
        c.setLineWidth(0.6)
        c.line(sx - 30 * mm, 34 * mm, sx + 30 * mm, 34 * mm)
        c.setFillColor(C_INK)
        c.setFont(font_b, 11)
        c.drawCentredString(sx, 29 * mm, v.signer_name or "")
        if v.signer_title:
            c.setFont(font, 9)
            c.setFillColor(C_MUTED)
            c.drawCentredString(sx, 24.5 * mm, v.signer_title)

    if "qr" in f:
        qs = 24 * mm
        qx, qy = pw - 22 * mm - qs, 20 * mm
        c.drawImage(_qr(v.verify_url), qx, qy, qs, qs)
        c.setFont(font, 7)
        c.setFillColor(C_MUTED)
        c.drawCentredString(qx + qs / 2, qy - 3.5 * mm, "Həqiqiliyini yoxlayın")

    if v.revoked:
        c.saveState()
        c.translate(cx, ph / 2)
        c.rotate(25)
        c.setFont(font_b, 72)
        c.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.25))
        c.drawCentredString(0, 0, "LƏĞV EDİLİB")
        c.restoreState()

    c.showPage()
    c.save()
    return buf.getvalue()
