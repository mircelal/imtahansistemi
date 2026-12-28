"""AI Beyni dərsliyinin səhifəsini PNG kimi göstərmək (Ümumi beyin); kurslar üçün su nişanı ilə."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict

import fitz

from app.config import get_settings
from app.services.ai_brain_books import open_document
from app.services.booklet_view import render_watermarked_page_png
from app.services.storage import StorageService

_TTL_SEC = 300.0
_MAX_ITEMS = 3
_LOCK = threading.Lock()
_CACHE: OrderedDict[str, tuple[float, bytes]] = OrderedDict()


def load_book_pdf_sync(object_key: str, filename: str) -> bytes:
    """MinIO-dan dərslik; şəkil kimi yüklənibsə PDF-ə çevrilir. Səhifə vərəqləmək üçün qısa müddətli keş."""
    now = time.monotonic()
    with _LOCK:
        entry = _CACHE.get(object_key)
        if entry is not None and now - entry[0] < _TTL_SEC:
            _CACHE.move_to_end(object_key)
            return entry[1]
    raw = StorageService().get_bytes(get_settings().minio_bucket_uploads, object_key)
    if not (filename or "").lower().endswith(".pdf"):
        doc = open_document(raw, filename)
        try:
            raw = doc.convert_to_pdf()
        finally:
            doc.close()
    with _LOCK:
        _CACHE[object_key] = (now, raw)
        _CACHE.move_to_end(object_key)
        while len(_CACHE) > _MAX_ITEMS:
            _CACHE.popitem(last=False)
    return raw


def render_page_png(pdf: bytes, page_no: int, *, course_name: str | None, user_label: str | None, dpi: int = 130) -> bytes:
    """course_name verilməyibsə (admin) su nişanısız."""
    if course_name is not None:
        return render_watermarked_page_png(pdf, page_number=page_no, course_name=course_name, user_label=user_label or "", dpi=dpi)
    doc = fitz.open(stream=pdf, filetype="pdf")
    try:
        if page_no < 1 or page_no > len(doc):
            raise IndexError(page_no)
        return doc[page_no - 1].get_pixmap(dpi=dpi, alpha=False).tobytes("png")
    finally:
        doc.close()
