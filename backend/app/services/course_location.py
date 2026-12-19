"""Kurs yerləşməsi: region/area validasiyası. Mövcud data təxmin edilmir."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Area, Course, Region, User, UserRole

LOCATION_FIELDS = frozenset({"region_id", "area_id"})


def assert_can_edit_course_location(user: User) -> None:
    if user.role == UserRole.OPERATOR:
        raise HTTPException(
            status_code=403,
            detail="Yerləşmə məlumatlarını yalnız administrator və ya menecer dəyişə bilər",
        )
    if user.role not in (UserRole.ADMIN, UserRole.MANAGER):
        raise HTTPException(status_code=403, detail="Forbidden")


async def resolve_course_location(
    db: AsyncSession,
    *,
    region_id: int | None,
    area_id: int | None,
) -> tuple[int | None, int | None]:
    """region/area cütlüyünü yoxlayır. Hər ikisi None ola bilər."""
    if region_id is None and area_id is None:
        return None, None
    if region_id is None and area_id is not None:
        raise HTTPException(status_code=400, detail="Ərazi üçün əvvəlcə bölgə seçin")

    region = await db.get(Region, int(region_id))
    if region is None or not region.is_active:
        raise HTTPException(status_code=400, detail="Bölgə tapılmadı")

    if area_id is None:
        return int(region.id), None

    area = await db.get(Area, int(area_id))
    if area is None or not area.is_active:
        raise HTTPException(status_code=400, detail="Ərazi tapılmadı")
    if int(area.region_id) != int(region.id):
        raise HTTPException(status_code=400, detail="Ərazi seçilmiş bölgəyə aid deyil")
    return int(region.id), int(area.id)


async def apply_course_location(
    db: AsyncSession,
    course: Course,
    data: dict,
) -> None:
    """data-da region_id/area_id varsa course üzərinə tətbiq et."""
    if not LOCATION_FIELDS.intersection(data):
        return
    region_id = data["region_id"] if "region_id" in data else course.region_id
    area_id = data["area_id"] if "area_id" in data else course.area_id
    if "region_id" in data and data["region_id"] is None:
        area_id = None
    resolved_r, resolved_a = await resolve_course_location(
        db, region_id=region_id, area_id=area_id
    )
    course.region_id = resolved_r
    course.area_id = resolved_a
    data.pop("region_id", None)
    data.pop("area_id", None)
