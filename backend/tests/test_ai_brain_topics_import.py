"""AI Beyni mövzu idxalı və booklet köməkçisi."""

from __future__ import annotations

from io import BytesIO

import pytest
from fastapi import HTTPException
from openpyxl import Workbook

from app.routers import ai_brain as ai_brain_router
from app.schemas.ai_brain import BrainBookletRequest, BrainGeneratedItem
from app.services.ai_brain_topics_import import (
    _parse_grade,
    _parse_text_lines,
    parse_topics_file,
    parse_topics_from_excel,
)


def test_parse_grade_variants():
    assert _parse_grade(9) == 9
    assert _parse_grade("9-cu sinif") == 9
    assert _parse_grade(0) is None
    assert _parse_grade(12) is None
    assert _parse_grade("") is None


def test_parse_text_lines_accepts_cu_ordinal():
    rows = _parse_text_lines("9-cu sinif\nFənn: Fizika\n1. Kinematika\n", "pdf")
    assert any(r.topic_title == "Kinematika" and r.grade_level == 9 and r.subject_name == "Fizika" for r in rows)


def test_parse_text_lines_pipe_and_headers():
    text = """
9-ci sinif
Fənn: Riyaziyyat
1. Cəbr
2. Həndəsə
9 | Azərbaycan dili | Orfoqrafiya | Nöqtə
"""
    rows = _parse_text_lines(text, "pdf")
    titles = [r.topic_title for r in rows]
    assert "Cəbr" in titles
    assert "Həndəsə" in titles
    assert any(r.subject_name == "Riyaziyyat" and r.grade_level == 9 for r in rows)
    assert any(r.topic_title == "Orfoqrafiya" and r.subtopic_title == "Nöqtə" for r in rows)


def test_parse_topics_from_excel_with_headers():
    wb = Workbook()
    ws = wb.active
    ws.append(["Sinif", "Fənn", "Mövzu", "Alt mövzu"])
    ws.append([9, "Riyaziyyat", "Kvadrat tənlik", "Diskriminant"])
    ws.append(["", "", "", ""])
    ws.append([10, "Tarix", "Azərbaycan Xalq Cümhuriyyəti", None])
    buf = BytesIO()
    wb.save(buf)
    rows = parse_topics_from_excel(buf.getvalue())
    assert len(rows) == 2
    assert rows[0].subject_name == "Riyaziyyat"
    assert rows[0].topic_title == "Kvadrat tənlik"
    assert rows[0].subtopic_title == "Diskriminant"
    assert rows[0].grade_level == 9
    assert rows[1].topic_title == "Azərbaycan Xalq Cümhuriyyəti"
    assert rows[1].source == "excel"


def test_parse_topics_file_rejects_bad_ext():
    with pytest.raises(ValueError, match="Excel"):
        parse_topics_file("notes.txt", b"hello")


def test_brain_booklet_by_order():
    body = BrainBookletRequest(
        exam_kind="buraxilis_9",
        title="Test kitabça",
        questions=[
            BrainGeneratedItem(
                qtype="mcq",
                difficulty="medium",
                stem="<p>1</p>",
                options={"choices": [{"key": "A", "text": "a"}], "correct_key": "A"},
                points=1.0,
            ),
            BrainGeneratedItem(
                qtype="essay",
                difficulty="medium",
                stem="<p>2</p>",
                options=None,
                points=2.0,
            ),
        ],
    )
    kind, by_order, title = ai_brain_router._brain_booklet_by_order(body)
    assert kind == "buraxilis_9"
    assert title == "Test kitabça"
    assert by_order[1]["qtype"] == "mcq"
    assert by_order[2]["qtype"] == "essay"
    assert len(by_order) == 2


def test_brain_booklet_rejects_unknown_kind():
    body = BrainBookletRequest(
        exam_kind="namelum",
        questions=[
            BrainGeneratedItem(qtype="mcq", difficulty="medium", stem="x", options=None, points=1.0)
        ],
    )
    with pytest.raises(HTTPException) as ei:
        ai_brain_router._brain_booklet_by_order(body)
    assert ei.value.status_code == 400
