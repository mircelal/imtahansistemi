"""Tətbiqin «Onlayn» bölməsi: imtahanlar sessiya → növ üzrə qruplaşır."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

from app.routers.student_marketplace import group_online_sessions

NOW = datetime(2026, 12, 20, 12, 0)


def _exam(eid, title, *, sid=78, grade=6, lang="az", start=NOW + timedelta(days=1), end=None):
    return SimpleNamespace(
        id=eid,
        title=title,
        session_id=sid,
        grade_level=grade,
        language_section=lang,
        scheduled_at=start,
        ends_at=end or (start + timedelta(hours=3) if start else None),
        duration_minutes=90,
        delivery_mode="online",
        is_active=True,
        exam_category="monitorinq",
        timing_mode="sync",
    )


def test_groups_children_by_kind():
    exams = [
        _exam(1, "Onlayn — 6-monitorinq · 6-ci sinif (Azərbaycan)"),
        _exam(2, "Onlayn — 6-monitorinq · 6-ci sinif (Rus)", lang="rus"),
        _exam(3, "Onlayn — 9-buraxılış · 9-cu sinif (Azərbaycan)", grade=9),
    ]
    out = group_online_sessions(exams, {78: "Onlayn"}, now=NOW)
    assert len(out) == 1
    s = out[0]
    assert s.session_id == 78 and s.title == "Onlayn"
    assert [k.label for k in s.kinds] == ["6-monitorinq", "9-buraxılış"]
    assert [e.exam_id for e in s.kinds[0].exams] == [1, 2]


def test_ended_exams_hidden_and_single_exam_kept():
    exams = [
        _exam(4, "Köhnə — X · 6-ci sinif (Azərbaycan)", start=NOW - timedelta(days=3)),
        _exam(5, "Tək onlayn", sid=None),
    ]
    out = group_online_sessions(exams, {78: "Köhnə"}, now=NOW)
    assert [s.title for s in out] == ["Tək onlayn"]
    assert out[0].kinds[0].exams[0].exam_id == 5
