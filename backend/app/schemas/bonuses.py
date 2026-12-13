from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.entities import (
    BonusAwardStatus,
    BonusRewardType,
    BonusTriggerType,
)


class BonusRewardCreate(BaseModel):
    course_id: int | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=20_000)
    reward_type: BonusRewardType
    payload: dict[str, Any] | None = None
    image_url: str | None = Field(default=None, max_length=512)
    is_active: bool = True
    stock_limit: int | None = Field(default=None, ge=0)


class BonusRewardUpdate(BaseModel):
    course_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=20_000)
    reward_type: BonusRewardType | None = None
    payload: dict[str, Any] | None = None
    image_url: str | None = Field(default=None, max_length=512)
    is_active: bool | None = None
    stock_limit: int | None = Field(default=None, ge=0)


class BonusRewardOut(BaseModel):
    id: int
    course_id: int | None = None
    title: str
    description: str | None = None
    reward_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    image_url: str | None = None
    is_active: bool
    stock_limit: int | None = None
    created_by_id: int | None = None
    created_at: datetime
    awarded_count: int = 0


class BonusRuleCreate(BaseModel):
    reward_id: int = Field(ge=1)
    course_id: int | None = None
    name: str = Field(min_length=1, max_length=255)
    is_active: bool = True
    trigger_type: BonusTriggerType
    conditions: dict[str, Any] | None = None


class BonusRuleUpdate(BaseModel):
    reward_id: int | None = Field(default=None, ge=1)
    course_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    trigger_type: BonusTriggerType | None = None
    conditions: dict[str, Any] | None = None


class BonusRuleOut(BaseModel):
    id: int
    reward_id: int
    course_id: int | None = None
    name: str
    is_active: bool
    trigger_type: str
    conditions: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    reward_title: str | None = None


class ManualAwardCreate(BaseModel):
    student_id: int = Field(ge=1)
    reward_id: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=2000)
    exam_id: int | None = None


class StudentBonusAwardOut(BaseModel):
    id: int
    student_id: int
    reward_id: int
    rule_id: int | None = None
    source: str
    status: str
    awarded_by_id: int | None = None
    note: str | None = None
    fulfillment: dict[str, Any] = Field(default_factory=dict)
    exam_id: int | None = None
    created_at: datetime
    claimed_at: datetime | None = None
    reward_title: str | None = None
    reward_type: str | None = None
    reward_description: str | None = None
    reward_payload: dict[str, Any] = Field(default_factory=dict)
    reward_image_url: str | None = None


class AwardStatusUpdate(BaseModel):
    status: BonusAwardStatus
