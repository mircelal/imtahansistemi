"""Mövsümi reytinq: bütün şagirdlər üzrə, 10 yanvar – 15 iyun, iştirak edilən imtahanların faizlərinin cəmi."""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Course, Exam, ExamSession, ExamTicket, ExamType, Region, ResultStatus, ScanResult, ScanSession, Student, TicketOrder, User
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


async def _collect(db: AsyncSession, start: datetime, end: datetime):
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
    for v in by_student.values():
        v.sort()
    totals = {sid: sum(p for *_, p in v) for sid, v in by_student.items()}
    return exams, best, by_student, totals


async def _groups(db: AsyncSession, exams, best, by_student, totals):
    """Sinif, imtahan növü, fənn və kurs üzrə qruplar."""
    grades = dict((await db.execute(
        select(Student.id, Student.grade_level).where(Student.id.in_(list(totals))))).all())
    by_grade: dict[int, dict[int, float]] = defaultdict(dict)
    for sid, v in by_student.items():
        g = grades.get(sid)
        if g is None:
            g = next((exams[e].grade_level for _, e, _ in reversed(v) if exams[e].grade_level), None)
        if g is not None:
            by_grade[g][sid] = totals[sid]

    cats: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    subj: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    subj_label: dict[str, str] = {}
    names = {eid: _subject_name_map(ex.grading_config) for eid, ex in exams.items()}
    for (sid, eid), (pct, _, bd) in best.items():
        cats[exams[eid].exam_category or "custom"][sid] += pct
        for code, name, earned, mx in _extract_subject_rows(bd, names[eid]):
            if mx > 0 and code != "__default__":
                key = name.strip().casefold().replace("\u0307", "")
                subj_label.setdefault(key, name.strip())
                subj[key][sid] += max(0.0, 100.0 * earned / mx)

    courses: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    links = (await db.execute(
        ticket_links(TicketOrder.student_id, ExamTicket.exam_id, ExamTicket.course_id, ExamTicket.event_starts_at)
        .where(ExamTicket.exam_id.in_(list(exams))).distinct()
    )).all()
    for sid, eid, cid in {(s, e, c) for s, e, c, _ in links}:
        if (sid, eid) in best:
            courses[cid][sid] += best[(sid, eid)][0]
    labels = {**_CATEGORIES, **dict((await db.execute(select(ExamType.slug, ExamType.label))).all())}
    return {
        "grade": [(f"{g} sinif üzrə", grp) for g, grp in sorted(by_grade.items())],
        "category": sorted(((labels.get(k, k), grp) for k, grp in cats.items()), key=lambda x: x[0]),
        "subject": sorted(((subj_label[k], grp) for k, grp in subj.items()), key=lambda x: x[0]),
    }, courses, links


def _header(now: datetime):
    start, end, active = season_window(now)
    return start, end, {"active": active, "starts_on": (start + _BAKU).date().isoformat(),
                        "resets_on": (end + _BAKU).date().isoformat()}


async def season_rating(db: AsyncSession, student: Student, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    start, end, out = _header(now)
    out.update(points=0.0, exam_count=0, rank=None, total=0, points_to_next=None, extra=[])
    if not out["active"]:
        return out

    exams, best, by_student, totals = await _collect(db, start, end)
    out["total"] = len(totals)
    me = student.id
    if me not in totals:
        return out
    out.update(_place(totals, me), exam_count=len(by_student[me]))
    extra: list[dict] = out["extra"]

    def add(kind: str, title: str, group: dict[int, float], unit: str = "xal"):
        if me in group:
            extra.append({"kind": kind, "title": title, "unit": unit, **_place(group, me)})

    groups, courses, _ = await _groups(db, exams, best, by_student, totals)
    for title, grp in groups["grade"]:
        add("grade", title, grp)

    regions = dict((await db.execute(
        select(User.linked_student_id, User.preferred_region_id).where(
            User.linked_student_id.in_(list(totals)), User.preferred_region_id.is_not(None),
            User.deleted_at.is_(None))
    )).all())
    if me in regions:
        region = await db.get(Region, regions[me])
        if region is not None:
            add("region", region.name, {s: t for s, t in totals.items() if regions.get(s) == region.id})

    month = (now + _BAKU).month
    monthly: dict[int, float] = defaultdict(float)
    for (sid, _), (pct, at, _) in best.items():
        if (at + _BAKU).month == month:
            monthly[sid] += pct
    add("month", "Bu ay", monthly)
    add("attendance", "İştirak sayına görə", {s: len(v) for s, v in by_student.items()}, "imtahan")
    add("progress", "İrəliləyiş", {s: v[-1][2] - v[0][2] for s, v in by_student.items() if len(v) > 1}, "faiz")

    my_cids = [c for c, g in courses.items() if me in g]
    if my_cids:
        cnames = dict((await db.execute(select(Course.id, Course.name).where(Course.id.in_(my_cids)))).all())
        for cid in sorted(my_cids, key=lambda c: cnames.get(c, "Kurs")):
            add("course", cnames.get(cid, "Kurs"), courses[cid])
    for kind in ("category", "subject"):
        for title, grp in groups[kind]:
            add(kind, title, grp)
    return out


async def course_rating(db: AsyncSession, course: Course, now: datetime | None = None) -> dict:
    """Kursun nəticəsi olan son imtahanında (sessiyasında) iştirak edənlərin mövsümi reytinqi."""
    start, end, out = _header(now or datetime.utcnow())
    out.update(exam_title=None, held_on=None, groups=[])
    if not out["active"]:
        return out
    exams, best, by_student, totals = await _collect(db, start, end)
    if not totals:
        return out
    links = (await db.execute(
        ticket_links(TicketOrder.student_id, ExamTicket.exam_id, ExamTicket.event_starts_at)
        .where(ExamTicket.course_id == course.id, ExamTicket.exam_id.in_(list(exams))).distinct()
    )).all()
    held: dict[int, datetime] = {}
    people: dict[int, set[int]] = defaultdict(set)
    for sid, eid, event_at in links:
        if (sid, eid) in best:
            at = event_at or best[(sid, eid)][1]
            held[eid] = max(at, held.get(eid, at))
            people[eid].add(sid)
    if not held:
        return out

    last = max(held, key=lambda e: (held[e], e))
    sess_id = exams[last].session_id
    chosen = [e for e in held if e == last or (sess_id is not None and exams[e].session_id == sess_id)]
    members = set().union(*(people[e] for e in chosen))
    sess = await db.get(ExamSession, sess_id) if sess_id is not None else None
    out.update(exam_title=(sess or exams[last]).title, held_on=(held[last] + _BAKU).date().isoformat())
    studs = {s.id: s for s in (await db.scalars(select(Student).where(Student.id.in_(list(members))))).all()}

    # Yalnız bu kursun iştirakçıları və bu kursdan alınan imtahanlar
    best = {k: v for k, v in best.items() if k[0] in members and k[0] in people.get(k[1], ())}
    by_student = {s: [x for x in by_student[s] if (s, x[1]) in best] for s in members}
    totals = {s: sum(p for *_, p in v) for s, v in by_student.items()}
    groups, _, _ = await _groups(db, exams, best, by_student, totals)

    sections = [("course", course.name, totals)]
    sections += [(k, t, g) for k in ("grade", "subject", "category") for t, g in groups[k]]
    for kind, title, grp in sections:
        mine = members & grp.keys() & studs.keys()
        if not mine:
            continue
        neg = sorted(-round(t, 1) for t in grp.values())
        rows = [{"student_id": s, "full_name": studs[s].full_name, "student_number": studs[s].student_number,
                 "points": round(grp[s], 1), "rank": bisect_left(neg, -round(grp[s], 1)) + 1} for s in mine]
        rows.sort(key=lambda r: (r["rank"], r["full_name"] or ""))
        out["groups"].append({"kind": kind, "title": title, "total": len(neg), "rows": rows})
    return out
