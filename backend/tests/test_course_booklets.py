"""Kursa satışa açılmış imtahanın PDF kitabçası — siyahı və qorunan baxış."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services.booklet_view import reject_download_attempt


def test_routes_registered():
    from app.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/course-booklets" in paths
    assert "/api/course-booklets/stats" in paths
    assert "/api/course-booklets/{exam_id}/meta" in paths
    assert "/api/course-booklets/{exam_id}/pages/{page_number}" in paths
    assert "/api/course-booklets/{exam_id}/print" in paths
    assert "/api/course-booklets/{exam_id}/view" in paths
    assert not any(p.startswith("/api/course-booklets") and "download" in p for p in paths)


def test_render_watermarked_page_png():
    import fitz
    from app.services.booklet_view import get_pdf_page_count, render_watermarked_page_png

    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text(fitz.Point(72, 72), "Sual 1")
    doc.new_page()
    raw = doc.tobytes()
    doc.close()

    assert get_pdf_page_count(raw) == 2
    png = render_watermarked_page_png(
        raw,
        page_number=1,
        course_name="Bilik Kursu",
        user_label="Aytən Menecer",
        dpi=120,
    )
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 1000
    with pytest.raises(HTTPException) as exc:
        render_watermarked_page_png(
            raw,
            page_number=3,
            course_name="Bilik Kursu",
            user_label="Aytən Menecer",
        )
    assert exc.value.status_code == 404


@pytest.mark.parametrize("kwargs", [{"download": True}, {"disposition": "attachment"}])
def test_download_rejected(kwargs):
    with pytest.raises(HTTPException) as exc:
        reject_download_attempt(**kwargs)
    assert exc.value.status_code == 403
