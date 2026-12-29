import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import (
    Course, CourseRoom, Exam, ExamSaleApplication, ExamSession, ExamTicket, Student, TicketOrder,
    TicketOrderStatus, TicketSeat, User,
)
from app.services import seating
from app.services.admit_ticket_pdf import admit_pdf_to_jpg, build_admit_pdf_bytes


def test_pick_seat_groups_same_class():
    rooms = [SimpleNamespace(id=1, capacity=3), SimpleNamespace(id=2, capacity=3)]
    occ = {1: [(1, (6, "az"))]}
    assert seating.pick_seat(rooms, occ, (6, "az")) == (1, 2)
    assert seating.pick_seat(rooms, occ, (6, "rus")) == (2, 1)


def _add(db, i):
    db.add_all([
        Student(id=i, student_number=f"100{i}", full_name=f"Şagird {i}", grade_level=6, language_section="az"),
        TicketOrder(id=i, ticket_id=1, buyer_name="S", buyer_email=f"s{i}@t.az", student_id=i,
                    status=TicketOrderStatus.CONFIRMED),
        ExamSaleApplication(id=i, listing_id=1, course_id=1, exam_id=10, user_id=i, student_id=i,
                            student_full_name="S", grade_level=6, status="confirmed", ticket_order_id=i),
    ])


def test_seating_flow():
    pytest.importorskip("aiosqlite")

    async def check(engine):
        tables = [User, Course, ExamSession, Exam, ExamTicket, Student, TicketOrder, ExamSaleApplication,
                  CourseRoom, TicketSeat]
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=[t.__table__ for t in tables])
        async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as db:
            db.add_all([
                Course(id=1, name="Kurs", manager_id=1, address="Xırdalan"),
                ExamSession(id=5, title="Payız"),
                Exam(id=10, title="Monitorinq", question_count=0, options_per_question=4, columns_count=1,
                     session_id=5, grade_level=6),
                ExamTicket(id=1, course_id=1, exam_id=10, title="B"),
            ])
            _add(db, 1)
            await db.commit()
            assert await seating.auto_assign(db, 1, order_id=1) == 0

            db.add(CourseRoom(id=1, course_id=1, name="3", capacity=2))
            await db.flush()
            assert await seating.auto_assign(db, 1, order_id=1) == 1
            await seating.move_seat(db, 1, 1, 1, 2)
            _add(db, 2)
            await db.flush()
            await seating.auto_assign(db, 1, order_id=2)
            assert await seating.seats_for(db, [1, 2]) == {1: ("3", 2), 2: ("3", 1)}
            with pytest.raises(HTTPException):
                await seating.move_seat(db, 1, 2, 1, 2)

            _add(db, 3)
            await db.flush()
            with pytest.raises(HTTPException):
                await seating.auto_assign(db, 1, order_id=3)

            (await db.get(TicketOrder, 2)).status = TicketOrderStatus.CANCELLED
            await db.flush()
            await seating.auto_assign(db, 1, order_id=3)
            assert (await seating.seats_for(db, [3]))[3] == ("3", 1)
            data = await seating.overview(db, 1)
            assert data["participants"][0]["scope_title"] == "Payız"

            pdf = await build_admit_pdf_bytes(db, user=SimpleNamespace(linked_student_id=1, email="x"), order_id=1)
            assert admit_pdf_to_jpg(pdf)[:2] == b"\xff\xd8"

            from app.services.admit_card import load_admit_card

            card = await load_admit_card(db, 1)
            assert (card.room_name, card.seat_number) == ("3", 2)
            assert card.exam_type_label != card.exam_type_code

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            await check(engine)
        finally:
            await engine.dispose()

    asyncio.run(run())
