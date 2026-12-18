"""Kurs PDF kitabça satışı — M2 DTO."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BookletCatalogItemOut(BaseModel):
    id: int
    session_id: int
    exam_id: int
    exam_type_slug: str
    grade_level: int
    language_section: str | None = None
    title: str
    object_key: str
    is_published: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class BookletCourseOfferOut(BaseModel):
    id: int
    catalog_item_id: int
    course_id: int
    price_amount: float
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class BookletCourseOfferUpsert(BaseModel):
    catalog_item_id: int
    course_id: int
    price_amount: float = Field(ge=0)
    currency: str = Field(default="AZN", max_length=8)
    is_active: bool = True


class BookletCourseOfferPatch(BaseModel):
    price_amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    is_active: bool | None = None


class BookletCatalogPublishPatch(BaseModel):
    is_published: bool


class BookletOrderCreate(BaseModel):
    course_id: int
    offer_id: int


class BookletOrderConfirm(BaseModel):
    """Boş = avtomatik free/wallet; admin_grant yalnız admin."""

    payment_method: str | None = None


class BookletAdminGrant(BaseModel):
    course_id: int
    catalog_item_id: int


class BookletOrderOut(BaseModel):
    id: int
    course_id: int
    catalog_item_id: int
    offer_id: int | None
    unit_price_amount: float
    currency: str
    status: str
    payment_method: str | None
    created_by_id: int | None
    confirmed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BookletEntitlementOut(BaseModel):
    id: int
    course_id: int
    catalog_item_id: int
    order_id: int
    acquired_at: datetime

    model_config = {"from_attributes": True}


class BookletConfirmResult(BaseModel):
    order: BookletOrderOut
    entitlement: BookletEntitlementOut
