import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.entities import (
    Base,
    Course,
    Exam,
    ExamTicket,
    ResultStatus,
    ScanResult,
    Question,
    ScanSession,
    Student,
    TicketOrder,
    TicketOrderStatus,
    User,
)
from app.routers.public_results import booklet_result
from app.services.admit_card import AdmitCard
from app.services.admit_card import admit_token, booklet_result_token, parse_booklet_result_token


def test_token_roundtrip_and_admit_token_rejected():
    t = booklet_result_token(42)
    assert parse_booklet_result_token(t) == 42
    for bad in (admit_token(42), "42.0000", "abc"):
        with pytest.raises(ValueError):
            parse_booklet_result_token(bad)


def test_cover_renders_with_result_qr():
    from app.services.exam_booklet_face import render_cover_jpeg

    card = AdmitCard(
        order_id=77, course_name="ARZUM T-İ-M", course_address=None, course_phone=None, logo=None,
        student_name="Turqut Aydın", fin_code="1AAAAAA", grade_label="6-cı sinif", section_label="Azərbaycan",
        foreign_language_label=None, exam_type_label="6 monitorinq", block_label=None, subblock_label=None,
        exam_title="Payız imtahanı", sitting="10.01.2027 10:00", checked_in=False, status="confirmed",
        qr_url="https://bilik.sayt.cam/bilet/x", course_id=1, buyer_phone=None, buyer_email=None, price_label=None,
        created_label=None, ticket_title=None, work_number="2460582", app_password="2460582",
        course_description="ARZUM Tədris İmtahan Mərkəzi 2015-ci ildən şagirdləri buraxılış, blok və monitorinq imtahanlarına hazırlayır. "
        "Hər ay sınaq imtahanları keçirilir və nəticələr valideynlərə təqdim olunur.",
        course_email="info@arzum.az", exam_date="10.01.2027 10:00", exam_place="ARZUM binası · Bakı",
    )
    card.course_address, card.course_phone = "Bakı, Nərimanov r., Atatürk pr. 45", "+994 50 000 00 00"
    jpeg = render_cover_jpeg(card)
    assert jpeg[:3] == b"\xff\xd8\xff"

    import io

    import fitz
    from openpyxl import load_workbook

    from app.services.exam_booklet_face import render_covers_pdf, sales_excel

    card.room_name, card.seat_number = "12", 7
    with fitz.open(stream=render_covers_pdf([card]), filetype="pdf") as doc:
        text = doc[0].get_text()
    assert all(s in text for s in ("Payız imtahanı", "Otaq:", "Yer:", "12"))
    ws = load_workbook(io.BytesIO(sales_excel([card]))).active
    assert [c.value for c in ws[2]][-3:] == ["2460582", "12", 7]


def test_booklet_result_only_this_exam():
    pytest.importorskip("aiosqlite")
    import asyncio

    from starlette.requests import Request

    req = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "client": ("127.0.0.1", 1), "query_string": b""})

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        tables = [User, Course, Question, Student, Exam, ExamTicket, TicketOrder, ScanSession, ScanResult]
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all, tables=[t.__table__ for t in tables])
            async with async_sessionmaker(engine)() as db:
                db.add(Course(id=1, name="Kurs", manager_id=1))
                db.add(Student(id=5, course_id=1, student_number="2460582", full_name="Turqut Aydın"))
                db.add(Exam(id=10, title="6 monitorinq", course_id=1, question_count=0, options_per_question=4, columns_count=1))
                db.add(Exam(id=11, title="Başqa imtahan", course_id=1, question_count=0, options_per_question=4, columns_count=1))
                await db.flush()
                db.add(ExamTicket(id=3, course_id=1, exam_id=10, title="Bilet", price_amount=0))
                await db.flush()
                db.add(TicketOrder(id=77, ticket_id=3, buyer_name="T", buyer_email="a@x", status=TicketOrderStatus.CONFIRMED, student_id=5))
                db.add(ScanSession(id=1, exam_id=11, operator_id=1))
                await db.flush()
                db.add(ScanResult(session_id=1, student_id=5, image_path="x", status=ResultStatus.OK, score=90, max_score=100))
                await db.commit()

                pending = await booklet_result(req, booklet_result_token(77), db)
                assert pending["ready"] is False and pending["exam_title"] == "6 monitorinq"

                db.add(ScanSession(id=2, exam_id=10, operator_id=1))
                await db.flush()
                db.add(ScanResult(session_id=2, student_id=5, image_path="y", status=ResultStatus.OK, score=45, max_score=60))
                await db.commit()
                done = await booklet_result(req, booklet_result_token(77), db)
                assert done["ready"] is True and done["score"] == 45 and done["percent"] == 75.0
                assert "fin" not in str(done).lower()

                with pytest.raises(HTTPException):
                    await booklet_result(req, admit_token(77), db)
        finally:
            await engine.dispose()

    asyncio.run(run())
