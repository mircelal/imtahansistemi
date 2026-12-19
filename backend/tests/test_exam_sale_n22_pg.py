"""N2.2: real PostgreSQL parallel / fulfillment tests.

Yalnız TEST_DATABASE_URL verildikdə və URL 55432 + imtahan_n22_test olduqda işləyir.
5432 fallback yoxdur. Mock nəticə real sübut sayılmır.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

TEST_DATABASE_URL = (os.environ.get("TEST_DATABASE_URL") or "").strip()
TEST_SYNC_DATABASE_URL = (os.environ.get("TEST_SYNC_DATABASE_URL") or "").strip()


def _is_n22_url(url: str) -> bool:
    return "55432" in url and "imtahan_n22_test" in url


requires_n22_pg = pytest.mark.skipif(
    not (TEST_DATABASE_URL and _is_n22_url(TEST_DATABASE_URL)),
    reason="TEST_DATABASE_URL=...@127.0.0.1:55432/imtahan_n22_test tələb olunur",
)


def _sync_url() -> str:
    if TEST_SYNC_DATABASE_URL and _is_n22_url(TEST_SYNC_DATABASE_URL):
        return TEST_SYNC_DATABASE_URL
    return TEST_DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)


def _session_factory():
    engine = create_async_engine(TEST_DATABASE_URL, pool_pre_ping=True, pool_size=8)
    return engine, async_sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@requires_n22_pg
def test_n22_url_gate_no_5432_fallback():
    hostport = TEST_DATABASE_URL.split("@")[-1].split("/")[0]
    assert "55432" in hostport
    assert "imtahan_n22_test" in TEST_DATABASE_URL


@requires_n22_pg
def test_migration_upgrade_downgrade_n22_chain():
    url = _sync_url()
    os.environ["TEST_SYNC_DATABASE_URL"] = url
    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "20261219_0056")
    command.upgrade(cfg, "20261219_0057")
    command.downgrade(cfg, "20261219_0054")
    command.upgrade(cfg, "head")


async def _seed(Session) -> dict:
    from app.models.entities import (
        BookletCatalogItem,
        Course,
        CourseExamListing,
        Exam,
        ExamSaleApplication,
        ExamSession,
        ExamTicket,
        Student,
        User,
        UserRole,
    )
    from app.security import hash_password

    tag = uuid.uuid4().hex[:8]
    now = datetime.utcnow()
    async with Session() as db:
        # Migration downgrade application cədvəlini silir, ticket_orders qalır —
        # serial yenidən 1-dən başlayanda idempotency_key toqquşmasın.
        await db.execute(text("DELETE FROM ticket_orders WHERE idempotency_key LIKE 'course_exam_b2c:%'"))
        await db.commit()

    async with Session() as db:
        staff = User(
            email=f"n22-staff-{tag}@test.local",
            full_name="N22 Staff",
            password_hash=hash_password("x"),
            role=UserRole.ADMIN,
        )
        db.add(staff)
        await db.flush()

        course_a = Course(name=f"N22A-{tag}", manager_id=staff.id, is_active=True)
        course_b = Course(name=f"N22B-{tag}", manager_id=staff.id, is_active=True)
        db.add_all([course_a, course_b])
        await db.flush()

        session = ExamSession(title=f"N22S-{tag}")
        db.add(session)
        await db.flush()

        exam = Exam(
            title=f"N22Exam-{tag}",
            course_id=None,
            session_id=session.id,
            is_active=True,
            seat_quota=50,
            question_count=10,
            options_per_question=5,
            columns_count=1,
            grade_level=9,
            b2c_sale_published=True,
            b2c_sale_all_courses=True,
        )
        db.add(exam)
        await db.flush()

        cat = BookletCatalogItem(
            session_id=session.id,
            exam_id=exam.id,
            exam_type_slug="blok",
            grade_level=9,
            title=f"Cat-{tag}",
            object_key=f"n22/{tag}.pdf",
            is_published=True,
        )
        db.add(cat)
        await db.flush()

        listing_a = CourseExamListing(
            course_id=course_a.id,
            exam_id=exam.id,
            catalog_item_id=cat.id,
            session_id=session.id,
            exam_type_slug="blok",
            default_price_amount=5.0,
            currency="AZN",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        listing_b = CourseExamListing(
            course_id=course_b.id,
            exam_id=exam.id,
            catalog_item_id=cat.id,
            session_id=session.id,
            exam_type_slug="blok",
            default_price_amount=5.0,
            currency="AZN",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        db.add_all([listing_a, listing_b])
        await db.flush()

        student = Student(
            course_id=course_a.id,
            student_number="900001",
            full_name=f"N22 Student {tag}",
            grade_level=9,
        )
        db.add(student)
        await db.flush()

        fin = f"N{tag[:6].upper()}"
        user = User(
            email=f"n22-{tag}@test.local",
            full_name=student.full_name,
            password_hash=hash_password("x"),
            role=UserRole.STUDENT,
            fin_code=fin,
            linked_student_id=student.id,
        )
        db.add(user)
        await db.flush()

        app_a = ExamSaleApplication(
            listing_id=listing_a.id,
            course_id=course_a.id,
            catalog_item_id=cat.id,
            exam_id=exam.id,
            user_id=user.id,
            student_id=student.id,
            student_full_name=student.full_name,
            fin_code=fin,
            grade_level=9,
            price_amount=5.0,
            currency="AZN",
            status="pending",
            created_at=now,
            updated_at=now,
        )
        app_b = ExamSaleApplication(
            listing_id=listing_b.id,
            course_id=course_b.id,
            catalog_item_id=cat.id,
            exam_id=exam.id,
            user_id=user.id,
            student_id=student.id,
            student_full_name=student.full_name,
            fin_code=fin,
            grade_level=9,
            price_amount=5.0,
            currency="AZN",
            status="pending",
            created_at=now,
            updated_at=now,
        )
        db.add_all([app_a, app_b])
        await db.flush()

        ticket_a = ExamTicket(
            course_id=course_a.id,
            exam_id=exam.id,
            title=f"T-{tag}-A",
            price_amount=10.0,
            currency="AZN",
            quota=100,
            is_active=True,
        )
        db.add(ticket_a)
        await db.flush()
        await db.commit()
        return {
            "course_a": course_a.id,
            "course_b": course_b.id,
            "exam_id": exam.id,
            "student_id": student.id,
            "staff_id": staff.id,
            "app_a": app_a.id,
            "app_b": app_b.id,
            "ticket_a": ticket_a.id,
            "fin": fin,
            "student_name": student.full_name,
        }


@requires_n22_pg
def test_pg_two_courses_parallel_confirm():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from app.models.entities import (
        BookletCatalogItem,
        ExamSaleApplication,
        TicketOrder,
        TicketOrderStatus,
        User,
    )
    from app.services import exam_sale_applications as svc

    async def _run():
        engine, Session = _session_factory()
        try:
            seed = await _seed(Session)
            barrier = asyncio.Barrier(2)
            results: list[tuple] = []

            async def _ent(db, *, course_id, catalog_item_id):
                cat = await db.get(BookletCatalogItem, int(catalog_item_id))
                return SimpleNamespace(id=1), cat

            async def confirm_one(app_id: int, label: str):
                async with Session() as db:
                    staff = await db.get(User, seed["staff_id"])
                    await barrier.wait()
                    try:
                        with patch(
                            "app.services.exam_sale_applications.assert_course_can_list_catalog",
                            new=AsyncMock(side_effect=_ent),
                        ):
                            row = await svc.confirm_application(
                                db, application_id=app_id, actor=staff
                            )
                            await db.commit()
                        results.append((label, "ok", row.status))
                    except Exception as exc:  # noqa: BLE001
                        await db.rollback()
                        results.append((label, "err", getattr(exc, "status_code", type(exc).__name__)))

            await asyncio.gather(
                confirm_one(seed["app_a"], "a"),
                confirm_one(seed["app_b"], "b"),
            )

            async with Session() as db:
                apps = (
                    await db.scalars(
                        select(ExamSaleApplication).where(
                            ExamSaleApplication.id.in_([seed["app_a"], seed["app_b"]])
                        )
                    )
                ).all()
                confirmed = [a for a in apps if a.status == "confirmed"]
                cancelled = [a for a in apps if a.status == "cancelled"]
                assert len(confirmed) == 1
                assert len(cancelled) == 1
                b2c = (
                    await db.scalars(
                        select(TicketOrder).where(
                            TicketOrder.student_id == seed["student_id"],
                            TicketOrder.status == TicketOrderStatus.CONFIRMED,
                            TicketOrder.payment_method == "course_exam_b2c",
                        )
                    )
                ).all()
                assert len(b2c) == 1
            assert len([r for r in results if r[1] == "ok"]) == 1
            assert len([r for r in results if r[1] == "err"]) == 1
        finally:
            await engine.dispose()

    asyncio.run(_run())


@requires_n22_pg
def test_pg_b2c_vs_kassa_parallel():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from app.models.entities import (
        BookletCatalogItem,
        ExamTicket,
        TicketOrder,
        TicketOrderStatus,
        User,
    )
    from app.services import exam_sale_applications as svc
    from app.services.ticket_pos import create_in_person_order

    async def _run():
        engine, Session = _session_factory()
        try:
            seed = await _seed(Session)
            barrier = asyncio.Barrier(2)
            results: list[str] = []

            async def _ent(db, *, course_id, catalog_item_id):
                cat = await db.get(BookletCatalogItem, int(catalog_item_id))
                return SimpleNamespace(id=1), cat

            async def do_b2c():
                async with Session() as db:
                    staff = await db.get(User, seed["staff_id"])
                    await barrier.wait()
                    try:
                        with patch(
                            "app.services.exam_sale_applications.assert_course_can_list_catalog",
                            new=AsyncMock(side_effect=_ent),
                        ):
                            await svc.confirm_application(
                                db, application_id=seed["app_a"], actor=staff
                            )
                            await db.commit()
                        results.append("b2c_ok")
                    except Exception:  # noqa: BLE001
                        await db.rollback()
                        results.append("b2c_err")

            async def do_kassa():
                async with Session() as db:
                    staff = await db.get(User, seed["staff_id"])
                    ticket = await db.get(ExamTicket, seed["ticket_a"])
                    await barrier.wait()
                    try:
                        await create_in_person_order(
                            db,
                            ticket=ticket,
                            fin_code=seed["fin"],
                            full_name=seed["student_name"],
                            buyer_phone=None,
                            buyer_email=None,
                            student_number=None,
                            notes="n22",
                            cashier=staff,
                            grade_level=9,
                        )
                        await db.commit()
                        results.append("kassa_ok")
                    except Exception:  # noqa: BLE001
                        await db.rollback()
                        results.append("kassa_err")

            await asyncio.gather(do_b2c(), do_kassa())
            assert results.count("b2c_ok") + results.count("kassa_ok") == 1
            assert results.count("b2c_err") + results.count("kassa_err") == 1

            async with Session() as db:
                confirmed = await db.scalar(
                    select(func.count())
                    .select_from(TicketOrder)
                    .where(
                        TicketOrder.student_id == seed["student_id"],
                        TicketOrder.status == TicketOrderStatus.CONFIRMED,
                    )
                )
                assert int(confirmed or 0) == 1
        finally:
            await engine.dispose()

    asyncio.run(_run())


@requires_n22_pg
def test_pg_parallel_fulfillment_webhook_wallet_once():
    from app.models.entities import (
        ExamTicket,
        PaymentIntent,
        TicketOrder,
        TicketOrderStatus,
        WalletTransaction,
    )
    from app.services.payment_fulfillment import fulfill_intent

    async def _run():
        engine, Session = _session_factory()
        try:
            seed = await _seed(Session)
            async with Session() as db:
                ticket = await db.get(ExamTicket, seed["ticket_a"])
                order = TicketOrder(
                    ticket_id=ticket.id,
                    buyer_name=seed["student_name"],
                    buyer_email="a@b.c",
                    quantity=1,
                    status=TicketOrderStatus.PENDING,
                    student_id=seed["student_id"],
                    payment_method="online",
                    created_at=datetime.utcnow(),
                )
                db.add(order)
                await db.flush()
                intent = PaymentIntent(
                    public_id=str(uuid.uuid4()),
                    purpose="ticket_order",
                    amount_cents=1000,
                    currency="AZN",
                    status="redirected",
                    driver="mock",
                    course_id=seed["course_a"],
                    ticket_order_id=order.id,
                    buyer_email="a@b.c",
                    meta={"student_id": seed["student_id"]},
                    created_at=datetime.utcnow(),
                )
                db.add(intent)
                await db.flush()
                intent_id = intent.id
                order_id = order.id
                await db.commit()

            barrier = asyncio.Barrier(4)
            outcomes: list[str] = []

            async def once():
                async with Session() as db:
                    intent = await db.get(PaymentIntent, intent_id)
                    await barrier.wait()
                    try:
                        out = await fulfill_intent(db, intent)
                        await db.commit()
                        outcomes.append(out.status)
                    except Exception as exc:  # noqa: BLE001
                        await db.rollback()
                        outcomes.append(f"err:{type(exc).__name__}")

            await asyncio.gather(once(), once(), once(), once())
            assert all(x == "paid" for x in outcomes)
            assert len(outcomes) == 4

            async with Session() as db:
                order = await db.get(TicketOrder, order_id)
                assert order.status == TicketOrderStatus.CONFIRMED
                intent = await db.get(PaymentIntent, intent_id)
                out2 = await fulfill_intent(db, intent)
                await db.commit()
                assert out2.status == "paid"
                deposits = await db.scalar(
                    select(func.count())
                    .select_from(WalletTransaction)
                    .where(
                        WalletTransaction.ref_type == "ticket_order",
                        WalletTransaction.ref_id == order_id,
                        WalletTransaction.tx_type == "deposit",
                    )
                )
                assert int(deposits or 0) == 1
        finally:
            await engine.dispose()

    asyncio.run(_run())


@requires_n22_pg
def test_pg_duplicate_fulfillment_manual_review_and_late_webhook():
    from app.models.entities import ExamTicket, PaymentIntent, TicketOrder, TicketOrderStatus, User
    from app.services.payment_fulfillment import fulfill_intent
    from app.services.ticket_pos import create_in_person_order

    async def _run():
        engine, Session = _session_factory()
        try:
            seed = await _seed(Session)
            async with Session() as db:
                staff = await db.get(User, seed["staff_id"])
                ticket = await db.get(ExamTicket, seed["ticket_a"])
                await create_in_person_order(
                    db,
                    ticket=ticket,
                    fin_code=seed["fin"],
                    full_name=seed["student_name"],
                    buyer_phone=None,
                    buyer_email=None,
                    student_number=None,
                    notes="existing",
                    cashier=staff,
                    grade_level=9,
                )
                order = TicketOrder(
                    ticket_id=ticket.id,
                    buyer_name=seed["student_name"],
                    buyer_email="dup@b.c",
                    quantity=1,
                    status=TicketOrderStatus.PENDING,
                    student_id=seed["student_id"],
                    payment_method="online",
                    created_at=datetime.utcnow(),
                )
                db.add(order)
                await db.flush()
                intent = PaymentIntent(
                    public_id=str(uuid.uuid4()),
                    purpose="ticket_order",
                    amount_cents=1000,
                    currency="AZN",
                    status="redirected",
                    driver="mock",
                    course_id=seed["course_a"],
                    ticket_order_id=order.id,
                    meta={"student_id": seed["student_id"]},
                    created_at=datetime.utcnow(),
                )
                db.add(intent)
                await db.flush()
                intent_id = intent.id
                order_id = order.id
                await db.commit()

            async with Session() as db:
                intent = await db.get(PaymentIntent, intent_id)
                out = await fulfill_intent(db, intent)
                await db.commit()
                assert out.status == "needs_manual_review"
                assert out.meta and out.meta.get("manual_review_reason")
                order = await db.get(TicketOrder, order_id)
                assert order.status == TicketOrderStatus.CANCELLED
                out2 = await fulfill_intent(db, intent)
                await db.commit()
                assert out2.status == "needs_manual_review"
                order2 = await db.get(TicketOrder, order_id)
                assert order2.status == TicketOrderStatus.CANCELLED
        finally:
            await engine.dispose()

    asyncio.run(_run())


@requires_n22_pg
def test_pg_fulfillment_hard_error_rolls_back_intent():
    from app.models.entities import PaymentIntent
    from app.services.payment_fulfillment import fulfill_intent

    async def _run():
        engine, Session = _session_factory()
        try:
            async with Session() as db:
                intent = PaymentIntent(
                    public_id=str(uuid.uuid4()),
                    purpose="ticket_order",
                    amount_cents=500,
                    currency="AZN",
                    status="redirected",
                    driver="mock",
                    ticket_order_id=None,
                    created_at=datetime.utcnow(),
                )
                db.add(intent)
                await db.flush()
                intent_id = intent.id
                await db.commit()

            async with Session() as db:
                intent = await db.get(PaymentIntent, intent_id)
                with pytest.raises(ValueError, match="ticket_order_id"):
                    await fulfill_intent(db, intent)
                await db.rollback()
                intent2 = await db.get(PaymentIntent, intent_id)
                assert intent2.status == "redirected"
        finally:
            await engine.dispose()

    asyncio.run(_run())


@requires_n22_pg
def test_pg_lock_order_helper_uses_advisory_then_order():
    import inspect

    from app.routers import tickets as tickets_router
    from app.services import exam_participation as part
    from app.services import payment_fulfillment as pf

    src = inspect.getsource(part.lock_order_for_student_exam)
    assert "acquire_student_exam_lock" in src
    assert "lock_ticket_order" in src
    fsrc = inspect.getsource(pf._fulfill_ticket_order)
    assert fsrc.index("acquire_student_exam_lock") < fsrc.index("lock_ticket_order")
    assert fsrc.index("lock_ticket_order") < fsrc.index("order.status = TicketOrderStatus.CONFIRMED")
    assert "lock_payment_intent" in inspect.getsource(pf.fulfill_intent)
    csrc = inspect.getsource(tickets_router.confirm_order)
    assert "lock_order_for_student_exam" in csrc
    assert csrc.index("lock_order_for_student_exam") < csrc.index("order.status = TicketOrderStatus.CONFIRMED")


@requires_n22_pg
def test_pg15_not_provisioned_documented():
    """PG15 ayrıca instance yoxdur (Docker yox, ikinci quraşdırma bu bağlanışda edilmədi)."""
    import socket

    s = socket.socket()
    s.settimeout(0.4)
    try:
        pg15_open = s.connect_ex(("127.0.0.1", 55433)) == 0
    except OSError:
        pg15_open = False
    finally:
        s.close()
    if not pg15_open:
        pytest.skip("PostgreSQL 15 test instance (55433) əlçatan deyil — yoxlama PG17.5 / 55432-də aparılıb")
