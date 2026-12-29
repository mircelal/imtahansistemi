import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.deps import get_current_user
from app.models.entities import (
    Area, Course, CourseOperator, ExamTicket, Region, Student, TicketOrder, User, UserRole,
)
from app.routers import users as users_router
from app.services.user_map import build_user_map
from tests.test_student_course import ticket_for


def _u(i, role, **kw):
    return User(id=i, email=f"u{i}@t.az", password_hash="x", full_name=f"U{i}", role=role, **kw)


def test_users_grouped_by_area_and_course():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        tables = [Region, Area, User, Course, CourseOperator, Student, ExamTicket, TicketOrder]
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=[t.__table__ for t in tables])
        async with async_sessionmaker(engine)() as db:
            db.add_all([
                Region(id=1, name="Bakı", slug="baki", latitude=40.4, longitude=49.8),
                Area(id=2, region_id=1, name="Yasamal", slug="yasamal"),
                Course(id=3, name="Kurs", manager_id=1, latitude=40.45, longitude=49.78),
                CourseOperator(course_id=3, operator_user_id=2),
                Student(id=9, student_number="1", full_name="S"),
                *ticket_for(9, 3),
                _u(1, UserRole.MANAGER),
                _u(2, UserRole.OPERATOR),
                _u(3, UserRole.STUDENT, preferred_region_id=1, preferred_area_id=2),
                _u(4, UserRole.STUDENT, preferred_region_id=1),
                _u(5, UserRole.STUDENT, linked_student_id=9),
                _u(6, UserRole.ADMIN),
            ])
            await db.commit()
            data = await build_user_map(db)
        await engine.dispose()
        return data

    data = asyncio.run(run())
    got = {g["key"]: [u["id"] for u in g["users"]] for g in data["groups"]}
    assert got == {"course-3": [1, 2, 5], "area-2": [3], "region-1": [4]}
    assert [u["id"] for u in data["unplaced"]] == [6]


def test_map_is_admin_only():
    app = FastAPI()
    app.include_router(users_router.router)

    async def _db():
        yield None

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1, role=UserRole.MANAGER)
    app.dependency_overrides[get_db] = _db
    assert TestClient(app).get("/api/users/map").status_code == 403
