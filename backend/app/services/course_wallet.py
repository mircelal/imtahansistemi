"""Kurs balansı — bilet satışından gəlir, geri qaytarma, admin düzəlişi, skan debiti."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    Course,
    CourseExamGrant,
    CourseWallet,
    Exam,
    SystemSetting,
    TicketOrder,
    TicketOrderStatus,
    WalletTransaction,
    WalletTransactionType,
)
from app.services.session_courses import course_scan_price_cents, course_scan_price_cents_sync

KEY_SCAN_PRICE_PER_SHEET_CENTS = "scan.price_per_sheet_cents"


def amount_to_cents(amount: float) -> int:
    return int(round(float(amount) * 100))


def cents_to_amount(cents: int) -> float:
    return round(cents / 100.0, 2)


def estimated_sheets_remaining(balance_cents: int, price_cents: int) -> int | None:
    """Qiymət 0 olduqda pulsuz (None); əks halda balansdan təxmini kart sayı."""
    if price_cents <= 0:
        return None
    return max(0, int(balance_cents) // int(price_cents))


async def ensure_course_wallet(db: AsyncSession, course_id: int, currency: str = "AZN") -> CourseWallet:
    row = await db.get(CourseWallet, course_id)
    if row is not None:
        return row
    row = CourseWallet(course_id=course_id, balance_cents=0, currency=currency, updated_at=datetime.utcnow())
    db.add(row)
    await db.flush()
    return row


async def _tx_exists_for_order(db: AsyncSession, course_id: int, order_id: int, tx_type: str) -> bool:
    found = await db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == "ticket_order",
            WalletTransaction.ref_id == order_id,
            WalletTransaction.tx_type == tx_type,
        )
    )
    return int(found or 0) > 0


async def credit_ticket_sale(
    db: AsyncSession,
    *,
    course_id: int,
    order_id: int,
    amount_cents: int,
    created_by: int | None,
    note: str | None = None,
) -> WalletTransaction | None:
    if amount_cents <= 0:
        return None
    await ensure_course_wallet(db, course_id)
    wallet = await db.scalar(
        select(CourseWallet).where(CourseWallet.course_id == course_id).with_for_update()
    )
    if wallet is None:
        return None
    # Kiliddən sonra təkrar yoxla — paralel fulfillment ikinci deposit yazmasın.
    if await _tx_exists_for_order(db, course_id, order_id, WalletTransactionType.DEPOSIT.value):
        return None
    wallet.balance_cents = (wallet.balance_cents or 0) + amount_cents
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=amount_cents,
        tx_type=WalletTransactionType.DEPOSIT.value,
        ref_type="ticket_order",
        ref_id=order_id,
        created_by=created_by,
        note=note or "Bilet satışı",
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def refund_ticket_sale(
    db: AsyncSession,
    *,
    course_id: int,
    order_id: int,
    amount_cents: int,
    created_by: int | None,
    note: str | None = None,
) -> WalletTransaction | None:
    if amount_cents <= 0:
        return None
    if await _tx_exists_for_order(db, course_id, order_id, WalletTransactionType.REFUND.value):
        return None
    if not await _tx_exists_for_order(db, course_id, order_id, WalletTransactionType.DEPOSIT.value):
        return None
    wallet = await ensure_course_wallet(db, course_id)
    wallet.balance_cents = max(0, (wallet.balance_cents or 0) - amount_cents)
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=-amount_cents,
        tx_type=WalletTransactionType.REFUND.value,
        ref_type="ticket_order",
        ref_id=order_id,
        created_by=created_by,
        note=note or "Bilet sifarişi ləğvi",
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def credit_wallet_topup(
    db: AsyncSession,
    *,
    course_id: int,
    payment_intent_id: int,
    amount_cents: int,
    created_by: int | None,
    note: str | None = None,
) -> WalletTransaction | None:
    """Online balans artırımı — ref_type=payment_intent, idempotent."""
    if amount_cents <= 0:
        return None
    found = await db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == "payment_intent",
            WalletTransaction.ref_id == payment_intent_id,
            WalletTransaction.tx_type == WalletTransactionType.DEPOSIT.value,
        )
    )
    if int(found or 0) > 0:
        return None
    wallet = await ensure_course_wallet(db, course_id)
    wallet.balance_cents = (wallet.balance_cents or 0) + amount_cents
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=amount_cents,
        tx_type=WalletTransactionType.DEPOSIT.value,
        ref_type="payment_intent",
        ref_id=payment_intent_id,
        created_by=created_by,
        note=note or "Online balans artırımı",
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def adjust_wallet_balance(
    db: AsyncSession,
    *,
    course_id: int,
    amount_cents: int,
    created_by: int | None,
    note: str,
) -> WalletTransaction:
    wallet = await ensure_course_wallet(db, course_id)
    wallet.balance_cents = max(0, (wallet.balance_cents or 0) + amount_cents)
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=amount_cents,
        tx_type=WalletTransactionType.ADJUSTMENT.value,
        ref_type="manual",
        ref_id=None,
        created_by=created_by,
        note=note,
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def get_scan_price_cents(db: AsyncSession) -> int:
    """Qlobal ayar: hər yoxlanan cavab kartı üçün qiymət (qəpik)."""
    row = await db.get(SystemSetting, KEY_SCAN_PRICE_PER_SHEET_CENTS)
    if row is None or not str(row.value or "").strip():
        return 0
    try:
        return max(0, int(str(row.value).strip()))
    except (TypeError, ValueError):
        return 0


async def resolve_scan_price_cents_for_course(
    db: AsyncSession,
    course: Course | None,
    *,
    grant: CourseExamGrant | None = None,
) -> int:
    """Tarif sırası: qrant → kurs → qlobal."""
    if grant is not None and grant.scan_price_cents is not None:
        return max(0, int(grant.scan_price_cents))
    if course is not None and getattr(course, "scan_price_cents", None) is not None:
        return max(0, int(course.scan_price_cents))
    return await get_scan_price_cents(db)


async def resolve_scan_price_for_billing(
    db: AsyncSession, *, billing_course_id: int, exam_id: int | None = None
) -> tuple[int, str]:
    """Qiymət və mənbə etiketi (debit note üçün)."""
    course = await db.get(Course, billing_course_id)
    grant = None
    if exam_id is not None:
        grant = await db.scalar(
            select(CourseExamGrant).where(
                CourseExamGrant.course_id == billing_course_id,
                CourseExamGrant.exam_id == exam_id,
            )
        )
    if grant is not None and grant.scan_price_cents is not None:
        return max(0, int(grant.scan_price_cents)), "grant"
    session_price = await course_scan_price_cents(db, exam_id, billing_course_id)
    if session_price is not None:
        return session_price, "session"
    if course is not None and getattr(course, "scan_price_cents", None) is not None:
        return max(0, int(course.scan_price_cents)), "course"
    return await get_scan_price_cents(db), "global"


async def has_sufficient_balance(db: AsyncSession, course_id: int, needed_cents: int) -> bool:
    if needed_cents <= 0:
        return True
    wallet = await ensure_course_wallet(db, course_id)
    return int(wallet.balance_cents or 0) >= needed_cents


async def debit_scan_sheet(
    db: AsyncSession,
    *,
    course_id: int,
    scan_result_id: int,
    amount_cents: int,
    created_by: int | None = None,
    note: str | None = None,
) -> WalletTransaction | None:
    """Bir ScanResult üçün idempotent skan debiti. Balans kifayət etməzsə None."""
    if amount_cents <= 0:
        return None
    found = await db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == "scan_result",
            WalletTransaction.ref_id == scan_result_id,
            WalletTransaction.tx_type == WalletTransactionType.SCAN_DEBIT.value,
        )
    )
    if int(found or 0) > 0:
        return None
    wallet = await ensure_course_wallet(db, course_id)
    balance = int(wallet.balance_cents or 0)
    if balance < amount_cents:
        return None
    wallet.balance_cents = balance - amount_cents
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=-amount_cents,
        tx_type=WalletTransactionType.SCAN_DEBIT.value,
        ref_type="scan_result",
        ref_id=scan_result_id,
        created_by=created_by,
        note=note or f"Cavab kartı yoxlaması #{scan_result_id}",
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def assert_course_wallet_sufficient_for_scan(
    db: AsyncSession,
    exam: Exam,
    sheet_count: int,
    *,
    billing_course_id: int | None = None,
) -> None:
    """Yükləmə/skan öncəsi hard-block — billing_course_id verilərsə o kursun kisəsi."""
    course_id = billing_course_id if billing_course_id is not None else exam.course_id
    if course_id is None:
        return
    n = max(0, int(sheet_count or 0))
    if n < 1:
        return
    price, _src = await resolve_scan_price_for_billing(db, billing_course_id=int(course_id), exam_id=exam.id)
    if price <= 0:
        return
    needed = price * n
    wallet = await ensure_course_wallet(db, int(course_id))
    balance = int(wallet.balance_cents or 0)
    if balance >= needed:
        return
    raise HTTPException(
        status_code=402,
        detail={
            "code": "INSUFFICIENT_WALLET_BALANCE",
            "message": (
                f"Balans kifayət etmir — {cents_to_amount(needed):.2f} AZN lazımdır, "
                f"mövcud balans {cents_to_amount(balance):.2f} AZN"
            ),
            "needed_cents": needed,
            "balance_cents": balance,
            "price_per_sheet_cents": price,
            "sheet_count": n,
            "course_id": int(course_id),
        },
    )


# ----- Sync helpers (Celery worker) -----


def get_scan_price_cents_sync(db) -> int:
    row = db.get(SystemSetting, KEY_SCAN_PRICE_PER_SHEET_CENTS)
    if row is None or not str(row.value or "").strip():
        return 0
    try:
        return max(0, int(str(row.value).strip()))
    except (TypeError, ValueError):
        return 0


def resolve_scan_price_cents_sync(db, *, billing_course_id: int, exam_id: int | None = None) -> tuple[int, str]:
    course = db.get(Course, billing_course_id)
    grant = None
    if exam_id is not None:
        grant = db.scalar(
            select(CourseExamGrant).where(
                CourseExamGrant.course_id == billing_course_id,
                CourseExamGrant.exam_id == exam_id,
            )
        )
    if grant is not None and grant.scan_price_cents is not None:
        return max(0, int(grant.scan_price_cents)), "grant"
    session_price = course_scan_price_cents_sync(db, exam_id, billing_course_id)
    if session_price is not None:
        return session_price, "session"
    if course is not None and getattr(course, "scan_price_cents", None) is not None:
        return max(0, int(course.scan_price_cents)), "course"
    return get_scan_price_cents_sync(db), "global"


def ensure_course_wallet_sync(db, course_id: int, currency: str = "AZN") -> CourseWallet:
    row = db.get(CourseWallet, course_id)
    if row is not None:
        return row
    row = CourseWallet(course_id=course_id, balance_cents=0, currency=currency, updated_at=datetime.utcnow())
    db.add(row)
    db.flush()
    return row


def has_sufficient_balance_sync(db, course_id: int, needed_cents: int) -> bool:
    if needed_cents <= 0:
        return True
    wallet = ensure_course_wallet_sync(db, course_id)
    return int(wallet.balance_cents or 0) >= needed_cents


def debit_scan_sheet_sync(
    db,
    *,
    course_id: int,
    scan_result_id: int,
    amount_cents: int,
    created_by: int | None = None,
    note: str | None = None,
) -> WalletTransaction | None:
    if amount_cents <= 0:
        return None
    found = db.scalar(
        select(func.count())
        .select_from(WalletTransaction)
        .where(
            WalletTransaction.course_id == course_id,
            WalletTransaction.ref_type == "scan_result",
            WalletTransaction.ref_id == scan_result_id,
            WalletTransaction.tx_type == WalletTransactionType.SCAN_DEBIT.value,
        )
    )
    if int(found or 0) > 0:
        return None
    wallet = ensure_course_wallet_sync(db, course_id)
    balance = int(wallet.balance_cents or 0)
    if balance < amount_cents:
        return None
    wallet.balance_cents = balance - amount_cents
    wallet.updated_at = datetime.utcnow()
    tx = WalletTransaction(
        course_id=course_id,
        amount_cents=-amount_cents,
        tx_type=WalletTransactionType.SCAN_DEBIT.value,
        ref_type="scan_result",
        ref_id=scan_result_id,
        created_by=created_by,
        note=note or f"Cavab kartı yoxlaması #{scan_result_id}",
        created_at=datetime.utcnow(),
    )
    db.add(tx)
    return tx


async def course_revenue_stats(db: AsyncSession, course_id: int) -> dict:
    """Təsdiqlənmiş bilet satışlarından ümumi və bu günkü gəlir."""
    from app.models.entities import Exam, ExamTicket
    from app.services.ticket_split import snapshot_or_live

    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    rows = (
        await db.execute(
            select(TicketOrder, ExamTicket)
            .join(ExamTicket, ExamTicket.id == TicketOrder.ticket_id)
            .where(
                ExamTicket.course_id == course_id,
                TicketOrder.status == TicketOrderStatus.CONFIRMED,
                TicketOrder.payment_method != "course_exam_b2c",
            )
        )
    ).all()
    total = 0.0
    today = 0.0
    platform_total = 0.0
    platform_today = 0.0
    tickets_sold = 0
    for order, ticket in rows:
        exam = None
        if ticket.exam_id:
            exam = await db.get(Exam, ticket.exam_id)
        split = snapshot_or_live(order, ticket, exam)
        total += split.course_amount
        platform_total += split.platform_amount
        tickets_sold += order.quantity
        if order.created_at and order.created_at >= today_start:
            today += split.course_amount
            platform_today += split.platform_amount
    wallet = await db.get(CourseWallet, course_id)
    balance = cents_to_amount(wallet.balance_cents) if wallet else 0.0
    currency = wallet.currency if wallet else "AZN"
    return {
        "wallet_balance": balance,
        "wallet_currency": currency,
        "revenue_total": round(total, 2),
        "revenue_today": round(today, 2),
        "platform_owed_total": round(platform_total, 2),
        "platform_owed_today": round(platform_today, 2),
        "tickets_sold_total": tickets_sold,
    }
