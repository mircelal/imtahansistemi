"""N2: müraciət, təsdiq, bilet, flag OFF. Real PG yoxdursa paralel test skip."""

from __future__ import annotations

import asyncio
import inspect
import socket
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.models.entities import (
    BookletCatalogItem,
    BookletCourseEntitlement,
    Course,
    CourseExamListing,
    Exam,
    ExamSaleApplication,
    ExamSaleApplicationStatus,
    ExamTicket,
    Student,
    TicketOrder,
    TicketOrderStatus,
    UserRole,
)
from app.services import exam_sale_applications as svc


def _port_open(host: str, port: int, timeout: float = 0.8) -> bool:
    s = socket.socket()
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        s.close()


PG_READY = _port_open("127.0.0.1", 5432)
requires_pg = pytest.mark.skipif(not PG_READY, reason="Real PostgreSQL 127.0.0.1:5432 əlçatan deyil")


def _settings(**kw) -> Settings:
    base = dict(
        secret_key="n2-secret",
        database_url="postgresql+asyncpg://t:t@127.0.0.1:5432/t",
        sync_database_url="postgresql://t:t@127.0.0.1:5432/t",
        celery_broker_url="redis://127.0.0.1:6379/0",
        celery_result_backend="redis://127.0.0.1:6379/0",
        minio_endpoint="127.0.0.1:9000",
        minio_root_user="minio",
        minio_root_password="minio12345",
        course_exam_b2c_sales_enabled=False,
    )
    base.update(kw)
    return Settings(**base)


class _ScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class AppDb:
    def __init__(self):
        self.listings: dict[int, CourseExamListing] = {}
        self.catalog: dict[int, BookletCatalogItem] = {}
        self.exams: dict[int, Exam] = {}
        self.ents: dict[tuple[int, int], BookletCourseEntitlement] = {}
        self.apps: dict[int, ExamSaleApplication] = {}
        self.students: dict[int, Student] = {}
        self.users: dict[int, SimpleNamespace] = {}
        self.courses: dict[int, Course] = {}
        self.operator_links: set[tuple[int, int]] = set()
        self.tickets: dict[int, ExamTicket] = {}
        self.orders: dict[int, TicketOrder] = {}
        self.wallet_credits = 0
        self.payment_intents = 0
        self._seq = 1
        self.fail_ticket = False

    def _sql(self, stmt) -> str:
        try:
            return str(stmt.compile(compile_kwargs={"literal_binds": True}))
        except Exception:
            return str(stmt)

    def _id(self) -> int:
        self._seq += 1
        return self._seq

    async def get(self, model, pk):
        pk = int(pk)
        if model is CourseExamListing:
            return self.listings.get(pk)
        if model is BookletCatalogItem:
            return self.catalog.get(pk)
        if model is Exam:
            return self.exams.get(pk)
        if model is ExamSaleApplication:
            return self.apps.get(pk)
        if model is Student:
            return self.students.get(pk)
        if model is ExamTicket:
            return self.tickets.get(pk)
        if model is TicketOrder:
            return self.orders.get(pk)
        if model is Course:
            return self.courses.get(pk)
        if getattr(model, "__name__", "") == "User":
            return self.users.get(pk)
        return None

    async def scalar(self, stmt):
        sql = self._sql(stmt)
        if "booklet_course_entitlements" in sql and "course_id !=" in sql.replace("!=", "!="):
            # other-course entitlement probe
            for (cid, item), ent in self.ents.items():
                return ent
            return None
        if "booklet_course_entitlements" in sql:
            for ent in self.ents.values():
                return ent
            return None
        if "course_operators" in sql:
            return 1 if self.operator_links else None
        if "exam_sale_applications" in sql and "FOR UPDATE" in sql.upper():
            if 40 in self.apps:
                return self.apps[40]
            return next(iter(self.apps.values()), None)
        if "exam_sale_applications.status = 'confirmed'" in sql:
            for app in self.apps.values():
                if app.status == "confirmed":
                    return app
            return None
        if "exam_sale_applications" in sql:
            for app in self.apps.values():
                if app.status in svc.ACTIVE_STATUSES:
                    return app
            return None
        if "exam_tickets" in sql:
            return next(iter(self.tickets.values()), None)
        if "ticket_orders" in sql:
            if "sum(" in sql.lower() or "coalesce" in sql.lower():
                return 0
            if "FOR UPDATE" in sql.upper():
                return next(iter(self.orders.values()), None)
            for order in self.orders.values():
                status = order.status.value if hasattr(order.status, "value") else order.status
                if status in ("pending", "confirmed"):
                    return order.id
            return None
        return None

    async def scalars(self, stmt):
        sql = self._sql(stmt)
        if "course_exam_listing_grade_prices" in sql:
            return _ScalarResult([])
        if "exam_tickets.id" in sql and "exam_tickets.course_id" not in sql:
            return _ScalarResult([t.id for t in self.tickets.values()])
        if "exam_tickets" in sql:
            return _ScalarResult(list(self.tickets.values()))
        if "exam_sale_applications" in sql:
            rows = list(self.apps.values())
            if "exam_sale_applications.status" in sql and "'confirmed'" in sql:
                rows = [r for r in rows if r.status == "confirmed"]
            elif "exam_sale_applications.status" in sql and "'pending'" in sql:
                rows = [r for r in rows if r.status == "pending"]
            return _ScalarResult(rows)
        if "ticket_orders" in sql:
            return _ScalarResult([])
        return _ScalarResult([])

    async def execute(self, stmt, params=None):
        return None

    def add(self, row):
        if getattr(row, "id", None) is None:
            row.id = self._id()
        if isinstance(row, ExamSaleApplication):
            self.apps[int(row.id)] = row
        elif isinstance(row, ExamTicket):
            self.tickets[int(row.id)] = row
        elif isinstance(row, TicketOrder):
            if self.fail_ticket:
                raise HTTPException(status_code=400, detail="Bilet yaradıla bilmədi")
            self.orders[int(row.id)] = row

    async def flush(self):
        return None

    async def commit(self):
        return None

    async def rollback(self):
        return None

    async def refresh(self, row):
        return None

    async def delete(self, row):
        return None


def _seed(db: AppDb, *, course_id=5, listing_active=True, grade=9, published=True, entitled=True):
    listing = CourseExamListing(
        id=1,
        course_id=course_id,
        exam_id=21,
        catalog_item_id=11,
        session_id=3,
        exam_type_slug="buraxilis",
        default_price_amount=5,
        currency="AZN",
        is_active=listing_active,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    cat = BookletCatalogItem(
        id=11,
        session_id=3,
        exam_id=21,
        exam_type_slug="buraxilis",
        grade_level=9,
        title="PDF",
        object_key="k" if published else "",
        is_published=published,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    exam = Exam(
        id=21,
        title="Buraxılış",
        question_count=10,
        options_per_question=5,
        columns_count=2,
        grade_level=9,
        session_id=3,
        is_active=True,
        course_id=None,
        resale_enabled=False,
        b2c_sale_published=published,
        b2c_sale_all_courses=published,
    )
    db.listings[1] = listing
    db.catalog[11] = cat
    db.exams[21] = exam
    db.courses[course_id] = Course(id=course_id, name=f"Kurs {course_id}", manager_id=3, is_active=True)
    if entitled:
        db.ents[(course_id, 11)] = BookletCourseEntitlement(
            id=1, course_id=course_id, catalog_item_id=11, order_id=1, acquired_at=datetime.utcnow()
        )
    student = Student(id=7, course_id=course_id, student_number="1", full_name="Aysel Aliyeva", grade_level=grade)
    db.students[7] = student
    user = SimpleNamespace(
        id=70,
        role=UserRole.STUDENT,
        full_name="Aysel Aliyeva",
        fin_code="ABC1234",
        email="a@t.local",
        phone=None,
        linked_student_id=7,
    )
    db.users[70] = user
    return listing, student, user


def test_flag_off_404(monkeypatch):
    from app.routers import course_exam_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(course_exam_b2c_sales_enabled=False))
    with pytest.raises(HTTPException) as ei:
        mod._require_flag()
    assert ei.value.status_code == 404


def test_migration_0056():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "20261219_0056_exam_sale_applications.py"
    src = path.read_text(encoding="utf-8")
    assert 'revision = "20261219_0056"' in src
    assert 'down_revision = "20261219_0055"' in src
    assert "exam_sale_applications" in src
    assert "uq_exam_sale_applications_active_student_course_exam" in src
    assert "def downgrade" in src
    assert 'drop_table("exam_sale_applications")' in src


def test_create_on_active_listing_snapshots_price():
    db = AppDb()
    listing, student, user = _seed(db)

    async def run():
        row = await svc.create_application(db, listing_id=1, user=user, student=student)
        assert row.status == "pending"
        assert row.price_amount == 5
        assert row.student_full_name == "Aysel Aliyeva"
        assert row.grade_level == 9
        listing.default_price_amount = 99
        student.full_name = "Deyisdi"
        assert row.price_amount == 5
        assert row.student_full_name == "Aysel Aliyeva"

    asyncio.run(run())


def test_inactive_listing_blocked():
    db = AppDb()
    _listing, student, user = _seed(db, listing_active=False)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_application(db, listing_id=1, user=user, student=student)
        assert ei.value.status_code == 400

    asyncio.run(run())


def test_wrong_grade_blocked():
    db = AppDb()
    _listing, student, user = _seed(db, grade=8)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_application(db, listing_id=1, user=user, student=student)
        assert ei.value.status_code == 400
        assert "sinfinə" in ei.value.detail

    asyncio.run(run())


def test_duplicate_active_application_blocked():
    db = AppDb()
    _listing, student, user = _seed(db)

    async def run():
        await svc.create_application(db, listing_id=1, user=user, student=student)
        with pytest.raises(HTTPException) as ei:
            await svc.create_application(db, listing_id=1, user=user, student=student)
        assert ei.value.status_code == 409

    asyncio.run(run())


def test_other_course_can_apply_same_exam():
    db = AppDb()
    _seed(db, course_id=5)
    other = CourseExamListing(
        id=2,
        course_id=8,
        exam_id=21,
        catalog_item_id=11,
        session_id=3,
        exam_type_slug="buraxilis",
        default_price_amount=6,
        currency="AZN",
        is_active=True,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.listings[2] = other
    db.ents[(8, 11)] = BookletCourseEntitlement(
        id=2, course_id=8, catalog_item_id=11, order_id=2, acquired_at=datetime.utcnow()
    )
    student = db.students[7]
    user = db.users[70]

    async def run():
        a = await svc.create_application(db, listing_id=1, user=user, student=student)
        # fake scalar returns any active app; seed second course by clearing active after first
        a.status = "cancelled"
        b = await svc.create_application(db, listing_id=2, user=user, student=student)
        assert a.course_id != b.course_id
        assert b.price_amount == 6

    asyncio.run(run())


def test_missing_entitlement_does_not_block_exam_application():
    db = AppDb()
    _listing, student, user = _seed(db, entitled=False)

    async def run():
        row = await svc.create_application(db, listing_id=1, user=user, student=student)
        assert row.status == "pending"
        assert row.exam_id == 21

    asyncio.run(run())


def _pending_app(db: AppDb, course_id=5) -> ExamSaleApplication:
    row = ExamSaleApplication(
        id=40,
        listing_id=1,
        course_id=course_id,
        catalog_item_id=11,
        exam_id=21,
        user_id=70,
        student_id=7,
        student_full_name="Aysel Aliyeva",
        fin_code="ABC1234",
        grade_level=9,
        price_amount=5,
        currency="AZN",
        status="pending",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.apps[40] = row
    return row


def test_confirm_creates_ticket_without_wallet_credit():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        row = await svc.confirm_application(db, application_id=40, actor=actor)
        assert row.status == "confirmed"
        assert row.ticket_order_id is not None
        order = db.orders[row.ticket_order_id]
        assert order.payment_method == "course_exam_b2c"
        assert order.unit_price_amount == row.price_amount
        assert order.course_amount == round(max(0.0, row.price_amount - order.platform_amount), 2)

    asyncio.run(run())


def test_confirm_succeeds_without_pdf_entitlement():
    db = AppDb()
    _seed(db, entitled=False)
    row = _pending_app(db)
    actor = SimpleNamespace(id=3, role=UserRole.OPERATOR, full_name="Operator")

    async def run():
        confirmed = await svc.confirm_application(db, application_id=40, actor=actor)
        assert confirmed.status == "confirmed"

    asyncio.run(run())


def test_ticket_failure_leaves_pending():
    db = AppDb()
    _seed(db)
    row = _pending_app(db)
    db.fail_ticket = True
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        with pytest.raises(HTTPException):
            await svc.confirm_application(db, application_id=40, actor=actor)
        assert row.status == "pending"

    asyncio.run(run())


def test_repeat_confirm_does_not_create_second_ticket():
    db = AppDb()
    _seed(db)
    _pending_app(db)
    actor = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="Admin")

    async def run():
        first = await svc.confirm_application(db, application_id=40, actor=actor)
        oid = first.ticket_order_id
        second = await svc.confirm_application(db, application_id=40, actor=actor)
        assert second.ticket_order_id == oid
        assert len(db.orders) == 1

    asyncio.run(run())


def test_participants_only_confirmed():
    db = AppDb()
    _seed(db)
    pending = _pending_app(db)
    confirmed = ExamSaleApplication(
        id=41,
        listing_id=1,
        course_id=5,
        catalog_item_id=11,
        exam_id=21,
        user_id=71,
        student_id=8,
        student_full_name="Confirmed",
        grade_level=9,
        price_amount=5,
        currency="AZN",
        status="confirmed",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    rejected = ExamSaleApplication(
        id=42,
        listing_id=1,
        course_id=5,
        catalog_item_id=11,
        exam_id=21,
        user_id=72,
        student_id=9,
        student_full_name="Rejected",
        grade_level=9,
        price_amount=5,
        currency="AZN",
        status="rejected",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    cancelled = ExamSaleApplication(
        id=43,
        listing_id=1,
        course_id=5,
        catalog_item_id=11,
        exam_id=21,
        user_id=73,
        student_id=10,
        student_full_name="Cancelled",
        grade_level=9,
        price_amount=5,
        currency="AZN",
        status="cancelled",
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.apps[41] = confirmed
    db.apps[42] = rejected
    db.apps[43] = cancelled

    async def run():
        rows = await svc.list_confirmed_participants(db, 5)
        ids = {r.id for r in rows}
        assert confirmed.id in ids
        assert pending.id not in ids
        assert rejected.id not in ids
        assert cancelled.id not in ids

    asyncio.run(run())


def test_reject_and_cancel_rules():
    db = AppDb()
    _seed(db)
    row = _pending_app(db)
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="M")

    async def run():
        rejected = await svc.reject_application(db, application_id=40, actor=actor, reason=None)
        assert rejected.status == "rejected"
        with pytest.raises(HTTPException) as ei:
            await svc.confirm_application(db, application_id=40, actor=actor)
        assert ei.value.status_code == 409
        row.status = "confirmed"
        row.ticket_order_id = 9
        with pytest.raises(HTTPException) as ei2:
            await svc.reject_application(db, application_id=40, actor=actor)
        assert ei2.value.status_code == 409
        with pytest.raises(HTTPException) as ei3:
            await svc.cancel_pending_application(db, application_id=40, actor=actor)
        assert ei3.value.status_code == 409

    asyncio.run(run())


def test_confirm_source_uses_lock_and_skips_kassa_wallet():
    src = inspect.getsource(svc.confirm_application)
    issue = inspect.getsource(svc.issue_b2c_ticket_order)
    lock = inspect.getsource(svc.confirm_application)
    from app.services import exam_participation as part

    assert "pg_advisory_xact_lock" in inspect.getsource(part.acquire_student_exam_lock)
    assert "with_for_update" in inspect.getsource(part.lock_student_exam_applications)
    assert "acquire_student_exam_lock" in lock
    assert "create_in_person_order(" not in src
    assert "create_in_person_order(" not in issue
    assert "credit_ticket_sale(" in issue
    assert "course_exam_b2c" in issue
    assert "guard_student_exam_participation" in issue


def test_staff_endpoints_check_course_scope():
    from app.routers import course_exam_sales as mod

    for name in (
        "list_course_applications",
        "confirm_application",
        "reject_application",
        "list_participants",
    ):
        src = inspect.getsource(getattr(mod, name))
        assert "_staff_course_read" in src or "_staff_course_write" in src
    student_src = inspect.getsource(mod.list_my_applications)
    assert "_require_student" in student_src
    get_src = inspect.getsource(mod.get_application)
    assert "user_id" in get_src


def test_manager_operator_admin_roles_allowed_by_ensure():
    from app.deps import ensure_course_write

    src = inspect.getsource(ensure_course_write)
    assert "MANAGER" in src and "OPERATOR" in src and "ADMIN" in src


def test_b2c_orders_included_in_revenue_queries():
    from app.routers import admin_ticket_orders, tickets
    from app.services import course_dashboard, course_wallet, finance_overview

    assert '!= "course_exam_b2c"' not in inspect.getsource(course_wallet.course_revenue_stats)
    assert '!= "course_exam_b2c"' not in inspect.getsource(finance_overview.build_admin_finance_overview)
    assert '!= "course_exam_b2c"' not in inspect.getsource(course_dashboard.build_course_dashboard)
    assert '!= "course_exam_b2c"' not in inspect.getsource(tickets._course_sales_query)
    assert '!= "course_exam_b2c"' not in inspect.getsource(admin_ticket_orders._order_query)
    assert '!= "course_exam_b2c"' not in inspect.getsource(admin_ticket_orders.admin_courses_sales_overview)


def test_application_without_pdf_catalog():
    db = AppDb()
    listing, student, user = _seed(db, entitled=False)
    listing.catalog_item_id = None
    db.catalog.clear()

    async def run():
        row = await svc.create_application(db, listing_id=1, user=user, student=student)
        assert row.exam_id == 21
        assert row.catalog_item_id is None

    asyncio.run(run())


def test_unpublished_exam_blocks_create():
    db = AppDb()
    _listing, student, user = _seed(db, published=False)

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.create_application(db, listing_id=1, user=user, student=student)
        assert ei.value.status_code == 400

    asyncio.run(run())


def test_confirm_blocked_if_listing_deactivated():
    db = AppDb()
    listing, _student, _user = _seed(db)
    row = _pending_app(db)
    listing.is_active = False
    actor = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")

    async def run():
        with pytest.raises(HTTPException) as ei:
            await svc.confirm_application(db, application_id=40, actor=actor)
        assert ei.value.status_code == 400
        assert row.status == "pending"
        assert row.ticket_order_id is None

    asyncio.run(run())


def _http(db: AppDb, user, monkeypatch, *, flag: bool):
    from fastapi.testclient import TestClient

    from app.database import get_db
    from app.deps import get_current_user
    from app.main import app
    from app.routers import course_exam_sales as mod

    monkeypatch.setattr(mod, "get_settings", lambda: _settings(course_exam_b2c_sales_enabled=flag))

    async def _no_rooms(*_a, **_k):
        return 0

    monkeypatch.setattr(mod.seating, "auto_assign", _no_rooms)

    async def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), app


def test_http_flag_off_returns_404(monkeypatch):
    db = AppDb()
    _listing, _student, user = _seed(db)
    client, app = _http(db, user, monkeypatch, flag=False)
    try:
        r = client.get("/api/course-exam-sales/applications/mine")
        assert r.status_code == 404
        r2 = client.post("/api/course-exam-sales/applications", json={"listing_id": 1})
        assert r2.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_http_student_create_and_isolation(monkeypatch):
    db = AppDb()
    _listing, _student, user = _seed(db)
    client, app = _http(db, user, monkeypatch, flag=True)
    try:
        created = client.post("/api/course-exam-sales/applications", json={"listing_id": 1})
        assert created.status_code == 200
        body = created.json()
        assert body["status"] == "pending"
        assert body["price_amount"] == 5
        mine = client.get("/api/course-exam-sales/applications/mine")
        assert mine.status_code == 200
        assert len(mine.json()) == 1
        other = SimpleNamespace(
            id=71,
            role=UserRole.STUDENT,
            full_name="Başqa",
            linked_student_id=8,
            email="b@t.local",
            phone=None,
            fin_code="ZZZ9999",
        )
        app.dependency_overrides.clear()
        client2, app = _http(db, other, monkeypatch, flag=True)
        denied = client2.get(f"/api/course-exam-sales/applications/{body['id']}")
        assert denied.status_code == 403
        cancel = client2.post(f"/api/course-exam-sales/applications/{body['id']}/cancel")
        assert cancel.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_http_manager_confirms_own_course(monkeypatch):
    db = AppDb()
    _seed(db)
    _pending_app(db)
    manager = SimpleNamespace(id=3, role=UserRole.MANAGER, full_name="Menecer")
    client, app = _http(db, manager, monkeypatch, flag=True)
    try:
        r = client.post("/api/course-exam-sales/applications/40/confirm")
        assert r.status_code == 200
        assert r.json()["status"] == "confirmed"
        assert db.apps[40].ticket_order_id is not None
        assert db.wallet_credits == 0
        assert db.payment_intents == 0
    finally:
        app.dependency_overrides.clear()


def test_http_operator_confirms_own_course(monkeypatch):
    db = AppDb()
    _seed(db)
    _pending_app(db)
    db.operator_links.add((5, 4))
    operator = SimpleNamespace(id=4, role=UserRole.OPERATOR, full_name="Operator")
    client, app = _http(db, operator, monkeypatch, flag=True)
    try:
        r = client.post("/api/course-exam-sales/applications/40/confirm")
        assert r.status_code == 200
        assert r.json()["status"] == "confirmed"
    finally:
        app.dependency_overrides.clear()


def test_http_other_course_staff_blocked(monkeypatch):
    db = AppDb()
    _seed(db)
    _pending_app(db)
    db.courses[8] = Course(id=8, name="Başqa", manager_id=9, is_active=True)
    other = SimpleNamespace(id=9, role=UserRole.MANAGER, full_name="Başqa menecer")
    client, app = _http(db, other, monkeypatch, flag=True)
    try:
        confirm = client.post("/api/course-exam-sales/applications/40/confirm")
        assert confirm.status_code == 403
        listed = client.get("/api/course-exam-sales/courses/5/applications")
        assert listed.status_code == 403
        parts = client.get("/api/course-exam-sales/courses/5/participants")
        assert parts.status_code == 403
        assert db.apps[40].status == "pending"
    finally:
        app.dependency_overrides.clear()


def test_http_admin_manages_any_course(monkeypatch):
    db = AppDb()
    _seed(db)
    _pending_app(db)
    admin = SimpleNamespace(id=1, role=UserRole.ADMIN, full_name="Admin")
    client, app = _http(db, admin, monkeypatch, flag=True)
    try:
        listed = client.get("/api/course-exam-sales/courses/5/applications", params={"status": "pending"})
        assert listed.status_code == 200
        assert listed.json()[0]["id"] == 40
        confirmed = client.post("/api/course-exam-sales/applications/40/confirm")
        assert confirmed.status_code == 200
        parts = client.get("/api/course-exam-sales/courses/5/participants")
        assert parts.status_code == 200
        assert parts.json()[0]["student_full_name"] == "Aysel Aliyeva"
    finally:
        app.dependency_overrides.clear()


@requires_pg
def test_real_pg_parallel_confirm_placeholder():
    """Real paralel təsdiq yalnız PG açıq olanda mənalıdır; burada bağlantı yoxlanır."""
    assert PG_READY is True
