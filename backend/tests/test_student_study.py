import asyncio
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import Student, TicketOrder, TicketOrderStatus, User, UserRole
from app.routers import student_portal, students_admin
from app.schemas.courses import AdminStudentUpdate
from app.schemas.student_portal import StudentProfileUpdate
from app.services.ticket_helpers import sale_grade_level, sale_language_section


def test_study_update_keeps_old_tickets(monkeypatch):
    pytest.importorskip("aiosqlite")

    async def fake_profile(db, st, account_user=None):
        return st

    monkeypatch.setattr(student_portal, "build_student_profile", fake_profile)
    monkeypatch.setattr(students_admin, "build_student_profile", fake_profile)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[m.__table__ for m in (User, Student, TicketOrder)])
            async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as db:
                user = User(id=1, email="a@t.az", full_name="A", password_hash="x", role=UserRole.STUDENT,
                            linked_student_id=1)
                db.add_all([
                    Student(id=1, student_number="100001", full_name="A", grade_level=6, language_section="az"),
                    user,
                    TicketOrder(id=1, ticket_id=1, buyer_name="A", buyer_email="a@t.az", student_id=1,
                                status=TicketOrderStatus.CONFIRMED),
                ])
                await db.commit()
                st = await student_portal.update_my_student_profile(
                    StudentProfileUpdate(grade_level=7, language_section="rus", foreign_language="ingilis"),
                    user=user, db=db,
                )
                assert (st.grade_level, st.language_section, st.foreign_language) == (7, "rus", "ingilis")
                assert user.grade_label == "7-ci sinif"
                order = await db.get(TicketOrder, 1)
                assert order.language_section == "az"
                exam = SimpleNamespace(grade_level=6, language_section="az")
                assert (sale_grade_level(st, exam), sale_language_section(st, exam)) == (6, "az")

                st = await students_admin.admin_update_student(
                    1, AdminStudentUpdate(grade_level=8, foreign_language=None), db=db,
                    user=SimpleNamespace(role=UserRole.ADMIN),
                )
                assert (st.grade_level, st.language_section, st.foreign_language) == (8, "rus", None)
        finally:
            await engine.dispose()

    asyncio.run(run())
