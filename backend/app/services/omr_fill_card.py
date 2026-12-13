"""Yaradılmış cavab kartının şəklində məlum balonları qaraldır (OMR yoxlaması üçün)."""

from __future__ import annotations

import io
import re
from typing import Any

import fitz
from PIL import Image, ImageDraw

from app.services.dim_sheet_layout import PX_PER_MM

RENDER_DPI = 300


def render_pdf_page(pdf_bytes: bytes, page_index: int = 0, dpi: int = RENDER_DPI) -> Image.Image:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc.load_page(page_index)
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()


def _direction(block: dict[str, Any]) -> str:
    raw = str(block.get("direction") or "").strip().lower()
    if raw in ("vertical", "horizontal"):
        return raw
    ft = str(block.get("fieldType") or "")
    if ft in ("QTYPE_INT", "QTYPE_INT_FROM_1"):
        return "vertical"
    return "horizontal"


def bubble_center(block: dict[str, Any], label_i: int, value_j: int, bubble_d: float) -> tuple[float, float]:
    ox, oy = block.get("origin") or [0, 0]
    bg = float(block.get("bubblesGap") or bubble_d)
    lg = float(block.get("labelsGap") or bg)
    if _direction(block) == "vertical":
        return float(ox) + label_i * lg + bubble_d / 2, float(oy) + value_j * bg + bubble_d / 2
    return float(ox) + value_j * bg + bubble_d / 2, float(oy) + label_i * lg + bubble_d / 2


def _values(block: dict[str, Any]) -> list[str]:
    vals = block.get("bubbleValues") or block.get("values")
    if vals:
        return [str(x) for x in vals]
    ft = str(block.get("fieldType") or "")
    if ft == "QTYPE_INT":
        return [str(i) for i in range(10)]
    if ft == "QTYPE_INT_FROM_1":
        return [str(i) for i in range(1, 10)] + ["0"]
    if ft.startswith("QTYPE_MCQ"):
        n = int(ft.replace("QTYPE_MCQ", "") or "4")
        return list("ABCDE"[:n])
    return []


def _fill(draw: ImageDraw.ImageDraw, cx: float, cy: float, bubble_d: float, ox: float, oy: float) -> None:
    r = max(3.0, bubble_d * 0.38)
    x, y = cx + ox, cy + oy
    draw.ellipse((x - r, y - r, x + r, y + r), fill=(15, 15, 15))


def mark_bubbles(
    img: Image.Image,
    template: dict[str, Any],
    *,
    mcq: dict[int, str],
    student_code: str = "",
    offset_px: tuple[float, float] = (0.0, 0.0),
) -> Image.Image:
    """template fieldBlocks üzrə MCQ və şagird kodu balonlarını qaraldır."""
    out = img.convert("RGB")
    draw = ImageDraw.Draw(out)
    bd = float((template.get("bubbleDimensions") or [28, 28])[0])
    ox, oy = offset_px
    blocks = template.get("fieldBlocks") or {}
    code = re.sub(r"\D", "", student_code or "")
    for block in blocks.values():
        if not isinstance(block, dict):
            continue
        labels = [str(x) for x in (block.get("fieldLabels") or [])]
        values = _values(block)
        if not labels or not values:
            continue
        values_u = [v.upper() for v in values]
        for i, lab in enumerate(labels):
            low = lab.lower()
            m = re.match(r"^q(\d+)$", low)
            if m:
                qn = int(m.group(1))
                letter = (mcq.get(qn) or "").upper()
                if letter in values_u:
                    cx, cy = bubble_center(block, i, values_u.index(letter), bd)
                    _fill(draw, cx, cy, bd, ox, oy)
                continue
            m2 = re.match(r"^(?:id_)?student_code(\d+)$", low)
            if m2 and code:
                pos = int(m2.group(1)) - 1
                if 0 <= pos < len(code) and code[pos] in values:
                    cx, cy = bubble_center(block, i, values.index(code[pos]), bd)
                    _fill(draw, cx, cy, bd, ox, oy)
    return out


def image_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def mm_offset_px(x_mm: float, y_mm: float = 0.0) -> tuple[float, float]:
    return x_mm * PX_PER_MM, y_mm * PX_PER_MM
