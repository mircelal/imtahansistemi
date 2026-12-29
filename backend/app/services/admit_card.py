"""İmtahan giriş bileti: PDF, JPG və skan ilə təsdiq tokeni."""

from __future__ import annotations

import asyncio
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
from app.security import verify_password
from app.services.pdf_fonts import _font_paths, register_pdf_fonts
from app.services.public_app_url import resolve_public_app_base
from app.services.storage import StorageService
from app.services.ticket_event import ticket_sitting
from app.services.ticket_helpers import detect_foreign_language, sale_grade_level, sale_language_section

PLAY_STORE_URL = "https://play.google.com/store/apps/details?id=az.imtahansistemi.student_app&hl=tr"

_EXAM = {
    "sinif_1_8": "1–8 sinif",
    "monitorinq_4": "4 monitorinq",
    "monitorinq_6": "6 monitorinq",
    "buraxilis": "Buraxılış",
    "blok": "Blok",
    "sinif": "Sinif imtahanı",
    "qebul": "Qəbul",
    "custom": "Sərbəst",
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


def booklet_result_token(order_id: int) -> str:
    """Kitabça QR-i üçün ayrıca imza: giriş bileti tokeni nəticə açmır, əksi də."""
    secret = get_settings().secret_key.encode()
    sig = hmac.new(secret, f"booklet-result:{order_id}".encode(), hashlib.sha256).hexdigest()[:20]
    return f"{order_id}.{sig}"


def parse_booklet_result_token(token: str) -> int:
    order_s, _, sig = (token or "").strip().partition(".")
    if not order_s.isdigit() or not sig:
        raise ValueError("Kitabça kodu yanlışdır")
    expect = booklet_result_token(int(order_s)).split(".", 1)[1]
    if not hmac.compare_digest(sig, expect):
        raise ValueError("Kitabça kodu yanlışdır")
    return int(order_s)


def booklet_result_url(order_id: int) -> str:
    return f"{resolve_public_app_base()}/neticem/{booklet_result_token(order_id)}"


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
    app_password: str | None = None
    course_description: str | None = None
    course_email: str | None = None
    exam_date: str | None = None
    exam_place: str | None = None
    room_name: str | None = None
    seat_number: int | None = None
    exam_type_code: str | None = None

    @property
    def seat_label(self) -> str | None:
        return f"Otaq {self.room_name}, yer {self.seat_number}" if self.room_name else None

    def rows(self) -> list[tuple[str, str]]:
        items = [
            ("Yer", self.seat_label),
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
    from app.services.datetime_utils import to_baku

    sitting_at, venue, city = ticket_sitting(ticket, exam)
    sitting_at = to_baku(sitting_at)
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
    card = AdmitCard(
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
        exam_type_code=exam_type,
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
        course_description=(course.description or "").strip() or None,
        course_email=(course.email or "").strip() or None,
        exam_date=sitting_at.strftime("%d.%m.%Y %H:%M") if sitting_at else None,
        exam_place=" · ".join(x for x in (venue, city) if x) or (course.address or None),
    )
    if account is not None and account.fin_code and card.work_number and account.password_hash:
        same = verify_password(card.work_number, account.password_hash)
        card.app_password = card.work_number if same else "öz şifrəniz"
    return card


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
    card = card_from_joined(order, ticket, exam, student, course, account)
    await fill_card_details(db, [card])
    return card


async def fill_card_details(db: AsyncSession, cards: list[AdmitCard]) -> list[AdmitCard]:
    """Otaq, yer və imtahan növünün tam adı."""
    from app.models.entities import ExamType
    from app.services.seating import seats_for

    if not cards:
        return cards
    seats = await seats_for(db, [c.order_id for c in cards])
    codes = {c.exam_type_code for c in cards if c.exam_type_code and c.exam_type_code not in _EXAM}
    labels = {}
    if codes:
        labels = dict((await db.execute(select(ExamType.slug, ExamType.label).where(ExamType.slug.in_(codes)))).all())
    for card in cards:
        card.room_name, card.seat_number = seats.get(card.order_id, (None, None))
        card.exam_type_label = labels.get(card.exam_type_code) or card.exam_type_label
    return cards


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
    img = Image.new("RGB", (w, 1800), "white")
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

    def qr_at(payload: str, size: int, x: int, top: int, caption: str) -> int:
        img.paste(Image.open(io.BytesIO(_qr_png(payload))).convert("RGB").resize((size, size)), (x, top))
        draw.text((x + size // 2, top + size + 8), caption, fill="#555555", font=small_f, anchor="ma")
        return top + size + 34

    q1, q2 = 220, 240
    qr_bottom = qr_at(card.qr_url, q1, w - 36 - q1, y, "İştirak QR")
    for label, value in card.rows():
        draw.text((36, y), label, fill="#6e6e73", font=label_f)
        draw.text((210, y - 2), _clip(value, 26), fill="#111111", font=value_f)
        y += 40
    y = max(y, qr_bottom)
    creds = bool(card.fin_code and card.app_password)
    bottom = q2 + 44 + (104 if creds else 0) + 60
    app_top = max(y + 30, h - bottom)
    qr_at(PLAY_STORE_URL, q2, (w - q2) // 2, app_top, "Bilik tətbiqini yüklə")
    if creds:
        by = app_top + q2 + 44
        draw.rounded_rectangle((36, by, w - 36, by + 84), radius=14, fill="#f2f6ff")
        draw.text((56, by + 10), "Tətbiqə giriş", fill="#007aff", font=label_f)
        draw.text((56, by + 38), f"FIN kodu: {card.fin_code}", fill="#111111", font=value_f)
        draw.text((w // 2 + 10, by + 38), f"Şifrə: {card.app_password}", fill="#111111", font=value_f)
    h = app_top + bottom
    img = img.crop((0, 0, w, h))
    draw = ImageDraw.Draw(img)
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
    big, small = 32 * mm, 30 * mm
    for size, x, qy, payload, caption in (
        (big, w - 14 * mm - big, y + 4 * mm - big, card.qr_url, "İştirak QR"),
        (small, (w - small) / 2, 34 * mm, PLAY_STORE_URL, "Bilik tətbiqini yüklə"),
    ):
        c.drawImage(ImageReader(io.BytesIO(_qr_png(payload, box=6))), x, qy, size, size, preserveAspectRatio=True, mask="auto")
        c.setFont(font, 8)
        c.setFillColorRGB(0.33, 0.33, 0.35)
        c.drawCentredString(x + size / 2, qy - 4 * mm, caption)
    for label, value in card.rows():
        c.setFont(font, 9)
        c.setFillColorRGB(0.43, 0.43, 0.45)
        c.drawString(14 * mm, y, label)
        c.setFont(font_b, 11)
        c.setFillColorRGB(0.07, 0.07, 0.07)
        c.drawString(42 * mm, y, _clip(value, 26))
        y -= 6.5 * mm
    if card.fin_code and card.app_password:
        c.setFillColorRGB(0.95, 0.96, 1)
        c.roundRect(14 * mm, 15.5 * mm, w - 28 * mm, 12 * mm, 2 * mm, stroke=0, fill=1)
        c.setFillColorRGB(0.0, 0.48, 1)
        c.setFont(font, 8)
        c.drawString(17 * mm, 23.5 * mm, "Tətbiqə giriş")
        c.setFillColorRGB(0.07, 0.07, 0.07)
        c.setFont(font_b, 10)
        c.drawString(17 * mm, 18 * mm, f"FIN kodu: {card.fin_code}")
        c.drawString(w / 2 + 2 * mm, 18 * mm, f"Şifrə: {_clip(card.app_password, 16)}")
    c.setFont(font, 8)
    c.setFillColorRGB(0.33, 0.33, 0.35)
    c.drawCentredString(w / 2, 11 * mm, "Bu bileti imtahana gətirin. QR oxunanda iştirak təsdiqlənir.")
    c.showPage()
    c.save()
    return buf.getvalue()


def _clip(text: str, n: int) -> str:
    t = (text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"
