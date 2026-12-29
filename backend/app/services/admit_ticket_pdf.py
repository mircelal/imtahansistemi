"""Printable admit ticket PDF (Azerbaijani-capable fonts)."""

from __future__ import annotations

import io
from datetime import datetime

import qrcode
from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, Student, TicketOrder, TicketOrderStatus, User
from app.services.pdf_fonts import register_pdf_fonts
from app.services.ticket_event import ticket_sitting


async def build_admit_pdf_bytes(
    db: AsyncSession,
    *,
    user: User,
    order_id: int,
) -> bytes:
    student = None
    if user.linked_student_id:
        student = await db.get(Student, user.linked_student_id)

    filters = [TicketOrder.id == order_id]
    ownership = [TicketOrder.buyer_email == user.email]
    if student:
        ownership.append(TicketOrder.student_id == student.id)

    row = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam, Student)
            .join(ExamTicket, TicketOrder.ticket_id == ExamTicket.id)
            .outerjoin(Exam, ExamTicket.exam_id == Exam.id)
            .outerjoin(Student, TicketOrder.student_id == Student.id)
            .where(*filters)
            .where(or_(*ownership))
        )
    ).first()
    if row is None:
        raise LookupError("Bilet tapılmadı")

    order, ticket, exam, st = row
    if order.status != TicketOrderStatus.CONFIRMED:
        raise PermissionError("Yalnız təsdiqlənmiş biletlər çap oluna bilər")

    sitting_at, sitting_venue, sitting_city = ticket_sitting(ticket, exam)

    st_id = st.id if st else (student.id if student else 0)
    st_num = (st.student_number if st else None) or "—"
    st_name = (st.full_name if st else None) or order.buyer_name or user.full_name
    exam_id = exam.id if exam else (ticket.exam_id or 0)
    qr_payload = f"IMT|{order.id}|{st_id}|{exam_id}|{st_num}"

    font, font_b = register_pdf_fonts()
    buf = io.BytesIO()
    w, h = A5
    c = canvas.Canvas(buf, pagesize=A5)

    # Frame
    c.setStrokeColorRGB(0.05, 0.37, 0.36)
    c.setLineWidth(2)
    c.roundRect(10 * mm, 10 * mm, w - 20 * mm, h - 20 * mm, 6 * mm)

    c.setFillColorRGB(0.05, 0.37, 0.36)
    c.setFont(font_b, 14)
    c.drawString(16 * mm, h - 22 * mm, "İMTAHAN GİRİŞ BİLETİ")
    c.setFont(font, 9)
    c.setFillColorRGB(0.35, 0.4, 0.38)
    c.drawString(16 * mm, h - 28 * mm, "Çap olunmuş bilet — telefonsuz da qəbul edilir")

    c.setFillColorRGB(0.08, 0.09, 0.09)
    c.setFont(font_b, 12)
    title = (exam.title if exam else ticket.title) or "İmtahan"
    c.drawString(16 * mm, h - 40 * mm, _clip(title, 42))

    y = h - 50 * mm
    c.setFont(font, 10)
    lines = [
        f"Şagird: {st_name}",
        f"Kod: {st_num}",
        f"Sifariş №: {order.id}",
        f"Status: Təsdiqlənib",
    ]
    course = await db.get(Course, ticket.course_id)
    if course is not None and course.name:
        lines.append(f"Kurs: {course.name}")
    if sitting_at:
        lines.append(f"Tarix: {sitting_at.strftime('%d.%m.%Y %H:%M')}")
    place = " · ".join(x for x in [sitting_venue, sitting_city] if x)
    if place:
        lines.append(f"Məkan: {place}")
    for line in lines:
        c.drawString(16 * mm, y, _clip(line, 55))
        y -= 6 * mm

    # QR
    qr_img = qrcode.make(qr_payload)
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format="PNG")
    qr_buf.seek(0)
    from reportlab.lib.utils import ImageReader

    qr_size = 42 * mm
    c.drawImage(
        ImageReader(qr_buf),
        (w - qr_size) / 2,
        28 * mm,
        qr_size,
        qr_size,
        preserveAspectRatio=True,
        mask="auto",
    )
    c.setFont(font, 8)
    c.setFillColorRGB(0.35, 0.4, 0.38)
    c.drawCentredString(w / 2, 22 * mm, "Zal girişində QR-ı göstərin və ya skan etdirin")
    c.setFont(font, 7)
    c.drawCentredString(w / 2, 16 * mm, f"Çap: {datetime.utcnow().strftime('%d.%m.%Y %H:%M')} UTC · {qr_payload}")

    c.showPage()
    c.save()
    return buf.getvalue()


def admit_pdf_to_jpg(pdf: bytes) -> bytes:
    import fitz

    with fitz.open(stream=pdf, filetype="pdf") as doc:
        return doc[0].get_pixmap(dpi=200, alpha=False).tobytes("jpeg", jpg_quality=92)


def _clip(text: str, n: int) -> str:
    t = (text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"
