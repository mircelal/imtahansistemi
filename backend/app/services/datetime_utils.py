"""DB TIMESTAMP WITHOUT TIME ZONE və Azərbaycan (Asia/Baku) vaxt köməkçiləri.

DB-də bütün imtahan vaxtları UTC naive saxlanılır.
UI/validasiya Azərbaycan vaxtına (UTC+4, DST yoxdur) əsaslanır.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BAKU_TZ = ZoneInfo("Asia/Baku")
UTC = timezone.utc

# Form göndərilənə qədər kiçik saat sürüşməsi üçün güzəşt
PAST_GRACE = timedelta(minutes=2)


def utc_now_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def as_utc_naive(dt: datetime | None) -> datetime | None:
    """Pydantic/ISO (aware) və ya naive dəyərləri UTC naive-ə çevirir.

    Naive gələrsə UTC kimi qəbul edilir (API artıq ISO-Z göndərir).
    """
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def as_utc_aware(dt: datetime | None) -> datetime | None:
    """Cavabda zona olsun ki, klient UTC vaxtı yerli vaxt kimi oxumasın."""
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


def to_baku(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(BAKU_TZ)


def format_baku(dt: datetime | None, fmt: str = "%d.%m.%Y %H:%M") -> str:
    b = to_baku(dt)
    return b.strftime(fmt) if b else ""
