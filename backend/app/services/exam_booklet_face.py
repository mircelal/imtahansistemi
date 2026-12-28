"""Bilet məlumatından A3 imtahan kitabça üzlüyü və Excel siyahısı."""

from __future__ import annotations

import io
import os

import fitz
import qrcode
from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services.admit_card import PLAY_STORE_URL, AdmitCard
from app.services.pdf_fonts import register_pdf_fonts

_STATUS = {"confirmed": "Təsdiqlənib", "pending": "Gözləyir", "cancelled": "Ləğv"}


def _background_path() -> str | None:
    base = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
    for name in ("kitabca_uzluk_bg.png", "kitabca_uzluk_bg.jpg", "kitabca_uzluk_bg.jpeg"):
        path = os.path.join(base, name)
        if os.path.isfile(path):
            return path
    return None


def _qr_reader() -> ImageReader:
    img = qrcode.make(PLAY_STORE_URL, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _cover_rows(card: AdmitCard) -> list[tuple[str, str]]:
    items = [
        ("Ad soyad", card.student_name),
        ("FIN", card.fin_code),
        ("Sinif", card.grade_label),
        ("Bölmə", card.section_label),
        ("Xarici dil", card.foreign_language_label),
        ("İmtahan növü", card.exam_type_label),
        ("Blok", card.block_label),
        ("Alt blok", card.subblock_label),
        ("İmtahan", card.exam_title),
        ("Vaxt", card.sitting),
        ("Kurs", card.course_name),
        ("Ünvan", card.course_address),
        ("Telefon", card.course_phone),
    ]
    return [(k, v) for k, v in items if v]


async def load_cover_backgrounds(db, cards: list[AdmitCard]) -> dict[int, bytes]:
    """Kursların yüklədiyi üzlük fonları; yükləməyənlər üçün açar olmur (standart fon)."""
    from sqlalchemy import select

    from app.config import get_settings
    from app.models.entities import Course
    from app.services.storage import StorageService

    ids = {c.course_id for c in cards}
    rows = (await db.execute(select(Course.id, Course.booklet_bg_object_key).where(Course.id.in_(ids or {-1})))).all()
    out: dict[int, bytes] = {}
    for cid, key in rows:
        if key:
            try:
                out[int(cid)] = StorageService().get_bytes(get_settings().minio_bucket_uploads, key)
            except Exception:  # noqa: BLE001
                pass
    return out


def render_covers_pdf(cards: list[AdmitCard], backgrounds: dict[int, bytes] | None = None) -> bytes:
    if not cards:
        raise ValueError("Bu filtrə uyğun bilet tapılmadı")
    regular, bold = register_pdf_fonts()
    bg = _background_path()
    qr = _qr_reader()
    page = landscape(A3)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=page)
    pw, ph = page
    for card in cards:
        custom = (backgrounds or {}).get(card.course_id)
        _draw_cover(c, card, pw, ph, regular, bold, bg, qr, custom)
        c.showPage()
    c.save()
    return buf.getvalue()


def render_cover_jpeg(card: AdmitCard, backgrounds: dict[int, bytes] | None = None) -> bytes:
    pdf = render_covers_pdf([card], backgrounds)
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        pix = doc[0].get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False)
        return pix.tobytes("jpeg")
    finally:
        doc.close()


def _draw_background(c: canvas.Canvas, path: str | io.BytesIO, pw: float, ph: float) -> None:
    reader = ImageReader(path)
    iw, ih = reader.getSize()
    scale = max(pw / float(iw), ph / float(ih))
    w, h = float(iw) * scale, float(ih) * scale
    c.saveState()
    clip = c.beginPath()
    clip.rect(0, 0, pw, ph)
    c.clipPath(clip, stroke=0, fill=0)
    c.drawImage(reader, (pw - w) / 2, (ph - h) / 2, width=w, height=h, preserveAspectRatio=True, mask="auto")
    c.restoreState()


def _draw_cover(
    c: canvas.Canvas,
    card: AdmitCard,
    pw: float,
    ph: float,
    regular: str,
    bold: str,
    bg: str | None,
    qr: ImageReader,
    custom_bg: bytes | None = None,
) -> None:
    if custom_bg:
        _draw_background(c, io.BytesIO(custom_bg), pw, ph)
    elif bg:
        _draw_background(c, bg, pw, ph)
    else:
        c.setFillColorRGB(0.90, 0.95, 0.99)
        c.rect(0, 0, pw, ph, fill=1, stroke=0)

    panel_w = 168 * mm
    panel_x = pw - 16 * mm - panel_w
    panel_bottom = 14 * mm
    panel_top = ph - 14 * mm
    c.setFillColorRGB(1, 1, 1)
    c.roundRect(panel_x, panel_bottom, panel_w, panel_top - panel_bottom, 5 * mm, fill=1, stroke=0)

    box = 36 * mm
    right = panel_x + panel_w - 8 * mm
    qx = right - box
    qy = panel_top - 10 * mm - box
    c.drawImage(qr, qx, qy, width=box, height=box, preserveAspectRatio=True, mask="auto")
    c.setFillColorRGB(0.11, 0.11, 0.12)
    c.setFont(bold, 8)
    c.drawRightString(right, qy - 5 * mm, "Şagird tətbiqi")

    from app.services.admit_card import booklet_result_url

    rbox = 30 * mm
    ry = panel_bottom + 8 * mm
    rimg = qrcode.make(booklet_result_url(card.order_id), box_size=8, border=1)
    rbuf = io.BytesIO()
    rimg.save(rbuf, format="PNG")
    rbuf.seek(0)
    c.drawImage(ImageReader(rbuf), panel_x + 8 * mm, ry, width=rbox, height=rbox, mask="auto")
    c.setFillColorRGB(0.11, 0.11, 0.12)
    c.setFont(bold, 10)
    c.drawString(panel_x + 8 * mm + rbox + 4 * mm, ry + rbox / 2 + 2 * mm, "Nəticənizi görmək üçün")
    c.setFont(regular, 9)
    c.drawString(panel_x + 8 * mm + rbox + 4 * mm, ry + rbox / 2 - 4 * mm, "QR kodu telefonla oxudun")

    c.setFont(bold, 16)
    c.drawRightString(qx - 6 * mm, panel_top - 16 * mm, "İmtahan kitabçası")
    c.setFillColorRGB(0.32, 0.32, 0.35)
    c.setFont(regular, 9)
    course = (card.course_name or "").strip()
    if course:
        c.drawRightString(qx - 6 * mm, panel_top - 22 * mm, course[:42])

    y = qy - 16 * mm
    text_right = right
    text_w = panel_w - 16 * mm
    for label, value in _cover_rows(card):
        if y < ry + rbox + 6 * mm:
            break
        shown = value.strip()
        size = 11
        line = f"{label}:  {shown}"
        while size > 8 and c.stringWidth(line, bold, size) > text_w:
            size -= 0.5
        if c.stringWidth(line, bold, size) > text_w:
            while shown and c.stringWidth(f"{label}:  {shown}…", bold, size) > text_w:
                shown = shown[:-1]
            line = f"{label}:  {shown}…"
        c.setFillColorRGB(0.11, 0.11, 0.12)
        c.setFont(bold, size)
        c.drawRightString(text_right, y, line)
        y -= 8.2 * mm


def sales_excel(cards: list[AdmitCard]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Bilet alanlar"
    headers = [
        "Sifariş",
        "Tarix",
        "Kurs",
        "Ad soyad",
        "FIN",
        "Telefon",
        "E-poçt",
        "Sinif",
        "Bölmə",
        "Xarici dil",
        "İmtahan növü",
        "Blok",
        "Alt blok",
        "İmtahan",
        "Bilet",
        "Vaxt və məkan",
        "Ünvan",
        "Kurs telefonu",
        "Qiymət",
        "Status",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for card in cards:
        ws.append(
            [
                card.order_id,
                card.created_label or "",
                card.course_name,
                card.student_name,
                card.fin_code or "",
                card.buyer_phone or "",
                card.buyer_email or "",
                card.grade_label or "",
                card.section_label or "",
                card.foreign_language_label or "",
                card.exam_type_label or "",
                card.block_label or "",
                card.subblock_label or "",
                card.exam_title or "",
                card.ticket_title or "",
                card.sitting or "",
                card.course_address or "",
                card.course_phone or "",
                card.price_label or "",
                _STATUS.get(card.status, card.status),
            ]
        )
    for column in ws.columns:
        letter = column[0].column_letter
        width = max(len(str(cell.value or "")) for cell in column)
        ws.column_dimensions[letter].width = min(max(width + 2, 12), 36)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
