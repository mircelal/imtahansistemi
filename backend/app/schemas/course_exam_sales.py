"""N1: kurs imtahan listing və qiymət DTO."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class CourseExamEligibleOut(BaseModel):
    exam_id: int
    catalog_item_id: int | None = None
    entitlement_id: int | None = None
    session_id: int
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int
    language_section: str | None = None
    title: str
    list_price_amount: float = 0
    list_price_currency: str = "AZN"
    has_pdf: bool = False
    listing_id: int | None = None
    listed: bool = False
    starts_at: datetime | None = None


class CourseExamTime(BaseModel):
    starts_at: datetime


class CourseExamGradePriceOut(BaseModel):
    grade_level: int
    price_amount: float
    resolved_price_amount: float


class CourseExamListingOut(BaseModel):
    id: int
    course_id: int
    exam_id: int
    catalog_item_id: int | None = None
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
    has_pdf: bool = False
    grade_prices: list[CourseExamGradePriceOut] = Field(default_factory=list)
    entitlement_valid: bool = True


class CourseExamListingCreate(BaseModel):
    exam_id: int | None = None
    catalog_item_id: int | None = None
    default_price_amount: float = Field(ge=0)
    currency: str = Field(default="AZN", max_length=8)
    is_active: bool = True

    @model_validator(mode="after")
    def need_exam_or_catalog(self):
        if self.exam_id is None and self.catalog_item_id is None:
            raise ValueError("exam_id və ya catalog_item_id lazımdır")
        return self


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


class AdminSaleExamOut(BaseModel):
    exam_id: int
    title: str
    session_id: int | None = None
    session_title: str | None = None
    exam_type_slug: str
    grade_level: int | None = None
    language_section: str | None = None
    has_pdf: bool = False
    b2c_sale_published: bool = False
    b2c_sale_all_courses: bool = False
    course_ids: list[int] = []
    is_active: bool = True


class AdminSalePublishPatch(BaseModel):
    published: bool
    all_courses: bool = False
    course_ids: list[int] = []
