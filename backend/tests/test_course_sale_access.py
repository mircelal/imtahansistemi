"""Satış növünə görə kurs hüquqları və cavab kartlarının skanda tanınması."""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.deps import ensure_scan_session_access
from app.models.entities import (
    AnswerKey, Base, ExamType, Course, Exam, ExamSession, ExamSessionCourse, ResultStatus, ScanResult,
    ScanSession, SessionStatus, Student, User, UserRole,
)
from app.routers import course_exams as ce
from app.routers.course_booklets import list_course_booklet_exams
from app.routers.exam_sessions import SessionCourseIn, put_session_courses
from app.services import card_registry as reg
from app.services.course_caps import assert_course_can_check_exam
from app.services.course_wallet import resolve_scan_price_cents_sync
from app.services.exam_score_rules import get_rule
from app.services.exam_scoring_profiles import exam_updates_from_rule
from app.services.scan_scoring import score_exam
from app.services.student_codes import work_number_check_digit
from tests.test_scan_session_courses import _AsyncSessionAdapter
from tests.test_student_course import ticket_for


class _Nested:
    def __init__(self, db):
        self.n = db.begin_nested()

    async def __aenter__(self):
        return self.n.__enter__()

    async def __aexit__(self, *a):
        return self.n.__exit__(*a)


class _Db(_AsyncSessionAdapter):
    def begin_nested(self):
        return _Nested(self._db)


def _code(base):
    return base + work_number_check_digit(base)


@pytest.fixture()
def env(monkeypatch):
    from app.services import storage

    monkeypatch.setattr(storage.StorageService, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(storage.StorageService, "upload_bytes", lambda self, *a, **k: None)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(engine, expire_on_commit=False)
    with Session() as s:
        menu = ["scan", "answers", "question_booklets", "exam_structure"]
        s.add(ExamType(slug="custom", label="Custom"))
        s.add(User(id=1, email="a@t", password_hash="x", full_name="A", role=UserRole.ADMIN))
        for i in (2, 3, 4):
            s.add(User(id=i, email=f"m{i}@t", password_hash="x", full_name="M", role=UserRole.MANAGER))
            s.add(Course(id=i, name=f"K{i}", manager_id=i, menu_permissions=list(menu)))
        s.add(ExamSession(id=1, title="Payız", resale_enabled=True, created_by_id=1, capacity_matrix={
            "_sales_fee_plan": {"mode": "ticket", "per_ticket_amount": 5},
            "_course_sale_modes": {"3": "pdf_and_scan"},
        }))
        s.add(ExamSessionCourse(session_id=1, course_id=2))
        s.add(ExamSessionCourse(session_id=1, course_id=3, per_ticket_amount=0, per_scan_amount=2))
        up = exam_updates_from_rule(get_rule("monitorinq_vi"))
        s.add(Exam(id=10, title="M6", session_id=1, columns_count=4, grade_level=6, created_by_id=1,
                   content_mode="answer_key_only", external_booklet_object_key="k", b2c_sale_published=True, b2c_sale_all_courses=True,
                   resale_enabled=True, **up))
        s.add(Student(id=1, full_name="Əli Vəli", student_number=_code("123456")))
        s.add(Student(id=2, full_name="Biletsiz", student_number=_code("223456")))
        s.add_all([AnswerKey(exam_id=10, question_number=n, correct_answer="A", points=1.0) for n in range(1, 11)])
        s.flush()
        s.add_all(ticket_for(1, 2, 10))
        s.add(ScanSession(id=1, exam_id=10, operator_id=2, status=SessionStatus.PROCESSING))
        s.add(ScanSession(id=2, exam_id=10, operator_id=3, status=SessionStatus.PROCESSING))
        s.commit()
        yield s, _Db(s), Session


def run(c):
    return asyncio.run(c)


def test_access_follows_sale_mode_and_admin_menu(env):
    s, db, _ = env
    exam, m2, m3, m4 = s.get(Exam, 10), s.get(User, 2), s.get(User, 3), s.get(User, 4)
    run(assert_course_can_check_exam(db, m2, exam))
    run(assert_course_can_check_exam(db, m3, exam))
    with pytest.raises(HTTPException):
        run(assert_course_can_check_exam(db, m4, exam))
    assert resolve_scan_price_cents_sync(s, billing_course_id=2, exam_id=10)[0] == 0
    assert resolve_scan_price_cents_sync(s, billing_course_id=3, exam_id=10)[0] == 200
    assert run(list_course_booklet_exams(db, 2)) == []
    assert len(run(list_course_booklet_exams(db, 3))) == 1

    run(ensure_scan_session_access(1, m2, db))
    with pytest.raises(HTTPException):
        run(ensure_scan_session_access(2, m2, db))

    rows = run(ce.list_course_exams(2, db, m2)).exams
    assert [(r.sale_mode, r.can_check, r.can_pdf, r.tickets) for r in rows] == [("ticket", True, False, 1)]

    # Admin skan menyusunu bağlayır
    s.get(Course, 2).menu_permissions = ["answers"]
    s.commit()
    with pytest.raises(HTTPException):
        run(assert_course_can_check_exam(db, m2, exam))
    assert run(ce.list_checkable(db, m2)) == []

    # Admin bu sessiya üçün yoxlamanı bağlayır
    out = run(put_session_courses(1, [SessionCourseIn(course_id=3, per_ticket_amount=0, per_scan_amount=2,
                                                      effective_mode="pdf_and_scan", check_enabled=False)], db, s.get(User, 1)))
    assert out[0].check_enabled is False
    with pytest.raises(HTTPException):
        run(assert_course_can_check_exam(db, m3, exam))


def test_cards_registered_and_own_exam(env):
    s, db, _ = env
    m3 = s.get(User, 3)
    with pytest.raises(HTTPException):
        run(ce.course_exam_card(10, 2, "", "", db, s.get(User, 2)))
    pdf = run(ce.course_exam_card(10, 3, "Başlıq", "", db, m3)).body
    assert pdf[:4] == b"%PDF"
    parent = run(reg.catalog_parent(db, get_rule("monitorinq_vi").answer_card))
    assert run(reg.card_cfg_for_uuid(db, 10, parent.stock_uuid))

    design = {"paper_size": "A4", "question_count": 20, "options_per_question": 5, "columns_count": 2}
    qr = run(reg.register_card(db, design, course_id=3))
    assert qr == run(reg.register_card(db, {**design, "title": "X"}, course_id=3))
    assert run(reg.card_cfg_for_uuid(db, 10, qr))["question_count"] == 20

    body = ce.NewExamIn(course_id=3, title="Öz imtahanım", format="serbest_1",
                        subjects=[{"title": "Riyaziyyat", "count": 20}, {"title": "Fizika", "count": 10}])
    own = s.get(Exam, run(ce.create_course_exam(body, db, m3))["exam_id"])
    assert own.course_id == 3 and own.question_count == 30
    keys = [AnswerKey(exam_id=own.id, question_number=n, correct_answer="A", points=1.0) for n in range(1, 31)]
    score, mx, _b = score_exam({f"Q{n}": "A" for n in range(1, 31)}, keys, own)
    assert score == mx == 30
    assert run(ce.course_exam_card(own.id, 3, "", "", db, m3)).body[:4] == b"%PDF"
    for f in ce._FORMATS:
        run(ce.create_course_exam(ce.NewExamIn(course_id=3, title="Test", format=f), db, m3))


def test_worker_ticket_cards(env, monkeypatch):
    from app.models.entities import TicketOrder
    from app.worker import scan_tasks as w

    s, db, Session = env
    from app.services.course_wallet import ensure_course_wallet_sync

    ensure_course_wallet_sync(s, 3).balance_cents = 1000
    s.commit()
    state = {}
    monkeypatch.setattr(w, "SyncSessionLocal", Session)
    monkeypatch.setattr(w, "_normalize_image_bytes_for_omr", lambda b: b)
    monkeypatch.setattr(w, "_read_qr_from_omr_service", lambda b: {"qr_raw": state["qr"]})
    monkeypatch.setattr(w, "_call_omr", lambda *a, **k: {"answers": dict(state["ans"]), "confidence": 1.0, "status": "ok"})

    def scan(sess, qr, code=None):
        ans = {f"Q{n}": "A" for n in range(1, 11)}
        if code:
            ans.update({f"id_student_code{i}": ch for i, ch in enumerate(code, 1)})
        state.update(qr=qr, ans=ans)
        w._persist_result(sess, 10, b"x", "f.jpg")
        return s.scalars(select(ScanResult).order_by(ScanResult.id.desc())).first()

    order = s.scalars(select(TicketOrder)).first()
    r = scan(1, f"omr:v1:{reg.ticket_sheet_uuid(order.id)}:10")
    assert r.student_id == 1 and r.status != ResultStatus.ERROR, r.error_message
    assert "başqa kursun" in scan(2, f"omr:v1:{reg.ticket_sheet_uuid(order.id)}:10").error_message

    parent = run(reg.catalog_parent(db, get_rule("monitorinq_vi").answer_card))
    assert "Bilet tapılmadı" in scan(1, f"omr:v2:{parent.stock_uuid}", _code("223456")).error_message
    assert scan(1, f"omr:v2:{parent.stock_uuid}", _code("123456")).student_id == 1

    blok = run(reg.catalog_parent(db, get_rule("blok").answer_card))
    assert "uyğun deyil" in scan(2, f"omr:v2:{blok.stock_uuid}").error_message
