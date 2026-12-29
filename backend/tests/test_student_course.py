import asyncio
from itertools import count

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base
from app.models.entities import (
    Course, Exam, ExamSession, ExamTicket, ExamTopicCourseShare, ExamTopicPack, ResultStatus, ScanResult,
    ScanSession, SessionStatus, Student, TicketOrder, TicketOrderStatus, User, UserRole,
)

_ids = count(1000)


def ticket_for(student_id, course_id, exam_id=None, status=TicketOrderStatus.CONFIRMED):
    """Şagirdi kursa bağlayan bilet (test köməkçisi)."""
    i = next(_ids)
    return [
        ExamTicket(id=i, course_id=course_id, exam_id=exam_id, title="T"),
        TicketOrder(id=i, ticket_id=i, buyer_name="B", buyer_email="b@t.az", student_id=student_id, status=status),
    ]


def _u(i, role, **kw):
    return User(id=i, email=f"u{i}@t.az", password_hash="x", full_name=f"U{i}", role=role, **kw)


def _exam(i, **kw):
    return Exam(id=i, title=f"E{i}", question_count=10, options_per_question=5, columns_count=2,
                created_by_id=1, grade_level=8, **kw)


def test_course_link_comes_only_from_tickets():
    pytest.importorskip("aiosqlite")
    from app.routers import admin_ticket_orders, courses, exam_topics, reports, scans, students_admin
    from app.schemas.courses import AdminStudentUpdate, StudentCreate
    from app.services import certificates, voice_brain_tools as vb
    from app.services.course_dashboard import build_course_dashboard
    from app.services.exam_readiness import compute_exam_readiness
    from app.services.platform_dashboard import build_platform_dashboard
    from app.services.students_list import StudentListParams, query_students_page, query_students_summary
    from app.services.system_brain import snapshot

    async def run():
        engine = create_async_engine("sqlite+aiosqlite://")
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with async_sessionmaker(engine, expire_on_commit=False, autoflush=False)() as db:
                admin, m1, m2 = _u(1, UserRole.ADMIN), _u(2, UserRole.MANAGER), _u(3, UserRole.MANAGER)
                pupil = _u(4, UserRole.STUDENT, linked_student_id=1)
                c1, c2 = Course(id=1, name="C1", manager_id=2), Course(id=2, name="C2", manager_id=3)
                db.add_all([
                    admin, m1, m2, pupil, c1, c2,
                    ExamSession(id=1, title="S1"), ExamSession(id=2, title="S2"),
                    _exam(1, session_id=1), _exam(2, session_id=2), _exam(3, course_id=1),
                    Student(id=1, course_id=2, student_number="111111", full_name="Aysel"),
                    Student(id=2, course_id=1, student_number="222222", full_name="Köhnə"),
                    Student(id=3, student_number="222222", full_name="Dublikat"),
                    *ticket_for(1, 1, 1), *ticket_for(1, 2, 2), *ticket_for(2, 1, 1, TicketOrderStatus.PENDING),
                ])
                for i in (1, 2):
                    db.add(ScanSession(id=i, exam_id=i, operator_id=1, status=SessionStatus.DONE))
                    db.add(ScanResult(id=i, session_id=i, student_id=1, image_path="a", score=5, max_score=10,
                                      status=ResultStatus.OK))
                for i, sess, grade in ((1, 1, 8), (2, 2, 8), (3, None, 9)):
                    db.add(ExamTopicPack(id=i, title=f"P{i}", session_id=sess, grade_level=grade,
                                         is_published_to_courses=True))
                    db.add(ExamTopicCourseShare(pack_id=i, course_id=1, is_open_to_students=True))
                await db.commit()

                page = await query_students_page(db, StudentListParams(course_id=1))
                assert [(r.id, r.course_id, r.exam_count) for r in page.items] == [(1, 1, 1)]
                assert (await query_students_page(db, StudentListParams(course_ids=[2]))).items[0].course_id == 2
                assert (await query_students_summary(db, course_id=1)).total == 1

                prof = await students_admin.admin_get_student_profile(1, db=db, user=m1)
                assert [r.exam_id for r in prof.results] == [1]
                assert prof.student.courses == ["C1"] and len(prof.registrations) == 1
                assert len((await students_admin.admin_get_student_profile(1, db=db, user=admin)).results) == 2
                assert len((await reports.student_history(1, db=db, user=m2))["history"]) == 1
                rows = await courses.list_course_student_results(1, exam_id=None, limit=10, db=db, user=m1)
                assert len(rows) == 1

                packs = await exam_topics.student_list_packs(db=db, user=pupil)
                assert [(p.id, p.course_id) for p in packs] == [(1, 1)]

                for call in (
                    students_admin.admin_get_student_profile(2, db=db, user=m1),
                    students_admin.admin_update_student(1, AdminStudentUpdate(full_name="X"), db=db, user=m1),
                    courses.delete_student(1, 1, db=db, user=m1),
                    courses.add_student(1, StudentCreate(full_name="X"), db=db, user=admin),
                    scans.ensure_scan_result_edit_access(await db.get(ScanResult, 2), m1, db),
                    exam_topics._student_pack(db, pupil, 2),
                ):
                    with pytest.raises(HTTPException):
                        await call

                assert await certificates._student_courses(db, {1}) == {(1, 1, 1), (1, 2, 2)}
                await build_course_dashboard(db, c1)
                await build_platform_dashboard(db, m1)
                await compute_exam_readiness(db, await db.get(Exam, 3))
                await snapshot(db, m1)
                await admin_ticket_orders.admin_courses_sales_overview(db=db, _user=admin)
                await vb.query_courses_list(db, m1)
                await vb.query_students_list(db, m1)
                assert await vb.query_student_exam_results(db, m1, "Aysel") is not None
                await vb.query_top_students(db, m1, None)

                await courses.delete_course(1, db=db, user=admin)
                left = (await db.execute(select(Student.id, Student.course_id, Student.student_number))).all()
                assert len(left) == 3 and len({n for _, _, n in left}) == 3
        finally:
            await engine.dispose()

    asyncio.run(run())
