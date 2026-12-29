import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import Course, CourseExamListing, Exam, ExamB2cSaleCourse, Student
from app.services import exam_sale_marketplace as m


def _exam(i, grade, section):
    return Exam(id=i, title=f"E{i}", question_count=0, options_per_question=4, columns_count=1,
                session_id=1, grade_level=grade, language_section=section,
                b2c_sale_published=True, b2c_sale_all_courses=True)


def _listing(course_id, exam_id):
    return CourseExamListing(course_id=course_id, exam_id=exam_id, session_id=1, exam_type_slug="sinif")


def test_courses_match_student_grade_and_section():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        tables = [Course, Exam, CourseExamListing, ExamB2cSaleCourse, Student]
        try:
            await check(engine, tables)
        finally:
            await engine.dispose()

    async def check(engine, tables):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=[t.__table__ for t in tables])
        async with async_sessionmaker(engine)() as db:
            student = Student(id=1, student_number="1", full_name="S", grade_level=6, language_section="az")
            db.add_all([
                student,
                Course(id=1, name="A", manager_id=1, description="Haqqında", logo_object_key="k",
                       latitude=40.4, longitude=49.8),
                Course(id=2, name="B", manager_id=1),
                Course(id=3, name="C", manager_id=1, logo_object_key="k3"),
                _exam(10, 6, "az"), _exam(11, 6, "rus"), _exam(12, 7, "az"),
                _listing(1, 10), _listing(1, 11), _listing(2, 12),
            ])
            await db.commit()
            await db.refresh(student)
            rows = await m.list_marketplace_courses(db, q=None, region_id=None, area_id=None, student=student)
            assert [(r["course_id"], r["exam_ids"], r["active_listing_count"]) for r in rows] == [(1, [10], 1)]
            detail = await m.get_marketplace_course(db, 1, student)
            assert detail["description"] == "Haqqında" and detail["has_logo"] and detail["latitude"] == 40.4
            assert await m.get_marketplace_course_logo(db, 1) == ("k", "image/png")
            with pytest.raises(HTTPException):
                await m.get_marketplace_course_logo(db, 3)

    asyncio.run(run())
