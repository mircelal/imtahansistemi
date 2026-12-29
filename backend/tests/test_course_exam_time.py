import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import Course, CourseExamListing, Exam, ExamSession, ExamTicket, Student, UserRole
from app.routers import course_exam_sales as r
from app.schemas.course_exam_sales import CourseExamTime
from app.services import course_exam_listings as svc
from app.services import exam_sale_marketplace as m


def test_manager_sets_time_only_for_own_course(monkeypatch):
    pytest.importorskip("aiosqlite")
    monkeypatch.setattr(r, "_require_flag", lambda: None)
    at = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)
    manager = SimpleNamespace(id=1, role=UserRole.MANAGER)

    async def put(db, course_id, when=at, user=manager, exam_id=10):
        return await r.set_exam_time(course_id, exam_id, CourseExamTime(starts_at=when), db=db, user=user)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as db:
                student = Student(id=1, student_number="1", full_name="S", grade_level=6, language_section="az")
                exam = Exam(id=10, title="E", question_count=0, options_per_question=4, columns_count=1,
                            session_id=1, grade_level=6, b2c_sale_published=True, b2c_sale_all_courses=True)
                db.add_all([student, ExamSession(id=1, title="S"), exam,
                            Course(id=1, name="A", manager_id=1), Course(id=2, name="B", manager_id=2),
                            CourseExamListing(course_id=2, exam_id=10, session_id=1, exam_type_slug="sinif")])
                await db.commit()

                for kwargs in ({"course_id": 2}, {"course_id": 1, "when": at - timedelta(days=9)},
                               {"course_id": 1, "user": SimpleNamespace(id=3, role=UserRole.ADMIN)}):
                    with pytest.raises(HTTPException):
                        await put(db, **kwargs)

                assert (await put(db, 1)).starts_at == at
                ticket = await db.scalar(select(ExamTicket))
                assert ticket.course_id == 1 and not ticket.is_active and exam.scheduled_at is None
                assert (await svc.list_eligible_exams(db, 1))[0]["starts_at"] == at
                assert (await svc.list_eligible_exams(db, 2))[0]["starts_at"] is None

                await svc.create_listing(db, course_id=1, exam_id=10, default_price_amount=5,
                                         currency="AZN", created_by_id=1)
                assert ticket.is_active
                assert (await m.list_marketplace_listings(db, course_id=1, student=student))[0]["scheduled_at"] == at
                assert (await m.list_marketplace_listings(db, course_id=2, student=student))[0]["scheduled_at"] is None
        finally:
            await engine.dispose()

    asyncio.run(run())
