"""Kursun ödənişsiz bilet icazəsi."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.models.entities import UserRole
from app.services.free_ticket_allowance import assert_manager_free_ticket_quota, free_ticket_allowance


def test_allowance_remaining_never_negative():
    course = SimpleNamespace(id=1, name="Kurs", free_ticket_quota=2)
    db = AsyncMock()
    db.scalar = AsyncMock(return_value=5)

    async def _run():
        row = await free_ticket_allowance(db, course)
        assert row["quota"] == 2
        assert row["used"] == 5
        assert row["remaining"] == 0

    asyncio.run(_run())


def test_manager_blocked_without_quota():
    course = SimpleNamespace(id=1, name="Kurs", free_ticket_quota=0)
    db = AsyncMock()
    db.scalar = AsyncMock(side_effect=[course, 0])
    cashier = SimpleNamespace(role=UserRole.MANAGER)

    async def _run():
        with pytest.raises(HTTPException) as exc:
            await assert_manager_free_ticket_quota(db, 1, cashier)
        assert exc.value.status_code == 403

    asyncio.run(_run())


def test_admin_skips_course_quota():
    db = AsyncMock()
    cashier = SimpleNamespace(role=UserRole.ADMIN)

    async def _run():
        await assert_manager_free_ticket_quota(db, 1, cashier)
        db.scalar.assert_not_called()

    asyncio.run(_run())
