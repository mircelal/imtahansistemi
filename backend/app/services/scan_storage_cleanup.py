"""Skan foto retention — MinIO təmizliyi; DB balları qalır."""

from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import ScanResult, ScanSession, SystemSetting
from app.services.storage import StorageService

KEY_RETENTION_MONTHS = "scan.retention_months"
KEY_RETENTION_ENABLED = "scan.retention_enabled"
DEFAULT_RETENTION_MONTHS = 12


@dataclass
class MonthBucket:
    year: int
    month: int
    session_count: int
    result_count: int
    bytes_total: int
    object_count: int
    session_ids: list[int]


@dataclass
class PurgeResult:
    sessions: int
    objects_deleted: int
    bytes_deleted: int
    dry_run: bool
    session_ids: list[int]


def scan_prefix(session_id: int) -> str:
    return f"scans/{session_id}/"


def _parse_session_id_from_key(name: str) -> int | None:
    # scans/{id}/...
    parts = name.split("/")
    if len(parts) < 2 or parts[0] != "scans":
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


async def _get_setting(db: AsyncSession, key: str) -> str | None:
    row = await db.get(SystemSetting, key)
    return row.value if row else None


async def _set_setting(db: AsyncSession, key: str, value: str) -> None:
    row = await db.get(SystemSetting, key)
    if row:
        row.value = value
    else:
        db.add(SystemSetting(key=key, value=value))


async def get_retention_settings(db: AsyncSession) -> dict[str, Any]:
    enabled_raw = await _get_setting(db, KEY_RETENTION_ENABLED)
    months_raw = await _get_setting(db, KEY_RETENTION_MONTHS)
    enabled = True if enabled_raw is None else enabled_raw.strip().lower() in {"1", "true", "yes", "on"}
    try:
        months = int(months_raw) if months_raw is not None else DEFAULT_RETENTION_MONTHS
    except ValueError:
        months = DEFAULT_RETENTION_MONTHS
    months = max(0, min(60, months))
    if months == 0:
        enabled = False
    return {
        "retention_enabled": enabled,
        "retention_months": months,
        "default_months": DEFAULT_RETENTION_MONTHS,
    }


async def save_retention_settings(
    db: AsyncSession,
    *,
    retention_enabled: bool,
    retention_months: int,
) -> dict[str, Any]:
    months = max(0, min(60, int(retention_months)))
    enabled = bool(retention_enabled) and months > 0
    await _set_setting(db, KEY_RETENTION_MONTHS, str(months))
    await _set_setting(db, KEY_RETENTION_ENABLED, "true" if enabled else "false")
    return await get_retention_settings(db)


def _subtract_months(dt: datetime, months: int) -> datetime:
    y, m = dt.year, dt.month - months
    while m <= 0:
        m += 12
        y -= 1
    day = min(dt.day, monthrange(y, m)[1])
    return dt.replace(year=y, month=m, day=day)


def retention_cutoff(months: int, *, now: datetime | None = None) -> datetime | None:
    if months <= 0:
        return None
    now = now or datetime.utcnow()
    return _subtract_months(now, months)


def _clear_result_refs_sync(db: Session, session_ids: list[int]) -> int:
    if not session_ids:
        return 0
    res = db.execute(
        update(ScanResult)
        .where(ScanResult.session_id.in_(session_ids))
        .values(image_path="", essay_crops=None)
    )
    return int(res.rowcount or 0)


async def _clear_result_refs(db: AsyncSession, session_ids: list[int]) -> int:
    if not session_ids:
        return 0
    res = await db.execute(
        update(ScanResult)
        .where(ScanResult.session_id.in_(session_ids))
        .values(image_path="", essay_crops=None)
    )
    return int(res.rowcount or 0)


def delete_session_storage(storage: StorageService, bucket: str, session_id: int) -> tuple[int, int]:
    """Returns (objects_deleted, bytes_deleted)."""
    prefix = scan_prefix(session_id)
    objs = storage.list_objects(bucket, prefix)
    bytes_total = sum(o.size for o in objs)
    deleted = storage.delete_prefix(bucket, prefix) if objs else 0
    return deleted, bytes_total


async def purge_session_ids(
    db: AsyncSession,
    session_ids: list[int],
    *,
    dry_run: bool = False,
    actor_user_id: int | None = None,
) -> PurgeResult:
    settings = get_settings()
    storage = StorageService()
    bucket = settings.minio_bucket_uploads
    objects = 0
    bytes_del = 0
    for sid in session_ids:
        if dry_run:
            objs = storage.list_objects(bucket, scan_prefix(sid))
            objects += len(objs)
            bytes_del += sum(o.size for o in objs)
        else:
            d, b = delete_session_storage(storage, bucket, sid)
            objects += d
            bytes_del += b
    if not dry_run and session_ids:
        await _clear_result_refs(db, session_ids)
        try:
            from app.services.audit import write_audit

            await write_audit(
                db,
                action="scan.storage_purge",
                actor_user_id=actor_user_id,
                resource_type="scan_storage",
                meta={
                    "sessions": len(session_ids),
                    "objects_deleted": objects,
                    "bytes_deleted": bytes_del,
                },
            )
        except Exception:
            pass
    return PurgeResult(
        sessions=len(session_ids),
        objects_deleted=objects,
        bytes_deleted=bytes_del,
        dry_run=dry_run,
        session_ids=list(session_ids),
    )


async def sessions_before_cutoff(db: AsyncSession, cutoff: datetime) -> list[int]:
    rows = (
        await db.scalars(select(ScanSession.id).where(ScanSession.created_at < cutoff).order_by(ScanSession.id))
    ).all()
    return list(rows)


async def purge_expired(
    db: AsyncSession,
    *,
    dry_run: bool = False,
    actor_user_id: int | None = None,
) -> PurgeResult:
    cfg = await get_retention_settings(db)
    if not cfg["retention_enabled"] or cfg["retention_months"] <= 0:
        return PurgeResult(sessions=0, objects_deleted=0, bytes_deleted=0, dry_run=dry_run, session_ids=[])
    cutoff = retention_cutoff(cfg["retention_months"])
    assert cutoff is not None
    ids = await sessions_before_cutoff(db, cutoff)
    return await purge_session_ids(db, ids, dry_run=dry_run, actor_user_id=actor_user_id)


async def sessions_in_month(db: AsyncSession, year: int, month: int) -> list[int]:
    start = datetime(year, month, 1)
    last = monthrange(year, month)[1]
    end = datetime(year, month, last, 23, 59, 59, 999999)
    rows = (
        await db.scalars(
            select(ScanSession.id).where(
                ScanSession.created_at >= start,
                ScanSession.created_at <= end,
            )
        )
    ).all()
    return list(rows)


async def collect_scan_stats(db: AsyncSession) -> list[MonthBucket]:
    """Group sessions by year/month and sum MinIO sizes under scans/{id}/."""
    settings = get_settings()
    storage = StorageService()
    bucket = settings.minio_bucket_uploads

    sess_rows = (
        await db.execute(select(ScanSession.id, ScanSession.created_at).order_by(ScanSession.created_at.desc()))
    ).all()
    if not sess_rows:
        return []

    result_counts = dict(
        (
            await db.execute(
                select(ScanResult.session_id, func.count(ScanResult.id)).group_by(ScanResult.session_id)
            )
        ).all()
    )

    # One MinIO walk under scans/
    size_by_session: dict[int, tuple[int, int]] = {}
    for obj in storage.list_objects(bucket, "scans/"):
        sid = _parse_session_id_from_key(obj.name)
        if sid is None:
            continue
        prev_n, prev_b = size_by_session.get(sid, (0, 0))
        size_by_session[sid] = (prev_n + 1, prev_b + obj.size)

    buckets: dict[tuple[int, int], MonthBucket] = {}
    for sid, created in sess_rows:
        if created is None:
            continue
        key = (created.year, created.month)
        obj_n, obj_b = size_by_session.get(sid, (0, 0))
        # Skip months with no remaining storage and no session? Still show sessions for visibility
        if key not in buckets:
            buckets[key] = MonthBucket(
                year=key[0],
                month=key[1],
                session_count=0,
                result_count=0,
                bytes_total=0,
                object_count=0,
                session_ids=[],
            )
        b = buckets[key]
        b.session_count += 1
        b.result_count += int(result_counts.get(sid, 0))
        b.bytes_total += obj_b
        b.object_count += obj_n
        b.session_ids.append(int(sid))

    return sorted(buckets.values(), key=lambda x: (x.year, x.month), reverse=True)


# --- Sync helpers for Celery ---

def get_retention_settings_sync(db: Session) -> dict[str, Any]:
    enabled_row = db.get(SystemSetting, KEY_RETENTION_ENABLED)
    months_row = db.get(SystemSetting, KEY_RETENTION_MONTHS)
    enabled = True if enabled_row is None else (enabled_row.value or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    try:
        months = int(months_row.value) if months_row and months_row.value is not None else DEFAULT_RETENTION_MONTHS
    except ValueError:
        months = DEFAULT_RETENTION_MONTHS
    months = max(0, min(60, months))
    if months == 0:
        enabled = False
    return {"retention_enabled": enabled, "retention_months": months}


def purge_expired_sync() -> dict[str, Any]:
    from app.database_sync import SyncSessionLocal

    db = SyncSessionLocal()
    try:
        cfg = get_retention_settings_sync(db)
        if not cfg["retention_enabled"] or cfg["retention_months"] <= 0:
            return {"sessions": 0, "objects_deleted": 0, "bytes_deleted": 0}
        cutoff = retention_cutoff(cfg["retention_months"])
        assert cutoff is not None
        ids = list(
            db.scalars(select(ScanSession.id).where(ScanSession.created_at < cutoff).order_by(ScanSession.id)).all()
        )
        settings = get_settings()
        storage = StorageService()
        bucket = settings.minio_bucket_uploads
        objects = 0
        bytes_del = 0
        for sid in ids:
            d, b = delete_session_storage(storage, bucket, sid)
            objects += d
            bytes_del += b
        if ids:
            _clear_result_refs_sync(db, ids)
        db.commit()
        return {"sessions": len(ids), "objects_deleted": objects, "bytes_deleted": bytes_del}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
