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


def _qr_reader_for(url: str) -> ImageReader:
    img = qrcode.make(url, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def _wrap_lines(c: canvas.Canvas, text: str, font: str, size: float, width: float, limit: int) -> list[str]:
    lines: list[str] = []
    for para in (text or "").splitlines():
        cur = ""
        for word in para.split():
            trial = f"{cur} {word}".strip()
            if c.stringWidth(trial, font, size) <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    if len(lines) > limit:
        lines = lines[:limit]
        lines[-1] = lines[-1].rstrip("…") + "…"
    return lines


def _clip_to(c: canvas.Canvas, text: str, font: str, size: float, width: float) -> str:
    t = (text or "").strip()
    while t and c.stringWidth(t, font, size) > width:
        t = t[:-2].rstrip() + "…" if not t.endswith("…") else t[:-2] + "…"
    return t


def _panel(c: canvas.Canvas, x: float, y: float, w: float, h: float) -> None:
    """Fon naxışlı olsa da yazı oxunsun deyə yarımşəffaf ağ zolaq."""
    c.saveState()
    c.setFillColorRGB(1, 1, 1)
    c.setFillAlpha(0.78)
    c.roundRect(x, y, w, h, 3 * mm, fill=1, stroke=0)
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
    """A3 üfüqi: sol yarım arxa üz, sağ yarım ön üz. Yerlər nümunə şəklinə uyğundur."""
    from app.services.admit_card import booklet_result_url

    if custom_bg:
        _draw_background(c, io.BytesIO(custom_bg), pw, ph)
    elif bg:
        _draw_background(c, bg, pw, ph)
    else:
        c.setFillColorRGB(1, 1, 1)
        c.rect(0, 0, pw, ph, fill=1, stroke=0)

    def X(px: float) -> float:
        return pw * px / 1600

    def Y(py: float) -> float:
        return ph * (1 - py / 1131)

    ink = (0.10, 0.12, 0.18)
    cx = pw * 0.75

    # ——— Arxa üz (sol): təsvir, tətbiq QR, əlaqə ———
    half = pw / 2
    desc_w = half - 20 * mm
    desc = _wrap_lines(c, card.course_description or "", regular, 33, desc_w, 6)
    if desc:
        c.setFillColorRGB(*ink)
        c.setFont(regular, 33)
        y = ph - 16 * mm
        for line in desc:
            c.drawString(10 * mm, y, line)
            y -= 14 * mm

    qbox = 40 * mm
    qx = X(286) - qbox / 2
    qy = 108 * mm
    c.drawImage(qr, qx, qy, width=qbox, height=qbox, mask="auto")
    c.setFillColorRGB(*ink)
    if card.fin_code:
        c.setFont(regular, 24)
        cred = f"FIN: {card.fin_code}"
        if card.app_password:
            cred += f"    Şifrə: {card.app_password}"
        c.drawCentredString(qx + qbox / 2, qy - 10 * mm, cred)

    contact = [x for x in (card.course_name, card.course_address, card.course_phone, card.course_email) if x]
    if contact:
        lines = [ln for item in contact for ln in _wrap_lines(c, item, regular, 30, half - 20 * mm, 2)][:5]
        c.setFillColorRGB(*ink)
        c.setFont(bold, 30)
        y = 12 * mm + len(lines) * 12 * mm + 12 * mm
        c.drawString(10 * mm, y, "Əlaqə")
        c.setFont(regular, 30)
        y -= 12 * mm
        for line in lines:
            c.drawString(10 * mm, y, line)
            y -= 12 * mm

    # ——— Ön üz (sağ): loqo, cədvəl, nəticə QR ———
    rows = [
        ("Ad Soyad", card.student_name),
        ("İş nömrəsi", card.work_number),
        ("Sinif", card.grade_label),
        ("Bölmə", card.section_label),
        ("Xarici dil", card.foreign_language_label),
        ("İmtahan növü", " · ".join(x for x in (card.exam_type_label, card.block_label, card.subblock_label) if x)),
        ("İmtahan tarixi", card.exam_date),
        ("İmtahan ünvanı", card.exam_place),
    ]
    rbox = 32 * mm
    pitch = 15 * mm
    logo_size = 160 * mm
    below = 10 * mm + 22 * mm + 8 * mm + len(rows) * pitch + rbox + 16 * mm
    logo_size = min(logo_size, ph - 8 * mm - below, half - 16 * mm)
    logo_bottom = ph - 6 * mm - logo_size
    if card.logo:
        try:
            c.drawImage(
                ImageReader(io.BytesIO(card.logo)),
                cx - logo_size / 2,
                logo_bottom,
                logo_size,
                logo_size,
                preserveAspectRatio=True,
                mask="auto",
            )
        except Exception:  # noqa: BLE001
            pass
    elif card.course_name:
        c.setFillColorRGB(*ink)
        c.setFont(bold, 39)
        c.drawCentredString(cx, logo_bottom + logo_size / 2, _clip_to(c, card.course_name, bold, 39, half - 16 * mm))

    title_y = logo_bottom - 18 * mm
    c.setFillColorRGB(*ink)
    c.setFont(bold, 60)
    c.drawCentredString(cx, title_y, "SUAL KİTABÇASI")
    c.setStrokeColorRGB(0.27, 0.56, 0.76)
    c.setLineWidth(2.4)
    c.line(X(816), title_y - 6 * mm, X(1588), title_y - 6 * mm)

    label_x = X(826)
    c.setFont(regular, 33)
    label_w = max(c.stringWidth(f"{label}:", regular, 33) for label, _ in rows)
    value_x = label_x + label_w + 4 * mm
    line_r = X(1585)
    base = title_y - 16 * mm
    c.setStrokeColorRGB(0.72, 0.72, 0.72)
    c.setLineWidth(0.8)
    for i, (label, value) in enumerate(rows):
        y = base - i * pitch
        c.setFillColorRGB(*ink)
        c.setFont(regular, 33)
        c.drawString(label_x, y, f"{label}:")
        c.drawString(value_x, y, _clip_to(c, value or "", regular, 33, line_r - value_x - 2 * mm))
        c.line(X(818), y - 3 * mm, line_r, y - 3 * mm)

    rx = X(1222) - rbox / 2
    ry = 8 * mm
    c.drawImage(_qr_reader_for(booklet_result_url(card.order_id)), rx, ry + 8 * mm, width=rbox, height=rbox, mask="auto")
    c.setFillColorRGB(*ink)
    c.setFont(bold, 27)
    c.drawCentredString(rx + rbox / 2, ry, "Nəticəniz")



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
