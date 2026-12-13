"""Push / in-app notification schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class NotificationPrefsOut(BaseModel):
    results: bool = True
    news: bool = True
    promos: bool = False
    broadcast: bool = True
    tickets: bool = True


class NotificationPrefsUpdate(BaseModel):
    results: bool | None = None
    news: bool | None = None
    promos: bool | None = None
    broadcast: bool | None = None
    tickets: bool | None = None


class StudentNotificationOut(ORMModel):
    id: int
    kind: str
    title: str
    body: str = ""
    data: dict = Field(default_factory=dict)
    is_read: bool = False
    created_at: datetime


class UnreadCountOut(BaseModel):
    unread_count: int


class DeviceUnregister(BaseModel):
    push_token: str = Field(min_length=8, max_length=512)


class PushCampaignCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(default="", max_length=4000)
    kind: str = Field(default="broadcast", max_length=32)
    data: dict | None = None


class PushCampaignOut(ORMModel):
    id: int
    title: str
    body: str = ""
    kind: str
    audience: str
    status: str
    targeted_count: int = 0
    sent_count: int = 0
    failed_count: int = 0
    data: dict = Field(default_factory=dict)
    created_by_id: int | None = None
    created_at: datetime
    finished_at: datetime | None = None


class PushStatusOut(BaseModel):
    push_enabled: bool
    credentials_loaded: bool
    project_id: str | None = None
    active_devices: int = 0
