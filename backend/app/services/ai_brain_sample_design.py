"""Format nümunəsi PDF-indən kitabça dizaynı: sütun, başlıq, altlıq."""

from __future__ import annotations

import base64
import re
import unicodedata

HEADER_TOP = 36
HEADER_BOTTOM = 88
FOOTER_BAND = 82


def _png(page, clip) -> str:
    pix = page.get_pixmap(matrix=__import__("fitz").Matrix(2, 2), clip=clip, alpha=False)
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def sample_pdf_design(data: bytes) -> dict:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    if doc.page_count < 1:
        raise ValueError("Nümunə PDF boşdur")
    page = doc[0]
    w, h = page.rect.width, page.rect.height
    headers: dict[str, str] = {}
    default_header = ""
    votes = []
    number_odd = number_even = None
    for i, pg in enumerate(doc):
        head_clip = fitz.Rect(0, HEADER_TOP, pg.rect.width, HEADER_BOTTOM)
        head_text = _norm(pg.get_text("text", clip=head_clip))
        uri = _png(pg, head_clip)
        if not default_header:
            default_header = uri
        for word in ("azərbaycan dili", "riyaziyyat", "həyat bilgisi", "ingilis dili", "fizika", "kimya", "biologiya", "tarix", "coğrafiya", "ədəbiyyat", "informatika"):
            if word in head_text and word not in headers:
                headers[word] = uri
        top, bot = HEADER_BOTTOM + 4, pg.rect.height - FOOTER_BAND
        blocks = [b for b in pg.get_text("blocks") if b[6] == 0 and b[1] >= top and b[3] <= bot]
        right = sum(1 for b in blocks if b[0] > pg.rect.width * 0.48)
        left = sum(1 for b in blocks if b[2] < pg.rect.width * 0.55)
        if left + right >= 4:
            votes.append(2 if right >= 3 and left >= 3 else 1)
        for block in pg.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block.get("lines") or []:
                text = "".join(span.get("text") or "" for span in line.get("spans") or []).strip()
                box = line.get("bbox") or (0, 0, 0, 0)
                if box[1] > pg.rect.height - FOOTER_BAND and re.fullmatch(r"\d+", text):
                    pos = ((box[0] + box[2]) / 2, box[1])
                    if (i + 1) % 2 and number_odd is None:
                        number_odd = pos
                    if (i + 1) % 2 == 0 and number_even is None:
                        number_even = pos
    footer_clip = fitz.Rect(0, h - FOOTER_BAND, w, h - 28)
    footer_page = doc[0]
    # Nümunədəki səhifə nömrəsi silinir, çapda öz nömrəmiz yazılır.
    for block in footer_page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines") or []:
            text = "".join(span.get("text") or "" for span in line.get("spans") or []).strip()
            box = line.get("bbox") or (0, 0, 0, 0)
            if box[1] > h - FOOTER_BAND and re.fullmatch(r"\d+", text):
                footer_page.draw_rect(fitz.Rect(box[0] - 4, box[1] - 3, box[2] + 4, box[3] + 3), color=None, fill=(1, 1, 1), width=0)
    footer = _png(footer_page, footer_clip)
    columns = 2 if votes and votes.count(2) > votes.count(1) else 1
    return {
        "columns": columns,
        "headers": headers,
        "default_header": default_header,
        "footer": footer,
        "number_odd": number_odd or (w - 48, h - 52),
        "number_even": number_even or number_odd or (36, h - 52),
        "header_mm": round((HEADER_BOTTOM - HEADER_TOP) * 25.4 / 72, 1),
        "footer_mm": round((footer_clip.height) * 25.4 / 72, 1),
        "page": (w, h),
    }


def merge_sample_pdfs(parts: list[bytes], design: dict) -> bytes:
    import fitz

    out = fitz.open()
    for part in parts:
        out.insert_pdf(fitz.open(stream=part, filetype="pdf"))
    for i, page in enumerate(out):
        x, y = design["number_odd"] if (i + 1) % 2 else design["number_even"]
        label = str(i + 1)
        page.insert_text((x - 3 * len(label), y + 9), label, fontsize=9, fontname="helv", color=(1, 1, 1))
    return out.tobytes()


def header_for(design: dict, title: str) -> str:
    key = _norm(title)
    for name, uri in (design.get("headers") or {}).items():
        if name in key or key in name:
            return uri
    return design.get("default_header") or ""
