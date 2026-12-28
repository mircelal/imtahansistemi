"""İmtahan giriş bileti: PDF, JPG və skan ilə təsdiq tokeni."""

from __future__ import annotations

import hashlib
import hmac
import io
from dataclasses import dataclass

import qrcode
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A5
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import Course, Exam, ExamTicket, Student, TicketOrder, User
from app.services.pdf_fonts import _font_paths, register_pdf_fonts
from app.services.public_app_url import resolve_public_app_base
from app.services.storage import StorageService
from app.services.ticket_event import ticket_sitting
from app.services.ticket_helpers import detect_foreign_language, sale_grade_level, sale_language_section

_EXAM = {
    "sinif_1_8": "1–8 sinif",
    "monitorinq_4": "4 monitorinq",
    "monitorinq_6": "6 monitorinq",
    "buraxilis": "Buraxılış",
    "blok": "Blok",
}
_LANG = {"ingilis": "İngilis", "alman": "Alman", "fransiz": "Fransız", "rus": "Rus"}
_SECTION = {"az": "Azərbaycan", "rus": "Rus"}
_BLOCK = {"1": "1-ci blok", "2": "2-ci blok", "3": "3-cü blok", "4": "4-cü blok"}
_SUB = {"informatika": "İnformatika", "cografiya": "Coğrafiya"}


def admit_token(order_id: int) -> str:
    secret = get_settings().secret_key.encode()
    sig = hmac.new(secret, f"admit:{order_id}".encode(), hashlib.sha256).hexdigest()[:20]
    return f"{order_id}.{sig}"


def parse_admit_token(token: str) -> int:
    raw = (token or "").strip()
    order_s, _, sig = raw.partition(".")
    if not order_s.isdigit() or not sig:
        raise ValueError("Bilet kodu yanlışdır")
    order_id = int(order_s)
    expect = admit_token(order_id).split(".", 1)[1]
    if not hmac.compare_digest(sig, expect):
        raise ValueError("Bilet kodu yanlışdır")
    return order_id


def admit_page_url(order_id: int) -> str:
    return f"{resolve_public_app_base()}/bilet/{admit_token(order_id)}"


def _grade_label(n: int | None) -> str | None:
    if n is None:
        return None
    suffix = {3: "cü", 4: "cü", 6: "cı", 9: "cu", 10: "cu"}.get(int(n), "ci")
    return f"{int(n)}-{suffix} sinif"


@dataclass
class AdmitCard:
    order_id: int
    course_name: str
    course_address: str | None
    course_phone: str | None
    logo: bytes | None
    student_name: str
    fin_code: str | None
    grade_label: str | None
    section_label: str | None
    foreign_language_label: str | None
    exam_type_label: str | None
    block_label: str | None
    subblock_label: str | None
    exam_title: str | None
    sitting: str | None
    checked_in: bool
    status: str
    qr_url: str
    course_id: int
    buyer_phone: str | None
    buyer_email: str | None
    price_label: str | None
    created_label: str | None
    ticket_title: str | None
    work_number: str | None = None

    def rows(self) -> list[tuple[str, str]]:
        items = [
            ("FIN", self.fin_code),
            ("İş nömrəsi", self.work_number),
            ("Ad soyad", self.student_name),
            ("Sinif", self.grade_label),
            ("Bölmə", self.section_label),
            ("Xarici dil", self.foreign_language_label),
            ("İmtahan növü", self.exam_type_label),
            ("Blok", self.block_label),
            ("Alt blok", self.subblock_label),
        ]
        return [(k, v) for k, v in items if v]


def card_from_joined(
    order: TicketOrder,
    ticket: ExamTicket,
    exam: Exam | None,
    student: Student | None,
    course: Course,
    account: User | None,
) -> AdmitCard:
    fin = account.fin_code if account and account.fin_code else None
    grade_n = sale_grade_level(student, exam)
    section = order.language_section or sale_language_section(student, exam)
    foreign = (order.foreign_language or (student.foreign_language if student else None) or "").lower()
    exam_type = order.sale_exam_type or (exam.exam_category if exam else None)
    block = _BLOCK.get(order.sale_block or "") if order.sale_exam_type == "blok" else None
    sub = _SUB.get(order.sale_subblock or "") if order.sale_exam_type == "blok" else None
    sitting_at, venue, city = ticket_sitting(ticket, exam)
    sitting_bits = []
    if sitting_at:
        sitting_bits.append(sitting_at.strftime("%d.%m.%Y %H:%M"))
    place = " · ".join(x for x in (venue, city) if x)
    if place:
        sitting_bits.append(place)
    price = None
    if order.unit_price_amount is not None:
        price = f"{float(order.unit_price_amount):.2f} {order.currency or 'AZN'}"
    created = order.created_at.strftime("%d.%m.%Y %H:%M") if order.created_at else None
    return AdmitCard(
        order_id=order.id,
        course_name=course.name,
        course_address=course.address,
        course_phone=course.phone,
        logo=_logo_bytes(course),
        student_name=(student.full_name if student else None) or order.buyer_name,
        fin_code=fin,
        grade_label=_grade_label(grade_n),
        section_label=_SECTION.get((section or "").lower()) or (section or None),
        foreign_language_label=_LANG.get(foreign) or (detect_foreign_language(exam) if not foreign else foreign),
        exam_type_label=_EXAM.get(exam_type or "") or exam_type,
        block_label=block,
        subblock_label=sub,
        exam_title=(exam.title if exam else None) or ticket.title,
        sitting=" · ".join(sitting_bits) or None,
        checked_in=order.checked_in_at is not None,
        status=order.status.value if hasattr(order.status, "value") else str(order.status),
        qr_url=admit_page_url(order.id),
        course_id=course.id,
        buyer_phone=order.buyer_phone,
        buyer_email=order.buyer_email,
        price_label=price,
        created_label=created,
        ticket_title=ticket.title,
        work_number=(student.student_number if student else None) or None,
    )


async def load_admit_card(db: AsyncSession, order_id: int) -> AdmitCard:
    row = (
        await db.execute(
            select(TicketOrder, ExamTicket, Exam, Student, Course, User)
            .join(ExamTicket, TicketOrder.ticket_id == ExamTicket.id)
            .join(Course, ExamTicket.course_id == Course.id)
            .outerjoin(Exam, ExamTicket.exam_id == Exam.id)
            .outerjoin(Student, TicketOrder.student_id == Student.id)
            .outerjoin(User, User.linked_student_id == Student.id)
            .where(TicketOrder.id == order_id)
        )
    ).first()
    if row is None:
        raise LookupError("Bilet tapılmadı")
    order, ticket, exam, student, course, account = row
    return card_from_joined(order, ticket, exam, student, course, account)


def _logo_bytes(course: Course) -> bytes | None:
    if not course.logo_object_key:
        return None
    try:
        return StorageService().get_bytes(get_settings().minio_bucket_uploads, course.logo_object_key)
    except Exception:
        return None


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    reg, bld = _font_paths()
    path = (bld if bold else reg) or reg
    if path:
        try:
            return ImageFont.truetype(path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def _qr_png(payload: str, box: int = 8) -> bytes:
    img = qrcode.make(payload, box_size=box, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, width: int) -> list[str]:
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for word in words[1:]:
        trial = f"{cur} {word}"
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def render_admit_jpeg(card: AdmitCard) -> bytes:
    w, h = 900, 1280
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_f = _font(34, True)
    name_f = _font(26, True)
    label_f = _font(18)
    value_f = _font(24, True)
    small_f = _font(18)
    y = 36
    if card.logo:
        try:
            logo = Image.open(io.BytesIO(card.logo)).convert("RGBA")
            logo.thumbnail((96, 96))
            bg = Image.new("RGB", logo.size, "white")
            bg.paste(logo, mask=logo.split()[-1])
            img.paste(bg, (36, y))
        except Exception:
            pass
    draw.text((150, y + 8), card.course_name, fill="#111111", font=title_f)
    y += 110
    for line in (card.course_address, card.course_phone):
        if not line:
            continue
        for part in _wrap(draw, line, small_f, w - 72):
            draw.text((36, y), part, fill="#555555", font=small_f)
            y += 26
    y += 8
    draw.line((36, y, w - 36, y), fill="#e5e5ea", width=2)
    y += 22
    draw.text((36, y), "İmtahan giriş bileti", fill="#007aff", font=name_f)
    y += 40
    if card.exam_title:
        for part in _wrap(draw, card.exam_title, value_f, w - 72):
            draw.text((36, y), part, fill="#111111", font=value_f)
            y += 32
    if card.sitting:
        draw.text((36, y), card.sitting, fill="#555555", font=small_f)
        y += 32
    y += 8
    for label, value in card.rows():
        draw.text((36, y), label, fill="#6e6e73", font=label_f)
        draw.text((230, y - 2), value, fill="#111111", font=value_f)
        y += 40
    qr = Image.open(io.BytesIO(_qr_png(card.qr_url))).convert("RGB")
    qr = qr.resize((280, 280))
    img.paste(qr, ((w - 280) // 2, min(y + 16, h - 360)))
    foot = "Bu bileti imtahana gətirin. QR oxunanda iştirak təsdiqlənir."
    draw.text((36, h - 48), foot, fill="#6e6e73", font=small_f)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    return out.getvalue()


def render_admit_pdf(card: AdmitCard) -> bytes:
    font, font_b = register_pdf_fonts()
    buf = io.BytesIO()
    w, h = A5
    c = canvas.Canvas(buf, pagesize=A5)
    c.setStrokeColorRGB(0.0, 0.48, 1)
    c.setLineWidth(1.5)
    c.roundRect(8 * mm, 8 * mm, w - 16 * mm, h - 16 * mm, 4 * mm)
    y = h - 18 * mm
    if card.logo:
        try:
            c.drawImage(ImageReader(io.BytesIO(card.logo)), 14 * mm, y - 16 * mm, 16 * mm, 16 * mm, preserveAspectRatio=True, mask="auto")
        except Exception:
            pass
    c.setFillColorRGB(0.07, 0.07, 0.07)
    c.setFont(font_b, 13)
    c.drawString(34 * mm, y - 6 * mm, _clip(card.course_name, 32))
    c.setFont(font, 9)
    c.setFillColorRGB(0.33, 0.33, 0.35)
    meta = " · ".join(x for x in (card.course_address, card.course_phone) if x)
    c.drawString(34 * mm, y - 12 * mm, _clip(meta, 52))
    y -= 24 * mm
    c.setFillColorRGB(0.0, 0.48, 1)
    c.setFont(font_b, 12)
    c.drawString(14 * mm, y, "İmtahan giriş bileti")
    y -= 7 * mm
    c.setFillColorRGB(0.07, 0.07, 0.07)
    c.setFont(font_b, 11)
    c.drawString(14 * mm, y, _clip(card.exam_title or "", 48))
    if card.sitting:
        y -= 5 * mm
        c.setFont(font, 9)
        c.setFillColorRGB(0.33, 0.33, 0.35)
        c.drawString(14 * mm, y, _clip(card.sitting, 52))
    y -= 8 * mm
    for label, value in card.rows():
        c.setFont(font, 9)
        c.setFillColorRGB(0.43, 0.43, 0.45)
        c.drawString(14 * mm, y, label)
        c.setFont(font_b, 11)
        c.setFillColorRGB(0.07, 0.07, 0.07)
        c.drawString(42 * mm, y, _clip(value, 36))
        y -= 6.5 * mm
    qr = ImageReader(io.BytesIO(_qr_png(card.qr_url, box=6)))
    size = 42 * mm
    c.drawImage(qr, (w - size) / 2, 18 * mm, size, size, preserveAspectRatio=True, mask="auto")
    c.setFont(font, 8)
    c.setFillColorRGB(0.33, 0.33, 0.35)
    c.drawCentredString(w / 2, 12 * mm, "Bu bileti imtahana gətirin. QR oxunanda iştirak təsdiqlənir.")
    c.showPage()
    c.save()
    return buf.getvalue()


def _clip(text: str, n: int) -> str:
    t = (text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"
