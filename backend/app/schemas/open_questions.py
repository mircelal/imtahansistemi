"""Açıq suallar modulu (M1–M4) Pydantic sxemləri."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class OpenQuestionAccessOut(BaseModel):
    is_admin: bool = False
    is_manager: bool = False
    is_operator: bool = False
    is_marker: bool = False
    can_view_courses: bool = False
    can_assign_tasks: bool = False
    can_manage_markers: bool = False
    can_approve_results: bool = False
    can_view_finance: bool = False
    can_pay_markers: bool = False
    allowed_course_ids: list[int] = Field(default_factory=list)
    allowed_subjects: list[str] = Field(default_factory=list)


class OpenQuestionDashboardActivity(BaseModel):
    exam_id: int
    exam_title: str
    course_name: str
    total: int
    graded: int
    pending: int
    status: str


class OpenQuestionDashboardOut(BaseModel):
    total_questions: int = 0
    in_progress_questions: int = 0
    awaiting_approval_questions: int = 0
    completed_questions: int = 0
    ai_graded_count: int = 0
    marker_graded_count: int = 0
    active_markers_count: int = 0
    active_operators_count: int = 0
    exams_with_open_questions: int = 0
    pending_wallet_azn: float = 0.0
    approved_unpaid_azn: float = 0.0
    paid_total_azn: float = 0.0
    recent_exams: list[OpenQuestionDashboardActivity] = Field(default_factory=list)


class OpenQuestionCourseOut(BaseModel):
    course_id: int
    course_name: str
    exams_count: int = 0
    total_items: int = 0
    graded_items: int = 0
    pending_items: int = 0


class ExamAssignedMarkerBrief(BaseModel):
    user_id: int
    full_name: str
    subjects: list[str] = Field(default_factory=list)


class OpenQuestionCourseExamOut(BaseModel):
    exam_id: int
    title: str
    grade_level: int | None = None
    open_question_count: int = 0
    total_items: int = 0
    graded_items: int = 0
    pending_items: int = 0
    doubtful_items: int = 0
    grading_mode: str = "unassigned"
    essay_grading_status: str = "not_required"
    assigned_markers: list[ExamAssignedMarkerBrief] = Field(default_factory=list)


class ConfigureExamGradingIn(BaseModel):
    mode: Literal["ai", "marker", "mixed"]
    marker_user_ids: list[int] = Field(default_factory=list)
    run_ai_now: bool = True


class ConfigureExamGradingOut(BaseModel):
    exam_id: int
    mode: str
    assigned_markers_count: int = 0
    tasks_synced: int = 0
    ai_graded_count: int = 0
    message: str = ""


class MarkerProfileOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    email: str
    phone: str | None = None
    subjects: list[str] = Field(default_factory=list)
    grades: list[int] = Field(default_factory=list)
    default_rate_azn: float = 0.03
    subject_rates: dict[str, float] = Field(default_factory=dict)
    daily_limit: int = 200
    is_active: bool = True
    notes: str | None = None
    graded_count: int = 0
    pending_count: int = 0
    pending_balance_azn: float = 0.0
    approved_balance_azn: float = 0.0
    paid_total_azn: float = 0.0
    created_at: datetime | None = None


class MarkerProfileCreateIn(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)
    subjects: list[str] = Field(default_factory=list)
    grades: list[int] = Field(default_factory=list)
    default_rate_azn: float = Field(default=0.03, ge=0.0, le=1000.0)
    subject_rates: dict[str, float] = Field(default_factory=dict)
    daily_limit: int = Field(default=200, ge=1, le=50000)
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=500)


class MarkerProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, min_length=4, max_length=128)
    subjects: list[str] | None = None
    grades: list[int] | None = None
    default_rate_azn: float | None = Field(default=None, ge=0.0, le=1000.0)
    subject_rates: dict[str, float] | None = None
    daily_limit: int | None = Field(default=None, ge=1, le=50000)
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=500)


class EssayOperatorOut(BaseModel):
    id: int
    user_id: int
    full_name: str
    email: str
    phone: str | None = None
    course_ids: list[int] = Field(default_factory=list)
    subjects: list[str] = Field(default_factory=list)
    can_view_courses: bool = True
    can_assign_tasks: bool = True
    can_manage_markers: bool = False
    can_approve_results: bool = False
    can_view_finance: bool = False
    can_pay_markers: bool = False
    is_active: bool = True
    created_at: datetime | None = None


class EssayOperatorCreateIn(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)
    course_ids: list[int] = Field(default_factory=list)
    subjects: list[str] = Field(default_factory=list)
    can_view_courses: bool = True
    can_assign_tasks: bool = True
    can_manage_markers: bool = False
    can_approve_results: bool = False
    can_view_finance: bool = False
    can_pay_markers: bool = False
    is_active: bool = True


class EssayOperatorUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    password: str | None = Field(default=None, min_length=4, max_length=128)
    course_ids: list[int] | None = None
    subjects: list[str] | None = None
    can_view_courses: bool | None = None
    can_assign_tasks: bool | None = None
    can_manage_markers: bool | None = None
    can_approve_results: bool | None = None
    can_view_finance: bool | None = None
    can_pay_markers: bool | None = None
    is_active: bool | None = None
