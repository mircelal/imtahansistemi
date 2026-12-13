"""Xəbər / elan / reklam schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

ContentKindLiteral = Literal["blog", "announcement", "promo"]


class ContentPostOut(ORMModel):
    id: int
    kind: str
    title: str
    summary: str | None = None
    body: str = ""
    cover_image_url: str | None = None
    cta_label: str | None = None
    cta_url: str | None = None
    badge: str | None = None
    is_published: bool
    is_pinned: bool
    sort_order: int
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None
    likes_count: int = 0
    comments_count: int = 0
    liked_by_me: bool = False


class ContentPostCreate(BaseModel):
    kind: ContentKindLiteral = "blog"
    title: str = Field(min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=512)
    body: str = ""
    cover_image_url: str | None = Field(default=None, max_length=1024)
    cta_label: str | None = Field(default=None, max_length=64)
    cta_url: str | None = Field(default=None, max_length=1024)
    badge: str | None = Field(default=None, max_length=64)
    is_published: bool = False
    is_pinned: bool = False
    sort_order: int = 0
    send_push: bool | None = Field(
        default=None,
        description="Yayımlananda şagirdlərə push; None → blog/elan true, promo false",
    )


class ContentPostUpdate(BaseModel):
    kind: ContentKindLiteral | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = None
    body: str | None = None
    cover_image_url: str | None = None
    cta_label: str | None = None
    cta_url: str | None = None
    badge: str | None = None
    is_published: bool | None = None
    is_pinned: bool | None = None
    sort_order: int | None = None
    send_push: bool | None = None


class HomeFeedOut(BaseModel):
    announcements: list[ContentPostOut]
    promos: list[ContentPostOut]
    posts: list[ContentPostOut]


class ContentCommentOut(BaseModel):
    id: int
    post_id: int
    user_id: int
    author_name: str
    body: str
    created_at: datetime
    is_mine: bool = False
    parent_id: int | None = None
    parent_author_name: str | None = None
    reply_count: int = 0


class ContentCommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    parent_id: int | None = Field(default=None, description="Cavab verilən şərh ID")


class ContentLikeOut(BaseModel):
    likes_count: int
    liked_by_me: bool
