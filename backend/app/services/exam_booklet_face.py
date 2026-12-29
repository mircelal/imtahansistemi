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


def _logo_png(raw: bytes) -> bytes:
    """Loqonu PNG edir; kənar fon eyni rəngdədirsə onu şəffaf edir."""
    from collections import deque

    from PIL import Image

    img = Image.open(io.BytesIO(raw)).convert("RGBA")
    if img.getchannel("A").getextrema()[0] >= 250:
        px = img.load()
        w, h = img.size
        corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
        bg = corners[0]

        def close(c: tuple[int, ...]) -> bool:
            return all(abs(c[i] - bg[i]) <= 32 for i in range(3))

        if all(close(c) for c in corners):
            seen: set[tuple[int, int]] = set()
            q = deque([(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)])
            while q:
                x, y = q.popleft()
                if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
                    continue
                seen.add((x, y))
                if not close(px[x, y]):
                    continue
                r, g, b, _a = px[x, y]
                px[x, y] = (r, g, b, 0)
                q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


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

    c.saveState()
    c.setFillColorRGB(1, 1, 1)
    c.setFillAlpha(0.52)
    c.rect(0, 0, pw, ph, fill=1, stroke=0)
    c.restoreState()
    c.saveState()
    c.setStrokeColorRGB(0.18, 0.22, 0.3)
    c.setLineWidth(1.8 * mm)
    c.line(pw / 2, 0, pw / 2, ph)
    c.restoreState()

    def X(px: float) -> float:
        return pw * px / 1600

    def Y(py: float) -> float:
        return ph * (1 - py / 1131)

    ink = (0.10, 0.12, 0.18)
    cx = pw * 0.75

    # ——— Arxa üz (sol): təsvir, tətbiq QR, əlaqə ———
    half = pw / 2
    left = 14 * mm
    desc_w = 92 * mm
    desc = _wrap_lines(c, card.course_description or "", regular, 15, desc_w, 8)
    if desc:
        c.setFillColorRGB(*ink)
        c.setFont(regular, 15)
        y = ph - 30 * mm
        for line in desc:
            c.drawString(left, y, line)
            y -= 7.2 * mm

    qbox = 42 * mm
    qx = half / 2 - qbox / 2
    qy = ph / 2 - qbox / 2 - 6 * mm
    c.drawImage(qr, qx, qy, width=qbox, height=qbox, mask="auto")
    c.setFillColorRGB(*ink)
    if card.fin_code:
        c.setFont(regular, 12)
        c.drawCentredString(half / 2, qy - 7 * mm, f"FIN: {card.fin_code}")
        if card.app_password:
            c.drawCentredString(half / 2, qy - 13 * mm, f"Şifrə: {card.app_password}")

    contact = [x for x in (card.course_name, card.course_address, card.course_phone, card.course_email) if x]
    if contact:
        lines = [ln for item in contact for ln in _wrap_lines(c, item, regular, 14, half - 28 * mm, 2)][:5]
        c.setFillColorRGB(*ink)
        c.setFont(bold, 14)
        y = 14 * mm + len(lines) * 6.4 * mm + 7 * mm
        c.drawString(left, y, "Əlaqə")
        c.setFont(regular, 14)
        y -= 6.6 * mm
        for line in lines:
            c.drawString(left, y, line)
            y -= 6.4 * mm

    # ——— Ön üz (sağ): loqo, cədvəl, nəticə QR ———
    logo_size = 75 * mm
    logo_bottom = ph - 16 * mm - logo_size
    if card.logo:
        try:
            c.drawImage(
                ImageReader(io.BytesIO(_logo_png(card.logo))),
                cx - logo_size / 2,
                logo_bottom,
                logo_size,
                logo_size,
                preserveAspectRatio=True,
                anchor="c",
                mask="auto",
            )
        except Exception:  # noqa: BLE001
            pass
    elif card.course_name:
        c.setFillColorRGB(*ink)
        c.setFont(bold, 18)
        c.drawCentredString(cx, logo_bottom + logo_size / 2, _clip_to(c, card.course_name, bold, 18, half - 24 * mm))

    rows = [
        ("Ad Soyad", card.student_name),
        ("İş nömrəsi", card.work_number),
        ("Sinif", card.grade_label),
        ("Bölmə", card.section_label),
        ("Xarici dil", card.foreign_language_label),
        ("İmtahan", card.exam_title),
        ("İmtahan növü", " · ".join(x for x in (card.exam_type_label, card.block_label, card.subblock_label) if x)),
        ("İmtahan tarixi", card.exam_date),
        ("İmtahan ünvanı", card.exam_place),
        ("Otaq", card.room_name),
        ("Yer", str(card.seat_number) if card.seat_number is not None else None),
    ]
    box_w = 156 * mm
    box_x = cx - box_w / 2
    pitch = 8.4 * mm
    wrap_gap = 6 * mm
    label_x = box_x + 6 * mm
    label_w = max(c.stringWidth(f"{label}:", regular, 14) for label, _ in rows)
    value_x = label_x + label_w + 5 * mm
    line_r = box_x + box_w - 6 * mm
    value_w = line_r - value_x - 2 * mm
    cells = []
    for label, value in rows:
        font = bold if label in ("Otaq", "Yer") else regular
        lines = _wrap_lines(c, value or "", font, 14, value_w, 2 if label in ("İmtahan", "İmtahan ünvanı") else 1)
        cells.append((label, font, [_clip_to(c, ln, font, 14, value_w) for ln in lines] or [""]))
    box_h = 18 * mm + sum(pitch + (len(ls) - 1) * wrap_gap for _, _, ls in cells) + 5 * mm
    space_top = logo_bottom - 6 * mm
    space_bottom = 52 * mm
    box_top = space_top - max(0, (space_top - space_bottom - box_h) / 2)
    box_bottom = box_top - box_h
    c.setStrokeColorRGB(0.25, 0.45, 0.7)
    c.setLineWidth(1.1)
    c.rect(box_x, box_bottom, box_w, box_h, fill=0, stroke=1)

    c.setFillColorRGB(*ink)
    c.setFont(bold, 22)
    c.drawCentredString(cx, box_top - 10 * mm, "SUAL KİTABÇASI")
    c.setStrokeColorRGB(0.27, 0.56, 0.76)
    c.setLineWidth(1.4)
    c.line(box_x + 6 * mm, box_top - 14 * mm, box_x + box_w - 6 * mm, box_top - 14 * mm)

    y = box_top - 22 * mm
    c.setStrokeColorRGB(0.72, 0.72, 0.72)
    c.setLineWidth(0.6)
    for label, font, lines in cells:
        c.setFillColorRGB(*ink)
        c.setFont(regular, 14)
        c.drawString(label_x, y, f"{label}:")
        c.setFont(font, 14)
        for i, ln in enumerate(lines):
            if i:
                y -= wrap_gap
            c.drawString(value_x, y, ln)
        c.line(label_x, y - 2.2 * mm, line_r, y - 2.2 * mm)
        y -= pitch

    rbox = 32 * mm
    rx = cx - rbox / 2
    ry = 16 * mm
    c.drawImage(_qr_reader_for(booklet_result_url(card.order_id)), rx, ry, width=rbox, height=rbox, mask="auto")
    c.setFillColorRGB(*ink)
    c.setFont(bold, 13)
    c.drawCentredString(cx, 10 * mm, "Nəticəniz")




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
        "İş nömrəsi",
        "Otaq",
        "Yer",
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
                card.work_number or "",
                card.room_name or "",
                card.seat_number if card.seat_number is not None else "",
            ]
        )
    for column in ws.columns:
        letter = column[0].column_letter
        width = max(len(str(cell.value or "")) for cell in column)
        ws.column_dimensions[letter].width = min(max(width + 2, 12), 36)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
