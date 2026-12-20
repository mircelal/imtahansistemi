"""İmtahan sessiyası (Payız və s.) + sinif uşaq-imtahanları."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel
from app.schemas.exams import ExamListRowOut, ExamOut


class SessionGradeSpec(BaseModel):
    grade_level: int = Field(ge=1, le=11)
    language_section: str = Field(max_length=8)
    # None → session/create default question_count istifadə olunur
    question_count: int | None = Field(default=None, ge=1, le=200)
    exam_category: str | None = Field(default=None, max_length=32)
    scoring_mode: str | None = Field(default=None, max_length=32)
    score_rule_slug: str | None = Field(default=None, max_length=48)
    options_per_question: int | None = Field(default=None, ge=2, le=5)
    use_dim_preset: bool | None = None
    label: str | None = Field(default=None, max_length=64)

    @field_validator("language_section")
    @classmethod
    def lang_ok(cls, v: str) -> str:
        s = (v or "").strip().lower()
        if s not in ("az", "rus"):
            raise ValueError("language_section must be az or rus")
        return s


class ExamSessionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    course_id: int | None = None
    scheduled_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=128)
    region_id: int | None = None
    area_id: int | None = None
    venue_id: int | None = None
    exam_category: str = Field(default="sinif", max_length=32)
    delivery_mode: str = Field(default="in_person", max_length=16)
    list_price_amount: float = Field(ge=0, default=0)
    list_price_currency: str = Field(default="AZN", max_length=8)
    resale_enabled: bool = True
    capacity_matrix: dict = Field(default_factory=dict)
    grades: list[SessionGradeSpec] = Field(default_factory=list, max_length=120)
    use_dim_preset: bool = True
    scoring_mode: str = Field(
        default="manual",
        max_length=32,
        description="manual | buraxilis | monitorinq_iv | monitorinq_vi | monitorinq_4 | monitorinq_6",
    )
    question_count: int = Field(default=100, ge=1, le=200)
    options_per_question: int = Field(default=5, ge=2, le=5)
    columns_count: int = Field(default=4, ge=1, le=6)
    content_mode: str = Field(default="questions", max_length=32)
    answer_sheet_preset_id: int | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=600)


class ExamSessionChildrenAdd(BaseModel):
    grades: list[SessionGradeSpec] = Field(min_length=1, max_length=120)
    use_dim_preset: bool = True
    scoring_mode: str | None = Field(
        default=None,
        max_length=32,
        description="Boşdursa mövcud uşaq imtahanın rejimi götürülür",
    )
    question_count: int | None = Field(default=None, ge=1, le=200)
    options_per_question: int | None = Field(default=None, ge=2, le=5)
    columns_count: int | None = Field(default=None, ge=1, le=6)
    content_mode: str | None = Field(default=None, max_length=32)
    answer_sheet_preset_id: int | None = None


class ExamSessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    scheduled_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=128)
    region_id: int | None = None
    area_id: int | None = None
    venue_id: int | None = None
    exam_category: str | None = Field(default=None, max_length=32)
    delivery_mode: str | None = Field(default=None, max_length=16)
    list_price_amount: float | None = Field(default=None, ge=0)
    list_price_currency: str | None = Field(default=None, max_length=8)
    resale_enabled: bool | None = None
    capacity_matrix: dict | None = None
    is_active: bool | None = None
    # Uşaq imtahanlara tarix/məkan yayımı
    propagate_schedule: bool = False


class ExamSessionOut(ORMModel):
    id: int
    title: str
    description: str | None
    course_id: int | None
    scheduled_at: datetime | None
    ends_at: datetime | None
    venue: str | None
    city: str | None
    region_id: int | None = None
    area_id: int | None = None
    venue_id: int | None = None
    exam_category: str = "sinif"
    delivery_mode: str = "in_person"
    list_price_amount: float = 0
    list_price_currency: str = "AZN"
    resale_enabled: bool = False
    capacity_matrix: dict = Field(default_factory=dict)
    created_by_id: int | None = None
    is_active: bool = True
    created_at: datetime
    children_count: int = 0
    children_ready: int = 0


class ExamSessionDetailOut(ExamSessionOut):
    children: list[ExamListRowOut] = Field(default_factory=list)


class ExamSessionCreateOut(BaseModel):
    session: ExamSessionOut
    children: list[ExamOut]
