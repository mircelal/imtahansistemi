"""N3: şagird marketplace DTO."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class MarketplaceCourseOut(BaseModel):
    course_id: int
    course_name: str
    address: str | None = None
    phone: str | None = None
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    active_listing_count: int = 0
    latitude: float | None = None
    longitude: float | None = None


class MarketplaceCourseDetailOut(BaseModel):
    course_id: int
    course_name: str
    address: str | None = None
    phone: str | None = None
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None


class MarketplaceListingOut(BaseModel):
    listing_id: int
    course_id: int
    course_name: str
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    catalog_item_id: int | None = None
    exam_id: int
    exam_title: str
    session_id: int
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int
    scheduled_at: datetime | None = None
    venue: str | None = None
    city: str | None = None
    price_amount: float
    currency: str
    price_source: str
    application_status: str | None = None


class MarketplaceCompareOut(BaseModel):
    listing_id: int
    course_id: int
    course_name: str
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    exam_id: int
    price_amount: float
    currency: str
    price_source: str
    application_status: str | None = None
    is_current: bool = False
