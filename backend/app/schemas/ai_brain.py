from datetime import datetime

from pydantic import BaseModel, Field


class AiBrainMaterialOut(BaseModel):
    id: int
    exam_kind: str
    monitor_variant: str | None = None
    title: str
    grade_level: int | None = None
    subject_name: str | None = None
    material_date: str | None = None
    notes: str | None = None
    original_filename: str
    content_type: str | None = None
    byte_size: int
    status: str
    status_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainMaterialUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    grade_level: int | None = None
    subject_name: str | None = Field(default=None, max_length=128)
    material_date: str | None = Field(default=None, max_length=32)
    notes: str | None = None
