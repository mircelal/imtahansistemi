"""N2: B2C müraciət DTO."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ExamSaleApplicationCreate(BaseModel):
    listing_id: int


class ExamSaleApplicationReject(BaseModel):
    reason: str | None = Field(default=None, max_length=512)


class ExamSaleApplicationCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=512)


class ExamSaleApplicationOut(BaseModel):
    id: int
    listing_id: int
    course_id: int
    catalog_item_id: int | None = None
    exam_id: int
    user_id: int
    student_id: int
    student_full_name: str
    fin_code: str | None = None
    grade_level: int
    price_amount: float
    currency: str
    status: str
    reject_reason: str | None = None
    cancel_reason: str | None = None
    ticket_id: int | None = None
    ticket_order_id: int | None = None
    confirmed_at: datetime | None = None
    confirmed_by_id: int | None = None
    rejected_at: datetime | None = None
    rejected_by_id: int | None = None
    cancelled_at: datetime | None = None
    cancelled_by_id: int | None = None
    checked_in_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    listing_title: str | None = None


class ExamSaleParticipantOut(BaseModel):
    application_id: int
    course_id: int
    exam_id: int
    student_id: int
    student_full_name: str
    fin_code: str | None = None
    grade_level: int
    price_amount: float
    currency: str
    ticket_order_id: int | None = None
    confirmed_at: datetime | None = None
    checked_in_at: datetime | None = None
