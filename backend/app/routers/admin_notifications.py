"""Admin push broadcast + FCM status."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import PushCampaign, StudentDevice, User
from app.schemas.notifications import PushCampaignCreate, PushCampaignOut, PushStatusOut
from app.services.fcm import credentials_available
from app.services.notify import enqueue_broadcast

router = APIRouter(prefix="/api/admin/notifications", tags=["admin-notifications"])

_FCM_PLATFORMS = ("ios", "android")


@router.get("/status", response_model=PushStatusOut)
async def push_status(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    n = await db.scalar(
        select(func.count()).select_from(StudentDevice).where(
            StudentDevice.is_active.is_(True),
            StudentDevice.platform.in_(_FCM_PLATFORMS),
        )
    )
    return PushStatusOut(
        push_enabled=bool(settings.push_enabled),
        credentials_loaded=credentials_available(),
        project_id=(settings.firebase_project_id or None),
        active_devices=int(n or 0),
    )


@router.get("/campaigns", response_model=list[PushCampaignOut])
async def list_campaigns(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=40, ge=1, le=100),
):
    rows = list(
        (
            await db.scalars(
                select(PushCampaign).order_by(PushCampaign.id.desc()).limit(limit)
            )
        ).all()
    )
    return [PushCampaignOut.model_validate(r) for r in rows]


@router.post("/broadcast", response_model=PushCampaignOut)
async def create_broadcast(
    payload: PushCampaignCreate,
    user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Başlıq boş ola bilməz")

    since = datetime.utcnow() - timedelta(hours=1)
    recent = await db.scalar(
        select(func.count()).select_from(PushCampaign).where(
            PushCampaign.created_by_id == user.id,
            PushCampaign.created_at >= since,
        )
    )
    if int(recent or 0) >= 10:
        raise HTTPException(
            status_code=429,
            detail="Saatda maksimum 10 elan göndərə bilərsiniz",
        )

    camp = PushCampaign(
        title=title,
        body=(payload.body or "").strip(),
        kind=(payload.kind or "broadcast").strip()[:32] or "broadcast",
        audience="pref_filter",
        status="pending",
        data=payload.data or {},
        created_by_id=user.id,
        created_at=datetime.utcnow(),
    )
    db.add(camp)
    await db.commit()
    await db.refresh(camp)
    enqueue_broadcast(camp.id)
    return PushCampaignOut.model_validate(camp)
