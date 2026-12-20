from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.entities import QuestionDifficulty, QuestionType
from app.schemas.common import ORMModel


class QuestionCreate(BaseModel):
    order_index: int = Field(ge=1, le=500)
    qtype: QuestionType = QuestionType.MCQ
    stem: str = Field(default="", max_length=100_000)
    options: dict[str, Any] | list[Any] | None = None
    points: float = Field(default=1.0, ge=0)
    metadata: dict[str, Any] | None = None
    subject_id: int | None = None
    difficulty: QuestionDifficulty | None = None
    explanation_text: str | None = Field(default=None, max_length=100_000)
    explanation_audio_url: str | None = Field(default=None, max_length=512)
    explanation_video_url: str | None = Field(default=None, max_length=512)


class QuestionUpdate(BaseModel):
    order_index: int | None = Field(default=None, ge=1, le=500)
    qtype: QuestionType | None = None
    stem: str | None = Field(default=None, max_length=100_000)
    options: dict[str, Any] | list[Any] | None = None
    points: float | None = Field(default=None, ge=0)
    metadata: dict[str, Any] | None = None
    subject_id: int | None = None
    difficulty: QuestionDifficulty | None = None
    explanation_text: str | None = Field(default=None, max_length=100_000)
    explanation_audio_url: str | None = Field(default=None, max_length=512)
    explanation_video_url: str | None = Field(default=None, max_length=512)


class QuestionOut(ORMModel):
    id: int
    exam_id: int
    bank_question_id: int | None = None
    subject_id: int | None = None
    subject_name: str | None = None
    subject_short_code: str | None = None
    difficulty: str | None = None
    order_index: int
    qtype: QuestionType
    stem: str
    options: dict[str, Any] | list[Any] | None
    points: float
    explanation_text: str | None = None
    explanation_audio_url: str | None = None
    explanation_video_url: str | None = None
    metadata_json: dict[str, Any]
    created_at: datetime


class QuestionImportResult(BaseModel):
    imported: int
    skipped: int = 0


class OnlineBookletImportResult(BaseModel):
    created: int
    updated: int
    warnings: list[str] = []
