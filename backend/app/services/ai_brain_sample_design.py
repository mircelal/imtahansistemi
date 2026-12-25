"""Format nümunəsi PDF-indən kitabça dizaynı: sütun, başlıq, altlıq."""

from __future__ import annotations

import base64
import re
import unicodedata

HEADER_TOP = 28
HEADER_BOTTOM = 92
CONTENT_TOP = 96
CONTENT_BOTTOM_GAP = 86
FOOTER_TOP_GAP = 84


def _png(page, clip) -> str:
    pix = page.get_pixmap(matrix=__import__("fitz").Matrix(2, 2), clip=clip, alpha=False)
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower()).strip()


def _grade_line(text: str) -> bool:
    return bool(re.fullmatch(r"\d+\s*-\s*c[iu]\s*sinif", text))


def _number_lines(page, footer_top: float) -> list[tuple[str, tuple[float, float, float, float]]]:
    found = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines") or []:
            text = "".join(span.get("text") or "" for span in line.get("spans") or []).strip()
            box = tuple(line.get("bbox") or (0, 0, 0, 0))
            if box[1] > footer_top and re.fullmatch(r"\d+", text):
                found.append((text, box))
    return found


def _blank_numbers(page, footer_top: float) -> None:
    import fitz

    for _text, box in _number_lines(page, footer_top):
        x = max(0, box[0] - 1.5)
        y = (box[1] + box[3]) / 2
        pix = page.get_pixmap(matrix=fitz.Matrix(1, 1), clip=fitz.Rect(x, y, x + 1, y + 1), alpha=False)
        color = tuple(c / 255 for c in pix.pixel(0, 0)[:3]) if pix.width and pix.height else (0.15, 0.45, 0.85)
        page.draw_rect(fitz.Rect(box[0] - 2, box[1] - 1.5, box[2] + 2, box[3] + 1.5), color=None, fill=color, width=0)


def _footer_uri(doc, index: int, clip) -> str:
    import fitz

    tmp = fitz.open()
    tmp.insert_pdf(doc, from_page=index, to_page=index)
    page = tmp[0]
    _blank_numbers(page, clip.y0)
    uri = _png(page, clip)
    tmp.close()
    return uri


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
    lefts, rights, tops, bottoms = [], [], [], []
    footer_top = h - FOOTER_TOP_GAP
    for i, pg in enumerate(doc):
        head_clip = fitz.Rect(0, HEADER_TOP, pg.rect.width, HEADER_BOTTOM)
        uri = _png(pg, head_clip)
        if not default_header:
            default_header = uri
        for line in pg.get_text("text", clip=head_clip).splitlines():
            name = _norm(line)
            if name and not _grade_line(name) and name not in headers:
                headers[name] = uri
        top, bot = HEADER_BOTTOM + 2, pg.rect.height - CONTENT_BOTTOM_GAP
        blocks = [b for b in pg.get_text("blocks") if b[6] == 0 and b[1] >= top and b[3] <= bot and b[0] >= 24]
        right = sum(1 for b in blocks if b[0] > pg.rect.width * 0.48)
        left = sum(1 for b in blocks if b[2] < pg.rect.width * 0.55)
        if left + right >= 4:
            votes.append(2 if right >= 3 and left >= 3 else 1)
        for b in blocks:
            lefts.append(b[0])
            rights.append(b[2])
            tops.append(b[1])
            bottoms.append(b[3])
        for _text, box in _number_lines(pg, footer_top):
            pos = ((box[0] + box[2]) / 2, box[3] - 1)
            if (i + 1) % 2 and number_odd is None:
                number_odd = pos
            if (i + 1) % 2 == 0 and number_even is None:
                number_even = pos
    footer_clip = fitz.Rect(0, footer_top, w, h)
    even_index = 1 if doc.page_count > 1 else 0
    footer_odd = _footer_uri(doc, 0, footer_clip)
    footer_even = _footer_uri(doc, even_index, footer_clip)
    columns = 2 if votes and votes.count(2) > votes.count(1) else 1
    left = min(lefts) if lefts else 46
    right = max(rights) if rights else w - 42
    content_top = max(CONTENT_TOP, (min(tops) - 4) if tops else CONTENT_TOP)
    content_bottom = min(h - CONTENT_BOTTOM_GAP, (max(bottoms) + 6) if bottoms else h - CONTENT_BOTTOM_GAP)
    if content_bottom - content_top < 200:
        content_top, content_bottom = CONTENT_TOP, h - CONTENT_BOTTOM_GAP
    return {
        "columns": columns,
        "headers": headers,
        "default_header": default_header,
        "footer": footer_odd,
        "footer_odd": footer_odd,
        "footer_even": footer_even,
        "header_box": (0, HEADER_TOP, w, HEADER_BOTTOM),
        "footer_box": (0, footer_top, w, h),
        "content": {"top": content_top, "bottom": content_bottom, "left": left, "right": right, "gap": 16},
        "number_odd": number_odd or (w - 48, h - 48),
        "number_even": number_even or number_odd or (36, h - 48),
        "header_mm": round((HEADER_BOTTOM - HEADER_TOP) * 25.4 / 72, 1),
        "footer_mm": round(footer_clip.height * 25.4 / 72, 1),
        "page": (w, h),
    }


def _uri_bytes(uri: str) -> bytes:
    return base64.b64decode(uri.split(",", 1)[1])


def _map_rect(box, src, page) -> object:
    import fitz

    sx, sy = page.rect.width / src[0], page.rect.height / src[1]
    return fitz.Rect(box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy)


def stamp_sample_pdf(pdf: bytes, design: dict, subjects: list[str]) -> bytes:
    """Hər səhifəyə nümunə başlığı, altlığı və səhifə nömrəsini yerləşdirir."""
    import fitz

    out = fitz.open(stream=pdf, filetype="pdf")
    src = design["page"]
    for i, page in enumerate(out):
        title = subjects[i] if i < len(subjects) else ""
        header = header_for(design, title)
        footer = design["footer_odd"] if (i + 1) % 2 else design.get("footer_even") or design["footer"]
        if header:
            page.insert_image(_map_rect(design["header_box"], src, page), stream=_uri_bytes(header), keep_proportion=False)
        if footer:
            page.insert_image(_map_rect(design["footer_box"], src, page), stream=_uri_bytes(footer), keep_proportion=False)
        cx, baseline = design["number_odd"] if (i + 1) % 2 else design["number_even"]
        sx, sy = page.rect.width / src[0], page.rect.height / src[1]
        label = str(i + 1)
        page.insert_text((cx * sx - 3.1 * len(label), baseline * sy), label, fontsize=11, fontname="helv", color=(1, 1, 1))
    return out.tobytes()


def merge_sample_pdfs(parts: list[bytes], design: dict) -> bytes:
    import fitz

    out = fitz.open()
    for part in parts:
        out.insert_pdf(fitz.open(stream=part, filetype="pdf"))
    return stamp_sample_pdf(out.tobytes(), design, [""] * out.page_count)


def header_for(design: dict, title: str) -> str:
    key = _norm(title)
    headers = design.get("headers") or {}
    if key in headers:
        return headers[key]
    hits = [(name, uri) for name, uri in headers.items() if name in key or key in name]
    if hits:
        hits.sort(key=lambda item: len(item[0]), reverse=True)
        return hits[0][1]
    return design.get("default_header") or ""


def pack_columns(heights: list[float], col_h: float, gap: float, columns: int) -> list[list[list[int]]]:
    """Blokları sütunlara yığır. Bir blok sütundan hündürdürsə, tək sütunda qalır."""
    pages: list[list[list[int]]] = []
    page = [[] for _ in range(columns)]
    col = 0
    used = 0.0
    for i, height in enumerate(heights):
        need = height if used == 0 else height + gap
        if used and used + need > col_h + 0.5:
            col += 1
            used = 0.0
            need = height
            if col >= columns:
                pages.append(page)
                page = [[] for _ in range(columns)]
                col = 0
        page[col].append(i)
        used += need
    if any(page):
        pages.append(page)
    return pages
