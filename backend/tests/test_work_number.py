import asyncio

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.entities import Base, Student
from app.services.student_codes import allocate_work_number, is_valid_work_number, work_number_check_digit
from app.services.student_resolve import async_resolve_student_id_from_scan

CARD7 = {"identity_fields": [{"kind": "digits", "id": "student_code", "label": "İş nömrəsi", "count": 7}]}


def _bubbles(code: str) -> dict:
    return {f"id_student_code{i}": ch for i, ch in enumerate(code, start=1)}


def test_check_digit_catches_single_digit_and_swap_errors():
    code = "123456" + work_number_check_digit("123456")
    assert is_valid_work_number(code)
    for i in range(7):
        for d in "0123456789":
            if d != code[i]:
                assert not is_valid_work_number(code[:i] + d + code[i + 1 :])
    assert not is_valid_work_number(code[1] + code[0] + code[2:])
    assert not is_valid_work_number("123456")
    assert not is_valid_work_number(None)


def test_allocate_and_resolve_from_7_digit_card():
    pytest.importorskip("aiosqlite")

    class Exam:
        course_id = 5

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[Student.__table__])
            async with async_sessionmaker(engine)() as db:
                code = await allocate_work_number(db)
                assert is_valid_work_number(code) and code[0] != "0"
                st = Student(course_id=9, student_number=code, full_name="Test Şagird")
                db.add(st)
                await db.flush()
                assert await async_resolve_student_id_from_scan(db, Exam(), _bubbles(code), CARD7) == (st.id, None)
                bad = code[:6] + str((int(code[6]) + 1) % 10)
                assert await async_resolve_student_id_from_scan(db, Exam(), _bubbles(bad), CARD7) == (None, None)
                assert await async_resolve_student_id_from_scan(db, Exam(), _bubbles(code[:5]), CARD7) == (None, None)
        finally:
            await engine.dispose()

    asyncio.run(run())
