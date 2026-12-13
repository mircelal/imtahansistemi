"""AI ilə sual generasiyası — draft və commit DTO-ları."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.entities import QuestionDifficulty, QuestionType
from app.schemas.question_bank import BankQuestionOut


SourceType = Literal["prompt", "text", "pdf", "image"]


class AiGeneratedDraft(BaseModel):
    """AI-dan gələn, hələ DB-yə yazılmamış sual."""

    qtype: QuestionType = QuestionType.MCQ
    difficulty: str = QuestionDifficulty.MEDIUM.value
    stem: str = ""
    options: dict[str, Any] | None = None
    points: float = 1.0
    explanation_text: str | None = None
    metadata: dict[str, Any] | None = None


class AiGenerateResult(BaseModel):
    questions: list[AiGeneratedDraft] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_excerpt: str | None = None
    dim_model: str | None = None
    dim_subject: str | None = None
    dim_block: str | None = None


class AiCommitItem(BaseModel):
    qtype: QuestionType = QuestionType.MCQ
    difficulty: QuestionDifficulty | str | None = QuestionDifficulty.MEDIUM
    stem: str = Field(default="", max_length=100_000)
    options: dict[str, Any] | list[Any] | None = None
    points: float = Field(default=1.0, ge=0)
    explanation_text: str | None = Field(default=None, max_length=100_000)
    metadata: dict[str, Any] | None = None


class AiCommitRequest(BaseModel):
    questions: list[AiCommitItem] = Field(min_length=1, max_length=20)
    subject_id: int | None = None
    exam_id: int | None = Field(default=None, ge=1)
    start_order_index: int | None = Field(default=None, ge=1, le=500)


class AiCommitResult(BaseModel):
    bank_created: int = 0
    exam_imported: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)
    bank_questions: list[BankQuestionOut] = Field(default_factory=list)
