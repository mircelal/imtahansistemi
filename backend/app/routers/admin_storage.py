from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import require_admin
from app.models.entities import User
from app.services.scan_storage_cleanup import (
    collect_scan_stats,
    get_retention_settings,
    purge_expired,
    purge_session_ids,
    save_retention_settings,
    sessions_in_month,
)
from app.services.server_storage import collect_capacity_overview

router = APIRouter(prefix="/api/admin", tags=["admin-storage"])


class StorageSettingsOut(BaseModel):
    retention_enabled: bool
    retention_months: int
    default_months: int = 12


class StorageSettingsUpdate(BaseModel):
    retention_enabled: bool = True
    retention_months: int = Field(default=12, ge=0, le=60)


class MonthStatOut(BaseModel):
    year: int
    month: int
    session_count: int
    result_count: int
    bytes_total: int
    object_count: int


class PurgeOut(BaseModel):
    sessions: int
    objects_deleted: int
    bytes_deleted: int
    dry_run: bool = False


class DiskCapacityOut(BaseModel):
    path: str
    total_bytes: int
    used_bytes: int
    free_bytes: int
    used_percent: float


class ObjectStorageOut(BaseModel):
    scans_bytes: int
    scans_objects: int
    other_uploads_bytes: int
    other_uploads_objects: int
    reports_bytes: int
    reports_objects: int
    sheets_bytes: int
    sheets_objects: int
    total_bytes: int
    total_objects: int


class StorageCapacityOut(BaseModel):
    disk: DiskCapacityOut
    object_storage: ObjectStorageOut


@router.get("/storage/capacity", response_model=StorageCapacityOut)
async def storage_capacity(_: User = Depends(require_admin)):
    data = collect_capacity_overview()
    return StorageCapacityOut(
        disk=DiskCapacityOut(**data["disk"]),
        object_storage=ObjectStorageOut(**data["object_storage"]),
    )


@router.get("/settings/storage", response_model=StorageSettingsOut)
async def get_storage_settings(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return StorageSettingsOut(**await get_retention_settings(db))


@router.put("/settings/storage", response_model=StorageSettingsOut)
async def update_storage_settings(
    payload: StorageSettingsUpdate,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    data = await save_retention_settings(
        db,
        retention_enabled=payload.retention_enabled,
        retention_months=payload.retention_months,
    )
    await db.commit()
    return StorageSettingsOut(**data)


@router.get("/storage/scans/stats", response_model=list[MonthStatOut])
async def scan_storage_stats(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    buckets = await collect_scan_stats(db)
    return [
        MonthStatOut(
            year=b.year,
            month=b.month,
            session_count=b.session_count,
            result_count=b.result_count,
            bytes_total=b.bytes_total,
            object_count=b.object_count,
        )
        for b in buckets
    ]


@router.delete("/storage/scans/months/{year}/{month}", response_model=PurgeOut)
async def delete_month_storage(
    year: int,
    month: int,
    confirm: bool = Query(False),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="confirm=true tələb olunur. Bu aydakı skan şəkilləri silinəcək; nəticə balları qalacaq.",
        )
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="Yanlış il/ay")
    ids = await sessions_in_month(db, year, month)
    result = await purge_session_ids(db, ids, dry_run=False, actor_user_id=user.id)
    await db.commit()
    return PurgeOut(
        sessions=result.sessions,
        objects_deleted=result.objects_deleted,
        bytes_deleted=result.bytes_deleted,
        dry_run=False,
    )


@router.delete("/storage/scans/sessions/{session_id}", response_model=PurgeOut)
async def delete_session_storage_api(
    session_id: int,
    confirm: bool = Query(False),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="confirm=true tələb olunur. Bu sessiyanın skan şəkilləri silinəcək; nəticə balları qalacaq.",
        )
    result = await purge_session_ids(db, [session_id], dry_run=False, actor_user_id=user.id)
    await db.commit()
    return PurgeOut(
        sessions=result.sessions,
        objects_deleted=result.objects_deleted,
        bytes_deleted=result.bytes_deleted,
        dry_run=False,
    )


@router.post("/storage/scans/purge-now", response_model=PurgeOut)
async def purge_now(
    dry_run: bool = Query(False),
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await purge_expired(db, dry_run=dry_run, actor_user_id=user.id)
    if not dry_run:
        await db.commit()
    return PurgeOut(
        sessions=result.sessions,
        objects_deleted=result.objects_deleted,
        bytes_deleted=result.bytes_deleted,
        dry_run=result.dry_run,
    )
