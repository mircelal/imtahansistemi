"""Mövsümi reytinq: bütün şagirdlər üzrə, 10 yanvar – 15 iyun, iştirak edilən imtahanların faizlərinin cəmi."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamTicket, ExamType, Region, ResultStatus, ScanResult, ScanSession, Student, TicketOrder, User
from app.services.essay_grading import essay_results_released_db
from app.services.student_analytics import _extract_subject_rows, _subject_name_map
from app.services.student_course import ticket_links

_BAKU = timedelta(hours=4)
_CATEGORIES = {"buraxilis": "Buraxılış", "blok": "Blok", "sinif": "Sinif imtahanı", "qebul": "Qəbul", "custom": "Digər"}


def season_window(now: datetime) -> tuple[datetime, datetime, bool]:
    """(başlanğıc, son, aktivdir) — naive UTC. Mövsüm bitibsə növbəti mövsüm qaytarılır."""
    local = now + _BAKU
    year = local.year + (1 if local >= datetime(local.year, 6, 15) else 0)
    start, end = datetime(year, 1, 10) - _BAKU, datetime(year, 6, 15) - _BAKU
    return start, end, start <= now < end


def _place(totals: dict[int, float], sid: int) -> dict:
    pts = round(totals[sid], 1)
    vals = [round(t, 1) for t in totals.values()]
    above = [t for t in vals if t > pts]
    return {"points": pts, "rank": len(above) + 1, "total": len(vals),
            "points_to_next": round(min(above) - pts, 1) if above else None}


async def season_rating(db: AsyncSession, student: Student, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    start, end, active = season_window(now)
    out = {
        "active": active,
        "starts_on": (start + _BAKU).date().isoformat(),
        "resets_on": (end + _BAKU).date().isoformat(),
        "points": 0.0,
        "exam_count": 0,
        "rank": None,
        "total": 0,
        "points_to_next": None,
        "extra": [],
    }
    if not active:
        return out

    held = func.coalesce(Exam.scheduled_at, ScanSession.created_at)
    rows = (
        await db.execute(
            select(ScanResult.student_id, Exam.id, ScanResult.score, ScanResult.max_score,
                   ScanResult.score_breakdown, held)
            .select_from(ScanResult)
            .join(ScanSession, ScanResult.session_id == ScanSession.id)
            .join(Exam, ScanSession.exam_id == Exam.id)
            .where(held >= start, held < end, ScanResult.status != ResultStatus.ERROR,
                   ScanResult.student_id.is_not(None),
                   ScanResult.score.is_not(None), ScanResult.max_score > 0)
        )
    ).all()

    exams: dict[int, Exam] = {}
    exam_ids = {r[1] for r in rows}
    if exam_ids:
        for ex in (await db.scalars(select(Exam).where(Exam.id.in_(exam_ids)))).all():
            if await essay_results_released_db(db, ex):
                exams[ex.id] = ex

    # (şagird, imtahan) -> (faiz, tarix, bölgü); ən yaxşı nəticə
    best: dict[tuple[int, int], tuple[float, datetime, dict | None]] = {}
    for sid, eid, score, mx, bd, at in rows:
        if eid not in exams:
            continue
        pct = max(0.0, round(100.0 * float(score) / float(mx), 2))
        cur = best.get((sid, eid))
        if cur is None or pct > cur[0]:
            best[(sid, eid)] = (pct, at, bd)

    by_student: dict[int, list[tuple[datetime, int, float]]] = defaultdict(list)
    for (sid, eid), (pct, at, _) in best.items():
        by_student[sid].append((at, eid, pct))
    totals = {sid: sum(p for *_, p in v) for sid, v in by_student.items()}
    out["total"] = len(totals)
    me = student.id
    if me not in totals:
        return out
    out.update(_place(totals, me), exam_count=len(by_student[me]))
    for v in by_student.values():
        v.sort()

    extra: list[dict] = []

    def add(kind: str, title: str, group: dict[int, float], unit: str = "xal"):
        if me in group:
            extra.append({"kind": kind, "title": title, "unit": unit, **_place(group, me)})

    def grouped(kind: str, groups: dict, label):
        for key in sorted((k for k, g in groups.items() if me in g), key=lambda k: label(k)):
            add(kind, label(key), groups[key])

    ids = list(totals)
    grades = dict((await db.execute(select(Student.id, Student.grade_level).where(Student.id.in_(ids)))).all())
    for sid, v in by_student.items():
        if grades.get(sid) is None:
            grades[sid] = next((exams[e].grade_level for _, e, _ in reversed(v) if exams[e].grade_level), None)
    if grades.get(me) is not None:
        add("grade", f"{grades[me]} sinif üzrə", {s: t for s, t in totals.items() if grades.get(s) == grades[me]})

    regions = dict((await db.execute(
        select(User.linked_student_id, User.preferred_region_id).where(
            User.linked_student_id.in_(ids), User.preferred_region_id.is_not(None), User.deleted_at.is_(None))
    )).all())
    if me in regions:
        region = await db.get(Region, regions[me])
        if region is not None:
            add("region", region.name, {s: t for s, t in totals.items() if regions.get(s) == region.id})

    month = (now + _BAKU).month
    monthly: dict[int, float] = defaultdict(float)
    cats: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    subj: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    subj_label: dict[str, str] = {}
    names = {eid: _subject_name_map(ex.grading_config) for eid, ex in exams.items()}
    for (sid, eid), (pct, at, bd) in best.items():
        if (at + _BAKU).month == month:
            monthly[sid] += pct
        cats[exams[eid].exam_category or "custom"][sid] += pct
        for code, name, earned, mx in _extract_subject_rows(bd, names[eid]):
            if mx > 0 and code != "__default__":
                key = name.strip().casefold().replace("\u0307", "")
                subj_label.setdefault(key, name.strip())
                subj[key][sid] += max(0.0, 100.0 * earned / mx)
    add("month", "Bu ay", monthly)
    add("attendance", "İştirak sayına görə", {s: len(v) for s, v in by_student.items()}, "imtahan")
    add("progress", "İrəliləyiş", {s: v[-1][2] - v[0][2] for s, v in by_student.items() if len(v) > 1}, "faiz")

    courses: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    links = (await db.execute(
        ticket_links(TicketOrder.student_id, ExamTicket.exam_id, ExamTicket.course_id)
        .where(ExamTicket.exam_id.in_(list(exams))).distinct()
    )).all()
    for sid, eid, cid in links:
        if (sid, eid) in best:
            courses[cid][sid] += best[(sid, eid)][0]
    my_cids = [c for c, g in courses.items() if me in g]
    if my_cids:
        cnames = dict((await db.execute(select(Course.id, Course.name).where(Course.id.in_(my_cids)))).all())
        grouped("course", courses, lambda c: cnames.get(c, "Kurs"))
    labels = {**_CATEGORIES, **dict((await db.execute(select(ExamType.slug, ExamType.label))).all())}
    grouped("category", cats, lambda k: labels.get(k, k))
    grouped("subject", subj, lambda k: subj_label[k])
    out["extra"] = extra
    return out
