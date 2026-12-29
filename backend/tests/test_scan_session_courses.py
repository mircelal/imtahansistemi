"""Skan partiyasının hədəf kurs(lar)a yönləndirilməsi — menecer profili və iş nömrəsi ilə şagird kabineti."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.entities import (
    Base,
    Course,
    Exam,
    ResultStatus,
    ScanResult,
    ScanSession,
    SessionStatus,
    Student,
    User,
    UserRole,
)
from app.routers.courses import list_course_student_results
from app.routers.scans import _rebind_unlinked_students_for_session, _set_session_target_courses
from app.services.report_analytics import (
    build_exam_report_detail,
    build_reports_overview,
    visible_scan_session_ids_for_exam,
)
from app.services.student_resolve import resolve_student_id_from_scan
from tests.test_student_course import ticket_for


class _AsyncSessionAdapter:
    """aiosqlite olmadan sinxron SQLite Session üzərində async funksiyaları test edir."""

    def __init__(self, sync_db: Session):
        self._db = sync_db

    def add(self, obj):
        self._db.add(obj)

    def add_all(self, objs):
        self._db.add_all(objs)

    async def flush(self):
        self._db.flush()

    async def commit(self):
        self._db.commit()

    async def refresh(self, obj):
        self._db.refresh(obj)

    async def get(self, model, pk):
        return self._db.get(model, pk)

    async def scalar(self, stmt):
        return self._db.scalar(stmt)

    async def scalars(self, stmt):
        return self._db.scalars(stmt)

    async def execute(self, stmt):
        return self._db.execute(stmt)


def test_resolve_student_prefers_target_course_ids():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    tc = {
        "identity_fields": [
            {"kind": "digit_groups", "groups": [{"id": "student_code", "label": "Kod", "count": 6}]}
        ]
    }
    det = {f"id_student_code{i}": str(i) for i in range(1, 7)}  # 123456
    with Session(engine) as db:
        m1 = User(email="m1@t.az", password_hash="x", full_name="M1", role=UserRole.MANAGER)
        m2 = User(email="m2@t.az", password_hash="x", full_name="M2", role=UserRole.MANAGER)
        db.add_all([m1, m2])
        db.flush()
        c1 = Course(name="Kurs A", manager_id=m1.id)
        c2 = Course(name="Kurs B", manager_id=m2.id)
        db.add_all([c1, c2])
        db.flush()
        s1 = Student(course_id=c1.id, full_name="A Şagird", student_number="123456")
        s2 = Student(course_id=c2.id, full_name="B Şagird", student_number="123456")
        s3 = Student(course_id=c2.id, full_name="Unikal", student_number="654321")
        db.add_all([s1, s2, s3])
        db.flush()
        for s in (s1, s2, s3):
            db.add_all(ticket_for(s.id, s.course_id))
        db.commit()

        platform_exam = SimpleNamespace(course_id=None)
        sid0, reason0 = resolve_student_id_from_scan(db, platform_exam, det, tc)
        assert sid0 is None and reason0 == "student_ambiguous_courses"

        sid1, reason1 = resolve_student_id_from_scan(
            db, platform_exam, det, tc, target_course_ids=[c1.id]
        )
        assert sid1 == s1.id and reason1 is None

        det_unique = {f"id_student_code{i}": str(7 - i) for i in range(1, 7)}  # 654321
        sid3, reason3 = resolve_student_id_from_scan(
            db, platform_exam, det_unique, tc, target_course_ids=[c1.id]
        )
        assert sid3 == s3.id and reason3 is None


def test_scan_session_target_courses_visible_to_selected_managers_only():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    async def run():
        with Session(engine) as sync_db:
            db = _AsyncSessionAdapter(sync_db)
            admin = User(email="a@t.az", password_hash="x", full_name="Admin", role=UserRole.ADMIN)
            m1 = User(email="m1@t.az", password_hash="x", full_name="M1", role=UserRole.MANAGER)
            m2 = User(email="m2@t.az", password_hash="x", full_name="M2", role=UserRole.MANAGER)
            m3 = User(email="m3@t.az", password_hash="x", full_name="M3", role=UserRole.MANAGER)
            db.add_all([admin, m1, m2, m3])
            await db.flush()

            c1 = Course(name="Kurs 1", manager_id=m1.id)
            c2 = Course(name="Kurs 2", manager_id=m2.id)
            c3 = Course(name="Kurs 3", manager_id=m3.id)
            db.add_all([c1, c2, c3])
            await db.flush()

            st1 = Student(course_id=c1.id, full_name="Əli", student_number="111111")
            st2 = Student(course_id=c2.id, full_name="Vəli", student_number="222222")
            db.add_all([st1, st2])
            await db.flush()

            exam = Exam(
                course_id=None,
                title="Payız — BLOK 8",
                question_count=10,
                options_per_question=5,
                columns_count=2,
                created_by_id=admin.id,
            )
            db.add(exam)
            await db.flush()
            db.add_all(ticket_for(st1.id, c1.id, exam.id))
            await db.flush()

            sess_a = ScanSession(exam_id=exam.id, operator_id=admin.id, status=SessionStatus.DONE)
            sess_b = ScanSession(exam_id=exam.id, operator_id=admin.id, status=SessionStatus.DONE)
            db.add_all([sess_a, sess_b])
            await db.flush()

            await _set_session_target_courses(db, sess_a.id, [c1.id, c2.id])
            await _set_session_target_courses(db, sess_b.id, [c2.id])

            r1 = ScanResult(
                session_id=sess_a.id,
                student_id=None,
                image_path="a.jpg",
                detected_answers={f"id_student_code{i}": "1" for i in range(1, 7)},
                score=8.0,
                max_score=10.0,
                status=ResultStatus.OK,
            )
            r2 = ScanResult(
                session_id=sess_b.id,
                student_id=st2.id,
                image_path="b.jpg",
                detected_answers={},
                score=6.0,
                max_score=10.0,
                status=ResultStatus.OK,
            )
            db.add_all([r1, r2])
            await db.flush()

            await _rebind_unlinked_students_for_session(db, sess_a.id, exam, [c1.id, c2.id])
            await db.commit()
            await db.refresh(r1)
            assert r1.student_id == st1.id

            # Kurs 1 meneceri yalnız sess_a-nı görür
            sids_m1 = await visible_scan_session_ids_for_exam(db, m1, exam)
            assert sids_m1 == [sess_a.id]
            ov_m1 = await build_reports_overview(db, m1)
            assert len(ov_m1["exams"]) == 1
            assert ov_m1["exams"][0]["scan_rows"] == 1
            det_m1 = await build_exam_report_detail(db, exam, session_ids=sids_m1)
            assert det_m1["summary"]["scan_rows"] == 1

            # Kurs 2 meneceri hər iki partiyanı görür
            sids_m2 = await visible_scan_session_ids_for_exam(db, m2, exam)
            assert sids_m2 == sorted([sess_a.id, sess_b.id])
            ov_m2 = await build_reports_overview(db, m2)
            assert ov_m2["exams"][0]["scan_rows"] == 2

            # Kurs 3 meneceri bu imtahanı görmür
            ov_m3 = await build_reports_overview(db, m3)
            assert ov_m3["exams"] == []

            # Kurs 1 «Nəticələr» cədvəli sess_a-nın nəticəsini göstərir
            c1_rows = await list_course_student_results(c1.id, exam_id=None, limit=100, db=db, user=m1)
            assert len(c1_rows) == 1
            assert c1_rows[0].student_id == st1.id

            # Kurs 2 «Nəticələr» cədvəli həm sess_a, həm sess_b-ni göstərir
            c2_rows = await list_course_student_results(c2.id, exam_id=None, limit=100, db=db, user=m2)
            assert len(c2_rows) == 2

    asyncio.run(run())
