"""Printable admit ticket PDF (Azerbaijani-capable fonts)."""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Student, TicketOrder, TicketOrderStatus, User
from app.services.admit_card import AdmitCard, _qr_png, load_admit_card
from app.services.pdf_fonts import register_pdf_fonts

_TEAL = (0.05, 0.37, 0.36)
_INK = (0.08, 0.09, 0.09)
_MUTED = (0.4, 0.43, 0.43)


async def build_admit_pdf_bytes(
    db: AsyncSession,
    *,
    user: User,
    order_id: int,
) -> bytes:
    student = None
    if user.linked_student_id:
        student = await db.get(Student, user.linked_student_id)

    ownership = [TicketOrder.buyer_email == user.email]
    if student:
        ownership.append(TicketOrder.student_id == student.id)

    order = await db.scalar(select(TicketOrder).where(TicketOrder.id == order_id, or_(*ownership)))
    if order is None:
        raise LookupError("Bilet tapılmadı")
    if order.status != TicketOrderStatus.CONFIRMED:
        raise PermissionError("Yalnız təsdiqlənmiş biletlər çap oluna bilər")
    return render_ticket(await load_admit_card(db, order_id))


def render_ticket(card: AdmitCard) -> bytes:
    font, bold = register_pdf_fonts()
    buf = io.BytesIO()
    w, h = A5
    c = canvas.Canvas(buf, pagesize=A5)
    left, right = 12 * mm, w - 12 * mm
    width = right - left

    def fit(text: str, face: str, size: float, limit: float) -> str:
        text = (text or "").strip()
        if stringWidth(text, face, size) <= limit:
            return text
        while text and stringWidth(text + "…", face, size) > limit:
            text = text[:-1]
        return text.rstrip() + "…"

    def text(x, y, value, size=10, face=font, color=_INK, center=False):
        c.setFont(face, size)
        c.setFillColorRGB(*color)
        (c.drawCentredString if center else c.drawString)(x, y, value)

    c.setFillColorRGB(*_TEAL)
    c.rect(0, h - 30 * mm, w, 30 * mm, stroke=0, fill=1)
    x = left
    if card.logo:
        try:
            logo = ImageReader(io.BytesIO(card.logo))
            c.setFillColorRGB(1, 1, 1)
            c.roundRect(left, h - 25 * mm, 20 * mm, 20 * mm, 3 * mm, stroke=0, fill=1)
            c.drawImage(logo, left + 1.5 * mm, h - 23.5 * mm, 17 * mm, 17 * mm, preserveAspectRatio=True, anchor="c", mask="auto")
            x = left + 25 * mm
        except Exception:
            pass
    text(x, h - 13 * mm, fit(card.course_name, bold, 15, right - x), 15, bold, (1, 1, 1))
    text(x, h - 20 * mm, "İmtahan giriş bileti", 10, font, (0.85, 0.95, 0.94))

    y = h - 41 * mm
    for line in simpleSplit(card.exam_title or "İmtahan", bold, 13, width)[:2]:
        text(left, y, line, 13, bold)
        y -= 6 * mm
    y -= 2 * mm

    rows = [
        ("Ad soyad", card.student_name),
        ("İş nömrəsi", card.work_number),
        ("Sinif", card.grade_label),
        ("Bölmə", card.section_label),
        ("Tarix və saat", card.exam_date),
        ("Ünvan", card.exam_place),
    ]
    for label, value in rows:
        if not value:
            continue
        text(left, y, label, 9.5, font, _MUTED)
        for line in simpleSplit(value, bold, 10.5, width - 32 * mm)[: 2 if label == "Ünvan" else 1]:
            text(left + 32 * mm, y, fit(line, bold, 10.5, width - 32 * mm), 10.5, bold)
            y -= 5 * mm
        y -= 1.5 * mm

    y -= 1 * mm
    if card.room_name:
        box_w, box_h = (width - 4 * mm) / 2, 22 * mm
        for i, (label, value) in enumerate((("OTAQ", card.room_name), ("YER", str(card.seat_number)))):
            bx = left + i * (box_w + 4 * mm)
            c.setFillColorRGB(0.9, 0.96, 0.95)
            c.roundRect(bx, y - box_h, box_w, box_h, 3 * mm, stroke=0, fill=1)
            text(bx + box_w / 2, y - 6.5 * mm, label, 9, bold, _MUTED, center=True)
            size = 26
            while size > 11 and stringWidth(value, bold, size) > box_w - 6 * mm:
                size -= 1
            text(bx + box_w / 2, y - 17 * mm, fit(value, bold, size, box_w - 6 * mm), size, bold, _TEAL, center=True)
        y -= box_h + 4 * mm

    qr = min(46 * mm, y - 24 * mm)
    c.drawImage(ImageReader(io.BytesIO(_qr_png(card.qr_url))), (w - qr) / 2, 22 * mm, qr, qr)
    text(w / 2, 15 * mm, "İmtahana 15 dəqiqə əvvəl gəlin və bu bileti göstərin.", 9.5, bold, _INK, center=True)
    text(w / 2, 10 * mm, f"Bilet № {card.order_id} · Təsdiqlənib", 8.5, font, _MUTED, center=True)

    c.showPage()
    c.save()
    return buf.getvalue()


def admit_pdf_to_jpg(pdf: bytes) -> bytes:
    import fitz

    with fitz.open(stream=pdf, filetype="pdf") as doc:
        return doc[0].get_pixmap(dpi=200, alpha=False).tobytes("jpeg", jpg_quality=92)
