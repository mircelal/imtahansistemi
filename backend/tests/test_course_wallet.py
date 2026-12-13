"""Kurs balansı — vahid funksiyalar."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.models.entities import WalletTransactionType
from app.services.course_wallet import (
    amount_to_cents,
    cents_to_amount,
    debit_scan_sheet_sync,
    estimated_sheets_remaining,
)
from app.services.platform_dashboard import _build_alerts


def test_amount_to_cents_rounding():
    assert amount_to_cents(10.5) == 1050
    assert amount_to_cents(0.01) == 1


def test_cents_to_amount():
    assert cents_to_amount(1050) == 10.5
    assert cents_to_amount(1) == 0.01


def test_estimated_sheets_remaining_free_price():
    assert estimated_sheets_remaining(5000, 0) is None
    assert estimated_sheets_remaining(0, 0) is None


def test_estimated_sheets_remaining_paid():
    assert estimated_sheets_remaining(1050, 10) == 105
    assert estimated_sheets_remaining(9, 10) == 0
    assert estimated_sheets_remaining(100, 10) == 10


def test_debit_scan_sheet_sync_skips_zero_price():
    db = MagicMock()
    assert debit_scan_sheet_sync(db, course_id=1, scan_result_id=10, amount_cents=0) is None
    db.add.assert_not_called()


def test_debit_scan_sheet_sync_insufficient_balance():
    db = MagicMock()
    wallet = SimpleNamespace(balance_cents=5, updated_at=None)
    db.get.return_value = wallet
    db.scalar.return_value = 0
    assert debit_scan_sheet_sync(db, course_id=1, scan_result_id=10, amount_cents=10) is None
    assert wallet.balance_cents == 5
    db.add.assert_not_called()


def test_debit_scan_sheet_sync_success_and_idempotent():
    db = MagicMock()
    wallet = SimpleNamespace(balance_cents=100, updated_at=None)
    db.get.return_value = wallet
    db.scalar.return_value = 0
    tx = debit_scan_sheet_sync(db, course_id=7, scan_result_id=42, amount_cents=25, note="test")
    assert tx is not None
    assert wallet.balance_cents == 75
    assert tx.amount_cents == -25
    assert tx.tx_type == WalletTransactionType.SCAN_DEBIT.value
    assert tx.ref_type == "scan_result"
    assert tx.ref_id == 42
    db.add.assert_called_once()

    db2 = MagicMock()
    db2.get.return_value = wallet
    db2.scalar.return_value = 1  # artıq debit var
    assert debit_scan_sheet_sync(db2, course_id=7, scan_result_id=42, amount_cents=25) is None
    db2.add.assert_not_called()
    assert wallet.balance_cents == 75


def test_build_alerts_revenue_today():
    alerts = _build_alerts(
        manual_review=0,
        sessions_open=0,
        exams_not_ready=0,
        exams_without_results=0,
        revenue_today=25.5,
    )
    assert any(a["key"] == "revenue_today" for a in alerts)


def test_build_alerts_pending_orders():
    alerts = _build_alerts(
        manual_review=0,
        sessions_open=0,
        exams_not_ready=0,
        exams_without_results=0,
        orders_pending=3,
    )
    assert any(a["key"] == "ticket_orders" for a in alerts)
