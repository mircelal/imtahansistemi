from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AnswerSheetStockBrief(BaseModel):
    id: int
    name: str
    stock_uuid: str
    max_question_count: int


class StockKindsBody(BaseModel):
    kind_runs: list[dict[str, Any]] = Field(default_factory=list)
    question_count: int = Field(default=0, ge=0, le=200)
    session_id: int | None = Field(default=None, description="Boşdursa kart bütün sessiyalarda keçərlidir")


class CatalogCardPdfBody(BaseModel):
    card_name: str = Field(min_length=1, max_length=255)
    kind_runs: list[dict[str, Any]] = Field(default_factory=list)
    question_count: int = Field(default=0, ge=0, le=200)
    session_id: int | None = None
    header_title: str | None = Field(default=None, max_length=120)
    header_subtitle: str | None = Field(default=None, max_length=120)


class AnswerSheetStockCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    course_id: int | None = Field(
        default=None,
        description="None — ümumi stok (yalnız administrator)",
    )
    layout_preset_id: int | None = None
    template_config: dict[str, Any] | None = None
    max_question_count: int = Field(ge=1, le=200)


class AnswerSheetStockOut(BaseModel):
    id: int
    stock_uuid: str
    name: str
    description: str | None
    course_id: int | None
    layout_preset_id: int | None
    template_config: dict[str, Any]
    pdf_path: str | None
    max_question_count: int
    options_per_question: int
    columns_count: int
    paper_size: str
    sheet_format: str
    is_active: bool
    published_at: datetime
    created_at: datetime
    exams_linked_count: int = 0

    class Config:
        from_attributes = True


class AnswerSheetStockUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    is_active: bool | None = None
