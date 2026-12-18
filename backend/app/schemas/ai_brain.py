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
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainMaterialUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    grade_level: int | None = None
    subject_name: str | None = Field(default=None, max_length=128)
    material_date: str | None = Field(default=None, max_length=32)
    notes: str | None = None


class AiBrainTopicOut(BaseModel):
    id: int
    exam_kind: str
    grade_level: int | None = None
    subject_name: str
    topic_title: str
    subtopic_title: str | None = None
    sort_order: int = 0
    source: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AiBrainTopicCreate(BaseModel):
    exam_kind: str
    grade_level: int | None = None
    subject_name: str = Field(min_length=1, max_length=128)
    topic_title: str = Field(min_length=1, max_length=512)
    subtopic_title: str | None = Field(default=None, max_length=512)
    sort_order: int = 0


class AiBrainTopicUpdate(BaseModel):
    grade_level: int | None = None
    subject_name: str | None = Field(default=None, max_length=128)
    topic_title: str | None = Field(default=None, max_length=512)
    subtopic_title: str | None = Field(default=None, max_length=512)
    sort_order: int | None = None


class AiBrainTopicImportResult(BaseModel):
    imported: int
    skipped: int = 0
    message: str = ""

