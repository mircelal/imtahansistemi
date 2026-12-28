import fitz
import pytest

from app.services.book_page_view import render_page_png


def _pdf(pages: int) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"Sehife {i + 1}")
    try:
        return doc.tobytes()
    finally:
        doc.close()


def test_render_page_png_plain_and_watermarked():
    pdf = _pdf(2)
    plain = render_page_png(pdf, 2, course_name=None, user_label=None, dpi=96)
    marked = render_page_png(pdf, 2, course_name="Test kursu", user_label="Operator", dpi=96)
    assert plain.startswith(b"\x89PNG") and marked.startswith(b"\x89PNG")
    assert plain != marked
    with pytest.raises(IndexError):
        render_page_png(pdf, 3, course_name=None, user_label=None)
