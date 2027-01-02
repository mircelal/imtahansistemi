import asyncio
from datetime import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.entities import (
    AnswerKey,
    Base,
    Course,
    Exam,
    ExamTicket,
    ExamType,
    Certificate,
    CertificateProgram,
    ExamSession,
    CourseExamListing,
    CourseExamListingGradePrice,
    ExamSaleApplication,
    ExamSessionCourse,
    EssayGrade,
    ExamTicket,
    ManualCorrection,
    Question,
    QuestionType,
    ScanResult,
    ScanSession,
    SessionStatus,
    Student,
    SystemBrainMessage,
    TicketOrder,
    TicketOrderStatus,
    User,
    UserRole,
    AiBrainSet,
)
from app.services.brain_exam_command import (
    ExamDraft,
    apply_text,
    key_errors,
    looks_like_create,
    next_prompt,
    parse_answers,
    parse_type,
    parse_variants,
    try_exam_create_command,
    _patch_answers,
)
from app.services.brain_set_command import parse_set_command
from app.services.system_brain import pack_message_content


def test_create_phrase_does_not_steal_set_command():
    assert looks_like_create("İmtahan yarat, növü VI sinif monitorinq")
    assert not looks_like_create("4 sinif 1 sual göstər")
    assert parse_set_command("4 sinif 1 sual göstər") is not None


def test_parse_monitorinq_and_variants():
    assert parse_type("VI sinif monitorinq")[:2] == ("monitorinq_vi", 6)
    assert parse_type("6 fənn sınağı")[0] == "monitorinq_6"
    assert parse_type("6 monitorinq")[2] is True
    assert parse_variants("Variant A və B") == ["A", "B"]


def test_numbered_answers_cover_special_questions():
    rule_count = 75
    parts = []
    for n in range(1, rule_count + 1):
        if n in (13, 25, 60, 72):
            parts.append(f"{n}-")
        elif n >= 73:
            parts.append(f"{n} {n}")
        else:
            parts.append(f"{n}A")
    text = "Variant A: " + " ".join(parts)
    parsed = parse_answers(text, "monitorinq_vi", ["A"])
    assert len(parsed["A"]) == 75
    assert key_errors("monitorinq_vi", parsed["A"]) is None


def test_patch_reads_one_question():
    assert _patch_answers("12-ci sual C", 60) == {12: "C"}
    assert _patch_answers("1-ci sual C", 60) == {1: "C"}


def test_pending_card_keeps_long_answer_state():
    draft = ExamDraft(slug="monitorinq_vi", grade=6, variants=["A"], keys={"A": {str(i): "A" for i in range(1, 76)}})
    prompt = next_prompt(draft)
    assert prompt is not None
    packed = pack_message_content(prompt.answer, prompt.cards)
    assert "examcreate:" in packed
    assert packed.count('"75"') >= 1 or "75" in packed


def test_voice_create_waits_for_confirm_then_writes_keys():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                for slug, label in (("sinif", "Sinif"), ("buraxilis", "Buraxılış"), ("blok", "Blok"), ("custom", "Sərbəst")):
                    db.add(ExamType(slug=slug, label=label, is_active=True))
                await db.commit()
                admin = await db.get(User, 1)
                first = await try_exam_create_command(db, admin, "İmtahan yarat")
                assert first is not None and "növ" in first.answer.lower()
                db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(first.answer, first.cards)))
                await db.commit()

                answers = []
                for n in range(1, 61):
                    if n in (16, 30, 40, 57):
                        answers.append(f"{n}-")
                    elif n >= 58:
                        answers.append(f"{n} 12")
                    else:
                        answers.append(f"{n}B")
                second = await try_exam_create_command(
                    db, admin, "IV sinif monitorinq, variant A. " + " ".join(answers)
                )
                assert second is not None and "Yaradım" in second.answer
                assert (await db.scalar(select(func.count()).select_from(Exam))) == 0
                db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(second.answer, second.cards)))
                await db.commit()

                third = await try_exam_create_command(db, admin, "Bəli, yarat")
                assert third is not None and "yaradıldı" in third.answer
                db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(third.answer, third.cards)))
                await db.commit()
                exam = await db.scalar(select(Exam).order_by(Exam.id.desc()))
                assert exam is not None
                assert exam.question_count == 60
                assert exam.grade_level == 4
                keys = await db.scalar(select(func.count()).select_from(AnswerKey).where(AnswerKey.exam_id == exam.id))
                assert keys == 60

                ask = await try_exam_create_command(db, admin, "Son imtahanın cavab açarını dəyiş")
                assert ask is not None and "sual" in ask.answer.lower()
                db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(ask.answer, ask.cards)))
                await db.commit()
                confirm = await try_exam_create_command(db, admin, "1-ci sual C")
                assert confirm is not None and "Yazım" in confirm.answer
                db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(confirm.answer, confirm.cards)))
                await db.commit()
                saved = await try_exam_create_command(db, admin, "Bəli, yaz")
                assert saved is not None and "yazıldı" in saved.answer
                first = await db.scalar(
                    select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.question_number == 1, AnswerKey.variant == "A")
                )
                second_q = await db.scalar(
                    select(AnswerKey).where(AnswerKey.exam_id == exam.id, AnswerKey.question_number == 2, AnswerKey.variant == "A")
                )
                assert first is not None and first.correct_answer == "C"
                assert second_q is not None and second_q.correct_answer == "B"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_ticket_sale_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, can_create_own_exams=True))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=4, language_section="az"))
                db.add(ExamType(slug="sinif", label="Sinif", is_active=True))
                await db.commit()
                manager = await db.get(User, 2)
                db.add(
                    Exam(
                        id=4,
                        course_id=1,
                        title="IV sinif monitorinq (ARTİ)",
                        question_count=60,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=4,
                        exam_category="sinif",
                        content_mode="answer_key_only",
                        list_price_amount=5,
                        created_by_id=2,
                    )
                )
                await db.commit()

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Son imtahana bilet sat")
                assert "şagird" in first.answer.lower() or "Şagird" in first.answer
                second = await say("Əli Vəliyev")
                assert "FİN" in second.answer or "FIN" in second.answer
                third = await say("1A2B3C4")
                assert "Satım" in third.answer
                assert (await db.scalar(select(func.count()).select_from(TicketOrder))) == 0
                done = await say("Bəli, sat")
                assert "satıldı" in done.answer
                assert (await db.scalar(select(func.count()).select_from(TicketOrder))) == 1
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_ticket_check_shows_status():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(User(id=3, email="ali@local.az", password_hash="x", full_name="Əli Vəliyev", role=UserRole.STUDENT, fin_code="1A2B3C4", linked_student_id=1))
                db.add(Exam(id=1, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=1, course_id=1, exam_id=1, title="VI sinif monitorinq"))
                db.add(TicketOrder(id=7, ticket_id=1, buyer_name="Əli Vəliyev", buyer_email="a@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Bilet yoxla")
                assert "FİN" in first.answer or "kod" in first.answer
                shown = await say("1A2B3C4")
                assert "keçərlidir" in shown.answer
                assert "Daxil edim" in shown.answer
                assert "1A2B3C4" not in shown.answer
                order = await db.get(TicketOrder, 7)
                assert order is not None and order.checked_in_at is None
                done = await say("Bəli, daxil et")
                assert "qeydə alındı" in done.answer
                await db.refresh(order)
                assert order.checked_in_at is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_scan_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["scan"]))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Skan et")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/scan?exam=4"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_results_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["scan", "reports"]))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Nəticələri göstər")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/reports?exam=4"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_booklet_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["question_booklets"]))
                db.add(ExamSession(id=1, title="Sessiya", resale_enabled=True, created_by_id=2, capacity_matrix={
                    "_sales_fee_plan": {"mode": "pdf_and_scan", "per_ticket_amount": 0, "per_scan_amount": 2}}))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(Exam(
                    id=4, title="9-cu sinif buraxılış", session_id=1, question_count=75, options_per_question=5,
                    columns_count=1, grade_level=9, created_by_id=2, external_booklet_object_key="k",
                    b2c_sale_published=True, b2c_sale_all_courses=True, resale_enabled=True,
                ))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Kitabçanı aç")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("9-cu sinif buraxılış №4")
                assert opened.navigate_to == "/question-booklets?exam=4&course=1"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_certificates_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["certificates"]))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(CertificateProgram(id=3, course_id=1, name="Kurs sertifikatı"))
                db.add(Certificate(
                    id=5, code="CERT1", verify_token="tok1", program_id=3, course_id=1, student_id=1,
                    exam_id=4, student_name="Əli Vəliyev", exam_title="VI sinif monitorinq",
                ))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Sertifikatları göstər")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/certificates?exam=4&program=3&tab=issued&course=1"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_sold_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["courses"]))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(
                    id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az",
                    student_id=1, status=TicketOrderStatus.CONFIRMED,
                ))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Satılanları göstər")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/courses/1?tab=sales&exam=4&period=all"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_student_answer_opens_sheet():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["scan"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(AnswerKey(exam_id=4, question_number=1, correct_answer="A", points=1.0, variant="A"))
                db.add(AnswerKey(exam_id=4, question_number=2, correct_answer="C", points=1.0, variant="A"))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(
                    id=11, session_id=3, student_id=1, image_path="sheet.jpg",
                    detected_answers={"Q1": "A", "Q2": "B", "id_var": "A"},
                    score=1.0, max_score=2.0, status="ok",
                    score_breakdown={"by_question": {
                        "1": {"earned": 1, "max": 1, "status": "ok"},
                        "2": {"earned": 0, "max": 1, "status": "wrong"},
                    }},
                ))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                by_name = await say("Əli Vəliyevin cavabını de")
                assert by_name.navigate_to == "/scan?exam=4&session=3&step=3&result=11"
                assert "2-ci sual" in by_name.answer and "düzgün C" in by_name.answer
                by_code = await say("iş nömrəsi 1234560 cavabını de")
                assert by_code.navigate_to == "/scan?exam=4&session=3&step=3&result=11"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_scan_answer_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["scan"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(AnswerKey(exam_id=4, question_number=1, correct_answer="A", points=1.0, variant="A"))
                db.add(AnswerKey(exam_id=4, question_number=2, correct_answer="C", points=1.0, variant="A"))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(
                    id=11, session_id=3, student_id=1, image_path="sheet.jpg",
                    detected_answers={"Q1": "A", "Q2": "B", "id_var": "A"},
                    score=1.0, max_score=2.0, status="ok",
                ))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Əli Vəliyevin skan cavabını dəyiş")
                assert "sual" in first.answer.lower()
                asked = await say("2-ci sual C")
                assert "Dəyişim" in asked.answer and "B → C" in asked.answer
                assert (await db.scalar(select(func.count()).select_from(ManualCorrection))) == 0
                done = await say("Bəli, dəyiş")
                assert "2" in done.answer
                assert done.navigate_to == "/scan?exam=4&session=3&step=3&result=11"
                row = await db.get(ScanResult, 11)
                assert row is not None and str((row.detected_answers or {}).get("Q2") or "") == "C"
                assert float(row.score or 0) == 2.0
                assert (await db.scalar(select(func.count()).select_from(ManualCorrection))) == 1
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_essay_grade_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["essay_grading"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(Question(id=5, exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0, options={"model_answer": "Bakı"}))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={"Q1": "A"}, score=0.0, max_score=2.0, status="ok"))
                db.add(EssayGrade(scan_result_id=11, question_id=5, question_number=2, awarded_points=1.0, max_points=2.0, graded_by=2, notes="saxla"))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Əli Vəliyevin açıq sual balını dəyiş")
                assert "bal" in first.answer.lower()
                asked = await say("2")
                assert "Dəyişim" in asked.answer and "1" in asked.answer and "2" in asked.answer
                grade = await db.scalar(select(EssayGrade).where(EssayGrade.scan_result_id == 11))
                assert grade is not None and float(grade.awarded_points) == 1.0
                done = await say("Bəli, dəyiş")
                assert done.navigate_to == "/yoxlama/4/cavab/p-11-2"
                grade = await db.scalar(select(EssayGrade).where(EssayGrade.scan_result_id == 11))
                assert grade is not None and float(grade.awarded_points) == 2.0 and grade.notes == "saxla"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_essay_submit_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["essay_grading"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(Question(id=5, exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0, options={"model_answer": "Bakı"}))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={"Q1": "A"}, score=0.0, max_score=2.0, status="ok"))
                db.add(EssayGrade(scan_result_id=11, question_id=5, question_number=2, awarded_points=1.0, max_points=2.0, graded_by=2, notes="saxla"))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Açıq sualları təsdiqlə")
                assert "Təsdiqləyim" in asked.answer and "1" in asked.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.essay_results_submitted_at is None
                done = await say("Bəli, təsdiqlə")
                assert done.navigate_to == "/yoxlama/4"
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.essay_results_submitted_at is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_essay_reopen_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["essay_grading"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(
                    Exam(
                        id=4,
                        course_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        essay_grading_status="submitted",
                        essay_results_submitted_at=datetime.utcnow(),
                    )
                )
                db.add(Question(id=5, exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0, options={"model_answer": "Bakı"}))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={"Q1": "A"}, score=1.0, max_score=2.0, status="ok"))
                db.add(EssayGrade(scan_result_id=11, question_id=5, question_number=2, awarded_points=1.0, max_points=2.0, graded_by=2, notes="saxla"))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Açıq sualları yenidən aç")
                assert "Açım" in asked.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.essay_results_submitted_at is not None
                done = await say("Bəli, aç")
                assert done.navigate_to == "/yoxlama/4"
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.essay_results_submitted_at is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_price_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        course_id=None,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet", price_amount=5.0, is_active=True))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Qiyməti dəyiş")
                assert "5" in first.answer
                asked = await say("8")
                assert "Dəyişim" in asked.answer and "5" in asked.answer and "8" in asked.answer
                ticket = await db.get(ExamTicket, 8)
                assert ticket is not None and float(ticket.price_amount or 0) == 5.0
                done = await say("Bəli, dəyiş")
                assert done.navigate_to == "/sales-tools"
                ticket = await db.get(ExamTicket, 8)
                listing = await db.scalar(select(CourseExamListing).where(CourseExamListing.exam_id == 4))
                assert ticket is not None and float(ticket.price_amount or 0) == 8.0
                assert listing is not None and float(listing.default_price_amount or 0) == 8.0
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_grade_price_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet", price_amount=5.0, is_active=True))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("6-cı sinif qiymətini dəyiş")
                assert "5" in first.answer and "sinif" in first.answer
                asked = await say("10")
                assert "Dəyişim" in asked.answer and "5" in asked.answer and "10" in asked.answer
                row = await db.scalar(select(CourseExamListingGradePrice).where(CourseExamListingGradePrice.grade_level == 6))
                assert row is None
                done = await say("Bəli, dəyiş")
                assert done.navigate_to == "/courses/1?tab=exam-sales"
                row = await db.scalar(select(CourseExamListingGradePrice).where(CourseExamListingGradePrice.grade_level == 6))
                assert row is not None and float(row.price_amount or 0) == 10.0
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_listing_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("İmtahanı satışa çıxar")
                assert "Satışa çıxarım" in asked.answer and "5" in asked.answer
                listing = await db.scalar(select(CourseExamListing).where(CourseExamListing.exam_id == 4))
                assert listing is None
                done = await say("Bəli, satışa çıxar")
                assert done.navigate_to == "/courses/1?tab=exam-sales"
                listing = await db.scalar(select(CourseExamListing).where(CourseExamListing.exam_id == 4))
                assert listing is not None and listing.is_active and float(listing.default_price_amount or 0) == 5.0
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_listing_state_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(
                    CourseExamListing(
                        id=7,
                        course_id=1,
                        exam_id=4,
                        session_id=1,
                        exam_type_slug="monitorinq",
                        default_price_amount=5.0,
                        currency="AZN",
                        is_active=True,
                    )
                )
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Satışı deaktiv et")
                assert "Deaktiv edim" in asked.answer
                listing = await db.get(CourseExamListing, 7)
                assert listing is not None and listing.is_active
                done = await say("Bəli, deaktiv et")
                assert done.navigate_to == "/courses/1?tab=exam-sales"
                listing = await db.get(CourseExamListing, 7)
                assert listing is not None and not listing.is_active
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_exam_time_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet", price_amount=5.0, is_active=True))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Başlama vaxtını dəyiş")
                assert "təyin edilməyib" in first.answer
                asked = await say("15.01.2028 10:00")
                assert "Dəyişim" in asked.answer and "15.01.2028 10:00" in asked.answer
                ticket = await db.get(ExamTicket, 8)
                assert ticket is not None and ticket.event_starts_at is None
                done = await say("Bəli, dəyiş")
                assert done.navigate_to == "/sales-tools"
                ticket = await db.get(ExamTicket, 8)
                assert ticket is not None and ticket.event_starts_at is not None
                assert ticket.event_starts_at.hour == 6
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_application_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=3, email="ali@local.az", password_hash="x", full_name="Əli Vəliyev", role=UserRole.STUDENT))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(
                    CourseExamListing(
                        id=7,
                        course_id=1,
                        exam_id=4,
                        session_id=1,
                        exam_type_slug="monitorinq",
                        default_price_amount=8.0,
                        currency="AZN",
                        is_active=True,
                    )
                )
                db.add(
                    ExamSaleApplication(
                        id=11,
                        listing_id=7,
                        course_id=1,
                        exam_id=4,
                        user_id=3,
                        student_id=1,
                        student_full_name="Əli Vəliyev",
                        grade_level=6,
                        price_amount=8.0,
                        currency="AZN",
                        status="pending",
                    )
                )
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Əli Vəliyevin müraciətini təsdiqlə")
                assert "Təsdiqləyim" in asked.answer and "Əli" in asked.answer
                app = await db.get(ExamSaleApplication, 11)
                assert app is not None and app.status == "pending" and app.ticket_order_id is None
                done = await say("Bəli, təsdiqlə")
                assert done.navigate_to == "/sales-tools?tab=applications"
                app = await db.get(ExamSaleApplication, 11)
                assert app is not None and app.status == "confirmed" and app.ticket_order_id is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_application_reject_waits_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=3, email="ali@local.az", password_hash="x", full_name="Əli Vəliyev", role=UserRole.STUDENT))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(
                    CourseExamListing(
                        id=7,
                        course_id=1,
                        exam_id=4,
                        session_id=1,
                        exam_type_slug="monitorinq",
                        default_price_amount=8.0,
                        currency="AZN",
                        is_active=True,
                    )
                )
                db.add(
                    ExamSaleApplication(
                        id=11,
                        listing_id=7,
                        course_id=1,
                        exam_id=4,
                        user_id=3,
                        student_id=1,
                        student_full_name="Əli Vəliyev",
                        grade_level=6,
                        price_amount=8.0,
                        currency="AZN",
                        status="pending",
                    )
                )
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Əli Vəliyevin müraciətini rədd et")
                assert "Rədd edim" in asked.answer and "Əli" in asked.answer
                app = await db.get(ExamSaleApplication, 11)
                assert app is not None and app.status == "pending" and app.ticket_order_id is None
                done = await say("Bəli, rədd et")
                assert done.navigate_to == "/sales-tools?tab=applications"
                app = await db.get(ExamSaleApplication, 11)
                assert app is not None and app.status == "rejected" and app.ticket_order_id is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_essay_answer_shows_student_work():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["essay_grading"]))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6, language_section="az"))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(ExamTicket(id=8, course_id=1, exam_id=4, title="Bilet"))
                db.add(TicketOrder(id=9, ticket_id=8, buyer_name="Əli Vəliyev", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(Question(id=5, exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0, options={"model_answer": "Bakı", "rubric": "Şəhər adı"}))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={"Q1": "A"}, score=0.0, max_score=2.0, status="ok", essay_crops={"2": "crop.jpg"}))
                db.add(EssayGrade(scan_result_id=11, question_id=5, question_number=2, awarded_points=1.0, max_points=2.0, graded_by=2, ai_ocr_text="Bakı şəhəri", ai_suggested_points=1.0, ai_reason="Yaxın cavab"))
                await db.commit()
                manager = await db.get(User, 2)

                res = await try_exam_create_command(db, manager, "Əli Vəliyevin açıq sualını göstər")
                assert res is not None
                assert "Bakı şəhəri" in res.answer and "Bakı" in res.answer and "1" in res.answer
                assert res.navigate_to == "/yoxlama/4/cavab/p-11-2"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_essay_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["essay_grading"]))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=2, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                db.add(Question(exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="Açıq sual", points=2.0))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Açıq sualları yoxla")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/yoxlama/4"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_answers_opens_exam():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["answers"]))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=75, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                first = await say("Cavabları göstər")
                assert "imtahan" in first.answer.lower() or "İmtahan" in first.answer
                opened = await say("VI sinif monitorinq №4")
                assert opened.navigate_to == "/exams?exam=4&wizardStep=2"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_remaining_batch_waits_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from types import SimpleNamespace

    from app.models.entities import AnswerSheetLayoutPreset, BankQuestion, CourseRoom, ExamScoringProfile
    from app.services import brain_batch_commands

    monkeypatch.setattr(brain_batch_commands, "get_settings", lambda: SimpleNamespace(course_exam_b2c_sales_enabled=True))

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(
                    Course(
                        id=1,
                        name="Test Kurs",
                        manager_id=2,
                        is_active=True,
                        menu_permissions=["sales", "question_bank", "scoring", "answer_sheet"],
                    )
                )
                db.add(ExamType(slug="custom", label="Fərdi", is_active=True))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(
                    Exam(
                        id=4,
                        session_id=1,
                        title="VI sinif monitorinq",
                        question_count=2,
                        options_per_question=5,
                        columns_count=1,
                        grade_level=6,
                        created_by_id=2,
                        is_active=True,
                        b2c_sale_published=True,
                        b2c_sale_all_courses=True,
                        list_price_amount=5.0,
                    )
                )
                db.add(
                    CourseExamListing(
                        id=7,
                        course_id=1,
                        exam_id=4,
                        session_id=1,
                        exam_type_slug="sinif",
                        default_price_amount=5.0,
                        currency="AZN",
                        is_active=True,
                    )
                )
                db.add(CourseExamListingGradePrice(listing_id=7, grade_level=6, price_amount=10.0))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text: str):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("6-cı sinif qiymətini sil")
                assert "silinsin" in asked.answer
                left = await db.scalar(select(CourseExamListingGradePrice).where(CourseExamListingGradePrice.listing_id == 7))
                assert left is not None
                done = await say("Bəli, sil")
                assert "silindi" in done.answer
                gone = await db.scalar(select(CourseExamListingGradePrice).where(CourseExamListingGradePrice.listing_id == 7))
                assert gone is None

                cap = await say("Otaq əlavə et")
                assert "tutum" in cap.answer.lower()
                ask_room = await say("30")
                assert "Əlavə edim" in ask_room.answer
                assert await db.scalar(select(CourseRoom).where(CourseRoom.course_id == 1)) is None
                room = await say("Bəli, əlavə et")
                assert room.navigate_to == "/courses/1?tab=exam-sales"
                saved_room = await db.scalar(select(CourseRoom).where(CourseRoom.course_id == 1))
                assert saved_room is not None and saved_room.capacity == 30

                name = await say("Operator əlavə et")
                assert "adını" in name.answer
                mail = await say("Aysel Məmmədova")
                assert "e-poçt" in mail.answer
                secret = await say("aysel@local.az")
                assert "şifrə" in secret.answer.lower() or "Şifrə" in secret.answer
                confirm_op = await say("parol12")
                assert "parol12" not in confirm_op.answer
                assert await db.scalar(select(User).where(User.email == "aysel@local.az")) is None
                op = await say("Bəli, əlavə et")
                assert op.navigate_to == "/courses/1?tab=operators"
                created = await db.scalar(select(User).where(User.email == "aysel@local.az"))
                assert created is not None and created.role == UserRole.OPERATOR

                sheet_name = await say("Cavab kağızı şablonu yarat")
                assert "adını" in sheet_name.answer
                sheet_ask = await say("Payız kartı")
                assert "yaradılsın" in sheet_ask.answer
                assert await db.scalar(select(AnswerSheetLayoutPreset)) is None
                sheet = await say("Bəli, yarat")
                assert sheet.navigate_to and sheet.navigate_to.startswith("/designer?presetId=")
                assert await db.scalar(select(AnswerSheetLayoutPreset).where(AnswerSheetLayoutPreset.name == "Payız kartı")) is not None

                stem = await say("Sual əlavə et")
                assert "mətnini" in stem.answer
                letter = await say("2 + 2 neçədir?")
                assert "Düzgün cavab" in letter.answer
                q_ask = await say("A")
                assert "Əlavə edim" in q_ask.answer
                assert await db.scalar(select(BankQuestion)) is None
                q_done = await say("Bəli, əlavə et")
                assert q_done.navigate_to == "/question-bank"
                question = await db.scalar(select(BankQuestion))
                assert question is not None and question.course_id == 1

                profile = await say("Hesablama profili əlavə et")
                assert "adını" in profile.answer
                p_ask = await say("Sadə profil")
                assert "yaradılsın" in p_ask.answer
                assert await db.scalar(select(ExamScoringProfile)) is None
                p_done = await say("Bəli, yarat")
                assert p_done.navigate_to == "/scoring-profiles"
                saved_profile = await db.scalar(select(ExamScoringProfile).where(ExamScoringProfile.name == "Sadə profil"))
                assert saved_profile is not None and saved_profile.course_id == 1
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_rest_batch_waits_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from types import SimpleNamespace

    from app.models.entities import (
        BonusReward,
        ContentPost,
        CourseOperator,
        CourseRoom,
        PushCampaign,
        ResultStatus,
        ScanResult,
        ScanSession,
        SessionStatus,
        SystemSetting,
        TicketOrder,
        TicketOrderStatus,
    )
    from app.services import brain_rest_commands

    monkeypatch.setattr(brain_rest_commands, "get_settings", lambda: SimpleNamespace(course_exam_b2c_sales_enabled=True))

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=3, email="op@local.az", password_hash="x", full_name="Operator Bir", role=UserRole.OPERATOR))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales", "exam_structure", "certificates"]))
                db.add(CourseOperator(course_id=1, operator_user_id=3))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(Exam(id=5, course_id=1, title="Onlayn sınaq", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, delivery_mode="online"))
                db.add(CourseRoom(id=1, course_id=1, name="1", capacity=20))
                db.add(ExamTicket(id=1, course_id=1, exam_id=4, title="T"))
                db.add(TicketOrder(id=1, ticket_id=1, buyer_name="Əli", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(CourseExamListing(id=7, course_id=1, exam_id=4, session_id=1, exam_type_slug="sinif", default_price_amount=5, currency="AZN", is_active=True))
                db.add(ExamSaleApplication(id=11, listing_id=7, course_id=1, exam_id=4, user_id=3, student_id=1, student_full_name="Əli Vəliyev", grade_level=6, price_amount=5, currency="AZN", status="confirmed", ticket_id=1, ticket_order_id=1))
                db.add(ScanSession(id=1, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=1, session_id=1, student_id=1, image_path="a.jpg", score=8, max_score=10, status=ResultStatus.OK))
                db.add(CertificateProgram(id=3, course_id=1, name="Kurs sertifikatı", rule_type="participation", is_active=True))
                await db.commit()
                manager = await db.get(User, 2)
                admin = await db.get(User, 1)

                async def say(who, uid, text):
                    res = await try_exam_create_command(db, who, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=uid, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(manager, 2, "Otaq tutumunu dəyiş")
                assert "Yeni tutum" in asked.answer
                cap = await say(manager, 2, "30")
                assert "Dəyişim" in cap.answer
                room = await db.get(CourseRoom, 1)
                assert room is not None and room.capacity == 20
                done = await say(manager, 2, "Bəli, dəyiş")
                assert "30" in done.answer
                room = await db.get(CourseRoom, 1)
                assert room is not None and room.capacity == 30

                seat_ask = await say(manager, 2, "Yeri dəyiş")
                assert "şagird" in seat_ask.answer.lower() or "Şagird" in seat_ask.answer
                seat_num = await say(manager, 2, "Əli Vəliyev")
                assert "Yer" in seat_num.answer or "yer" in seat_num.answer
                seat_ok = await say(manager, 2, "4")
                assert "Dəyişim" in seat_ok.answer
                seated = await say(manager, 2, "Bəli, dəyiş")
                assert "4" in seated.answer

                pw = await say(manager, 2, "Şifrəni sıfırla")
                assert "şifrə" in pw.answer.lower() or "Şifrə" in pw.answer
                pw_ok = await say(manager, 2, "yeni12")
                assert "yeni12" not in pw_ok.answer
                assert (await db.get(User, 3)).password_hash == "x"
                pw_done = await say(manager, 2, "Bəli, dəyiş")
                assert "dəyişdi" in pw_done.answer

                off = await say(manager, 2, "Operatoru çıxar")
                assert "çıxarılsın" in off.answer
                assert await db.scalar(select(CourseOperator).where(CourseOperator.operator_user_id == 3)) is not None
                off_done = await say(manager, 2, "Bəli, çıxar")
                assert "çıxarıldı" in off_done.answer

                st = await say(manager, 2, "Quruluşa fənn əlavə et")
                assert "imtahan" in st.answer.lower() or "fənn" in st.answer.lower() or "Fənn" in st.answer
                if "imtahan" in st.answer.lower():
                    st = await say(manager, 2, "VI sinif monitorinq №4")
                name = await say(manager, 2, "Riyaziyyat") if "adını" in st.answer else st
                if "adını" in st.answer:
                    name = await say(manager, 2, "Riyaziyyat")
                span = await say(manager, 2, "1-10")
                assert "yazım" in span.answer
                exam = await db.get(Exam, 4)
                assert not (exam.grading_config or {}).get("subjects")
                saved = await say(manager, 2, "Bəli, saxla")
                assert "yazıldı" in saved.answer

                cert = await say(manager, 2, "Sertifikat ver")
                assert "şagird" in cert.answer.lower() or "Şagird" in cert.answer or "imtahan" in cert.answer.lower()
                if "imtahan" in cert.answer.lower() and "şagird" not in cert.answer.lower():
                    cert = await say(manager, 2, "VI sinif monitorinq №4")
                who = await say(manager, 2, "Əli Vəliyev")
                assert "verilsin" in who.answer
                assert await db.scalar(select(Certificate)) is None
                given = await say(manager, 2, "Bəli, ver")
                assert "verildi" in given.answer

                pub = await say(admin, 1, "Nəticələri yayımla")
                assert "açılsın" in pub.answer or "imtahan" in pub.answer.lower()
                if "Hansı" in pub.answer:
                    pub = await say(admin, 1, "Onlayn sınaq №5")
                exam5 = await db.get(Exam, 5)
                assert exam5.results_published_at is None
                pub_done = await say(admin, 1, "Bəli, yayımla")
                assert "yayımlandı" in pub_done.answer

                course = await say(admin, 1, "Kurs yarat")
                assert "adını" in course.answer
                await say(admin, 1, "Yeni Kurs")
                await say(admin, 1, "Nigar")
                await say(admin, 1, "nigar@local.az")
                course_ok = await say(admin, 1, "parol12")
                assert "yaradılsın" in course_ok.answer
                assert await db.scalar(select(Course).where(Course.name == "Yeni Kurs")) is None
                course_done = await say(admin, 1, "Bəli, yarat")
                assert "yaradıldı" in course_done.answer

                role = await say(admin, 1, "İstifadəçi əlavə et")
                assert "Rol" in role.answer
                await say(admin, 1, "Müəllim")
                await say(admin, 1, "Kamran")
                await say(admin, 1, "kamran@local.az")
                user_ok = await say(admin, 1, "parol12")
                assert "yaradılsın" in user_ok.answer
                user_done = await say(admin, 1, "Bəli, yarat")
                assert "yaradıldı" in user_done.answer

                news = await say(admin, 1, "Xəbər yaz")
                assert "başlığını" in news.answer
                news_ok = await say(admin, 1, "Yeni elan")
                assert "saxlanılsın" in news_ok.answer
                news_done = await say(admin, 1, "Bəli, yaz")
                assert await db.scalar(select(ContentPost).where(ContentPost.title == "Yeni elan")) is not None

                note = await say(admin, 1, "Bildiriş göndər")
                await say(admin, 1, "Sabah")
                note_ok = await say(admin, 1, "İmtahan var")
                assert "göndərilsin" in note_ok.answer
                note_done = await say(admin, 1, "Bəli, göndər")
                assert await db.scalar(select(PushCampaign).where(PushCampaign.title == "Sabah")) is not None

                bonus = await say(admin, 1, "Bonus əlavə et")
                bonus_ok = await say(admin, 1, "Hədiyyə")
                assert "yaradılsın" in bonus_ok.answer
                bonus_done = await say(admin, 1, "Bəli, yarat")
                assert await db.scalar(select(BonusReward).where(BonusReward.title == "Hədiyyə")) is not None

                sett = await say(admin, 1, "Sistem adını dəyiş")
                sett_ok = await say(admin, 1, "Bilik")
                assert "Dəyişim" in sett_ok.answer
                sett_done = await say(admin, 1, "Bəli, dəyiş")
                row = await db.get(SystemSetting, "system_name")
                assert row is not None and row.value == "Bilik"

                deleted = await say(manager, 2, "Otağı sil")
                assert "silinsin" in deleted.answer
                assert await db.get(CourseRoom, 1) is not None
                gone = await say(manager, 2, "Bəli, sil")
                assert "silindi" in gone.answer
                assert await db.get(CourseRoom, 1) is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_left_batch_waits_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from types import SimpleNamespace

    from app.models.entities import BonusReward, ContentPost, CourseRoom, SystemSetting
    from app.services import brain_rest_commands

    monkeypatch.setattr(brain_rest_commands, "get_settings", lambda: SimpleNamespace(course_exam_b2c_sales_enabled=True))

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["sales", "certificates"]))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="VI sinif monitorinq", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(ExamSession(id=1, title="Sessiya 1", created_by_id=2))
                db.add(CourseRoom(id=1, course_id=1, name="1", capacity=20))
                db.add(CourseExamListing(id=7, course_id=1, exam_id=4, session_id=1, exam_type_slug="sinif", default_price_amount=5, currency="AZN", is_active=True))
                db.add(ExamSaleApplication(id=11, listing_id=7, course_id=1, exam_id=4, user_id=2, student_id=1, student_full_name="Əli Vəliyev", grade_level=6, price_amount=5, currency="AZN", status="pending"))
                db.add(ContentPost(id=1, kind="blog", title="Yeni elan", body="", is_published=False, created_by_id=1))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=True, created_by_id=1))
                await db.commit()
                manager = await db.get(User, 2)
                admin = await db.get(User, 1)

                async def say(who, uid, text):
                    res = await try_exam_create_command(db, who, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=uid, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(manager, 2, "Otaq adını dəyiş")
                assert "yeni adı" in asked.answer
                named = await say(manager, 2, "Böyük")
                assert "olsun" in named.answer
                room = await db.get(CourseRoom, 1)
                assert room is not None and room.name == "1"
                done = await say(manager, 2, "Bəli, dəyiş")
                assert "Böyük" in done.answer
                room = await db.get(CourseRoom, 1)
                assert room is not None and room.name == "Böyük"

                seat = await say(manager, 2, "Yerləri yerləşdir")
                assert "yer verilsin" in seat.answer
                placed = await say(manager, 2, "Bəli, yerləşdir")
                assert "yer verildi" in placed.answer

                cancel = await say(manager, 2, "Bileti ləğv et")
                assert "şagird" in cancel.answer.lower() or "Şagird" in cancel.answer or "ləğv" in cancel.answer
                if "Hansı" in cancel.answer:
                    cancel = await say(manager, 2, "Əli Vəliyev")
                assert "ləğv" in cancel.answer
                app = await db.get(ExamSaleApplication, 11)
                assert app is not None and app.status == "pending"
                cancelled = await say(manager, 2, "Bəli, ləğv et")
                assert "ləğv" in cancelled.answer

                news = await say(admin, 1, "Xəbəri yayımla")
                assert "yayım" in news.answer
                post = await db.get(ContentPost, 1)
                assert post is not None and post.is_published is False
                published = await say(admin, 1, "Bəli, yayımla")
                assert "yayımlandı" in published.answer

                bonus = await say(admin, 1, "Bonusu bağla")
                assert "bağlansın" in bonus.answer
                closed = await say(admin, 1, "Bəli, bağla")
                assert "bağlandı" in closed.answer

                price = await say(admin, 1, "Skan qiymətini dəyiş")
                priced = await say(admin, 1, "2")
                assert "Dəyişim" in priced.answer
                saved = await say(admin, 1, "Bəli, dəyiş")
                assert "2" in saved.answer
                row = await db.get(SystemSetting, "scan.price_per_sheet_cents")
                assert row is not None and row.value == "200"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_first_batch_waits_for_confirm():
    pytest.importorskip("aiosqlite")
    from app.models.entities import BonusReward, CertificateProgram, ContentPost, StudentBonusAward, SystemSetting

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["certificates"]))
                db.add(Student(id=1, course_id=None, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(CertificateProgram(id=3, course_id=1, name="Kurs sertifikatı", rule_type="participation", is_active=True))
                db.add(ContentPost(id=1, kind="blog", title="Köhnə elan", body="mətn", is_published=False, created_by_id=1))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=True, created_by_id=1))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(who, uid, text):
                    res = await try_exam_create_command(db, who, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=uid, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(admin, 1, "Şagird yarat")
                assert "adını" in asked.answer
                named = await say(admin, 1, "Nigar Əliyeva")
                assert "yaradılsın" in named.answer
                assert await db.scalar(select(Student).where(Student.full_name == "Nigar Əliyeva")) is None
                made = await say(admin, 1, "Bəli, yarat")
                assert "yaradıldı" in made.answer
                created = await db.scalar(select(Student).where(Student.full_name == "Nigar Əliyeva"))
                assert created is not None and created.course_id is None

                edit = await say(admin, 1, "Şagird adını dəyiş")
                assert "Hansı" in edit.answer
                who = await say(admin, 1, "Əli Vəliyev")
                assert "yeni adı" in who.answer
                ready = await say(admin, 1, "Əli Həsənov")
                assert "olsun" in ready.answer
                student = await db.get(Student, 1)
                assert student is not None and student.full_name == "Əli Vəliyev"
                renamed = await say(admin, 1, "Bəli, dəyiş")
                assert "Əli Həsənov" in renamed.answer

                prog = await say(manager, 2, "Sertifikat proqramını dəyiş")
                assert "yeni adı" in prog.answer
                prog_ready = await say(manager, 2, "Yeni proqram")
                assert "olsun" in prog_ready.answer
                saved = await say(manager, 2, "Bəli, dəyiş")
                assert "Yeni proqram" in saved.answer

                news = await say(admin, 1, "Xəbəri dəyiş")
                news_ready = await say(admin, 1, "Yeni elan")
                assert "olsun" in news_ready.answer
                post = await db.get(ContentPost, 1)
                assert post is not None and post.title == "Köhnə elan"
                news_done = await say(admin, 1, "Bəli, dəyiş")
                assert "Yeni elan" in news_done.answer

                bonus = await say(admin, 1, "Bonusu ver")
                assert "şagird" in bonus.answer.lower() or "Şagird" in bonus.answer
                bonus_who = await say(admin, 1, "Əli Həsənov")
                assert "verilsin" in bonus_who.answer
                assert await db.scalar(select(StudentBonusAward)) is None
                given = await say(admin, 1, "Bəli, ver")
                assert "verildi" in given.answer

                about = await say(admin, 1, "Haqqında mətni dəyiş")
                assert "mətn" in about.answer.lower() or "Mətn" in about.answer
                about_ready = await say(admin, 1, "Bilik platforması")
                assert "dəyişsin" in about_ready.answer
                about_done = await say(admin, 1, "Bəli, dəyiş")
                assert "yazıldı" in about_done.answer
                row = await db.get(SystemSetting, "about_text")
                assert row is not None and row.value == "Bilik platforması"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_second_batch_waits_for_confirm():
    pytest.importorskip("aiosqlite")
    from app.models.entities import CertificateProgram, ContentPost
    from app.security import hash_password, verify_password

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=8, email="muellim@local.az", password_hash=hash_password("oldpass"), full_name="Müəllim Bir", role=UserRole.TEACHER))
                db.add(User(id=9, email="sagird@local.az", password_hash=hash_password("oldpass"), full_name="Əli Vəliyev", role=UserRole.STUDENT, linked_student_id=1))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=["certificates"]))
                db.add(Course(id=2, name="Silinəcək kurs", manager_id=2, is_active=True))
                db.add(Student(id=1, course_id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="Köhnə ad", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(ExamSession(id=9, title="Silinəcək sessiya", course_id=1, created_by_id=2, is_active=True))
                db.add(CertificateProgram(id=3, course_id=1, name="Köhnə proqram", rule_type="participation", is_active=True))
                db.add(ContentPost(id=1, kind="blog", title="Silinəcək elan", body="mətn", is_published=False, created_by_id=1))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(who, uid, text):
                    res = await try_exam_create_command(db, who, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=uid, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(admin, 1, "Şagird şifrəsini dəyiş")
                assert "Hansı" in asked.answer
                who = await say(admin, 1, "Əli Vəliyev")
                assert "şifrə" in who.answer.lower() or "Şifrə" in who.answer
                ready = await say(admin, 1, "yeni12")
                assert "yeni12" not in ready.answer
                assert "dəyişsin" in ready.answer
                student_login = await db.get(User, 9)
                assert student_login is not None and verify_password("oldpass", student_login.password_hash)
                done = await say(admin, 1, "Bəli, dəyiş")
                assert "dəyişdi" in done.answer and "yeni12" not in done.answer
                student_login = await db.get(User, 9)
                assert student_login is not None and verify_password("yeni12", student_login.password_hash)

                user_ask = await say(admin, 1, "İstifadəçi şifrəsini dəyiş")
                assert "Hansı" in user_ask.answer
                user_who = await say(admin, 1, "Müəllim Bir")
                assert "şifrə" in user_who.answer.lower() or "Şifrə" in user_who.answer
                user_ready = await say(admin, 1, "yeni34")
                assert "yeni34" not in user_ready.answer
                user_done = await say(admin, 1, "Bəli, dəyiş")
                assert "dəyişdi" in user_done.answer and "yeni34" not in user_done.answer
                teacher = await db.get(User, 8)
                assert teacher is not None and verify_password("yeni34", teacher.password_hash)

                title = await say(manager, 2, "İmtahanın adını dəyiş")
                assert "yeni adı" in title.answer
                title_ready = await say(manager, 2, "Yeni ad")
                assert "olsun" in title_ready.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.title == "Köhnə ad"
                title_done = await say(manager, 2, "Bəli, dəyiş")
                assert "Yeni ad" in title_done.answer

                course = await say(manager, 2, "Kursu sil")
                if "Hansı" in course.answer:
                    course = await say(manager, 2, "Silinəcək kurs")
                assert "silinsin" in course.answer
                assert await db.get(Course, 2) is not None
                course_done = await say(manager, 2, "Bəli, sil")
                assert "silindi" in course_done.answer
                assert await db.get(Course, 2) is None

                sess = await say(manager, 2, "Sessiyanı sil")
                if "Hansı" in sess.answer:
                    sess = await say(manager, 2, "Silinəcək sessiya")
                assert "silinsin" in sess.answer
                sess_done = await say(manager, 2, "Bəli, sil")
                assert "silindi" in sess_done.answer
                assert await db.get(ExamSession, 9) is None

                prog = await say(manager, 2, "Sertifikat proqramını sil")
                assert "silinsin" in prog.answer
                prog_done = await say(manager, 2, "Bəli, sil")
                assert "silindi" in prog_done.answer.lower() or "Silindi" in prog_done.answer
                assert await db.get(CertificateProgram, 3) is None

                news = await say(admin, 1, "Xəbəri sil")
                assert "silinsin" in news.answer
                news_done = await say(admin, 1, "Bəli, sil")
                assert "silindi" in news_done.answer
                assert await db.get(ContentPost, 1) is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_third_batch_waits_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.config import get_settings
    from app.models.entities import BookletCatalogItem, BookletCourseOffer, BookletOrder
    from app.services.course_menu import MENU_KEYS

    monkeypatch.setattr(get_settings(), "booklet_course_sales_enabled", True)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(ExamSession(id=1, title="Sessiya", created_by_id=1, is_active=True))
                db.add(Exam(id=4, course_id=1, session_id=1, title="Köhnə ad", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=4, exam_type_slug="monitorinq_vi", grade_level=6, title="Kitabça bir", object_key="k", is_published=True))
                db.add(BookletCourseOffer(id=1, catalog_item_id=1, course_id=1, price_amount=0, currency="AZN", is_active=True))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(who, uid, text):
                    res = await try_exam_create_command(db, who, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=uid, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(manager, 2, "İmtahan sualını əlavə et")
                assert "mətn" in asked.answer
                long = await say(manager, 2, "x" * 200)
                assert "Qısa" in long.answer
                stem = await say(manager, 2, "İki üstəgəl iki")
                assert "cavab" in stem.answer.lower() or "Cavab" in stem.answer
                ready = await say(manager, 2, "B")
                assert "Əlavə" in ready.answer or "əlavə" in ready.answer
                assert await db.scalar(select(func.count()).select_from(Question)) == 0
                added = await say(manager, 2, "Bəli, əlavə et")
                assert "əlavə" in added.answer
                row = await db.scalar(select(Question).where(Question.exam_id == 4))
                assert row is not None and row.stem == "İki üstəgəl iki"

                edit = await say(manager, 2, "İmtahan sualını dəyiş")
                assert "Neçənci" in edit.answer
                num = await say(manager, 2, "1")
                assert "mətn" in num.answer
                edit_ready = await say(manager, 2, "Üç üstəgəl üç")
                assert "olsun" in edit_ready.answer
                row = await db.scalar(select(Question).where(Question.exam_id == 4))
                assert row is not None and row.stem == "İki üstəgəl iki"
                edited = await say(manager, 2, "Bəli, dəyiş")
                assert "dəyişdi" in edited.answer
                row = await db.scalar(select(Question).where(Question.exam_id == 4))
                assert row is not None and row.stem == "Üç üstəgəl üç"

                order = await say(manager, 2, "Kitabça sifarişi ver")
                assert "sifariş" in order.answer
                assert await db.scalar(select(func.count()).select_from(BookletOrder)) == 0
                ordered = await say(manager, 2, "Bəli, sifariş et")
                assert "verildi" in ordered.answer
                pending = await db.scalar(select(BookletOrder))
                assert pending is not None and pending.status == "pending"
                confirm = await say(manager, 2, "Kitabça sifarişini təsdiqlə")
                assert "təsdiqlənsin" in confirm.answer
                confirmed = await say(manager, 2, "Bəli, təsdiqlə")
                assert "təsdiqləndi" in confirmed.answer
                pending = await db.scalar(select(BookletOrder))
                assert pending is not None and pending.status == "confirmed"

                menu = await say(admin, 1, "Menyu icazəsini dəyiş")
                if "Hansı kurs" in menu.answer:
                    menu = await say(admin, 1, "Test Kurs")
                assert "Hansı menyu" in menu.answer
                picked = await say(admin, 1, "Skan")
                assert "açılsın" in picked.answer or "bağlansın" in picked.answer
                close = await say(admin, 1, "Bağlansın")
                assert "bağlansın" in close.answer and "Açıq qalacaq" in close.answer
                course = await db.get(Course, 1)
                assert course is not None and "scan" in course.menu_permissions
                closed = await say(admin, 1, "Bəli, dəyiş")
                assert "dəyişdi" in closed.answer
                course = await db.get(Course, 1)
                assert course is not None and "scan" not in course.menu_permissions

                delete = await say(manager, 2, "İmtahan sualını sil")
                assert "Neçənci" in delete.answer
                delete_ready = await say(manager, 2, "1")
                assert "silinsin" in delete_ready.answer
                assert await db.scalar(select(Question).where(Question.exam_id == 4)) is not None
                deleted = await say(manager, 2, "Bəli, sil")
                assert "silindi" in deleted.answer
                assert await db.scalar(select(Question).where(Question.exam_id == 4)) is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_safe_edits_wait_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, phone="050"))
                db.add(ExamSession(id=1, title="Köhnə sessiya", course_id=1, created_by_id=2, is_active=True, city="Bakı"))
                db.add(Exam(id=4, course_id=1, session_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True, duration_minutes=60))
                await db.commit()
                manager = await db.get(User, 2)

                async def say(text):
                    res = await try_exam_create_command(db, manager, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=2, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                course = await say("Kursu redaktə et")
                assert "Hansı sahə" in course.answer
                field = await say("Telefon")
                assert "telefon" in field.answer
                ready = await say("0551112233")
                assert "olsun" in ready.answer
                row = await db.get(Course, 1)
                assert row is not None and row.phone == "050"
                done = await say("Bəli, dəyiş")
                assert "dəyişdi" in done.answer
                row = await db.get(Course, 1)
                assert row is not None and row.phone == "0551112233"

                sess = await say("Sessiyanı redaktə et")
                assert "Hansı sahə" in sess.answer
                await say("Şəhər")
                sess_ready = await say("Gəncə")
                assert "olsun" in sess_ready.answer
                session = await db.get(ExamSession, 1)
                assert session is not None and session.city == "Bakı"
                sess_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in sess_done.answer
                session = await db.get(ExamSession, 1)
                assert session is not None and session.city == "Gəncə"

                exam = await say("İmtahanın müddətini dəyiş")
                if "Hansı imtahan" in exam.answer:
                    exam = await say("İmtahan №4")
                if "dəqiqə" in exam.answer and "Müddəti" in exam.answer:
                    pass
                ready_exam = exam if "dəqiqə" in exam.answer and "olsun" not in exam.answer else await say("90")
                if "olsun" not in ready_exam.answer:
                    ready_exam = await say("90")
                assert "olsun" in ready_exam.answer
                row_exam = await db.get(Exam, 4)
                assert row_exam is not None and row_exam.duration_minutes == 60
                exam_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in exam_done.answer
                row_exam = await db.get(Exam, 4)
                assert row_exam is not None and row_exam.duration_minutes == 90
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_more_writes_wait_for_confirm():
    pytest.importorskip("aiosqlite")

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, email="kohne@local.az"))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True))
                db.add(Exam(id=4, course_id=1, session_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(user, text):
                    res = await try_exam_create_command(db, user, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=user.id, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                ready = await say(manager, "İmtahanın şəhərini dəyiş")
                if "Hansı imtahan" in ready.answer:
                    ready = await say(manager, "İmtahan №4")
                if "şəhər" in ready.answer.lower() or "Şəhər" in ready.answer or "yazın" in ready.answer:
                    ready = await say(manager, "Gəncə")
                assert "olsun" in ready.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.city is None
                done = await say(manager, "Bəli, dəyiş")
                assert "dəyişdi" in done.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.city == "Gəncə"

                counted = await say(manager, "İmtahanın sual sayını dəyiş")
                if "yazın" in counted.answer:
                    counted = await say(manager, "12")
                assert "olsun" in counted.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.question_count == 10
                counted_done = await say(manager, "Bəli, dəyiş")
                assert "dəyişdi" in counted_done.answer
                exam = await db.get(Exam, 4)
                assert exam is not None and exam.question_count == 12

                mail = await say(manager, "Kursun e-poçtunu dəyiş")
                if "yazın" in mail.answer:
                    mail = await say(manager, "yeni@local.az")
                assert "olsun" in mail.answer
                course = await db.get(Course, 1)
                assert course is not None and course.email == "kohne@local.az"
                mail_done = await say(manager, "Bəli, dəyiş")
                assert "dəyişdi" in mail_done.answer
                course = await db.get(Course, 1)
                assert course is not None and course.email == "yeni@local.az"

                gone = await say(admin, "Şagirdi sil")
                if "Adını yazın" in gone.answer:
                    gone = await say(admin, "Əli Vəliyev")
                assert "silinsin" in gone.answer
                student = await db.get(Student, 1)
                assert student is not None
                gone_done = await say(admin, "Bəli, sil")
                assert "silindi" in gone_done.answer
                student = await db.get(Student, 1)
                assert student is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_left_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.config import get_settings
    from app.models.entities import BookletCatalogItem, BookletCourseOffer, EssayTaskAssignment, ExamSessionCourse, MarkerProfile

    monkeypatch.setattr(get_settings(), "booklet_course_sales_enabled", True)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=3, email="yox@local.az", password_hash="x", full_name="Yoxlayan", role=UserRole.TEACHER))
                db.add(User(id=4, email="eli@local.az", password_hash="x", full_name="Əli", role=UserRole.STUDENT, linked_student_id=1))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(Exam(id=4, course_id=1, session_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=2, is_active=True))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                from app.models.entities import ExamTopicPack, Question, ScanSession
                db.add(ExamTopicPack(id=1, title="Payız mövzuları", raw_text="Mövzu", is_published_to_courses=True, target_all_courses=True))
                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=4, exam_type_slug="buraxilis", grade_level=6, title="Kitabça", object_key="k", is_published=True))
                db.add(MarkerProfile(id=1, user_id=3, is_active=True, default_rate_azn=0.03))
                db.add(Question(id=5, exam_id=4, order_index=1, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={}, score=0.0, max_score=2.0))
                db.add(EssayTaskAssignment(id=1, exam_id=4, course_id=1, item_id="p-11-1", question_number=1, status="graded", marker_points=1, marker_user_id=3))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(user, text):
                    res = await try_exam_create_command(db, user, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=user.id, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                close = await say(admin, "Şagird kabinetini bağla")
                if "Adını yazın" in close.answer:
                    close = await say(admin, "Əli Vəliyev")
                assert "bağlansın" in close.answer
                assert await db.scalar(select(User).where(User.linked_student_id == 1)) is not None
                closed = await say(admin, "Bəli, bağla")
                assert "bağlandı" in closed.answer
                assert await db.scalar(select(User).where(User.linked_student_id == 1)) is None

                opened = await say(manager, "Mövzunu şagirdə aç")
                if "Hansı" in opened.answer:
                    opened = await say(manager, "Payız mövzuları №1")
                assert "açılsın" in opened.answer
                opened_done = await say(manager, "Bəli, aç")
                assert "dəyişdi" in opened_done.answer

                coord = await say(manager, "Kursun koordinatını dəyiş")
                if "yazın" in coord.answer:
                    coord = await say(manager, "40.40 49.86")
                assert "olsun" in coord.answer
                course = await db.get(Course, 1)
                assert course is not None and course.latitude is None
                coord_done = await say(manager, "Bəli, dəyiş")
                assert "dəyişdi" in coord_done.answer
                course = await db.get(Course, 1)
                assert course is not None and course.latitude == 40.4 and course.longitude == 49.86

                unbound = await say(admin, "Sessiyadan kursu çıxar")
                if "Hansı sessiya" in unbound.answer:
                    unbound = await say(admin, "Sessiya 1 №1")
                if "Hansı kurs" in unbound.answer:
                    unbound = await say(admin, "Test Kurs №1")
                assert "çıxarılsın" in unbound.answer
                assert await db.get(ExamSessionCourse, (1, 1)) is not None
                unbound_done = await say(admin, "Bəli, çıxar")
                assert "çıxarıldı" in unbound_done.answer
                assert await db.get(ExamSessionCourse, (1, 1)) is None

                archived = await say(admin, "Kataloqu arxivlə")
                assert "arxivlənsin" in archived.answer
                item = await db.get(BookletCatalogItem, 1)
                assert item is not None and item.is_published is True
                archived_done = await say(admin, "Bəli, arxivlə")
                assert "arxivləndi" in archived_done.answer
                item = await db.get(BookletCatalogItem, 1)
                assert item is not None and item.is_published is False

                price = await say(admin, "Kitabça kurs qiymətini yaz")
                if "Hansı kurs" in price.answer:
                    price = await say(admin, "Test Kurs №1")
                if "Qiymət" in price.answer or "yazın" in price.answer:
                    price = await say(admin, "3")
                assert "olsun" in price.answer
                assert await db.scalar(select(BookletCourseOffer)) is None
                price_done = await say(admin, "Bəli, yaz")
                assert "yazıldı" in price_done.answer
                offer = await db.scalar(select(BookletCourseOffer))
                assert offer is not None and offer.price_amount == 3

                renamed = await say(admin, "Yoxlayanın adını dəyiş")
                if "Hansı yoxlayan" in renamed.answer:
                    renamed = await say(admin, "Yoxlayan №1")
                if "yazın" in renamed.answer:
                    renamed = await say(admin, "Yeni Yoxlayan")
                assert "olsun" in renamed.answer
                marker_user = await db.get(User, 3)
                assert marker_user is not None and marker_user.full_name == "Yoxlayan"
                renamed_done = await say(admin, "Bəli, dəyiş")
                assert "dəyişdi" in renamed_done.answer
                marker_user = await db.get(User, 3)
                assert marker_user is not None and marker_user.full_name == "Yeni Yoxlayan"

                created = await say(admin, "Açıq sual operatoru yarat")
                if "adını" in created.answer.lower() or "Adını" in created.answer:
                    created = await say(admin, "Nigar")
                if "e-poçt" in created.answer.lower() or "E-poçt" in created.answer:
                    created = await say(admin, "nigar@local.az")
                if "Şifrə" in created.answer:
                    created = await say(admin, "local1")
                assert "yaradılsın" in created.answer
                assert "local1" not in created.answer
                created_done = await say(admin, "Bəli, yarat")
                assert "yaradıldı" in created_done.answer
                assert await db.scalar(select(User).where(User.email == "nigar@local.az")) is not None

                approved = await say(admin, "Yoxlama nəticəsini təsdiqlə")
                if "Hansı" in approved.answer:
                    approved = await say(admin, "İmtahan №1")
                assert "təsdiqlənsin" in approved.answer
                task = await db.get(EssayTaskAssignment, 1)
                assert task is not None and task.status == "graded"
                approved_done = await say(admin, "Bəli, təsdiqlə")
                assert "təsdiqləndi" in approved_done.answer
                task = await db.get(EssayTaskAssignment, 1)
                assert task is not None and task.status == "approved"

                gone = await say(admin, "Mövzu paketini sil")
                assert "silinsin" in gone.answer
                gone_done = await say(admin, "Bəli, sil")
                assert "silindi" in gone_done.answer
                assert await db.get(ExamTopicPack, 1) is None

                ai = await say(admin, "AI yoxlamasını başlat")
                if "Hansı imtahan" in ai.answer:
                    ai = await say(admin, "İmtahan №4")
                assert "başlasın" in ai.answer
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_batch_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.config import get_settings
    from app.models.entities import (
        AnswerSheetLayoutPreset,
        AnswerSheetStock,
        BankSubject,
        BookletCatalogItem,
        BookletOrder,
        CourseWallet,
        EssayOperatorPermission,
        EssayTaskAssignment,
        ExamType,
        MarkerProfile,
        Region,
        Area,
        ExamVenue,
        WalletTransaction,
    )

    monkeypatch.setattr(get_settings(), "booklet_course_sales_enabled", True)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="kurs@local.az", password_hash="x", full_name="Menecer", role=UserRole.MANAGER))
                db.add(User(id=3, email="yox@local.az", password_hash="x", full_name="Yoxlayan", role=UserRole.TEACHER))
                db.add(User(id=5, email="op@local.az", password_hash="x", full_name="Nigar", role=UserRole.OPERATOR))
                db.add(Course(id=1, name="Test Kurs", manager_id=2, is_active=True, booklet_mode="anonymous", booklet_unit_price=0, free_ticket_quota=0))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=4, course_id=1, session_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, language_section="az", created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=5, course_id=1, session_id=1, title="Kitabça iki", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True))
                db.add(Exam(id=6, course_id=1, session_id=1, title="Kitabça üç", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True))
                db.add(ExamType(id=1, slug="sinif", label="Sinif", is_active=True))
                db.add(ExamType(id=2, slug="custom", label="Sərbəst", is_active=True))
                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=4, exam_type_slug="sinif", grade_level=6, title="Kitabça bir", object_key="k1", is_published=True))
                db.add(BookletCatalogItem(id=2, session_id=1, exam_id=5, exam_type_slug="sinif", grade_level=6, title="Kitabça iki", object_key="k2", is_published=False))
                db.add(BookletCatalogItem(id=3, session_id=1, exam_id=6, exam_type_slug="sinif", grade_level=6, title="Kitabça üç", object_key="k3", is_published=True))
                db.add(BookletOrder(id=9, course_id=1, catalog_item_id=3, unit_price_amount=3, status="confirmed", payment_method="wallet"))
                db.add(CourseWallet(course_id=1, balance_cents=0))
                db.add(WalletTransaction(course_id=1, amount_cents=-300, tx_type="booklet_debit", ref_type="booklet_order", ref_id=9))
                db.add(AnswerSheetStock(id=1, stock_uuid="stock-1", name="Köhnə stok", template_config={}, max_question_count=20, options_per_question=5, course_id=1))
                db.add(AnswerSheetLayoutPreset(id=1, name="Köhnə şablon", template_config={}, course_id=1))
                db.add(EssayOperatorPermission(id=1, user_id=5, is_active=True))
                db.add(MarkerProfile(id=1, user_id=3, is_active=True, default_rate_azn=0.03))
                db.add(Question(id=5, exam_id=4, order_index=1, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0))
                db.add(Question(id=6, exam_id=4, order_index=2, qtype=QuestionType.ESSAY, stem="İkinci sual", points=2.0))
                db.add(ScanSession(id=3, exam_id=4, operator_id=2, status=SessionStatus.DONE))
                db.add(ScanResult(id=11, session_id=3, student_id=1, image_path="sheet.jpg", detected_answers={}, score=0.0, max_score=4.0))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(EssayTaskAssignment(id=1, exam_id=4, course_id=1, item_id="p-11-1", question_number=1, status="assigned", marker_user_id=3))
                db.add(EssayTaskAssignment(id=2, exam_id=4, course_id=1, item_id="p-11-2", question_number=2, status="graded", marker_points=1, marker_user_id=3))
                await db.commit()
                admin = await db.get(User, 1)
                manager = await db.get(User, 2)

                async def say(user, text):
                    res = await try_exam_create_command(db, user, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=user.id, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                gone = await say(admin, "Kataloqdan sil")
                if "Hansı" in gone.answer:
                    gone = await say(admin, "Kitabça iki №2")
                assert "silinsin" in gone.answer
                assert await db.get(BookletCatalogItem, 2) is not None
                gone_done = await say(admin, "Bəli, sil")
                assert "silindi" in gone_done.answer
                assert await db.get(BookletCatalogItem, 2) is None

                grant = await say(admin, "Kitabçanı ödənişsiz ver")
                if "Hansı" in grant.answer:
                    grant = await say(admin, "Kitabça bir №1")
                if "Hansı kurs" in grant.answer:
                    grant = await say(admin, "Test Kurs №1")
                assert "verilsin" in grant.answer
                assert await db.scalar(select(BookletOrder).where(BookletOrder.catalog_item_id == 1)) is None
                grant_done = await say(admin, "Bəli, ver")
                assert "verildi" in grant_done.answer
                granted = await db.scalar(select(BookletOrder).where(BookletOrder.catalog_item_id == 1))
                assert granted is not None and granted.status == "confirmed" and granted.payment_method == "admin_grant"

                refund = await say(admin, "Kitabça geri ödəniş")
                if "Hansı" in refund.answer:
                    refund = await say(admin, "№9")
                assert "qaytarılsın" in refund.answer
                order = await db.get(BookletOrder, 9)
                assert order is not None and order.status == "confirmed"
                refund_done = await say(admin, "Bəli, qaytar")
                assert "ödənildi" in refund_done.answer
                order = await db.get(BookletOrder, 9)
                assert order is not None and order.status == "cancelled"

                stock = await say(manager, "Stoku dəyiş")
                if "yazın" in stock.answer:
                    stock = await say(manager, "Yeni stok")
                assert "olsun" in stock.answer
                row = await db.get(AnswerSheetStock, 1)
                assert row is not None and row.name == "Köhnə stok"
                stock_done = await say(manager, "Bəli, dəyiş")
                assert "dəyişdi" in stock_done.answer
                row = await db.get(AnswerSheetStock, 1)
                assert row is not None and row.name == "Yeni stok"

                preset = await say(manager, "Şablonu sil")
                if "Hansı" in preset.answer:
                    preset = await say(manager, "Köhnə şablon")
                assert "silinsin" in preset.answer
                assert await db.get(AnswerSheetLayoutPreset, 1) is not None
                preset_done = await say(manager, "Bəli, sil")
                assert "silindi" in preset_done.answer
                assert await db.get(AnswerSheetLayoutPreset, 1) is None

                subj = await say(admin, "Sual bazasında fənn yarat")
                if "yazın" in subj.answer:
                    subj = await say(admin, "Riyaziyyat")
                assert "yaradılsın" in subj.answer
                assert await db.scalar(select(BankSubject)) is None
                subj_done = await say(admin, "Bəli, yaz")
                assert "yazıldı" in subj_done.answer
                created_subj = await db.scalar(select(BankSubject))
                assert created_subj is not None and created_subj.name == "Riyaziyyat"

                subj_del = await say(admin, "Sual bazasında fənn sil")
                assert "silinsin" in subj_del.answer
                subj_del_done = await say(admin, "Bəli, sil")
                assert "silindi" in subj_del_done.answer
                assert await db.scalar(select(BankSubject)) is None

                op = await say(admin, "Açıq sual operatorunu redaktə et")
                if "yazın" in op.answer:
                    op = await say(admin, "Nigar Yeni")
                assert "olsun" in op.answer
                op_user = await db.get(User, 5)
                assert op_user is not None and op_user.full_name == "Nigar"
                op_done = await say(admin, "Bəli, dəyiş")
                assert "dəyişdi" in op_done.answer
                op_user = await db.get(User, 5)
                assert op_user is not None and op_user.full_name == "Nigar Yeni"

                move = await say(admin, "Tapşırığı yenidən təyin et")
                if "Hansı tapşır" in move.answer:
                    move = await say(admin, "İmtahan №1")
                if "yoxlayan" in move.answer.lower():
                    move = await say(admin, "Yoxlayan №3")
                assert "təyin olunsun" in move.answer
                move_done = await say(admin, "Bəli, dəyiş")
                assert "təyin olundu" in move_done.answer
                task = await db.get(EssayTaskAssignment, 1)
                assert task is not None and task.marker_user_id == 3

                bulk = await say(admin, "Toplu təsdiq")
                assert "təsdiqlənsin" in bulk.answer
                graded = await db.get(EssayTaskAssignment, 2)
                assert graded is not None and graded.status == "graded"
                bulk_done = await say(admin, "Bəli, təsdiqlə")
                assert "təsdiqləndi" in bulk_done.answer
                graded = await db.get(EssayTaskAssignment, 2)
                assert graded is not None and graded.status == "approved"

                child = await say(admin, "Sessiyaya sinif imtahanı əlavə et")
                if "sinif" in child.answer.lower():
                    child = await say(admin, "7")
                assert "əlavə olunsun" in child.answer
                before = await db.scalar(select(func.count()).select_from(Exam).where(Exam.session_id == 1))
                child_done = await say(admin, "Bəli, əlavə et")
                assert "əlavə olundu" in child_done.answer
                after = await db.scalar(select(func.count()).select_from(Exam).where(Exam.session_id == 1))
                assert after == before + 1

                fmt = await say(admin, "Formatı yenidən tətbiq et")
                assert "tətbiq olunsun" in fmt.answer
                fmt_done = await say(admin, "Bəli, tətbiq et")
                assert "tətbiq olundu" in fmt_done.answer

                region = await say(admin, "Bölgə yarat")
                if "yazın" in region.answer:
                    region = await say(admin, "Gəncə")
                assert "yaradılsın" in region.answer
                assert await db.scalar(select(Region)) is None
                region_done = await say(admin, "Bəli, yarat")
                assert "yaradıldı" in region_done.answer
                assert await db.scalar(select(Region).where(Region.name == "Gəncə")) is not None

                area = await say(admin, "Ərazi yarat")
                if "yazın" in area.answer:
                    area = await say(admin, "Kəpəz")
                assert "yaradılsın" in area.answer
                area_done = await say(admin, "Bəli, yarat")
                assert "yaradıldı" in area_done.answer
                assert await db.scalar(select(Area).where(Area.name == "Kəpəz")) is not None

                venue = await say(admin, "Məkan yarat")
                if "yazın" in venue.answer:
                    venue = await say(admin, "Məktəb 1")
                assert "yaradılsın" in venue.answer
                venue_done = await say(admin, "Bəli, yarat")
                assert "yaradıldı" in venue_done.answer
                assert await db.scalar(select(ExamVenue).where(ExamVenue.name == "Məktəb 1")) is not None

                kind = await say(admin, "İmtahan növü əlavə et")
                if "yazın" in kind.answer:
                    kind = await say(admin, "Sınaq növü")
                assert "yaradılsın" in kind.answer
                kind_done = await say(admin, "Bəli, yarat")
                assert "yaradıldı" in kind_done.answer
                assert await db.scalar(select(ExamType).where(ExamType.slug == "sinaq_novu")) is not None

                quota = await say(admin, "Pulsuz bilet limiti")
                if "yazın" in quota.answer or "Limit" in quota.answer:
                    quota = await say(admin, "5")
                assert "olsun" in quota.answer
                course = await db.get(Course, 1)
                assert course is not None and course.free_ticket_quota == 0
                quota_done = await say(admin, "Bəli, dəyiş")
                assert "dəyişdi" in quota_done.answer
                course = await db.get(Course, 1)
                assert course is not None and course.free_ticket_quota == 5

                mode = await say(admin, "Kursun kitabça rejimini dəyiş")
                if "yazın" in mode.answer:
                    mode = await say(admin, "adlı")
                assert "olsun" in mode.answer
                course = await db.get(Course, 1)
                assert course is not None and course.booklet_mode == "anonymous"
                mode_done = await say(admin, "Bəli, dəyiş")
                assert "dəyişdi" in mode_done.answer
                course = await db.get(Course, 1)
                assert course is not None and course.booklet_mode == "named"

                price = await say(admin, "Kursun kitabça qiymətini dəyiş")
                if "yazın" in price.answer:
                    price = await say(admin, "4")
                assert "olsun" in price.answer
                course = await db.get(Course, 1)
                assert course is not None and float(course.booklet_unit_price or 0) == 0
                price_done = await say(admin, "Bəli, dəyiş")
                assert "dəyişdi" in price_done.answer
                course = await db.get(Course, 1)
                assert course is not None and float(course.booklet_unit_price) == 4
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_remain_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import (
        AnswerSheetLayoutPreset,
        BankQuestion,
        BankSubject,
        CertificateProgram,
        CourseBookletEntry,
        CourseExamGrant,
        CourseSheetAssignment,
        ExamScoringProfile,
        ExamTicket,
        MarkerProfile,
        Question,
        ScoringFormulaPreset,
    )
    from app.services.scan_storage_cleanup import get_retention_settings

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=3, email="yox@local.az", password_hash="x", full_name="Yoxlayan", role=UserRole.TEACHER))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, booklet_mode="anonymous", booklet_unit_price=4))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(ExamSessionCourse(session_id=1, course_id=1))
                db.add(Exam(id=4, course_id=1, session_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, language_section="az", created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=7, course_id=None, title="Platforma", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(ExamType(id=1, slug="sinif", label="Sinif", is_active=True, is_builtin=True))
                db.add(ExamType(id=2, slug="custom", label="Sərbəst", is_active=True, is_builtin=False))
                db.add(ExamType(id=3, slug="kohne_nov", label="Köhnə növ", is_active=True, is_builtin=False))
                db.add(BankSubject(id=1, course_id=None, name="Riyaziyyat", is_active=True))
                db.add(ScoringFormulaPreset(id=1, slug="kohne", label="Köhnə formul", engine="raw_sum", default_params={}, is_active=True))
                db.add(ExamScoringProfile(id=1, course_id=None, name="Sadə profil", category="custom", formula_config={"subjects": [{"code": "riy", "title": "Riyaziyyat", "weight": 1, "from_q": 1, "to_q": 10, "formula": "raw_sum"}]}, is_active=True, created_by_id=1))
                db.add(MarkerProfile(id=1, user_id=3, is_active=True, default_rate_azn=0.03))
                db.add(Question(id=5, exam_id=4, order_index=1, qtype=QuestionType.ESSAY, stem="Paytaxtı yaz", points=2.0))
                db.add(BankQuestion(id=1, course_id=None, stem="Bakı haradadır", qtype=QuestionType.MCQ, options={"A": "a", "B": "b"}, points=1.0))
                db.add(ExamTicket(id=1, course_id=1, exam_id=4, title="Köhnə bilet", price_amount=5, is_active=True))
                db.add(AnswerSheetLayoutPreset(id=1, name="Köhnə şablon", template_config={}, course_id=1))
                db.add(CertificateProgram(id=3, course_id=1, name="Kurs sertifikatı", rule_type="participation", is_active=True))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                typed = await say("İmtahan növünü dəyiş")
                if "Hansı" in typed.answer:
                    typed = await say("Sərbəst №2")
                if "yeni adı" in typed.answer:
                    typed = await say("Yeni növ")
                assert "Dəyişim" in typed.answer
                row = await db.get(ExamType, 2)
                assert row is not None and row.label == "Sərbəst"
                typed_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in typed_done.answer
                row = await db.get(ExamType, 2)
                assert row is not None and row.label == "Yeni növ"

                closed = await say("İmtahan növünü bağla")
                if "Hansı" in closed.answer:
                    closed = await say("Köhnə növ №3")
                assert "bağlansın" in closed.answer
                closed_done = await say("Bəli, bağla")
                assert "bağlandı" in closed_done.answer
                row = await db.get(ExamType, 3)
                assert row is not None and row.is_active is False

                subj = await say("Fənni redaktə et")
                if "Hansı" in subj.answer:
                    subj = await say("Riyaziyyat №1")
                if "yeni adı" in subj.answer:
                    subj = await say("Cəbr")
                assert "Dəyişim" in subj.answer
                subj_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in subj_done.answer
                subject = await db.get(BankSubject, 1)
                assert subject is not None and subject.name == "Cəbr"

                formula = await say("Hesablama formulunu yarat")
                if "adını" in formula.answer:
                    formula = await say("Sınaq formul")
                assert "yaradılsın" in formula.answer
                assert await db.scalar(select(ScoringFormulaPreset).where(ScoringFormulaPreset.slug == "sinaq_formul")) is None
                formula_done = await say("Bəli, yaz")
                assert "yazıldı" in formula_done.answer
                created = await db.scalar(select(ScoringFormulaPreset).where(ScoringFormulaPreset.label == "Sınaq formul"))
                assert created is not None

                formula_edit = await say("Hesablama formulunu dəyiş")
                if "Hansı" in formula_edit.answer:
                    formula_edit = await say("Sınaq formul №" + str(created.id))
                if "adını" in formula_edit.answer:
                    formula_edit = await say("Yeni formul")
                assert "dəyişsin" in formula_edit.answer
                formula_edit_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in formula_edit_done.answer

                formula_del = await say("Hesablama formulunu sil")
                if "Hansı" in formula_del.answer:
                    formula_del = await say("Yeni formul №" + str(created.id))
                assert "silinsin" in formula_del.answer
                formula_del_done = await say("Bəli, sil")
                assert "silindi" in formula_del_done.answer
                gone = await db.get(ScoringFormulaPreset, created.id)
                assert gone is not None and gone.is_active is False

                applied = await say("İmtahana hesablama profili tətbiq et")
                if "Hansı imtahan" in applied.answer:
                    applied = await say("İmtahan №4")
                if "Hansı profil" in applied.answer:
                    applied = await say("Sadə profil №1")
                assert "tətbiq olunsun" in applied.answer
                applied_done = await say("Bəli, tətbiq et")
                assert "tətbiq olundu" in applied_done.answer

                graded = await say("Açıq suala yoxlama təyin et")
                if "Hansı imtahan" in graded.answer:
                    graded = await say("İmtahan №4")
                if "üsulu" in graded.answer:
                    graded = await say("AI")
                assert "təyin olunsun" in graded.answer
                graded_done = await say("Bəli, təyin et")
                assert graded_done.answer

                brought = await say("İmtahana sual bazasından sual gətir")
                if "Hansı imtahan" in brought.answer:
                    brought = await say("İmtahan №4")
                if "Hansı sual" in brought.answer:
                    brought = await say("Bakı haradadır №1")
                assert "gətirilsin" in brought.answer
                brought_done = await say("Bəli, gətir")
                assert "gətirildi" in brought_done.answer
                assert await db.scalar(select(Question).where(Question.exam_id == 4, Question.bank_question_id == 1)) is not None

                grant = await say("Platform imtahanına yoxlama icazəsi ver")
                if "Hansı platform" in grant.answer:
                    grant = await say("Platforma №7")
                if "Hansı kurs" in grant.answer:
                    grant = await say("Test Kurs №1")
                assert "verilsin" in grant.answer
                grant_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in grant_done.answer
                grant_row = await db.scalar(select(CourseExamGrant).where(CourseExamGrant.exam_id == 7, CourseExamGrant.course_id == 1))
                assert grant_row is not None and grant_row.can_check is True

                priced = await say("Sessiya kurs qiymətini dəyiş")
                if "Hansı sessiya" in priced.answer:
                    priced = await say("Sessiya 1 №1")
                if "Hansı kurs" in priced.answer:
                    priced = await say("Test Kurs №1")
                if "qiyməti" in priced.answer:
                    priced = await say("8")
                assert "olsun" in priced.answer
                priced_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in priced_done.answer
                link = await db.get(ExamSessionCourse, (1, 1))
                assert link is not None and float(link.per_ticket_amount or 0) == 8

                entry = await say("Kurs kitabçasına qeydiyyat")
                if "Hansı kurs" in entry.answer:
                    entry = await say("Test Kurs №1")
                if "sinif" in entry.answer.lower() or "Hansı sinif" in entry.answer:
                    entry = await say("6")
                if "Bölmə" in entry.answer:
                    entry = await say("Azərbaycan")
                if "növü" in entry.answer:
                    entry = await say("Sinif №1")
                assert "yazılsın" in entry.answer
                entry_done = await say("Bəli, yaz")
                assert "yazıldı" in entry_done.answer
                assert await db.scalar(select(CourseBookletEntry).where(CourseBookletEntry.course_id == 1)) is not None

                ticket = await say("Bileti dəyiş")
                if "Hansı kurs" in ticket.answer:
                    ticket = await say("Test Kurs №1")
                if "Hansı bilet" in ticket.answer:
                    ticket = await say("Köhnə bilet №1")
                if "qiyməti" in ticket.answer:
                    ticket = await say("9")
                assert "olsun" in ticket.answer
                ticket_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in ticket_done.answer
                ticket_row = await db.get(ExamTicket, 1)
                assert ticket_row is not None and float(ticket_row.price_amount) == 9

                ticket_del = await say("Bileti sil")
                if "Hansı kurs" in ticket_del.answer:
                    ticket_del = await say("Test Kurs №1")
                if "Hansı bilet" in ticket_del.answer:
                    ticket_del = await say("Köhnə bilet №1")
                assert "silinsin" in ticket_del.answer
                ticket_del_done = await say("Bəli, sil")
                assert "silindi" in ticket_del_done.answer
                assert await db.get(ExamTicket, 1) is None

                sheet = await say("Kursa cavab kartı təyin et")
                if "Hansı kurs" in sheet.answer:
                    sheet = await say("Test Kurs №1")
                if "Hansı kart" in sheet.answer:
                    sheet = await say("Köhnə şablon №1")
                assert "təyin olunsun" in sheet.answer
                sheet_done = await say("Bəli, təyin et")
                assert "təyin olundu" in sheet_done.answer
                assert await db.scalar(select(CourseSheetAssignment).where(CourseSheetAssignment.course_id == 1)) is not None

                synced = await say("Sertifikatları sinxronlaşdır")
                if "Hansı" in synced.answer:
                    synced = await say("Kurs sertifikatı №3")
                assert "sinxronlaşsın" in synced.answer
                synced_done = await say("Bəli, sinxron et")
                assert "sinxronlaşdı" in synced_done.answer

                stored = await say("Saxlama müddəti")
                if "ay sayını" in stored.answer:
                    stored = await say("6")
                assert "olsun" in stored.answer
                before = await get_retention_settings(db)
                assert before["retention_months"] != 6 or before["retention_enabled"] is False
                stored_done = await say("Bəli, dəyiş")
                assert "oldu" in stored_done.answer
                after = await get_retention_settings(db)
                assert after["retention_months"] == 6
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_forgot_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import (
        AnswerSheetLayoutPreset,
        AnswerSheetStock,
        BankQuestion,
        CourseOperator,
        CourseSheetAssignment,
        ExamScoringProfile,
        ExamType,
        ScanSession,
        ScanSessionCourse,
        ScoringFormulaPreset,
    )
    from app.services.course_menu import MENU_KEYS

    monkeypatch.setattr("app.routers.admin_course_exam_sales.get_settings", lambda: type("S", (), {"course_exam_b2c_sales_enabled": True})())
    monkeypatch.setattr("app.routers.scans.celery_app.send_task", lambda *a, **k: None)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=4, email="op@local.az", password_hash="x", full_name="Operator", role=UserRole.OPERATOR))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(CourseOperator(course_id=1, operator_user_id=4))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=7, course_id=None, session_id=1, title="Platforma", question_count=10, options_per_question=5, columns_count=1, grade_level=6, language_section="az", created_by_id=1, is_active=True, exam_category="sinif", resale_enabled=False))
                db.add(Exam(id=4, course_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=8, course_id=1, title="Toplu imtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=9, course_id=1, title="Sifariş imtahanı", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(ExamTicket(id=1, course_id=1, exam_id=4, title="Köhnə bilet", price_amount=5, is_active=True))
                db.add(ExamTicket(id=2, course_id=1, exam_id=9, title="Sifariş bileti", price_amount=6, is_active=True))
                db.add(ExamTicket(id=3, course_id=1, exam_id=8, title="Toplu bilet", price_amount=6, is_active=True))
                db.add(TicketOrder(id=1, ticket_id=1, buyer_name="Əli", buyer_email="b@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED))
                db.add(TicketOrder(id=2, ticket_id=2, buyer_name="Nigar", buyer_email="n@t.az", student_id=1, status=TicketOrderStatus.PENDING))
                db.add(ExamScoringProfile(id=1, course_id=None, name="Sadə profil", category="custom", formula_config={}, is_active=True, is_builtin=False, created_by_id=1))
                db.add(ScoringFormulaPreset(id=2, slug="sinaq", label="Sınaq formul", engine="raw_sum", default_params={}, is_active=True, is_builtin=False))
                db.add(ExamType(id=2, slug="custom", label="Sərbəst", is_active=True, is_builtin=False))
                db.add(BankQuestion(id=1, course_id=None, stem="Bakı haradadır", qtype=QuestionType.MCQ, options={"A": "a", "B": "b"}, points=1.0))
                db.add(AnswerSheetLayoutPreset(id=1, name="Köhnə şablon", template_config={}, course_id=1))
                db.add(AnswerSheetStock(id=1, stock_uuid="stok-1", name="Köhnə stok", course_id=1, template_config={}, max_question_count=10, options_per_question=4))
                db.add(CourseSheetAssignment(id=1, course_id=1, preset_id=1))
                db.add(ScanSession(id=1, exam_id=4, operator_id=1))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                opened = await say("Platform imtahanını onlayn satışa aç")
                if "Hansı" in opened.answer:
                    opened = await say("Platforma №7")
                assert "açılsın" in opened.answer
                assert (await db.get(Exam, 7)).b2c_sale_published is not True
                opened_done = await say("Bəli, aç")
                assert "açıldı" in opened_done.answer

                resale = await say("Platform imtahanda bilet satışını aç")
                if "Hansı" in resale.answer:
                    resale = await say("Platforma №7")
                assert "açılsın" in resale.answer
                resale_done = await say("Bəli, aç")
                assert "açıldı" in resale_done.answer
                assert (await db.get(Exam, 7)).resale_enabled is True

                priced = await say("Platform imtahanda kursun bilet qiyməti və skan tarifi")
                if "Hansı platform" in priced.answer:
                    priced = await say("Platforma №7")
                if "Hansı kurs" in priced.answer:
                    priced = await say("Test Kurs №1")
                if "Bilet qiymətini" in priced.answer:
                    priced = await say("8")
                if "Skan tarifini" in priced.answer:
                    priced = await say("2")
                assert "Yazılsın" in priced.answer
                priced_done = await say("Bəli, yaz")
                assert "yazıldı" in priced_done.answer

                confirmed = await say("Gözləyən bilet sifarişini təsdiqlə")
                if "Hansı" in confirmed.answer:
                    confirmed = await say("Nigar №2")
                assert "təsdiqlənsin" in confirmed.answer
                confirmed_done = await say("Bəli, təsdiqlə")
                assert "təsdiqləndi" in confirmed_done.answer
                order = await db.get(TicketOrder, 2)
                assert order is not None and order.status == TicketOrderStatus.CONFIRMED

                bulk = await say("Toplu bilet sifarişi")
                if "Hansı kurs" in bulk.answer:
                    bulk = await say("Test Kurs №1")
                if "Hansı bilet" in bulk.answer:
                    bulk = await say("Toplu bilet №3")
                if "şagird" in bulk.answer:
                    bulk = await say("Hamısı")
                assert "yaradılsın" in bulk.answer
                bulk_done = await say("Bəli, yarat")
                assert "yaradıldı" in bulk_done.answer

                dim = await say("İmtahana DİM standartını tətbiq et")
                if "Hansı imtahan" in dim.answer:
                    dim = await say("İmtahan №4")
                assert "tətbiq olunsun" in dim.answer
                dim_done = await say("Bəli, tətbiq et")
                assert "tətbiq olundu" in dim_done.answer

                brought = await say("Sual bazasından imtahana toplu sual gətir")
                if "Hansı imtahan" in brought.answer:
                    brought = await say("İmtahan №4")
                assert "gətirilsin" in brought.answer
                brought_done = await say("Bəli, gətir")
                assert "gətirildi" in brought_done.answer

                cloned = await say("Hesablama profilini klonla")
                if "Hansı profil" in cloned.answer:
                    cloned = await say("Sadə profil №1")
                assert "klonlansın" in cloned.answer
                cloned_done = await say("Bəli, klonla")
                assert "yaradıldı" in cloned_done.answer

                body = await say("Profilin fənn və formula məzmununu dəyiş")
                if "Hansı profil" in body.answer:
                    body = await say("Sadə profil №1")
                if "Fənn adını" in body.answer:
                    body = await say("Riyaziyyat")
                if "aralığını" in body.answer:
                    body = await say("1-10")
                if "Formula" in body.answer:
                    body = await say("Sadə cəm")
                assert "Yazılsın" in body.answer
                body_done = await say("Bəli, yaz")
                assert "yazıldı" in body_done.answer

                formula = await say("Formulanın mühərrik və əmsallarını dəyiş")
                if "Hansı formula" in formula.answer:
                    formula = await say("Sınaq formul №2")
                if "Mühərrik" in formula.answer:
                    formula = await say("Xətti")
                if "əmsalını" in formula.answer:
                    formula = await say("2")
                assert "Yazılsın" in formula.answer
                formula_done = await say("Bəli, yaz")
                assert "yeniləndi" in formula_done.answer
                preset = await db.get(ScoringFormulaPreset, 2)
                assert preset is not None and preset.engine == "weighted_linear"

                typed = await say("İmtahan növünə default profil bağla")
                if "Hansı imtahan növü" in typed.answer:
                    typed = await say("Sərbəst №2")
                if "Hansı profil" in typed.answer:
                    typed = await say("Sadə profil №1")
                assert "bağlansın" in typed.answer
                typed_done = await say("Bəli, bağla")
                assert "bağlandı" in typed_done.answer
                row = await db.get(ExamType, 2)
                assert row is not None and row.default_scoring_profile_id == 1

                copied = await say("Cavab kartı şablonunu kopyala")
                if "Hansı şablon" in copied.answer:
                    copied = await say("Köhnə şablon №1")
                assert "kopyalansın" in copied.answer
                copied_done = await say("Bəli, kopyala")
                assert "yaradıldı" in copied_done.answer

                stocked = await say("Stok kartı şablona çevir")
                if "Hansı stok" in stocked.answer:
                    stocked = await say("Köhnə stok №1")
                assert "çevrilsin" in stocked.answer
                stocked_done = await say("Bəli, çevir")
                assert "yaradıldı" in stocked_done.answer

                removed = await say("Kursa təyin olunmuş cavab kartını sil")
                if "Hansı kurs" in removed.answer:
                    removed = await say("Test Kurs №1")
                if "Hansı təyinat" in removed.answer:
                    removed = await say("№1")
                assert "silinsin" in removed.answer
                removed_done = await say("Bəli, sil")
                assert "silindi" in removed_done.answer
                assert await db.get(CourseSheetAssignment, 1) is None

                menu = await say("Operatorun menyu icazəsini dəyiş")
                if "Hansı kurs" in menu.answer:
                    menu = await say("Test Kurs №1")
                if "Hansı operator" in menu.answer:
                    menu = await say("Operator")
                if "Hansı menyu" in menu.answer:
                    menu = await say("Skan")
                if "açılsın" in menu.answer:
                    menu = await say("Bağlansın")
                assert "bağlansın" in menu.answer
                menu_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in menu_done.answer

                scanned = await say("Skan partiyasının nəticə kursunu seç")
                if "Hansı skan" in scanned.answer:
                    scanned = await say("Skan №1")
                if "Hansı kurs" in scanned.answer:
                    scanned = await say("Test Kurs №1")
                assert "getsin" in scanned.answer
                scanned_done = await say("Bəli, seç")
                assert "seçildi" in scanned_done.answer
                assert await db.scalar(select(ScanSessionCourse).where(ScanSessionCourse.scan_session_id == 1, ScanSessionCourse.course_id == 1)) is not None

                ran = await say("Yüklənmiş skanı emala göndər")
                if "Hansı" in ran.answer:
                    ran = await say("Skan №1")
                assert "göndərilsin" in ran.answer
                ran_done = await say("Bəli, göndər")
                assert "göndərildi" in ran_done.answer

                purged = await say("Saxlamada skan şəkillərini indi sil")
                assert "silinsin" in purged.answer
                purged_done = await say("Bəli, sil")
                assert "silindi" in purged_done.answer
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_still_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import (
        AnswerSheetTemplate,
        BankQuestion,
        BonusReward,
        BonusRule,
        BookletCatalogItem,
        BookletCourseOffer,
        CourseOperator,
    )
    from app.services.course_menu import MENU_KEYS

    async def fake_finalize(exam_id, template_id, db, user):
        row = await db.get(AnswerSheetTemplate, template_id)
        row.is_draft = False
        await db.commit()
        return row

    async def fake_universal(db, user):
        return [object()]

    monkeypatch.setattr("app.routers.answer_sheets.finalize_answer_sheet_draft", fake_finalize)
    monkeypatch.setattr("app.routers.answer_sheet_stocks.ensure_universal_answer_sheet_stocks", fake_universal)
    monkeypatch.setattr(
        "app.routers.booklet_sales.get_settings",
        lambda: type("S", (), {"booklet_course_sales_enabled": True})(),
    )

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="mgr@local.az", password_hash="x", full_name="Mövcud Menecer", role=UserRole.MANAGER))
                db.add(User(id=5, email="op2@local.az", password_hash="x", full_name="Yeni Operator", role=UserRole.OPERATOR))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(Exam(id=4, course_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif", external_booklet_object_key="booklets/x.pdf"))
                db.add(ExamTicket(id=1, course_id=1, exam_id=4, title="Bilet", price_amount=5, is_active=True))
                db.add(TicketOrder(id=3, ticket_id=1, buyer_name="Nigar", buyer_email="n@t.az", student_id=1, status=TicketOrderStatus.PENDING, payment_method="fiscal"))
                db.add(BankQuestion(id=1, course_id=None, stem="Bakı haradadır", qtype=QuestionType.MCQ, options={"A": "a", "B": "b"}, points=1.0))
                db.add(BankQuestion(id=2, course_id=None, stem="İkinci sual", qtype=QuestionType.MCQ, options={"A": "a", "B": "b"}, points=1.0))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=True, created_by_id=1))
                db.add(BonusReward(id=2, title="Silinəcək", reward_type="other", payload_json={}, is_active=False, created_by_id=1))
                db.add(AnswerSheetTemplate(id=1, exam_id=4, sheet_uuid="sheet-1", template_config={}, is_draft=True))
                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=4, exam_type_slug="sinif", grade_level=6, title="Kitabça", object_key="k", is_published=True))
                db.add(BookletCourseOffer(id=1, catalog_item_id=1, course_id=1, price_amount=3, is_active=True))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                cancelled = await say("Satılmış bilet sifarişini ləğv et")
                if "Hansı kurs" in cancelled.answer:
                    cancelled = await say("Test Kurs №1")
                if "Hansı bilet" in cancelled.answer:
                    cancelled = await say("Nigar №3")
                assert "ləğv olunsun" in cancelled.answer
                assert (await db.get(TicketOrder, 3)).status == TicketOrderStatus.PENDING
                cancelled_done = await say("Bəli, ləğv et")
                assert "ləğv olundu" in cancelled_done.answer
                assert (await db.get(TicketOrder, 3)).status == TicketOrderStatus.CANCELLED

                attached = await say("Mövcud operatoru kursa bağla")
                if "Hansı kurs" in attached.answer:
                    attached = await say("Test Kurs №1")
                if "Hansı operator" in attached.answer:
                    attached = await say("Yeni Operator №5")
                assert "bağlansın" in attached.answer
                assert await db.scalar(select(CourseOperator).where(CourseOperator.operator_user_id == 5)) is None
                attached_done = await say("Bəli, bağla")
                assert "bağlandı" in attached_done.answer
                assert await db.scalar(select(CourseOperator).where(CourseOperator.course_id == 1, CourseOperator.operator_user_id == 5)) is not None

                created = await say("Mövcud menecerlə kurs yarat")
                if "adını" in created.answer:
                    created = await say("Yeni Kurs")
                if "Hansı menecer" in created.answer:
                    created = await say("Mövcud Menecer №2")
                assert "yaradılsın" in created.answer or "olsun" in created.answer
                created_done = await say("Bəli, yarat")
                assert "yaradıldı" in created_done.answer
                course = await db.scalar(select(Course).where(Course.name == "Yeni Kurs"))
                assert course is not None and course.manager_id == 2

                month = await say("Bir ayın skan şəkillərini sil")
                if "Hansı ay" in month.answer:
                    month = await say("Yanvar")
                assert "silinsin" in month.answer
                month_done = await say("Bəli, sil")
                assert "silindi" in month_done.answer

                opened = await say("Yeni skan partiyası aç")
                if "Hansı" in opened.answer:
                    opened = await say("İmtahan №4")
                assert "açılsın" in opened.answer
                opened_done = await say("Bəli, aç")
                assert "açıldı" in opened_done.answer
                assert await db.scalar(select(func.count()).select_from(ScanSession).where(ScanSession.exam_id == 4)) == 1

                sheet = await say("Cavab kartını təsdiqləyib PDF et")
                if "Hansı imtahan" in sheet.answer:
                    sheet = await say("İmtahan №4")
                if "Hansı kart" in sheet.answer:
                    sheet = await say("Kart №1")
                assert "təsdiqlənib" in sheet.answer
                assert (await db.get(AnswerSheetTemplate, 1)).is_draft is True
                sheet_done = await say("Bəli, təsdiqlə")
                assert "təsdiqləndi" in sheet_done.answer
                assert (await db.get(AnswerSheetTemplate, 1)).is_draft is False

                univ = await say("Universal stok kartlarını nəşr et")
                assert "nəşr olunsun" in univ.answer
                univ_done = await say("Bəli, nəşr et")
                assert "hazırdır" in univ_done.answer

                wiped = await say("Sual bazasından toplu sil")
                assert "silinsin" in wiped.answer
                assert await db.scalar(select(func.count()).select_from(BankQuestion)) == 2
                wiped_done = await say("Bəli, sil")
                assert "silindi" in wiped_done.answer
                assert await db.scalar(select(func.count()).select_from(BankQuestion)) == 0

                rule = await say("Bonus qaydası yarat")
                if "Hansı bonus" in rule.answer:
                    rule = await say("Hədiyyə")
                if "adını" in rule.answer:
                    rule = await say("Faiz qaydası")
                if "şərtini" in rule.answer:
                    rule = await say("İmtahan faizi")
                if "faizi" in rule.answer:
                    rule = await say("80")
                assert "yaradılsın" in rule.answer
                rule_done = await say("Bəli, yarat")
                assert "yaradıldı" in rule_done.answer
                saved = await db.scalar(select(BonusRule).where(BonusRule.name == "Faiz qaydası"))
                assert saved is not None and saved.conditions_json.get("min_percent") == 80

                rule_gone = await say("Bonus qaydasını sil")
                if "Hansı bonus qayda" in rule_gone.answer:
                    rule_gone = await say("Faiz qaydası")
                assert "silinsin" in rule_gone.answer
                rule_gone_done = await say("Bəli, sil")
                assert "silindi" in rule_gone_done.answer
                assert await db.scalar(select(BonusRule).where(BonusRule.name == "Faiz qaydası")) is None

                closed = await say("Hədiyyə bonusunu bağla")
                if "Hansı bonus" in closed.answer:
                    closed = await say("Hədiyyə")
                assert "bağlansın" in closed.answer
                closed_done = await say("Bəli, bağla")
                assert "bağlandı" in closed_done.answer
                assert (await db.get(BonusReward, 1)).is_active is False

                gone = await say("Silinəcək bonusu sil")
                if "Hansı bonus" in gone.answer:
                    gone = await say("Silinəcək")
                assert "silinsin" in gone.answer
                gone_done = await say("Bəli, sil")
                assert "silindi" in gone_done.answer
                assert await db.get(BonusReward, 2) is None

                offer = await say("Kitabça təklifini bağla")
                if "Hansı" in offer.answer:
                    offer = await say("Kitabça / Test Kurs")
                assert "bağlansın" in offer.answer
                offer_done = await say("Bəli, bağla")
                assert "bağlandı" in offer_done.answer
                assert (await db.get(BookletCourseOffer, 1)).is_active is False

                book = await say("Yüklənmiş xarici kitabçanı sil")
                if "Hansı" in book.answer:
                    book = await say("İmtahan №4")
                assert "silinsin" in book.answer
                book_done = await say("Bəli, sil")
                assert "silindi" in book_done.answer
                assert (await db.get(Exam, 4)).external_booklet_object_key is None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_next_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import AiBrainTopic, AnswerSheetLayoutPreset, AnswerSheetTemplate, BonusReward, BookletCatalogItem, BookletCourseOffer
    from app.schemas.ai_question_generate import AiCommitResult, AiGenerateResult, AiGeneratedDraft
    from app.services.course_menu import MENU_KEYS

    async def fake_draft(payload, db, user):
        db.add(AnswerSheetTemplate(exam_id=payload.exam_id, sheet_uuid="draft-next", template_config={}, is_draft=True))
        await db.commit()
        return type("D", (), {"id": 9, "sheet_uuid": "draft-next"})()

    async def fake_pdf(payload, db, user):
        return type("P", (), {"id": 1})()

    async def fake_scan(payload, db, user):
        row = ScanSession(id=7, exam_id=payload.exam_id, operator_id=payload.operator_id)
        db.add(row)
        await db.commit()
        return row

    async def fake_tasks(db, user, status=None, limit=12):
        return [type("T", (), {"task_id": 3, "anonymous_code": "MX-1"})()]

    async def fake_grade(task_id, payload, db, user):
        return type("G", (), {"task_id": task_id})()

    async def fake_gen(*args, **kwargs):
        return AiGenerateResult(questions=[AiGeneratedDraft(stem="2+2", options={"A": "4", "B": "3"})])

    async def fake_commit(payload, db, user):
        return AiCommitResult(bank_created=len(payload.questions))

    monkeypatch.setattr("app.routers.answer_sheets.save_answer_sheet_draft", fake_draft)
    monkeypatch.setattr("app.routers.answer_sheets.generate_answer_sheet", fake_pdf)
    monkeypatch.setattr("app.routers.scans.create_session", fake_scan)
    monkeypatch.setattr("app.services.open_questions.list_my_marker_tasks", fake_tasks)
    monkeypatch.setattr("app.routers.open_questions.post_grade_my_marker_task", fake_grade)
    monkeypatch.setattr("app.routers.question_bank.ai_generate_questions", fake_gen)
    monkeypatch.setattr("app.routers.question_bank.ai_commit_questions", fake_commit)
    monkeypatch.setattr(
        "app.routers.booklet_sales.get_settings",
        lambda: type("S", (), {"booklet_course_sales_enabled": True})(),
    )

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=5, email="op2@local.az", password_hash="x", full_name="Yeni Operator", role=UserRole.OPERATOR))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(Exam(id=4, course_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(AnswerSheetLayoutPreset(id=1, course_id=1, name="Köhnə şablon", template_config={"columns_count": 1}))
                db.add(AnswerSheetLayoutPreset(id=2, course_id=1, name="Yeni şablon", template_config={"columns_count": 2}))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=False, created_by_id=1))
                db.add(ExamSession(id=1, title="Sessiya 1", course_id=None, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=4, exam_type_slug="sinif", grade_level=6, title="Kitabça", object_key="k", is_published=True))
                db.add(BookletCourseOffer(id=1, catalog_item_id=1, course_id=1, price_amount=3, is_active=False))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                draft = await say("Cavab kartı qaralamasını saxla")
                if "Hansı imtahan" in draft.answer:
                    draft = await say("İmtahan №4")
                assert "saxlanılsın" in draft.answer
                draft_done = await say("Bəli, saxla")
                assert "saxlanıldı" in draft_done.answer

                pdf = await say("Dizayndan cavab kartı PDF yarat")
                if "Hansı imtahan" in pdf.answer:
                    pdf = await say("İmtahan №4")
                assert "PDF yaradılsın" in pdf.answer
                pdf_done = await say("Bəli, yarat")
                assert "yaradıldı" in pdf_done.answer

                design = await say("Cavab kartı şablonunun dizaynını dəyiş")
                if "Hansı şablon" in design.answer:
                    design = await say("Köhnə şablon №1")
                if "hansı şablondan" in design.answer.lower() or "Dizayn hansı" in design.answer:
                    design = await say("Yeni şablon №2")
                assert "götürülsün" in design.answer
                design_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in design_done.answer
                assert (await db.get(AnswerSheetLayoutPreset, 1)).template_config.get("columns_count") == 2

                scan = await say("Başqa operator üçün skan partiyası aç")
                if "Hansı imtahan" in scan.answer:
                    scan = await say("İmtahan №4")
                if "hansı operator" in scan.answer.lower():
                    scan = await say("Yeni Operator №5")
                assert "üçün skan partiyası açılsın" in scan.answer
                scan_done = await say("Bəli, aç")
                assert "açıldı" in scan_done.answer
                assert (await db.get(ScanSession, 7)).operator_id == 5

                bonus = await say("Bağlı bonusu yenidən aç")
                if "Hansı" in bonus.answer:
                    bonus = await say("Hədiyyə")
                assert "açılsın" in bonus.answer
                bonus_done = await say("Bəli, aç")
                assert "açıldı" in bonus_done.answer
                assert (await db.get(BonusReward, 1)).is_active is True

                offer = await say("Bağlı kitabça təklifini yenidən aç")
                if "Hansı" in offer.answer:
                    offer = await say("Kitabça / Test Kurs")
                assert "açılsın" in offer.answer
                offer_done = await say("Bəli, aç")
                assert "açıldı" in offer_done.answer
                assert (await db.get(BookletCourseOffer, 1)).is_active is True

                course = await say("Özümü menecer edərək kurs yarat")
                if "adını" in course.answer:
                    course = await say("Öz kursum")
                assert "yaradılsın" in course.answer
                course_done = await say("Bəli, yarat")
                assert "yaradıldı" in course_done.answer
                made = await db.scalar(select(Course).where(Course.name == "Öz kursum"))
                assert made is not None and made.manager_id == 1

                mark = await say("Marker tapşırığına bal yaz")
                if "Hansı" in mark.answer:
                    mark = await say("Tapşırıq №3")
                if "Balı" in mark.answer:
                    mark = await say("8")
                assert "yazılsın" in mark.answer
                mark_done = await say("Bəli, yaz")
                assert "yazıldı" in mark_done.answer

                aiq = await say("AI ilə sual yarat")
                if "prompt" in aiq.answer.lower() or "mətn" in aiq.answer:
                    aiq = await say("Toplama sualı")
                if "Neçə sual" in aiq.answer:
                    aiq = await say("5")
                assert "yazılsın" in aiq.answer
                aiq_done = await say("Bəli, yaz")
                assert "yazıldı" in aiq_done.answer

                topic = await say("AI Beyni mövzu yarat")
                if "növünə" in topic.answer:
                    topic = await say("9-buraxılış")
                if "Fənn" in topic.answer:
                    topic = await say("Riyaziyyat")
                if "Mövzu adını" in topic.answer:
                    topic = await say("Tənlik")
                assert "edilsin" in topic.answer
                topic_done = await say("Bəli, yaz")
                assert "yaradıldı" in topic_done.answer
                assert await db.scalar(select(AiBrainTopic).where(AiBrainTopic.topic_title == "Tənlik")) is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_cabinet_left_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import BonusReward, BonusRule, StudentBonusAward
    from app.services.course_menu import MENU_KEYS

    async def fake_purge(session_id, confirm, user, db):
        return type("P", (), {"objects_deleted": 2})()

    async def fake_design(payload, db, user):
        return {"summary": "Kart dizaynı hazırdır."}

    async def fake_compose(**kwargs):
        return {"question_count": 3}

    async def fake_structure(body, db, user):
        return type("S", (), {"used_ai": True, "structured": {}})()

    monkeypatch.setattr("app.routers.admin_storage.delete_session_storage_api", fake_purge)
    monkeypatch.setattr("app.routers.answer_sheets.ai_design_answer_sheet", fake_design)
    monkeypatch.setattr("app.routers.exams.compose_from_materials", fake_compose)
    monkeypatch.setattr("app.routers.exam_topics.ai_structure_topics", fake_structure)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=True, created_by_id=1))
                db.add(BonusRule(id=1, reward_id=1, name="Faiz qaydası", trigger_type="exam_score", conditions_json={"min_percent": 80}, is_active=True))
                db.add(StudentBonusAward(id=1, student_id=1, reward_id=1, source="manual", status="awarded"))
                db.add(ScanSession(id=3, exam_id=4, operator_id=1))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                ticket = await say("Yeni bilet yarat")
                if "Hansı kurs" in ticket.answer:
                    ticket = await say("Test Kurs №1")
                if "Hansı imtahan" in ticket.answer:
                    ticket = await say("İmtahan №4")
                if "adını" in ticket.answer:
                    ticket = await say("Yaz bileti")
                if "qiymət" in ticket.answer:
                    ticket = await say("5")
                assert "yaradılsın" in ticket.answer
                ticket_done = await say("Bəli, yarat")
                assert "yaradıldı" in ticket_done.answer
                assert await db.scalar(select(ExamTicket).where(ExamTicket.title == "Yaz bileti")) is not None

                rule = await say("Bonus qaydasını dəyiş")
                if "Hansı" in rule.answer:
                    rule = await say("Faiz qaydası")
                if "yeni ad" in rule.answer:
                    rule = await say("Yeni qayda")
                assert "olsun" in rule.answer
                rule_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in rule_done.answer
                assert (await db.get(BonusRule, 1)).name == "Yeni qayda"

                award = await say("Verilmiş bonusun statusunu dəyiş")
                if "Hansı" in award.answer:
                    award = await say("Əli Vəliyev / Hədiyyə")
                if "status" in award.answer.lower():
                    award = await say("Təhvil verildi")
                assert "olsun" in award.answer
                award_done = await say("Bəli, dəyiş")
                assert "dəyişdi" in award_done.answer
                assert (await db.get(StudentBonusAward, 1)).status == "delivered"

                purge = await say("Bir skan partiyasının şəkillərini sil")
                if "Hansı" in purge.answer:
                    purge = await say("Skan №3")
                assert "silinsin" in purge.answer
                purge_done = await say("Bəli, sil")
                assert "silindi" in purge_done.answer

                ref = await say("Buraxılış istinad kart şablonunu hazırla")
                assert "hazırlansın" in ref.answer
                ref_done = await say("Bəli, hazırla")
                assert "hazırdır" in ref_done.answer

                design = await say("AI ilə cavab kartı dizaynı")
                if "istəyi" in design.answer:
                    design = await say("A4 kart, 20 sual, şagird kodu olsun")
                assert "edilsin" in design.answer
                design_done = await say("Bəli, et")
                assert "hazırdır" in design_done.answer

                compose = await say("Prompt və ya mətndən imtahan suallarını yığ")
                if "prompt" in compose.answer.lower() or "mətn" in compose.answer:
                    compose = await say("Toplama sualları")
                assert "yığılsın" in compose.answer
                compose_done = await say("Bəli, yığ")
                assert "yığıldı" in compose_done.answer

                topic = await say("Mövzu mətnini AI ilə struktura çevir")
                if "mətnini" in topic.answer:
                    topic = await say("Tənliklər və bərabərsizliklər")
                assert "çevrilsin" in topic.answer
                topic_done = await say("Bəli, et")
                assert "çevrildi" in topic_done.answer
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_ai_brain_left_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import (
        AiBrainBook,
        AiBrainMaterial,
        AiBrainSample,
        AiBrainSet,
        AiBrainSetItem,
        AiBrainSource,
        AiBrainSourceItem,
        AiBrainTest,
        AiBrainTestQuestion,
        AiBrainTopic,
    )
    from app.schemas.ai_brain import BrainGenerateResult, BrainGeneratedItem

    async def fake_pending(exam_kind, db, user):
        return [type("M", (), {})()]

    async def fake_gen(body, db, user):
        return BrainGenerateResult(questions=[BrainGeneratedItem(qtype="mcq", difficulty="medium", stem="2+2")])

    async def fake_ok(*args, **kwargs):
        return type("R", (), {"created": 1})()

    monkeypatch.setattr("app.routers.ai_brain.process_pending_materials", fake_pending)
    monkeypatch.setattr("app.routers.ai_brain.generate_brain_questions", fake_gen)
    monkeypatch.setattr("app.routers.ai_brain_sets.retry_set", fake_ok)
    monkeypatch.setattr("app.routers.ai_brain_sets.regenerate_item", fake_ok)
    monkeypatch.setattr("app.routers.ai_brain_tests.recheck_flagged", fake_ok)
    async def fake_commit_test(*args, **kwargs):
        return {"created": 1, "skipped": []}

    monkeypatch.setattr("app.routers.ai_brain_tests.commit_questions", fake_commit_test)
    monkeypatch.setattr("app.routers.ai_brain_tests.test_to_sample", fake_ok)
    monkeypatch.setattr("app.routers.ai_brain_books.reread_page", fake_ok)
    monkeypatch.setattr("app.routers.ai_brain_books.reextract_topics", fake_ok)
    monkeypatch.setattr("app.routers.ai_brain_books.reextract_assets", fake_ok)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(AiBrainMaterial(id=1, exam_kind="buraxilis_9", title="Köhnə material", original_filename="a.pdf", object_key="k", status="pending"))
                db.add(AiBrainTopic(id=1, exam_kind="buraxilis_9", subject_name="Riyaziyyat", topic_title="Köhnə mövzu"))
                db.add(AiBrainBook(id=1, title="Köhnə dərslik", sector="az", subject="riyaziyyat", grade_level=9, status="ready", page_count=2, topics_status="ready"))
                db.add(AiBrainTest(id=1, title="Köhnə test", sector="az", subject="riyaziyyat", grade_level=8, original_filename="t.pdf", object_key="t", status="ready", n_flagged=1))
                db.add(AiBrainTestQuestion(id=1, test_id=1, order_no=1, stem="Sual", status="draft", stem_hash="h1"))
                db.add(AiBrainSample(id=1, title="Köhnə nümunə", format="buraxilis_9", original_filename="s.pdf", object_key="s", status="ready"))
                db.add(AiBrainSet(id=1, title="Köhnə dəst", format="buraxilis_9", sector="az", grade_level=9, status="error"))
                db.add(AiBrainSetItem(id=1, set_id=1, number=1, section="A", qtype="mcq", target="easy", status="draft", stem="Köhnə"))
                db.add(AiBrainSource(id=1, name="Kataloq", url="https://example.com/books", kind="page"))
                db.add(AiBrainSourceItem(id=1, source_id=1, ref="r1", url="https://example.com/a.pdf", title="Yeni dərslik", sector="az", subject="riyaziyyat", grade_level=9, file_name="a.pdf"))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                async def go(start, replies, confirm="Bəli, yaz"):
                    out = await say(start)
                    for text in replies:
                        out = await say(text)
                    assert "edilsin" in out.answer, out.answer
                    return await say(confirm)

                pending = await say("Gözləyən materialları emal et")
                assert "edilsin" in pending.answer
                pending_done = await say("Bəli, yaz")
                assert "emal olundu" in pending_done.answer

                mat = await go("Materialı dəyiş", ["Yeni material"])
                assert "dəyişdi" in mat.answer
                assert (await db.get(AiBrainMaterial, 1)).title == "Yeni material"

                top = await go("Mövzunu dəyiş", ["Yeni mövzu"])
                assert "dəyişdi" in top.answer
                assert (await db.get(AiBrainTopic, 1)).topic_title == "Yeni mövzu"

                book = await go("Dərsliyi dəyiş", ["Yeni dərslik"])
                assert "dəyişdi" in book.answer
                assert (await db.get(AiBrainBook, 1)).title == "Yeni dərslik"

                test = await go("Testi dəyiş", ["10"])
                assert "dəyişdi" in test.answer
                assert (await db.get(AiBrainTest, 1)).grade_level == 10

                sample = await go("Nümunəni dəyiş", ["Yeni nümunə"])
                assert "dəyişdi" in sample.answer
                assert (await db.get(AiBrainSample, 1)).title == "Yeni nümunə"

                gen = await say("AI Beyni sualı yarat")
                if "növünə" in gen.answer:
                    gen = await say("9-buraxılış")
                if "Fənn" in gen.answer:
                    gen = await say("Riyaziyyat")
                assert "edilsin" in gen.answer
                gen_done = await say("Bəli, yaz")
                assert "hazırdır" in gen_done.answer

                retry = await go("Dəsti yenidən işə sal", [])
                assert "salındı" in retry.answer

                edit = await go("Dəst sualını düzəlt", ["Yeni stem"])
                assert "düzəldi" in edit.answer
                assert (await db.get(AiBrainSetItem, 1)).stem == "Yeni stem"

                regen = await go("Dəst sualını yenidən yarat", [])
                assert "yaradılır" in regen.answer

                recheck = await go("Testi yenidən yoxla", [])
                assert "yoxlanır" in recheck.answer

                commit = await go("Testi banka yaz", [])
                assert "yazıldı" in commit.answer

                conv = await go("Testi nümunəyə çevir", [])
                assert "çevrildi" in conv.answer

                page = await go("Dərslik səhifəsini yenidən oxu", ["1"])
                assert "oxundu" in page.answer

                both = await go("Dərslik mövzu və şəkilləri yenidən çıxar", [])
                assert "çıxarılır" in both.answer

                imported = await go("Mənbədən dərslik idxal et", [])
                assert "idxal olundu" in imported.answer
                assert await db.scalar(select(AiBrainBook).where(AiBrainBook.source_ref == "r1")) is not None
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_hand_writes_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.models.entities import (
        AiBrainAsset,
        AiBrainBook,
        AiBrainBookTopic,
        AiBrainSample,
        AiBrainTest,
        AiBrainTestQuestion,
        BonusReward,
        ContentPost,
        ExamGradingAssignment,
        MarkerProfile,
    )
    from app.security import hash_password, verify_password
    from app.services.course_menu import MENU_KEYS

    async def fake_base(sample_id, db, user):
        return type("R", (), {"id": 2})()

    monkeypatch.setattr("app.routers.ai_brain_samples.sample_to_base", fake_base)

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash=hash_password("localtest1"), full_name="Admin", role=UserRole.ADMIN))
                db.add(User(id=2, email="muellim@local.az", password_hash="x", full_name="Aygün Müəllim", role=UserRole.TEACHER))
                db.add(User(id=3, email="sagird@local.az", password_hash="x", full_name="Əli Vəliyev", role=UserRole.STUDENT, linked_student_id=1))
                db.add(Course(id=1, name="Test Kurs", manager_id=1, is_active=True, menu_permissions=list(MENU_KEYS)))
                db.add(Student(id=1, full_name="Əli Vəliyev", student_number="1234560", grade_level=6))
                db.add(Exam(id=4, course_id=1, title="İmtahan", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, exam_category="sinif"))
                db.add(BonusReward(id=1, title="Hədiyyə", reward_type="other", payload_json={}, is_active=True, created_by_id=1))
                db.add(MarkerProfile(id=1, user_id=2, is_active=True))
                db.add(AiBrainBook(id=1, title="Köhnə dərslik", sector="az", subject="riyaziyyat", grade_level=9, status="ready", page_count=2, topics_status="ready"))
                db.add(AiBrainAsset(id=1, book_id=1, kind="image", page_no=1, title="Şəkil A", description="Köhnə"))
                db.add(AiBrainSample(id=1, title="Köhnə nümunə", format="buraxilis_9", original_filename="s.pdf", object_key="s", status="ready"))
                db.add(AiBrainTest(id=1, title="Köhnə test", sector="az", subject="riyaziyyat", grade_level=8, original_filename="t.pdf", object_key="t", status="ready"))
                db.add(AiBrainTestQuestion(id=1, test_id=1, order_no=1, stem="Sual", status="draft", stem_hash="h1"))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                bonus = await say("Bonusun adını dəyiş")
                if "yeni ad" in bonus.answer:
                    bonus = await say("Yeni hədiyyə")
                assert "olsun" in bonus.answer
                bonus_done = await say("Bəli, dəyiş")
                assert "oldu" in bonus_done.answer
                assert (await db.get(BonusReward, 1)).title == "Yeni hədiyyə"

                sample = await say("Nümunəni ümumi bazaya qoy")
                assert "edilsin" in sample.answer
                sdone = await say("Bəli, yaz")
                assert "bazaya qoyuldu" in sdone.answer

                qedit = await say("AI Beyni test sualını düzəlt")
                if "mətnini" in qedit.answer:
                    qedit = await say("Yeni sual")
                assert "edilsin" in qedit.answer
                qdone = await say("Bəli, yaz")
                assert "düzəldi" in qdone.answer
                assert (await db.get(AiBrainTestQuestion, 1)).stem == "Yeni sual"

                topics = await say("Dərslik mövzularını əl ilə yaz")
                if "vergüllə" in topics.answer:
                    topics = await say("Tənlik, Funksiya")
                assert "edilsin" in topics.answer
                tdone = await say("Bəli, yaz")
                assert "yazıldı" in tdone.answer
                assert await db.scalar(select(AiBrainBookTopic).where(AiBrainBookTopic.title == "Tənlik")) is not None

                hide = await say("Dərslik şəklini gizlət")
                assert "edilsin" in hide.answer
                hdone = await say("Bəli, yaz")
                assert "gizlədildi" in hdone.answer
                assert (await db.get(AiBrainAsset, 1)).hidden is True

                desc = await say("Dərslik şəklinin təsvirini dəyiş")
                if "təsvirini" in desc.answer:
                    desc = await say("Yeni təsvir")
                assert "edilsin" in desc.answer
                ddone = await say("Bəli, yaz")
                assert "dəyişdi" in ddone.answer
                assert (await db.get(AiBrainAsset, 1)).description == "Yeni təsvir"

                grade = await say("Açıq sual yoxlamasını qur")
                if "Hansı imtahan" in grade.answer:
                    grade = await say("İmtahan №4")
                if "üsulu" in grade.answer:
                    grade = await say("Marker")
                if "Hansı marker" in grade.answer:
                    grade = await say("Aygün Müəllim №2")
                assert "qurulsun" in grade.answer
                gdone = await say("Bəli, qur")
                assert "quruldu" in gdone.answer or "təyin" in gdone.answer.lower() or "yoxlama" in gdone.answer.lower()

                essay = await say("Esse yoxlayan müəllimi təyin et")
                if "Hansı imtahan" in essay.answer:
                    essay = await say("İmtahan №4")
                if "Hansı müəllim" in essay.answer:
                    essay = await say("Aygün Müəllim №2")
                assert "olsun" in essay.answer
                edone = await say("Bəli, təyin et")
                assert "təyin olundu" in edone.answer
                assert await db.scalar(select(ExamGradingAssignment).where(ExamGradingAssignment.teacher_id == 2)) is not None

                cab = await say("Şagird kabinetinə gir")
                assert "açılsın" in cab.answer
                cdone = await say("Bəli, gir")
                assert "hazırlandı" in cdone.answer
                assert "access_token" not in cdone.answer

                demo = await say("Demo xəbər yarat")
                assert "yaradılsın" in demo.answer
                dnews = await say("Bəli, yarat")
                assert "hazırdır" in dnews.answer
                assert await db.scalar(select(ContentPost.id).limit(1)) is not None

                pw = await say("Öz şifrəni dəyiş")
                if "İndiki" in pw.answer:
                    pw = await say("localtest1")
                if "Yeni şifrə" in pw.answer:
                    pw = await say("localtest2")
                assert "dəyişsin" in pw.answer
                assert "localtest" not in pw.answer
                pdone = await say("Bəli, dəyiş")
                assert "dəyişdi" in pdone.answer
                assert verify_password("localtest2", (await db.get(User, 1)).password_hash)
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_gap_writes_wait_for_confirm():
    pytest.importorskip("aiosqlite")
    from app.models.entities import ContentPost

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", phone="0500000000", role=UserRole.ADMIN))
                db.add(ContentPost(id=1, kind="blog", title="Köhnə elan", body="köhnə mətn", is_published=False, created_by_id=1))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Xəbərin mətnini dəyiş")
                if "Hansı" in asked.answer:
                    asked = await say("Köhnə elan №1")
                ready = await say("Yeni xəbər mətni")
                assert "Yazılsın" in ready.answer
                post = await db.get(ContentPost, 1)
                assert post is not None and post.body == "köhnə mətn"
                done = await say("Bəli, yaz")
                assert "dəyişdi" in done.answer
                post = await db.get(ContentPost, 1)
                assert post is not None and post.body == "Yeni xəbər mətni"

                name = await say("Öz adını dəyiş")
                named = await say("Yeni Admin")
                assert "Yazılsın" in named.answer
                assert (await db.get(User, 1)).full_name == "Admin"
                saved = await say("Bəli, yaz")
                assert "dəyişdi" in saved.answer
                assert (await db.get(User, 1)).full_name == "Yeni Admin"
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_gap_four_writes_wait_for_confirm():
    pytest.importorskip("aiosqlite")
    from app.models.entities import StudentDevice, StudentNotification

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(Course(id=1, name="Kurs", manager_id=1, is_active=True, can_create_own_exams=True))
                db.add(ExamType(id=1, slug="custom", label="Fərdi", is_active=True))
                db.add(ExamType(id=2, slug="sinif", label="Sinif", is_active=True))
                db.add(Student(id=1, course_id=1, student_number="100001", full_name="Əli"))
                db.add(User(id=2, email="sagird@local.az", password_hash="x", full_name="Əli", role=UserRole.STUDENT, linked_student_id=1))
                db.add(StudentNotification(id=1, user_id=2, kind="news", title="Birinci", body="a", is_read=False))
                db.add(StudentNotification(id=2, user_id=2, kind="news", title="İkinci", body="b", is_read=False))
                db.add(StudentDevice(id=1, user_id=2, platform="web", push_token="token-bir-123", is_active=True))
                db.add(ExamTicket(id=1, course_id=1, title="Bilet", price_amount=1))
                db.add(TicketOrder(id=1, ticket_id=1, buyer_name="Əli", buyer_email="sagird@local.az", status=TicketOrderStatus.CONFIRMED, student_id=1))
                await db.commit()
                student = await db.get(User, 2)
                admin = await db.get(User, 1)

                async def say(user, text):
                    res = await try_exam_create_command(db, user, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=user.id, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say(student, "Bildirişi oxundu et")
                if "Hansı" in asked.answer:
                    asked = await say(student, "Birinci №1")
                assert "Yazılsın" in asked.answer
                assert (await db.get(StudentNotification, 1)).is_read is False
                done = await say(student, "Bəli, yaz")
                assert "oxundu" in done.answer
                assert (await db.get(StudentNotification, 1)).is_read is True
                assert (await db.get(StudentNotification, 2)).is_read is False

                dev = await say(student, "Cihazı çıxar")
                assert "Yazılsın" in dev.answer
                assert "token-bir-123" not in dev.answer
                assert (await db.get(StudentDevice, 1)).is_active is True
                gone = await say(student, "Bəli, yaz")
                assert "çıxarıldı" in gone.answer
                assert (await db.get(StudentDevice, 1)).is_active is False

                ready = await say(admin, "Sərbəst imtahan yarat")
                if "Hansı" in ready.answer:
                    ready = await say(admin, "Kurs №1")
                ready = await say(admin, "Sınaq, Riyaziyyat 20, İngilis 10")
                assert "Yazılsın" in ready.answer
                assert await db.scalar(select(func.count()).select_from(Exam)) == 0
                made = await say(admin, "Bəli, yaz")
                assert "yaradıldı" in made.answer
                exam = await db.scalar(select(Exam).order_by(Exam.id.desc()))
                assert exam is not None and exam.title == "Sınaq"
                subjects = (exam.grading_config or {}).get("subjects") or []
                assert [s.get("title") for s in subjects] == ["Riyaziyyat", "İngilis"]

                cover = await say(admin, "Bilet kitabça üz qapağı")
                cover = await say(admin, "1")
                assert "Yazılsın" in cover.answer
                pdf = await say(admin, "Bəli, yaz")
                assert "hazırlandı" in pdf.answer
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_voice_gap_exports_wait_for_confirm(monkeypatch):
    pytest.importorskip("aiosqlite")
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "booklet_course_sales_enabled", True)
    monkeypatch.setattr(get_settings(), "course_exam_b2c_sales_enabled", True)
    monkeypatch.setattr("app.services.scan_storage_cleanup.StorageService.list_objects", lambda self, bucket, prefix="": [])

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            Session = async_sessionmaker(engine, expire_on_commit=False)
            async with Session() as db:
                db.add(User(id=1, email="admin@local.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN))
                db.add(Course(id=1, name="Kurs", manager_id=1, is_active=True))
                db.add(Exam(id=1, course_id=1, title="Sınaq", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, content_mode="answer_key_only"))
                db.add(AiBrainSet(id=1, title="Dəst", format="buraxilis_9", sector="az", grade_level=9))
                await db.commit()
                admin = await db.get(User, 1)

                async def say(text):
                    res = await try_exam_create_command(db, admin, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=1, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                asked = await say("Nəticə hesabatı Excel")
                if "Hansı" in asked.answer:
                    asked = await say("Sınaq №1")
                asked = await say("Excel")
                assert "Yazılsın" in asked.answer
                done = await say("Bəli, yaz")
                assert "Excel" in done.answer

                key = await say("Cavab açarı şablonu Excel")
                if "Hansı" in key.answer:
                    key = await say("Sınaq №1")
                assert "Yazılsın" in key.answer
                made = await say("Bəli, yaz")
                assert "şablonu" in made.answer

                cover = await say("İmtahan kitabça üz qapağı PDF")
                if "Hansı" in cover.answer:
                    cover = await say("Sınaq №1")
                if "variant" in cover.answer.lower():
                    cover = await say("A")
                assert "Yazılsın" in cover.answer
                cover_done = await say("Bəli, yaz")
                assert "qapağı" in cover_done.answer

                fin = await say("Açıq sual maliyyə CSV ixracı")
                assert "marker" in fin.answer
                fin = await say("marker")
                assert "Yazılsın" in fin.answer

                csv = await say("Saxlanmış cavab açarının CSV ixracı")
                if "Hansı" in csv.answer:
                    csv = await say("Sınaq №1")
                assert "Yazılsın" in csv.answer
                csv_done = await say("Bəli, yaz")
                assert "CSV" in csv_done.answer

                sales = await say("Admin bilet satışlarının CSV ixracı")
                assert "Yazılsın" in sales.answer
                sales_done = await say("Bəli, yaz")
                assert "CSV" in sales_done.answer

                approved = await say("Dəst çıxarışında yalnız təsdiqlənənlər")
                if "Hansı" in approved.answer:
                    approved = await say("Dəst №1")
                if "Növ" in approved.answer:
                    approved = await say("PDF student")
                assert "Yazılsın" in approved.answer

                from app.models.entities import CourseBookletEntry

                db.add(CourseBookletEntry(course_id=1, mode="anonymous", grade_level=9, language_section="az", exam_type_slug="buraxilis", display_name="A"))
                db.add(CourseBookletEntry(course_id=1, mode="anonymous", grade_level=10, language_section="rus", exam_type_slug="buraxilis", display_name="B"))
                db.add(
                    SystemBrainMessage(
                        user_id=1,
                        role="local_assistant",
                        content=pack_message_content(
                            "2 sual hazırlandı.",
                            [{"kind": "pending", "title": "", "to": "brainq:" + __import__("json").dumps({"kind": "buraxilis_9", "questions": [{"qtype": "mcq", "difficulty": "medium", "stem": "Birinci sual", "options": {"choices": [{"key": "A", "html": "1"}, {"key": "B", "html": "2"}], "correct_key": "A"}}, {"qtype": "mcq", "difficulty": "medium", "stem": "İkinci sual", "options": {"choices": [{"key": "A", "html": "3"}, {"key": "B", "html": "4"}], "correct_key": "B"}}]}, ensure_ascii=False)}],
                        ),
                    )
                )
                await db.commit()

                picked = await say("AI Beynində seçilmiş sualların PDF kitabçası")
                assert "Yazılsın" in picked.answer
                picked_done = await say("Bəli, yaz")
                assert "kitabçası" in picked_done.answer

                word = await say("AI Beynində seçilmiş sualların Word kitabçası")
                assert "Yazılsın" in word.answer
                word_done = await say("Bəli, yaz")
                assert "kitabçası" in word_done.answer

                covers = await say("Kurs kitabça üz qapaqlarının sinif və bölmə süzgəcli PDF-i")
                if "Hansı kurs" in covers.answer:
                    covers = await say("Kurs №1")
                if "Hansı sinif" in covers.answer:
                    covers = await say("9")
                if "Hansı bölmə" in covers.answer:
                    covers = await say("Azərbaycan")
                assert "Yazılsın" in covers.answer
                covers_done = await say("Bəli, yaz")
                assert "qapaqları" in covers_done.answer

                two = await say("Sual kitabçasının 2 sütunlu PDF-i")
                if "Hansı" in two.answer:
                    two = await say("Sınaq №1")
                if "variant" in two.answer.lower():
                    two = await say("A")
                assert "Yazılsın" in two.answer

                db.add(Student(id=1, course_id=1, student_number="1", full_name="Əli", grade_level=6, language_section="az"))
                db.add(ExamTicket(id=1, course_id=1, exam_id=1, title="Bilet", price_amount=10, is_active=True))
                db.add(TicketOrder(id=1, ticket_id=1, buyer_name="Əli", buyer_email="a@t.az", student_id=1, status=TicketOrderStatus.CONFIRMED, language_section="az"))
                exam = await db.get(Exam, 1)
                exam.grading_config = {"score_rule": "serbest_1", "kind_runs": [{"from_q": 1, "to_q": 10, "qtype": "mcq", "choices": 5}]}
                await db.commit()

                sold = await say("Satılmış biletlərin səhifə süzgəcli PDF-i")
                if "Hansı sinif" in sold.answer:
                    sold = await say("6")
                if "Hansı bölmə" in sold.answer:
                    sold = await say("Azərbaycan")
                assert "Yazılsın" in sold.answer
                sold_done = await say("Bəli, yaz")
                assert "PDF" in sold_done.answer

                sold_x = await say("Satılmış biletlərin səhifə süzgəcli Excel-i")
                if "Hansı sinif" in sold_x.answer:
                    sold_x = await say("6")
                if "Hansı bölmə" in sold_x.answer:
                    sold_x = await say("Azərbaycan")
                assert "Yazılsın" in sold_x.answer
                sold_x_done = await say("Bəli, yaz")
                assert "Excel" in sold_x_done.answer

                card = await say("İmtahan quruluşundakı hazır kart PDF-i")
                if "Hansı" in card.answer:
                    card = await say("Sınaq №1")
                assert "Yazılsın" in card.answer

                html = await say("Sual kitabçasının canlı HTML preview-i")
                if "Hansı" in html.answer:
                    html = await say("Sınaq №1")
                if "variant" in html.answer.lower():
                    html = await say("A")
                assert "Yazılsın" in html.answer

                doc = await say("Sənəd səhifəsindəki sual kitabçası PDF və Word-ün müəssisə, imtahan kodu, müddət və qeyd sətirləri")
                if "Hansı" in doc.answer:
                    doc = await say("Sınaq №1")
                if "variant" in doc.answer.lower():
                    doc = await say("A")
                if "PDF və ya Word" in doc.answer:
                    doc = await say("PDF")
                if "Müəssisə" in doc.answer:
                    doc = await say("Standart")
                assert "Yazılsın" in doc.answer

                dim = await say("Sənəd səhifəsindəki DİM üz qapağı PDF-inin eyni parametrləri")
                if "Hansı" in dim.answer:
                    dim = await say("Sınaq №1")
                if "variant" in dim.answer.lower():
                    dim = await say("A")
                if "Müəssisə" in dim.answer:
                    dim = await say("Standart")
                assert "Yazılsın" in dim.answer

                from app.models.entities import AnswerSheetLayoutPreset

                db.add(AnswerSheetLayoutPreset(id=1, name="Köhnə şablon", template_config={"columns_count": 1}, course_id=1))
                await db.commit()
                design = await say("Dizaynerdə imtahana bağlanmamış cavab kartı PDF-i")
                if "Hansı" in design.answer:
                    design = await say("Köhnə şablon №1")
                assert "Yazılsın" in design.answer
                await say("Ləğv et")

                from app.models.entities import AiBrainAsset, AiBrainBook, AiBrainSetItem, ContentPost, EssayTaskAssignment, ExamSession, ExamTopicPack, ScanSession

                db.add(ExamTopicPack(id=1, title="Paket", raw_text="Mövzu", structured_json={}))
                db.add(ContentPost(id=1, kind="blog", title="Elan", summary="Qısa", body="Mətn", is_published=True, created_by_id=1))
                db.add(ExamSession(id=1, title="Payız"))
                db.add(ScanSession(id=1, exam_id=1, operator_id=1))
                db.add(ScanResult(id=1, session_id=1, student_id=1, image_path="x.jpg", detected_answers={}))
                db.add(AiBrainBook(id=1, title="Dərslik", subject="riyaziyyat", page_count=2))
                db.add(AiBrainAsset(id=1, book_id=1, kind="image", page_no=1, title="Sxem"))
                db.add(AiBrainSetItem(id=1, set_id=1, number=1, section="A", qtype="mcq", target="ai", stem="Sual", image_url="/api/media/questions/a.png"))
                db.add(EssayTaskAssignment(id=1, exam_id=1, item_id="q1", question_number=1))
                await db.commit()

                async def walk(phrase, answers):
                    asked = await say(phrase)
                    for ans in answers:
                        if "Yazılsın" in asked.answer:
                            break
                        asked = await say(ans)
                    assert "Yazılsın" in asked.answer, asked.answer
                    return asked

                async def hold(phrase, answers):
                    asked = await walk(phrase, answers)
                    await say("Ləğv et")
                    return asked

                filt = await walk("Admin bilet satışları CSV-nin səhifə süzgəci", ["Hamısı", "Hamısı", "6", "Azərbaycan", "Təsdiq", "Hamısı"])
                filt_done = await say("Bəli, yaz")
                assert "CSV" in filt_done.answer

                course_csv = await walk("Kurs satışları CSV-nin səhifə süzgəci", ["Kurs №1", "Hamısı", "6", "Azərbaycan", "Hamısı"])
                course_done = await say("Bəli, yaz")
                assert "CSV" in course_done.answer

                poster = await walk("Mövzu afişasının canlı HTML önizləməsi", ["Paket №1"])
                poster_done = await say("Bəli, yaz")
                assert "HTML" in poster_done.answer

                look = await hold("Mövzu afişası PNG-nin önizləmədə seçilmiş dizaynı və qeydi", ["Paket №1", "Yaşıl və Qızılı", "Qeyd"])
                assert "Yazılsın" in look.answer

                brand = await hold("Admin mövzu afişasının kurs brendi seçimi", ["Paket №1", "Kurs №1"])
                assert "Yazılsın" in brand.answer

                two_doc = await hold("Sənəd səhifəsindəki 2 sütunlu sual kitabçası PDF-inin müəssisə, imtahan kodu, müddət və qeyd sətirləri", ["Sınaq №1", "A", "Standart"])
                assert "Yazılsın" in two_doc.answer

                html_doc = await hold("Sənəd səhifəsindəki canlı HTML preview-in müəssisə, imtahan kodu, müddət, qeyd və sütun parametrləri", ["Sınaq №1", "A", "Standart", "2"])
                assert "Yazılsın" in html_doc.answer

                view = await hold("Kurs sual kitabçasına qorunan baxış", ["Sınaq №1", "Kurs №1"])
                assert "Yazılsın" in view.answer

                cover = await hold("Satılmış bilet üz qapağına baxış", ["Kurs №1", "Əli №1"])
                assert "Yazılsın" in cover.answer

                sess = await hold("İmtahan quruluşu hazır kart PDF-inin sessiya seçimi", ["Sınaq №1", "Payız №1"])
                assert "Yazılsın" in sess.answer

                exam_png = await hold("İmtahan addımındakı cavab kartının canlı PNG önizləməsi", ["Sınaq №1", "Köhnə şablon №1"])
                assert "Yazılsın" in exam_png.answer

                dz_png = await hold("Dizaynerdə cari kanvasın canlı PNG önizləməsi", ["Köhnə şablon №1"])
                assert "Yazılsın" in dz_png.answer

                scan = await hold("Skan kart şəklinə baxış", ["1"])
                assert "Yazılsın" in scan.answer

                page = await hold("Dərslik səhifə şəklinə baxış", ["Dərslik №1", "1"])
                assert "Yazılsın" in page.answer

                asset = await hold("Dərslikdən çıxarılmış şəklə baxış", ["Sxem №1"])
                assert "Yazılsın" in asset.answer

                item = await hold("AI dəst sual şəklinə baxış", ["Dəst №1", "Sual №1"])
                assert "Yazılsın" in item.answer

                crop = await hold("Açıq sual kəsim şəklinə baxış", ["Tapşırıq №1"])
                assert "Yazılsın" in crop.answer

                review = await hold("Şagird skan cəhdinin cavablarına baxış", ["Sınaq №1", "1"])
                assert "Yazılsın" in review.answer

                content = await walk("Məzmun yazısının canlı önbaxışı", ["Elan №1"])
                content_done = await say("Bəli, yaz")
                assert "önbaxışı" in content_done.answer

                from app.models.entities import (
                    AiBrainBookPage,
                    AiBrainSample,
                    BonusReward,
                    BookletCatalogItem,
                    BookletCourseEntitlement,
                    BookletOrder,
                    StudentBonusAward,
                )

                db.add(BookletCatalogItem(id=1, session_id=1, exam_id=1, exam_type_slug="sinaq", grade_level=6, title="PDF", object_key="s"))
                db.add(BookletOrder(id=1, course_id=1, catalog_item_id=1, status="confirmed"))
                db.add(BookletCourseEntitlement(id=1, course_id=1, catalog_item_id=1, order_id=1))
                db.add(AiBrainBookPage(id=1, book_id=1, page_no=1, content="Oxunmuş mətn", method="text"))
                db.add(AiBrainSample(id=1, title="Nümunə", format="buraxilis_9", original_filename="n.pdf", object_key="s"))
                db.add(BonusReward(id=1, title="Material", reward_type="other", payload_json={"download_url": "https://example.test/m"}))
                db.add(StudentBonusAward(id=1, student_id=1, reward_id=1, source="manual", status="awarded"))
                await db.commit()

                acq = await hold("Əldə edilmiş PDF kitabçaya baxış", ["Hüquq №1"])
                assert "Yazılsın" in acq.answer

                ext = await hold("Xarici kitabça önizləməsi", ["Sınaq №1"])
                assert "Yazılsın" in ext.answer

                printed = await hold("Kurs sual kitabçasının çapı", ["Sınaq №1", "Kurs №1"])
                assert "Yazılsın" in printed.answer

                seats = await walk("Oturacaq siyahısının çapı", ["Kurs №1"])
                seats_done = await say("Bəli, yaz")
                assert "Oturacaq" in seats_done.answer

                read = await walk("Dərslik səhifəsinin oxunmuş mətninə baxış", ["Dərslik №1", "1"])
                read_done = await say("Bəli, yaz")
                assert "Oxunmuş" in read_done.answer

                sample = await hold("Nümunə imtahan səhifəsinə baxış", ["Nümunə №1", "1"])
                assert "Yazılsın" in sample.answer

                bonus = await hold("Şagird bonus materialını açmaq", ["Bonus №1"])
                assert "Yazılsın" in bonus.answer

                own = await hold("Şagirdin öz nəticələrinə baxış", [])
                assert "Yazılsın" in own.answer

                from app.models.entities import AiBrainSampleQuestion

                db.add(AiBrainSampleQuestion(id=1, sample_id=1, number=1, text="Nümunə sual"))
                db.add(User(id=9, email="sagird@local.az", password_hash="x", full_name="Şagird", role=UserRole.STUDENT, linked_student_id=1, fin_code="1A2B3C4"))
                await db.commit()
                pupil = await db.get(User, 9)

                async def pupil_say(text):
                    res = await try_exam_create_command(db, pupil, text)
                    assert res is not None, text
                    db.add(SystemBrainMessage(user_id=9, role="local_assistant", content=pack_message_content(res.answer, res.cards)))
                    await db.commit()
                    return res

                detail = await pupil_say("Şagird imtahan detalına baxış")
                if "Hansı" in detail.answer:
                    detail = await pupil_say("Sınaq №1")
                assert "Yazılsın" in detail.answer
                detail_done = await pupil_say("Bəli, yaz")
                assert "detalı" in detail_done.answer

                course_res = await walk("Kurs şagird nəticələrinə baxış", ["Kurs №1"])
                course_res_done = await say("Bəli, yaz")
                assert "nəticə" in course_res_done.answer

                sample_qs = await walk("Nümunə imtahanın oxunmuş suallarına baxış", ["Nümunə №1"])
                sample_qs_done = await say("Bəli, yaz")
                assert "Nümunə sual" in sample_qs_done.answer

                pages = await walk("Dərslik səhifələrinin oxunma siyahısına baxış", ["Dərslik №1"])
                pages_done = await say("Bəli, yaz")
                assert "səhifə" in pages_done.answer

                card_print = await hold("İmtahan quruluşundakı hazır kartın çapı", ["Sınaq №1"])
                assert "Yazılsın" in card_print.answer

                from app.models.entities import AiBrainBookTopic, ExamAttempt, StudentNotification

                db.add(StudentNotification(id=1, user_id=9, kind="news", title="Yeni xəbər", body="Mətn", is_read=False))
                db.add(AiBrainBookTopic(id=1, book_id=1, order_no=1, title="Tənlik", start_page=1, source="manual"))
                db.add(ExamAttempt(id=1, exam_id=1, user_id=9, student_id=1, attempt_no=1, status="submitted", deadline_at=datetime.utcnow(), score=8.0, max_score=10.0))
                await db.commit()

                notes = await pupil_say("Şagird bildirişlərinə baxış")
                assert "Yazılsın" in notes.answer
                notes_done = await pupil_say("Bəli, yaz")
                assert "Yeni xəbər" in notes_done.answer

                season = await pupil_say("Şagird mövsüm reytinqinə baxış")
                assert "Yazılsın" in season.answer
                season_done = await pupil_say("Bəli, yaz")
                assert "reytinqi" in season_done.answer

                certs = await pupil_say("Şagirdin öz sertifikatlarına baxış")
                assert "Yazılsın" in certs.answer
                certs_done = await pupil_say("Bəli, yaz")
                assert "sertifikat" in certs_done.answer

                ready = await walk("İmtahan hazırlığına baxış", ["Sınaq №1"])
                ready_done = await say("Bəli, yaz")
                assert "hazırlığı" in ready_done.answer

                dash = await walk("İmtahan dashboarduna baxış", ["Sınaq №1"])
                dash_done = await say("Bəli, yaz")
                assert "dashboard" in dash_done.answer

                items = await walk("İmtahan hesabatının sual analizinə baxış", ["Sınaq №1"])
                items_done = await say("Bəli, yaz")
                assert "analizi" in items_done.answer

                rank = await walk("İmtahan hesabatının reytinqinə baxış", ["Sınaq №1"])
                rank_done = await say("Bəli, yaz")
                assert "reytinqi" in rank_done.answer

                online = await walk("Onlayn imtahan cəhdinə baxış", ["Cəhd 1 №1"])
                online_done = await say("Bəli, yaz")
                assert "cəhdi" in online_done.answer

                topics = await walk("Dərslik mövzularına baxış", ["Dərslik №1"])
                topics_done = await say("Bəli, yaz")
                assert "Tənlik" in topics_done.answer

                overview = await walk("Kurs icmalına baxış", ["Kurs №1"])
                overview_done = await say("Bəli, yaz")
                assert "icmalı" in overview_done.answer

                course_rank = await walk("Kurs reytinqinə baxış", ["Kurs №1"])
                course_rank_done = await say("Bəli, yaz")
                assert "reytinqi" in course_rank_done.answer

                from app.models.entities import BankQuestion, CertificateProgram, Question, QuestionType

                db.add(Question(id=21, exam_id=1, order_index=1, qtype=QuestionType.MCQ, stem="Sual bir", points=1.0))
                db.add(BankQuestion(id=21, course_id=None, stem="Bank sualı", qtype=QuestionType.MCQ, options={"A": "a", "B": "b"}, points=1.0))
                db.add(CertificateProgram(id=3, course_id=1, name="Kurs sertifikatı", rule_type="participation", is_active=True))
                await db.commit()

                home = await walk("İdarə panelinə baxış", [])
                home_done = await say("Bəli, yaz")
                assert "paneli" in home_done.answer
                assert "1 imtahan" in home_done.answer

                reports = await walk("Nəticələr səhifəsinin ümumi icmalına baxış", [])
                reports_done = await say("Bəli, yaz")
                assert "icmalı" in reports_done.answer

                summary = await walk("İmtahan hesabatının ümumi baxışı", ["Sınaq №1"])
                summary_done = await say("Bəli, yaz")
                assert "Sınaq" in summary_done.answer

                fin = await walk("Nəticəni FİN kodu ilə yoxlama", ["1A2B3C4"])
                fin_done = await say("Bəli, yaz")
                assert "FİN" in fin_done.answer

                assets = await walk("Dərslik şəkillərinə baxış", ["Dərslik №1"])
                assets_done = await say("Bəli, yaz")
                assert "şəkil" in assets_done.answer

                attempts = await walk("Onlayn imtahan cəhdlərinin siyahısına baxış", ["Sınaq №1"])
                attempts_done = await say("Bəli, yaz")
                assert "cəhd" in attempts_done.answer

                scans = await walk("Skan sessiyası nəticələrinə baxış", ["Skan 1 №1"])
                scans_done = await say("Bəli, yaz")
                assert "Skan" in scans_done.answer

                questions = await walk("İmtahan suallarına baxış", ["Sınaq №1"])
                questions_done = await say("Bəli, yaz")
                assert "sual" in questions_done.answer

                bank = await walk("Sual bazasına baxış", [])
                bank_done = await say("Bəli, yaz")
                assert "bazası" in bank_done.answer

                panel = await walk("Açıq sual panelinə baxış", [])
                panel_done = await say("Bəli, yaz")
                assert "paneli" in panel_done.answer

                queue = await walk("Müəllim yoxlama növbəsinə baxış", [])
                queue_done = await say("Bəli, yaz")
                assert "növbəsi" in queue_done.answer

                marker = await walk("Marker kabinetinə baxış", [])
                marker_done = await say("Bəli, yaz")
                assert "kabineti" in marker_done.answer

                money = await walk("Maliyyə icmalına baxış", [])
                money_done = await say("Bəli, yaz")
                assert "Maliyyə" in money_done.answer

                ents = await walk("Əldə edilmiş PDF kitabça siyahısına baxış", ["Kurs №1"])
                ents_done = await say("Bəli, yaz")
                assert "kitabça" in ents_done.answer

                parts = await walk("Kurs iştirakçı siyahısına baxış", ["Kurs №1"])
                parts_done = await say("Bəli, yaz")
                assert "iştirakçı" in parts_done.answer

                market = await pupil_say("Şagird marketpleys kurslarına baxış")
                assert "Yazılsın" in market.answer
                market_done = await pupil_say("Bəli, yaz")
                assert "Marketpleys" in market_done.answer

                checks = await pupil_say("Şagirdin özünü yoxlama imtahanlarına baxış")
                assert "Yazılsın" in checks.answer
                checks_done = await pupil_say("Bəli, yaz")
                assert "yoxlama" in checks_done.answer

                apps = await pupil_say("Şagird müraciətlərinə baxış")
                assert "Yazılsın" in apps.answer
                apps_done = await pupil_say("Bəli, yaz")
                assert "müraciət" in apps_done.answer

                issued = await walk("Verilmiş sertifikatlara baxış", ["Kurs sertifikatı №3"])
                issued_done = await say("Bəli, yaz")
                assert "sertifikat" in issued_done.answer

                mapped = await walk("İstifadəçi xəritəsinə baxış", [])
                mapped_done = await say("Bəli, yaz")
                assert "xəritəsi" in mapped_done.answer

                bonuses = await pupil_say("Şagird bonuslarına baxış")
                assert "Yazılsın" in bonuses.answer
                bonuses_done = await pupil_say("Bəli, yaz")
                assert "bonus" in bonuses_done.answer

                topics = await pupil_say("Şagird imtahan mövzularına baxış")
                assert "Yazılsın" in topics.answer
                topics_done = await pupil_say("Bəli, yaz")
                assert "mövzu" in topics_done.answer

                packs = await walk("İmtahan mövzu paketlərinə baxış", [])
                packs_done = await say("Bəli, yaz")
                assert "paket" in packs_done.answer

                wallet = await walk("Kurs balansına baxış", ["Kurs №1"])
                wallet_done = await say("Bəli, yaz")
                assert "balans" in wallet_done.answer

                operators = await walk("Kurs operatorlarına baxış", ["Kurs №1"])
                operators_done = await say("Bəli, yaz")
                assert "operator" in operators_done.answer

                profiles = await walk("Hesablama profillərinə baxış", [])
                profiles_done = await say("Bəli, yaz")
                assert "profil" in profiles_done.answer

                sheets = await walk("Cavab vərəqi şablonlarına baxış", [])
                sheets_done = await say("Bəli, yaz")
                assert "şablon" in sheets_done.answer

                sales = await walk("Bilet satış icmalına baxış", ["Kurs №1"])
                sales_done = await say("Bəli, yaz")
                assert "satış" in sales_done.answer

                b2c = await walk("B2C imtahan satışlarına baxış", [])
                b2c_done = await say("Bəli, yaz")
                assert "B2C" in b2c_done.answer

                orders = await walk("Kitabça satış sifarişlərinə baxış", ["Kurs №1"])
                orders_done = await say("Bəli, yaz")
                assert "sifariş" in orders_done.answer

                pushes = await walk("Push bildiriş kampaniyalarına baxış", [])
                pushes_done = await say("Bəli, yaz")
                assert "kampaniya" in pushes_done.answer

                rewards = await walk("Bonus mükafatlarına baxış", [])
                rewards_done = await say("Bəli, yaz")
                assert "mükafat" in rewards_done.answer

                profile = await pupil_say("Şagird profilinə baxış")
                assert "Yazılsın" in profile.answer
                profile_done = await pupil_say("Bəli, yaz")
                assert "profil" in profile_done.answer

                activity = await walk("İstifadəçi fəaliyyətinə baxış", [])
                activity_done = await say("Bəli, yaz")
                assert "fəaliyyət" in activity_done.answer

                programs = await walk("Sertifikat proqramlarına baxış", [])
                programs_done = await say("Bəli, yaz")
                assert "proqram" in programs_done.answer

                cands = await walk("Sertifikat namizədlərinə baxış", ["Kurs sertifikatı №3", "Sınaq №1"])
                cands_done = await say("Bəli, yaz")
                assert "namizəd" in cands_done.answer

                reading = await walk("Skan oxunuşuna baxış", ["Nəticə №1"])
                reading_done = await say("Bəli, yaz")
                assert "oxunuş" in reading_done.answer

                seats = await walk("Oturacaq planına baxış", ["Kurs №1"])
                seats_done = await say("Bəli, yaz")
                assert "plan" in seats_done.answer

                books = await walk("AI beyin dərslik siyahısına baxış", [])
                books_done = await say("Bəli, yaz")
                assert "dərslik" in books_done.answer

                sets = await walk("AI beyin dəst siyahısına baxış", [])
                sets_done = await say("Bəli, yaz")
                assert "dəst" in sets_done.answer

                from app.models.entities import CourseOperator

                db.add(User(id=4, email="op@local.az", password_hash="x", full_name="Nigar", role=UserRole.OPERATOR))
                db.add(CourseOperator(course_id=1, operator_user_id=4))
                exam_online = await db.get(Exam, 1)
                exam_online.delivery_mode = "online"
                exam_online.course_id = None
                await db.commit()

                hard = await walk("Dərslik çətinlik xülasəsinə baxış", [])
                hard_done = await say("Bəli, yaz")
                assert "çətinlik" in hard_done.answer

                unread = await pupil_say("Şagird oxunmamış bildiriş sayına baxış")
                assert "Yazılsın" in unread.answer
                unread_done = await pupil_say("Bəli, yaz")
                assert "bildiriş" in unread_done.answer

                chat = await pupil_say("Şagird sual AI söhbətinə baxış")
                if "Hansı" in chat.answer:
                    chat = await pupil_say("Sual №21")
                assert "Yazılsın" in chat.answer
                chat_done = await pupil_say("Bəli, yaz")
                assert "söhbət" in chat_done.answer

                essays = await walk("Skan esse ballarına baxış", ["Nəticə №1"])
                essays_done = await say("Bəli, yaz")
                assert "esse" in essays_done.answer

                course_ov = await walk("Kurs satış icmalına baxış", [])
                course_ov_done = await say("Bəli, yaz")
                assert "satış" in course_ov_done.answer

                course_sales = await walk("Kurs satış siyahısına baxış", ["Kurs №1"])
                course_sales_done = await say("Bəli, yaz")
                assert "satış" in course_sales_done.answer

                kassa = await walk("Kassa imtahanlarına baxış", ["Kurs №1"])
                kassa_done = await say("Bəli, yaz")
                assert "imtahan" in kassa_done.answer

                admin_orders = await walk("Admin bilet sifarişlərinə baxış", [])
                admin_orders_done = await say("Bəli, yaz")
                assert "sifariş" in admin_orders_done.answer

                free = await walk("Pulsuz bilet icazələrinə baxış", [])
                free_done = await say("Bəli, yaz")
                assert "icazə" in free_done.answer

                tickets = await walk("Kurs biletlərinə baxış", ["Kurs №1"])
                tickets_done = await say("Bəli, yaz")
                assert "bilet" in tickets_done.answer

                ticket_orders = await walk("Bilet sifarişlərinə baxış", ["Bilet №1"])
                ticket_orders_done = await say("Bəli, yaz")
                assert "sifariş" in ticket_orders_done.answer

                sessions = await walk("İmtahan sessiyalarına baxış", [])
                sessions_done = await say("Bəli, yaz")
                assert "sessiya" in sessions_done.answer

                course_exams = await walk("Kurs imtahanlarına baxış", ["Kurs №1"])
                course_exams_done = await say("Bəli, yaz")
                assert "imtahan" in course_exams_done.answer

                market_exams = await pupil_say("Marketpleys kurs imtahanlarına baxış")
                if "Hansı" in market_exams.answer:
                    market_exams = await pupil_say("Kurs №1")
                assert "Yazılsın" in market_exams.answer
                market_exams_done = await pupil_say("Bəli, yaz")
                assert "listing" in market_exams_done.answer

                online_sessions = await pupil_say("Şagird onlayn sessiyalarına baxış")
                assert "Yazılsın" in online_sessions.answer
                online_sessions_done = await pupil_say("Bəli, yaz")
                assert "sessiya" in online_sessions_done.answer

                access = await pupil_say("Onlayn imtahan girişinə baxış")
                if "Hansı" in access.answer:
                    access = await pupil_say("Sınaq №1")
                assert "Yazılsın" in access.answer
                access_done = await pupil_say("Bəli, yaz")
                assert "giriş" in access_done.answer

                students = await walk("Kurs şagird siyahısına baxış", ["Kurs №1"])
                students_done = await say("Bəli, yaz")
                assert "şagird" in students_done.answer

                op_sales = await walk("Operator satışlarına baxış", ["Kurs №1"])
                op_sales_done = await say("Bəli, yaz")
                assert "operator" in op_sales_done.answer

                op_act = await walk("Operator fəaliyyətinə baxış", ["Kurs №1", "Nigar №4"])
                op_act_done = await say("Bəli, yaz")
                assert "fəaliyyət" in op_act_done.answer

                platform = await walk("Platforma imtahanlarına baxış", ["Kurs №1"])
                platform_done = await say("Bəli, yaz")
                assert "imtahan" in platform_done.answer

                from app.models.entities import AiBrainTest, AiBrainTestQuestion

                db.add(AiBrainTest(id=1, title="Test", subject="riyaziyyat", original_filename="t.pdf", object_key="s", sector="az", grade_level=9))
                db.add(AiBrainTestQuestion(id=1, test_id=1, order_no=1, stem="Test sualı", stem_hash="t1"))
                await db.commit()

                notes = await walk("Kitabça qeydlərinə baxış", ["Kurs №1"])
                notes_done = await say("Bəli, yaz")
                assert "qeyd" in notes_done.answer

                booklet_sum = await walk("Kitabça qeydiyyat xülasəsinə baxış", ["Kurs №1"])
                booklet_sum_done = await say("Bəli, yaz")
                assert "xülasə" in booklet_sum_done.answer

                cards = await walk("Kurs kart təyinatlarına baxış", ["Kurs №1"])
                cards_done = await say("Bəli, yaz")
                assert "təyinat" in cards_done.answer

                users = await walk("İstifadəçilər siyahısına baxış", [])
                users_done = await say("Bəli, yaz")
                assert "istifadəçi" in users_done.answer

                subjects = await walk("Sual bazası fənlərinə baxış", [])
                subjects_done = await say("Bəli, yaz")
                assert "fənn" in subjects_done.answer

                bank_q = await walk("Bank sualına baxış", ["Bank sualı №21"])
                bank_q_done = await say("Bəli, yaz")
                assert "Bank sualı" in bank_q_done.answer

                markers = await walk("Marker siyahısına baxış", [])
                markers_done = await say("Bəli, yaz")
                assert "marker" in markers_done.answer

                essay_ops = await walk("Esse operatorlarına baxış", [])
                essay_ops_done = await say("Bəli, yaz")
                assert "operator" in essay_ops_done.answer

                tasks = await walk("Açıq sual tapşırıqlarına baxış", [])
                tasks_done = await say("Bəli, yaz")
                assert "tapşırıq" in tasks_done.answer

                ai_ov = await walk("Açıq sual AI icmalına baxış", [])
                ai_ov_done = await say("Bəli, yaz")
                assert "icmal" in ai_ov_done.answer

                approvals = await walk("Mərkəzi təsdiq növbəsinə baxış", [])
                approvals_done = await say("Bəli, yaz")
                assert "təsdiq" in approvals_done.answer

                oq_fin = await walk("Açıq sual maliyyəsinə baxış", [])
                oq_fin_done = await say("Bəli, yaz")
                assert "maliyyə" in oq_fin_done.answer

                publish = await walk("Nəticə yayım hazırlığına baxış", [])
                publish_done = await say("Bəli, yaz")
                assert "hazırlığı" in publish_done.answer

                stocks = await walk("Stok cavab kartlarına baxış", [])
                stocks_done = await say("Bəli, yaz")
                assert "stok" in stocks_done.answer

                tests = await walk("AI test siyahısına baxış", [])
                tests_done = await say("Bəli, yaz")
                assert "test" in tests_done.answer

                test_qs = await walk("AI test suallarına baxış", ["Test №1"])
                test_qs_done = await say("Bəli, yaz")
                assert "sual" in test_qs_done.answer

                samples = await walk("AI nümunə siyahısına baxış", [])
                samples_done = await say("Bəli, yaz")
                assert "nümunə" in samples_done.answer

                sources = await walk("AI mənbə siyahısına baxış", [])
                sources_done = await say("Bəli, yaz")
                assert "mənbə" in sources_done.answer

                materials = await walk("AI materiallarına baxış", [])
                materials_done = await say("Bəli, yaz")
                assert "material" in materials_done.answer

                topics = await walk("AI mövzularına baxış", [])
                topics_done = await say("Bəli, yaz")
                assert "mövzu" in topics_done.answer

                exam_row = await db.get(Exam, 1)
                exam_row.scheduled_at = datetime(2020, 1, 1)
                if await db.scalar(select(AnswerKey.id).where(AnswerKey.exam_id == 1).limit(1)) is None:
                    db.add(AnswerKey(exam_id=1, question_number=1, correct_answer="A", points=1.0, variant="A"))
                db.add(Certificate(id=1, code="CERT1", verify_token="tok1", program_id=3, course_id=1, student_id=1, exam_id=1, student_name="Əli", exam_title="Sınaq"))
                await db.commit()

                prog_exams = await walk("Sertifikat proqram imtahanlarına baxış", ["Kurs sertifikatı №3"])
                prog_exams_done = await say("Bəli, yaz")
                assert "imtahan" in prog_exams_done.answer

                formulas = await walk("Bal formulalarına baxış", [])
                formulas_done = await say("Bəli, yaz")
                assert "formula" in formulas_done.answer

                types = await walk("İmtahan növlərinə baxış", [])
                types_done = await say("Bəli, yaz")
                assert "növ" in types_done.answer

                storage = await walk("Yaddaş tutumuna baxış", [])
                storage_done = await say("Bəli, yaz")
                assert "Yaddaş" in storage_done.answer

                scan_mem = await walk("Skan yaddaş statistikasına baxış", [])
                scan_mem_done = await say("Bəli, yaz")
                assert "statistikası" in scan_mem_done.answer

                push = await walk("Push statusuna baxış", [])
                push_done = await say("Bəli, yaz")
                assert "Push" in push_done.answer

                integ = await walk("İmtahan inteqrasiyalarına baxış", ["Sınaq №1"])
                integ_done = await say("Bəli, yaz")
                assert "inteqrasiya" in integ_done.answer

                sheets = await walk("İmtahan cavab kartı şablonlarına baxış", ["Sınaq №1"])
                sheets_done = await say("Bəli, yaz")
                assert "şablon" in sheets_done.answer

                listings = await walk("Kurs imtahan satış listinglərinə baxış", ["Kurs №1"])
                listings_done = await say("Bəli, yaz")
                assert "listing" in listings_done.answer

                course_apps = await walk("Kurs imtahan müraciətlərinə baxış", ["Kurs №1"])
                course_apps_done = await say("Bəli, yaz")
                assert "müraciət" in course_apps_done.answer

                form = await pupil_say("Özünü yoxlama formasına baxış")
                if "Hansı" in form.answer:
                    form = await pupil_say("Sınaq №1")
                assert "Yazılsın" in form.answer
                form_done = await pupil_say("Bəli, yaz")
                assert "forma" in form_done.answer

                smap = await pupil_say("Şagird xəritəsinə baxış")
                assert "Yazılsın" in smap.answer
                smap_done = await pupil_say("Bəli, yaz")
                assert "xəritə" in smap_done.answer

                verify = await walk("Sertifikat yoxlamasına baxış", ["CERT1 №1"])
                verify_done = await say("Bəli, yaz")
                assert "yoxlaması" in verify_done.answer

                booklet = await walk("Kitabça nəticəsinə baxış", ["Əli №1"])
                booklet_done = await say("Bəli, yaz")
                assert "nəticəsi" in booklet_done.answer

                prices = await walk("Kurs qiymət xülasəsinə baxış", [])
                prices_done = await say("Bəli, yaz")
                assert "qiymət" in prices_done.answer

                sess_courses = await walk("Sessiya kurslarına baxış", ["Payız №1"])
                sess_courses_done = await say("Bəli, yaz")
                assert "kurs" in sess_courses_done.answer

                news = await walk("Xəbərlər siyahısına baxış", [])
                news_done = await say("Bəli, yaz")
                assert "xəbər" in news_done.answer

                keys = await walk("Cavab açarına baxış", ["Sınaq №1"])
                keys_done = await say("Bəli, yaz")
                assert "açar" in keys_done.answer

                wallet_tx = await walk("Kurs balans əməliyyatlarına baxış", ["Kurs №1"])
                wallet_tx_done = await say("Bəli, yaz")
                assert "əməliyyat" in wallet_tx_done.answer

                catalog = await walk("Kitabça satış kataloquna baxış", [])
                catalog_done = await say("Bəli, yaz")
                assert "kataloq" in catalog_done.answer

                offers = await walk("Kitabça satış təkliflərinə baxış", [])
                offers_done = await say("Bəli, yaz")
                assert "təklif" in offers_done.answer

                booklet_stats = await walk("Kitabça satış statistikasına baxış", [])
                booklet_stats_done = await say("Bəli, yaz")
                assert "statistikası" in booklet_stats_done.answer

                b2c_listings = await walk("B2C listinglərə baxış", [])
                b2c_listings_done = await say("Bəli, yaz")
                assert "listing" in b2c_listings_done.answer

                b2c_apps = await walk("B2C müraciətlərə baxış", [])
                b2c_apps_done = await say("Bəli, yaz")
                assert "müraciət" in b2c_apps_done.answer

                ticket_catalog = await walk("Admin bilet kataloquna baxış", [])
                ticket_catalog_done = await say("Bəli, yaz")
                assert "kataloq" in ticket_catalog_done.answer

                admin_sales = await walk("Admin kurs satış icmalına baxış", [])
                admin_sales_done = await say("Bəli, yaz")
                assert "icmalı" in admin_sales_done.answer

                cabinet = await pupil_say("Şagird kabinetinə baxış")
                assert "Yazılsın" in cabinet.answer
                cabinet_done = await pupil_say("Bəli, yaz")
                assert "kabinet" in cabinet_done.answer

                scan_sessions = await walk("Skan sessiyalarına baxış", [])
                scan_sessions_done = await say("Bəli, yaz")
                assert "sessiya" in scan_sessions_done.answer

                from app.models.entities import AiBrainSample, AiBrainSource, AiBrainSourceItem, AnswerSheetStock, Area, BonusRule, EssayTaskAssignment, ExamType, ExamVenue, Question, QuestionType, Region

                db.add(Exam(id=2, course_id=None, title="Platforma", question_count=10, options_per_question=5, columns_count=1, grade_level=6, created_by_id=1, is_active=True, resale_enabled=True, list_price_amount=5))
                db.add(Region(id=1, name="Bakı", slug="baki"))
                db.add(Area(id=1, region_id=1, name="Nəsimi", slug="nesimi"))
                db.add(ExamVenue(id=1, area_id=1, name="Məktəb"))
                db.add(ExamType(id=1, slug="custom", label="Fərdi", is_active=True))
                db.add(AnswerSheetStock(id=1, stock_uuid="stok-1", name="Köhnə stok", course_id=1, template_config={}, max_question_count=10, options_per_question=4))
                db.add(BonusRule(id=1, reward_id=1, name="Qayda", trigger_type="score", conditions_json={}))
                db.add(AiBrainSource(id=1, name="Kataloq", url="https://example.com/books", kind="page"))
                db.add(AiBrainSourceItem(id=1, source_id=1, ref="r1", url="https://example.com/b", title="Kitab"))
                db.add(Question(id=22, exam_id=1, order_index=2, qtype=QuestionType.ESSAY, stem="Açıq sual", points=2.0))
                sample = await db.get(AiBrainSample, 1)
                sample.status = "ready"
                result = await db.get(ScanResult, 1)
                result.essay_crops = {"2": "crop.jpg"}
                task = await db.get(EssayTaskAssignment, 1)
                task.marker_user_id = 1
                task.item_id = "p-1-2"
                task.question_number = 2
                await db.commit()

                courses = await walk("Kurslar siyahısına baxış", [])
                courses_done = await say("Bəli, yaz")
                assert "kurs" in courses_done.answer

                course = await walk("Kurs məlumatına baxış", ["Kurs №1"])
                course_done = await say("Bəli, yaz")
                assert "məlumat" in course_done.answer

                exams = await walk("İmtahanlar siyahısına baxış", [])
                exams_done = await say("Bəli, yaz")
                assert "imtahan" in exams_done.answer

                exam = await walk("İmtahan məlumatına baxış", ["Sınaq №1"])
                exam_done = await say("Bəli, yaz")
                assert "məlumat" in exam_done.answer

                session = await walk("İmtahan sessiyası detalına baxış", ["Payız №1"])
                session_done = await say("Bəli, yaz")
                assert "sessiya" in session_done.answer

                admin_students = await walk("Admin şagird siyahısına baxış", [])
                admin_students_done = await say("Bəli, yaz")
                assert "şagird" in admin_students_done.answer

                admin_sum = await walk("Admin şagird xülasəsinə baxış", [])
                admin_sum_done = await say("Bəli, yaz")
                assert "xülasə" in admin_sum_done.answer

                admin_prof = await walk("Admin şagird profilinə baxış", ["Əli №1"])
                admin_prof_done = await say("Bəli, yaz")
                assert "profil" in admin_prof_done.answer

                course_sum = await walk("Kurs şagird xülasəsinə baxış", ["Kurs №1"])
                course_sum_done = await say("Bəli, yaz")
                assert "xülasə" in course_sum_done.answer

                course_prof = await walk("Kurs şagird profilinə baxış", ["Kurs №1", "Əli №1"])
                course_prof_done = await say("Bəli, yaz")
                assert "profil" in course_prof_done.answer

                staff = await walk("Kurs heyətinə baxış", ["Kurs №1"])
                staff_done = await say("Bəli, yaz")
                assert "heyət" in staff_done.answer

                op_sales = await walk("Operator satış sifarişlərinə baxış", ["Kurs №1", "Nigar №4"])
                op_sales_done = await say("Bəli, yaz")
                assert "sifariş" in op_sales_done.answer

                scan_detail = await walk("Skan sessiyası detalına baxış", ["Skan 1 №1"])
                scan_detail_done = await say("Bəli, yaz")
                assert "sessiya" in scan_detail_done.answer

                scan_result = await walk("Skan nəticəsi detalına baxış", ["Nəticə №1"])
                scan_result_done = await say("Bəli, yaz")
                assert "nəticə" in scan_result_done.answer

                published = await walk("Admin nəşr imtahanlarına baxış", [])
                published_done = await say("Bəli, yaz")
                assert "nəşr" in published_done.answer

                catalog_list = await pupil_say("Şagird imtahan kataloquna baxış")
                assert "Yazılsın" in catalog_list.answer
                catalog_list_done = await pupil_say("Bəli, yaz")
                assert "kataloq" in catalog_list_done.answer

                catalog_exam = await pupil_say("Şagird kataloq imtahanına baxış")
                if "Hansı" in catalog_exam.answer:
                    catalog_exam = await pupil_say("Platforma №2")
                assert "Yazılsın" in catalog_exam.answer
                catalog_exam_done = await pupil_say("Bəli, yaz")
                assert "kataloq imtahanı" in catalog_exam_done.answer

                rules = await walk("Bonus qaydalarına baxış", [])
                rules_done = await say("Bəli, yaz")
                assert "qayda" in rules_done.answer

                awards = await walk("Bonus mükafat qeydlərinə baxış", [])
                awards_done = await say("Bəli, yaz")
                assert "qeyd" in awards_done.answer

                feed = await walk("Ana lentə baxış", [])
                feed_done = await say("Bəli, yaz")
                assert "lent" in feed_done.answer

                post = await walk("Lent yazısına baxış", ["Elan №1"])
                post_done = await say("Bəli, yaz")
                assert "yazı" in post_done.answer

                prefs = await pupil_say("Şagird bildiriş ayarlarına baxış")
                assert "Yazılsın" in prefs.answer
                prefs_done = await pupil_say("Bəli, yaz")
                assert "bildiriş" in prefs_done.answer

                operators = await walk("Operatorlar siyahısına baxış", [])
                operators_done = await say("Bəli, yaz")
                assert "Operator" in operators_done.answer

                grading = await walk("Müəllim yoxlama xülasəsinə baxış", ["Sınaq №1"])
                grading_done = await say("Bəli, yaz")
                assert "xülasə" in grading_done.answer

                grading_items = await walk("Müəllim yoxlama suallarına baxış", ["Sınaq №1"])
                grading_items_done = await say("Bəli, yaz")
                assert "sual" in grading_items_done.answer

                grading_item = await walk("Müəllim yoxlama sualına baxış", ["Sınaq №1", "Sual 2 №p-1-2"])
                grading_item_done = await say("Bəli, yaz")
                assert "sual" in grading_item_done.answer

                audit = await walk("İmtahan kitabça yoxlamasına baxış", ["Sınaq №1"])
                audit_done = await say("Bəli, yaz")
                assert "yoxlama" in audit_done.answer

                score_rules = await walk("Bal qaydalarına baxış", [])
                score_rules_done = await say("Bəli, yaz")
                assert "qayda" in score_rules_done.answer

                cert_scopes = await walk("Sertifikat sahələrinə baxış", [])
                cert_scopes_done = await say("Bəli, yaz")
                assert "sahə" in cert_scopes_done.answer

                regions = await walk("Regionlara baxış", [])
                regions_done = await say("Bəli, yaz")
                assert "Region" in regions_done.answer

                areas = await walk("Ərazilərə baxış", ["Bakı №1"])
                areas_done = await say("Bəli, yaz")
                assert "ərazi" in areas_done.answer

                venues = await walk("Məkanlara baxış", ["Nəsimi №1"])
                venues_done = await say("Bəli, yaz")
                assert "Məkan" in venues_done.answer

                settings = await walk("Sistem ayarlarına baxış", [])
                settings_done = await say("Bəli, yaz")
                assert "ayar" in settings_done.answer

                course_offers = await walk("Kurs kitabça satış təkliflərinə baxış", ["Kurs №1"])
                course_offers_done = await say("Bəli, yaz")
                assert "təklif" in course_offers_done.answer

                free_allow = await walk("Kurs pulsuz bilet icazəsinə baxış", ["Kurs №1"])
                free_allow_done = await say("Bəli, yaz")
                assert "icazə" in free_allow_done.answer

                prices = await walk("İmtahan kurs qiymətlərinə baxış", ["Platforma №2"])
                prices_done = await say("Bəli, yaz")
                assert "qiymət" in prices_done.answer

                fin = await walk("FİN ilə şagird axtarışına baxış", ["1A2B3C4"])
                fin_done = await say("Bəli, yaz")
                assert "axtarış" in fin_done.answer

                oq_courses = await walk("Açıq sual kurslarına baxış", [])
                oq_courses_done = await say("Bəli, yaz")
                assert "kurs" in oq_courses_done.answer

                oq_exams = await walk("Açıq sual kurs imtahanlarına baxış", ["Kurs №1"])
                oq_exams_done = await say("Bəli, yaz")
                assert "imtahan" in oq_exams_done.answer

                marker_tasks = await walk("Marker tapşırıq siyahısına baxış", [])
                marker_tasks_done = await say("Bəli, yaz")
                assert "tapşırıq" in marker_tasks_done.answer

                marker_task = await walk("Marker tapşırıq detalına baxış", ["Tapşırıq 1 №1"])
                marker_task_done = await say("Bəli, yaz")
                assert "tapşırıq" in marker_task_done.answer

                set_detail = await walk("AI dəst detalına baxış", ["Dəst №1"])
                set_detail_done = await say("Bəli, yaz")
                assert "dəst" in set_detail_done.answer

                formats = await walk("AI dəst formatlarına baxış", [])
                formats_done = await say("Bəli, yaz")
                assert "format" in formats_done.answer

                source_items = await walk("AI mənbə suallarına baxış", ["Kataloq №1"])
                source_items_done = await say("Bəli, yaz")
                assert "mənbə" in source_items_done.answer

                sample_cards = await walk("AI nümunə kartlarına baxış", ["Nümunə №1"])
                sample_cards_done = await say("Bəli, yaz")
                assert "kart" in sample_cards_done.answer

                etype = await walk("İmtahan növü detalına baxış", ["Fərdi №1"])
                etype_done = await say("Bəli, yaz")
                assert "növ" in etype_done.answer

                preset = await walk("Cavab vərəqi şablonu detalına baxış", ["Köhnə şablon №1"])
                preset_done = await say("Bəli, yaz")
                assert "şablon" in preset_done.answer

                stock = await walk("Stok cavab kartı detalına baxış", ["Köhnə stok №1"])
                stock_done = await say("Bəli, yaz")
                assert "Stok" in stock_done.answer

                coords = await walk("Kurs koordinatlarına baxış", ["Kurs №1"])
                coords_done = await say("Bəli, yaz")
                assert "koordinat" in coords_done.answer

                from app.models.entities import AnswerSheetTemplate, ContentPostComment, CourseExamGrant, CourseExamListing, ExamSaleApplication, ExamScoringProfile, ScoringFormulaPreset

                if await db.get(ExamSession, 1) is None:
                    db.add(ExamSession(id=1, title="Payız", created_by_id=1, is_active=True))
                if await db.get(CourseExamListing, 7) is None:
                    db.add(CourseExamListing(id=7, course_id=1, exam_id=1, session_id=1, exam_type_slug="sinif", default_price_amount=5, currency="AZN", is_active=True))
                if await db.get(ExamSaleApplication, 11) is None:
                    db.add(ExamSaleApplication(id=11, listing_id=7, course_id=1, exam_id=1, user_id=9, student_id=1, student_full_name="Əli", grade_level=6, price_amount=5, currency="AZN", status="pending"))
                if await db.get(CourseExamGrant, 1) is None:
                    db.add(CourseExamGrant(id=1, course_id=1, exam_id=2, can_check=True))
                if await db.get(User, 3) is None:
                    db.add(User(id=3, email="muellim@local.az", password_hash="x", full_name="Müəllim", role=UserRole.TEACHER))
                if await db.get(ExamScoringProfile, 1) is None:
                    db.add(ExamScoringProfile(id=1, course_id=None, name="Sadə profil", category="custom", formula_config={}, is_active=True, created_by_id=1))
                if await db.get(ScoringFormulaPreset, 1) is None:
                    db.add(ScoringFormulaPreset(id=1, slug="kohne", label="Köhnə formul", engine="raw_sum", default_params={}, is_active=True))
                db.add(ContentPostComment(id=1, post_id=1, user_id=9, body="Şərh"))
                db.add(AnswerSheetTemplate(id=1, exam_id=1, sheet_uuid="sheet-uuid-1", template_config={"omr_template": {"pages": 1}}, pdf_path="sheet.pdf", is_draft=False))
                exam_two = await db.get(Exam, 2)
                if exam_two is not None:
                    exam_two.course_id = None
                    exam_two.is_active = True
                listed = await db.get(Exam, 1)
                if listed is not None:
                    listed.is_active = True
                    listed.session_id = 1
                    listed.b2c_sale_published = True
                    listed.b2c_sale_all_courses = True
                    listed.grade_level = 6
                await db.commit()

                retention = await walk("Yaddaş saxlama ayarlarına baxış", [])
                retention_done = await say("Bəli, yaz")
                assert "saxlama" in retention_done.answer

                report_sum = await walk("İmtahan hesabat xülasəsinə baxış", ["Sınaq №1"])
                report_sum_done = await say("Bəli, yaz")
                assert "xülasə" in report_sum_done.answer

                history = await walk("Şagird tarixçəsinə baxış", ["Əli №1"])
                history_done = await say("Bəli, yaz")
                assert "tarixçə" in history_done.answer

                teachers = await walk("Müəllimlər siyahısına baxış", [])
                teachers_done = await say("Bəli, yaz")
                assert "Müəllim" in teachers_done.answer

                async def pick_first(phrase):
                    asked = await say(phrase)
                    if "Hansı" in asked.answer:
                        title = next((str(card.get("title") or "") for card in asked.cards or [] if card.get("title") and card.get("title") not in {"Bəli, yaz", "Ləğv et", "Yazım?"}), "")
                        asked = await say(title)
                    assert "Yazılsın" in asked.answer, asked.answer
                    return asked

                profile = await pick_first("Hesablama profili detalına baxış")
                profile_done = await say("Bəli, yaz")
                assert "profil" in profile_done.answer

                formula = await pick_first("Bal formula detalına baxış")
                formula_done = await say("Bəli, yaz")
                assert "formula" in formula_done.answer

                listing = await pick_first("Listing detalına baxış")
                listing_done = await say("Bəli, yaz")
                assert "Listing" in listing_done.answer

                listing_price = await pick_first("Listing qiymətinə baxış")
                listing_price_done = await say("Bəli, yaz")
                assert "qiymət" in listing_price_done.answer

                market_detail = await pupil_say("Marketpleys kurs detalına baxış")
                if "Hansı" in market_detail.answer:
                    market_detail = await pupil_say("Kurs №1")
                assert "Yazılsın" in market_detail.answer, market_detail.answer
                market_detail_done = await pupil_say("Bəli, yaz")
                assert "kurs detalı" in market_detail_done.answer

                compare = await pupil_say("Marketpleys listing müqayisəsinə baxış")
                if "Hansı" in compare.answer:
                    title = next((str(card.get("title") or "") for card in compare.cards or [] if card.get("title") and card.get("title") not in {"Bəli, yaz", "Ləğv et", "Yazım?"}), "")
                    compare = await pupil_say(title)
                assert "Yazılsın" in compare.answer, compare.answer
                compare_done = await pupil_say("Bəli, yaz")
                assert "müqayisə" in compare_done.answer

                application = await pick_first("Müraciət detalına baxış")
                application_done = await say("Bəli, yaz")
                assert "Müraciət" in application_done.answer

                course_grants = await walk("Kurs imtahan qrantlarına baxış", ["Kurs №1"])
                course_grants_done = await say("Bəli, yaz")
                assert "qrant" in course_grants_done.answer

                exam_grants = await walk("İmtahan kurs qrantlarına baxış", ["Platforma №2"])
                exam_grants_done = await say("Bəli, yaz")
                assert "İmtahan kurs qrantları" in exam_grants_done.answer

                formats = await walk("Cavab vərəqi format profillərinə baxış", [])
                formats_done = await say("Bəli, yaz")
                assert "format" in formats_done.answer

                omr = await walk("İmtahan OMR şablonuna baxış", ["Sınaq №1"])
                omr_done = await say("Bəli, yaz")
                assert "OMR" in omr_done.answer

                sheet = await walk("Cavab vərəqi UUID məlumatına baxış", ["sheet-uuid-1"])
                sheet_done = await say("Bəli, yaz")
                assert "UUID" in sheet_done.answer

                comments = await walk("Lent şərhlərinə baxış", ["Elan №1"])
                comments_done = await say("Bəli, yaz")
                assert "şərh" in comments_done.answer

                posters = await walk("Poster mövzularına baxış", [])
                posters_done = await say("Bəli, yaz")
                assert "Poster" in posters_done.answer

                dim = await walk("DIM modellərinə baxış", [])
                dim_done = await say("Bəli, yaz")
                assert "DIM" in dim_done.answer

                knowledge = await walk("AI bilik axtarışına baxış", ["monitorinq"])
                knowledge_done = await say("Bəli, yaz")
                assert "axtarış" in knowledge_done.answer

                available = await walk("AI mövcud sual sayına baxış", ["az"])
                available_done = await say("Bəli, yaz")
                assert "sual" in available_done.answer

                bank_targets = await walk("AI bank hədəf fənlərinə baxış", [])
                bank_targets_done = await say("Bəli, yaz")
                assert "fənn" in bank_targets_done.answer

                test_src = await walk("AI test mənbələrinə baxış", ["az"])
                test_src_done = await say("Bəli, yaz")
                assert "mənbə" in test_src_done.answer

                topics = await walk("AI test mövzu seçimlərinə baxış", ["az Riyaziyyat 6"])
                topics_done = await say("Bəli, yaz")
                assert "mövzu" in topics_done.answer

                tickets = await pupil_say("Şagird biletlərinə baxış")
                assert "Yazılsın" in tickets.answer
                tickets_done = await pupil_say("Bəli, yaz")
                assert "bilet" in tickets_done.answer

                about = await walk("Haqqında məlumatına baxış", [])
                about_done = await say("Bəli, yaz")
                assert "Haqqında" in about_done.answer

                eligible = await walk("Kursun satışa uyğun imtahanlarına baxış", ["Kurs №1"])
                eligible_done = await say("Bəli, yaz")
                assert "uyğun imtahanları" in eligible_done.answer
        finally:
            await engine.dispose()

    asyncio.run(run())
