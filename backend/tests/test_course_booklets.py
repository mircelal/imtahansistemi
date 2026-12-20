"""Kursa satışa açılmış imtahanın PDF kitabçası — siyahı və qorunan baxış."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services.booklet_view import reject_download_attempt


def test_routes_registered():
    from app.main import app

    paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/course-booklets" in paths
    assert "/api/course-booklets/{exam_id}/view" in paths
    assert not any(p.startswith("/api/course-booklets") and "download" in p for p in paths)


@pytest.mark.parametrize("kwargs", [{"download": True}, {"disposition": "attachment"}])
def test_download_rejected(kwargs):
    with pytest.raises(HTTPException) as exc:
        reject_download_attempt(**kwargs)
    assert exc.value.status_code == 403
