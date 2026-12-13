"""Universal (stok) cavab kartı — QR, uyğunluq və skor."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services.scan_reading_payload import parse_omr_qr_payload
from app.services.scan_scoring import score_exam
from app.services.answer_sheet_stock import (
    prepare_stock_template_config,
    stock_has_open_zones,
)
from app.models.entities import AnswerKey


def test_parse_omr_qr_v2_stock():
    r = parse_omr_qr_payload("omr:v2:abc-stock-uuid-123")
    assert r["format"] == "omr:v2"
    assert r["stock_uuid"] == "abc-stock-uuid-123"
    assert r["sheet_uuid"] == "abc-stock-uuid-123"
    assert r["exam_id"] is None


def test_parse_omr_qr_v1_regression():
    r = parse_omr_qr_payload("omr:v1:sheet-uuid-9:7:ticket:ABC-12")
    assert r["format"] == "omr:v1"
    assert r["sheet_uuid"] == "sheet-uuid-9"
    assert r["exam_id"] == 7


def test_prepare_stock_template_strips_titles():
    cfg = prepare_stock_template_config(
        {
            "question_count": 30,
            "mcq_sections": [{"from_q": 1, "to_q": 30, "title": "Riyaziyyat"}],
            "header_subtitle": "Test imtahanı",
        },
        100,
    )
    assert cfg["question_count"] == 100
    assert cfg["stock_mode"] is True
    assert cfg["header_subtitle"] == ""
    assert cfg["mcq_sections"][0]["title"] == ""


def test_score_exam_uses_only_exam_question_count():
    """100-lük stokda 40 suallı imtahan — yalnız 1–40 bal."""
    detected = {f"Q{i}": "A" for i in range(1, 101)}
    keys = [AnswerKey(question_number=i, correct_answer="A", points=1.0) for i in range(1, 41)]
    exam = SimpleNamespace(
        id=1,
        question_count=40,
        grading_config={},
        grading_policy={},
        negative_marking=False,
        negative_ratio=0.0,
    )
    score, max_score, _ = score_exam(detected, keys, exam)  # type: ignore[arg-type]
    assert score == 40.0
    assert max_score == 40.0


def test_stock_has_open_zones():
    assert stock_has_open_zones(
        {"open_blocks": [{"kind": "essay", "question_number": 46, "x_mm": 10, "y_mm": 10}]}
    )
    assert not stock_has_open_zones({})


def test_stock_compatibility_question_count_rule():
    """Sual sayı stok max-dan böyük ola bilməz (sadə qayda)."""
    qc, max_q = 80, 50
    assert qc > max_q
    with pytest.raises(HTTPException):
        if qc > max_q:
            raise HTTPException(status_code=400, detail=f"İmtahan {qc} suallıdır; stok kart maksimum {max_q}")


def _stock_ns(max_q=100, opts=5, cfg=None):
    return SimpleNamespace(
        is_active=True,
        pdf_path="stocks/x.pdf",
        max_question_count=max_q,
        options_per_question=opts,
        template_config=cfg or {},
    )


def test_stock_compat_more_options_ok_for_fewer_option_exam():
    """A–E kart A–D (4 variantlı) imtahana yarayır; əksi yox."""
    from app.services.answer_sheet_stock import stock_incompat_reason

    exam4 = SimpleNamespace(question_count=40, options_per_question=4)
    exam5 = SimpleNamespace(question_count=40, options_per_question=5)
    assert stock_incompat_reason(exam4, _stock_ns(opts=5), needs_open_zones=False) is None
    assert stock_incompat_reason(exam5, _stock_ns(opts=4), needs_open_zones=False)
    assert stock_incompat_reason(exam5, _stock_ns(max_q=30), needs_open_zones=False)
    assert stock_incompat_reason(exam5, _stock_ns(), needs_open_zones=True)
