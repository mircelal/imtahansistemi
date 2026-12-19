"""N1: kurs imtahan listing və qiymət DTO."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class CourseExamEligibleOut(BaseModel):
    catalog_item_id: int
    entitlement_id: int
    session_id: int
    session_title: str | None = None
    exam_id: int
    exam_type_slug: str
    grade_level: int
    language_section: str | None = None
    title: str
    listing_id: int | None = None
    listed: bool = False


class CourseExamGradePriceOut(BaseModel):
    grade_level: int
    price_amount: float
    resolved_price_amount: float


class CourseExamListingOut(BaseModel):
    id: int
    course_id: int
    catalog_item_id: int
    session_id: int
    exam_type_slug: str
    default_price_amount: float
    currency: str
    is_active: bool
    created_by_id: int | None = None
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    grade_level: int | None = None
    language_section: str | None = None
    session_title: str | None = None
    grade_prices: list[CourseExamGradePriceOut] = Field(default_factory=list)
    entitlement_valid: bool = True


class CourseExamListingCreate(BaseModel):
    catalog_item_id: int
    default_price_amount: float = Field(ge=0)
    currency: str = Field(default="AZN", max_length=8)
    is_active: bool = True


class CourseExamListingPatch(BaseModel):
    default_price_amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    is_active: bool | None = None


class CourseExamGradePriceUpsert(BaseModel):
    price_amount: float = Field(ge=0)


class CourseExamResolvedPriceOut(BaseModel):
    listing_id: int
    course_id: int
    grade_level: int
    price_amount: float
    currency: str
    source: str
