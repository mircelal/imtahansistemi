"""N4: admin B2C imtahan satış monitorinqi. N1/N2 CRUD təkrarlanmır."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import require_admin
from app.models.entities import User
from app.schemas.exam_sale_admin import (
    ExamSaleAdminApplicationOut,
    ExamSaleAdminListingOut,
    ExamSaleAdminStatsOut,
)
from app.services import exam_sale_admin_monitor as mon

router = APIRouter(prefix="/api/admin/course-exam-sales", tags=["admin-course-exam-sales"])


def _require_flag() -> None:
    if not get_settings().course_exam_b2c_sales_enabled:
        raise HTTPException(status_code=404, detail="Kurs imtahan satışı aktiv deyil")


@router.get("/stats", response_model=ExamSaleAdminStatsOut)
async def admin_exam_sale_stats(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    _require_flag()
    return ExamSaleAdminStatsOut(**(await mon.admin_b2c_stats(db)))


@router.get("/listings", response_model=list[ExamSaleAdminListingOut])
async def admin_exam_sale_listings(
    course_id: int | None = Query(None),
    session_id: int | None = Query(None),
    exam_id: int | None = Query(None),
    region_id: int | None = Query(None),
    area_id: int | None = Query(None),
    exam_type_slug: str | None = Query(None),
    grade_level: int | None = Query(None),
    is_active: bool | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    _require_flag()
    rows = await mon.admin_list_listings(
        db,
        course_id=course_id,
        session_id=session_id,
        exam_id=exam_id,
        region_id=region_id,
        area_id=area_id,
        exam_type_slug=exam_type_slug,
        grade_level=grade_level,
        is_active=is_active,
        q=q,
        limit=limit,
    )
    return [ExamSaleAdminListingOut(**r) for r in rows]


@router.get("/applications", response_model=list[ExamSaleAdminApplicationOut])
async def admin_exam_sale_applications(
    status: str | None = Query(None),
    course_id: int | None = Query(None),
    exam_id: int | None = Query(None),
    session_id: int | None = Query(None),
    region_id: int | None = Query(None),
    area_id: int | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    q: str | None = Query(None),
    include_fin: bool = Query(False),
    limit: int = Query(200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
):
    _require_flag()
    rows = await mon.admin_list_applications(
        db,
        status=status,
        course_id=course_id,
        exam_id=exam_id,
        session_id=session_id,
        region_id=region_id,
        area_id=area_id,
        date_from=date_from,
        date_to=date_to,
        q=q,
        include_fin=include_fin,
        limit=limit,
    )
    return [ExamSaleAdminApplicationOut(**r) for r in rows]
