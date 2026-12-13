"""İctimai imtahan nəticəsi sorğusu (yalnız FIN)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class PublicResultLookupIn(BaseModel):
    fin_code: str = Field(..., min_length=7, max_length=7)
    student_number: str | None = Field(default=None, max_length=64)

    @field_validator("fin_code")
    @classmethod
    def fin_ok(cls, v: str) -> str:
        s = (v or "").strip().upper()
        if len(s) != 7 or not s.isalnum():
            raise ValueError("FIN kodu 7 simvol olmalıdır")
        return s

    @field_validator("student_number")
    @classmethod
    def sn_ok(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None


class PublicResultItemOut(BaseModel):
    exam_id: int
    exam_title: str
    exam_scope_label: str
    score: float | None = None
    max_score: float | None = None
    percent: float | None = None
    status: str
    processed_at: datetime | None = None


class PublicResultLookupOut(BaseModel):
    student_name: str
    student_number: str
    results: list[PublicResultItemOut] = Field(default_factory=list)
