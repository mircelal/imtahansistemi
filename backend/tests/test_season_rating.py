import asyncio
from datetime import datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import Course, Exam, Region, ScanResult, ScanSession, Student, User, UserRole
from app.services.season_rating import course_rating, season_rating, season_window
from tests.test_student_course import ticket_for


def test_window():
    assert season_window(datetime(2027, 1, 9, 19, 59))[2] is False
    assert season_window(datetime(2027, 1, 9, 20, 0))[2] is True
    assert season_window(datetime(2027, 6, 14, 19, 59))[2] is True
    start, _, active = season_window(datetime(2027, 6, 14, 20, 0))
    assert not active and start == datetime(2028, 1, 9, 20, 0)


def test_rating_sums_percents_across_grades():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False)() as db:
                studs = [Student(id=i, student_number=str(i), full_name="S", grade_level=g)
                         for i, g in ((1, 8), (2, 8), (3, 9), (4, None))]
                db.add_all(studs)
                for i, when in ((1, datetime(2027, 2, 1)), (2, datetime(2027, 3, 1)), (3, datetime(2026, 12, 1))):
                    db.add(Exam(id=i, title="E", question_count=1, options_per_question=5, columns_count=1,
                                created_by_id=1, grade_level=8, scheduled_at=when))
                    db.add(ScanSession(id=i, exam_id=i, operator_id=1))
                for sid, eid, score, mx in ((1, 1, 630, 700), (1, 3, 100, 100), (2, 1, 280, 400),
                                            (2, 2, 70, 100), (2, 2, 10, 100), (3, 1, 100, 100), (4, 1, 50, 100)):
                    db.add(ScanResult(session_id=eid, student_id=sid, image_path="a", score=score, max_score=mx,
                                      score_breakdown={"by_subject_raw": {"m": {"earned": score, "max": mx}},
                                                       "subject_titles": {"m": "Riyaziyyat"}}))
                db.add_all([Region(id=1, name="Bakı", slug="baki"), Course(id=1, name="Kurs A", manager_id=1),
                            *ticket_for(1, 1, 1), *ticket_for(2, 1, 1)])
                for i in (1, 2):
                    db.add(User(email=f"{i}@t.az", password_hash="x", full_name="S", role=UserRole.STUDENT,
                                linked_student_id=i, preferred_region_id=1))
                await db.commit()

                now = datetime(2027, 4, 1)
                r = await season_rating(db, studs[0], now)
                assert (r["points"], r["exam_count"], r["rank"], r["total"], r["points_to_next"]) == (90, 1, 3, 4, 10)
                r = await season_rating(db, studs[1], now)
                assert (r["points"], r["exam_count"], r["rank"]) == (140, 2, 1)
                r2 = await season_rating(db, studs[1], datetime(2027, 3, 20))
                got = {e["kind"]: (e["points"], e["rank"], e["total"]) for e in r2["extra"]}
                assert got == {
                    "grade": (140, 1, 3), "region": (140, 1, 2), "month": (70, 1, 1),
                    "attendance": (2, 1, 4), "progress": (0, 1, 1), "course": (70, 2, 2),
                    "category": (140, 1, 4), "subject": (140, 1, 4),
                }
                course = await db.get(Course, 1)
                c = await course_rating(db, course, now)
                assert c["held_on"] == "2027-02-01"
                assert [g["kind"] for g in c["groups"]] == ["course", "grade", "subject", "category"]
                for g in c["groups"]:  # başqa kursların iştirakçıları və imtahanları sayılmır
                    assert g["total"] == 2
                    assert [(r["student_id"], r["points"], r["rank"]) for r in g["rows"]] == [(1, 90, 1), (2, 70, 2)]
                db.add_all(ticket_for(2, 1, 2))
                await db.commit()
                c = await course_rating(db, course, now)
                assert c["held_on"] == "2027-03-01"
                g = c["groups"][0]
                assert g["total"] == 1 and [(r["student_id"], r["points"], r["rank"]) for r in g["rows"]] == [(2, 140, 1)]
                assert (await season_rating(db, studs[3], now))["rank"] == 4
                r = await season_rating(db, studs[0], datetime(2027, 7, 1))
                assert not r["active"] and r["rank"] is None and r["starts_on"] == "2028-01-10"
        finally:
            await engine.dispose()

    asyncio.run(run())
