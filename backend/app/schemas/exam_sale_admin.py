"""N4: admin B2C imtahan satış monitorinqi — gəlir/ödəniş deyil."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExamSaleAdminStatsOut(BaseModel):
    active_listings: int = 0
    selling_courses: int = 0
    applications_total: int = 0
    confirmed_participants: int = 0
    pending_applications: int = 0
    rejected_applications: int = 0
    cancelled_applications: int = 0
    source: str = "course_exam_b2c"


class ExamSaleAdminGradePriceOut(BaseModel):
    grade_level: int
    price_amount: float
    resolved_price_amount: float


class ExamSaleAdminListingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    listing_id: int
    course_id: int
    course_name: str | None = None
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    catalog_item_id: int | None = None
    exam_id: int | None = None
    exam_title: str | None = None
    session_id: int
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int | None = None
    default_price_amount: float
    currency: str = "AZN"
    is_active: bool
    entitlement_valid: bool
    grade_prices: list[ExamSaleAdminGradePriceOut] = Field(default_factory=list)
    created_by_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ExamSaleAdminApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    course_id: int
    course_name: str | None = None
    region_id: int | None = None
    region_name: str | None = None
    area_id: int | None = None
    area_name: str | None = None
    exam_id: int
    exam_title: str | None = None
    session_id: int | None = None
    session_title: str | None = None
    student_id: int
    student_full_name: str
    fin_code: str | None = None
    grade_level: int
    price_amount: float
    currency: str = "AZN"
    status: str
    reject_reason: str | None = None
    cancel_reason: str | None = None
    ticket_id: int | None = None
    ticket_order_id: int | None = None
    confirmed_at: datetime | None = None
    confirmed_by_id: int | None = None
    confirmed_by_name: str | None = None
    rejected_at: datetime | None = None
    rejected_by_id: int | None = None
    rejected_by_name: str | None = None
    cancelled_at: datetime | None = None
    cancelled_by_id: int | None = None
    cancelled_by_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    source: str = "course_exam_b2c"
