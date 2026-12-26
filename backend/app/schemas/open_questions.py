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


class EssayTaskItemOut(BaseModel):
    id: int
    exam_id: int
    exam_title: str
    course_id: int | None = None
    course_name: str = "Platforma"
    item_id: str
    subject_name: str | None = None
    grade_level: int | None = None
    question_number: int
    grading_mode: str
    distribution_mode: str
    marker_user_id: int | None = None
    marker_name: str | None = None
    status: str
    rate_azn: float = 0.03
    marker_points: float | None = None
    ai_points: float | None = None
    approved_points: float | None = None
    assigned_at: datetime | None = None
    graded_at: datetime | None = None


class DistributeTasksIn(BaseModel):
    exam_id: int
    distribution_mode: Literal["manual", "auto", "mixed"] = "auto"
    grading_mode: Literal["marker", "mixed", "ai"] = "marker"
    subject_name: str | None = None
    marker_user_ids: list[int] = Field(default_factory=list)
    quantity: int | None = Field(default=None, ge=1, le=50000)


class MarkerAllocationRow(BaseModel):
    marker_user_id: int
    marker_name: str
    assigned_count: int
    rate_azn: float


class DistributeTasksOut(BaseModel):
    exam_id: int
    total_synced: int = 0
    assigned_count: int = 0
    remaining_unassigned: int = 0
    allocations: list[MarkerAllocationRow] = Field(default_factory=list)
    message: str = ""


class ReassignTaskIn(BaseModel):
    marker_user_id: int | None = None
    status: Literal["pending", "assigned", "revision_requested"] | None = None


class AiExamSummaryRow(BaseModel):
    exam_id: int
    exam_title: str
    course_name: str
    total: int = 0
    pending: int = 0
    confirmed: int = 0
    doubtful: int = 0
    mismatch: int = 0
    error: int = 0
    skipped: int = 0


class AiReviewAlertRow(BaseModel):
    exam_id: int
    exam_title: str
    item_id: str
    question_number: int
    student_name: str
    ai_status: str
    ai_confidence: float | None = None
    ai_suggested_points: float | None = None
    max_points: float = 0.0
    ai_reason: str | None = None


class AiOverviewOut(BaseModel):
    total_items: int = 0
    pending: int = 0
    confirmed: int = 0
    doubtful: int = 0
    mismatch: int = 0
    error: int = 0
    skipped: int = 0
    exams: list[AiExamSummaryRow] = Field(default_factory=list)
    alerts: list[AiReviewAlertRow] = Field(default_factory=list)


class RunAiGradingIn(BaseModel):
    retry_errors: bool = False


class RunAiGradingOut(BaseModel):
    exam_id: int
    graded_count: int = 0
    message: str = ""


# ─────────────────────────────────────────────────────────────────────────────
# M3: Marker şəxsi kabineti və anonim sürətli yoxlama
# ─────────────────────────────────────────────────────────────────────────────


class MarkerWalletTxOut(BaseModel):
    id: int
    marker_user_id: int | None = None
    marker_name: str | None = None
    tx_type: str
    amount_azn: float = 0.0
    exam_id: int | None = None
    exam_title: str | None = None
    subject_name: str | None = None
    question_count: int = 1
    rate_azn: float = 0.0
    note: str | None = None
    created_at: datetime


class MarkerNotificationOut(BaseModel):
    id: int
    kind: str
    title: str
    body: str
    exam_id: int | None = None
    task_id: int | None = None
    is_read: bool = False
    created_at: datetime


class MarkerCabinetSummaryOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    is_active: bool = True
    has_profile: bool = False
    subjects: list[str] = Field(default_factory=list)
    grades: list[int] = Field(default_factory=list)
    default_rate_azn: float = 0.03
    subject_rates: dict[str, float] = Field(default_factory=dict)
    daily_limit: int = 200
    assigned_count: int = 0
    pending_count: int = 0
    revision_count: int = 0
    graded_count: int = 0
    approved_count: int = 0
    today_graded_count: int = 0
    pending_balance_azn: float = 0.0
    approved_balance_azn: float = 0.0
    paid_out_azn: float = 0.0
    unread_notifications_count: int = 0
    notifications: list[MarkerNotificationOut] = Field(default_factory=list)
    recent_transactions: list[MarkerWalletTxOut] = Field(default_factory=list)


class MarkerTaskListItemOut(BaseModel):
    task_id: int
    anonymous_code: str
    exam_id: int
    exam_title: str
    course_name: str | None = None
    item_id: str
    source: str
    question_number: int
    subject_name: str | None = None
    grade_level: int | None = None
    status: str
    rate_azn: float = 0.03
    max_points: float = 1.0
    scale: int | None = None
    marker_points: float | None = None
    approved_points: float | None = None
    has_crop: bool = False
    assigned_at: datetime | None = None
    graded_at: datetime | None = None
    review_notes: str | None = None


class MarkerTaskDetailOut(MarkerTaskListItemOut):
    stem: str = ""
    rubric: str | None = None
    model_answer: str | None = None
    student_answer: str | None = None
    notes: str | None = None
    crop_url: str | None = None
    prev_task_id: int | None = None
    next_task_id: int | None = None
    next_pending_task_id: int | None = None


class MarkerGradeTaskIn(BaseModel):
    awarded_points: float = Field(ge=0.0)
    notes: str | None = Field(default=None, max_length=2000)


class MarkerGradeTaskOut(BaseModel):
    task_id: int
    status: str
    awarded_points: float
    rate_azn: float
    pending_balance_azn: float
    next_pending_task_id: int | None = None


# ─────────────────────────────────────────────────────────────────────────────
# M4: Mərkəzi təsdiq, ödənişlər və maliyyə hesabatları
# ─────────────────────────────────────────────────────────────────────────────


class ApprovalQueueItemOut(BaseModel):
    task_id: int
    anonymous_code: str
    exam_id: int
    exam_title: str
    course_id: int | None = None
    course_name: str | None = None
    item_id: str
    source: str
    question_number: int
    subject_name: str | None = None
    grade_level: int | None = None
    student_name: str = ""
    marker_user_id: int | None = None
    marker_name: str | None = None
    grading_mode: str = "marker"
    status: str = "graded"
    max_points: float = 1.0
    scale: int | None = None
    marker_points: float | None = None
    ai_points: float | None = None
    approved_points: float | None = None
    points_diff: float | None = None
    ai_status: str | None = None
    ai_confidence: float | None = None
    ai_reason: str | None = None
    student_answer: str | None = None
    marker_notes: str | None = None
    review_notes: str | None = None
    rate_azn: float = 0.03
    has_crop: bool = False
    graded_at: datetime | None = None
    reviewed_at: datetime | None = None
    reviewed_by_name: str | None = None


class ReviewTaskActionIn(BaseModel):
    action: Literal["approve", "edit_approve", "return_revision", "reject"]
    approved_points: float | None = Field(default=None, ge=0.0)
    review_notes: str | None = Field(default=None, max_length=1000)


class BulkApproveTasksIn(BaseModel):
    task_ids: list[int] = Field(min_length=1, max_length=500)
    review_notes: str | None = Field(default=None, max_length=500)


class BulkApproveTasksOut(BaseModel):
    approved_count: int = 0
    skipped_count: int = 0
    total_credited_azn: float = 0.0
    message: str = ""


class MarkerFinanceRowOut(BaseModel):
    marker_user_id: int
    full_name: str
    email: str
    subjects: list[str] = Field(default_factory=list)
    default_rate_azn: float = 0.03
    graded_count: int = 0
    approved_count: int = 0
    pending_approval_count: int = 0
    pending_balance_azn: float = 0.0
    approved_total_azn: float = 0.0
    paid_out_azn: float = 0.0
    payable_balance_azn: float = 0.0


class FinanceCourseSummaryOut(BaseModel):
    course_id: int | None = None
    course_name: str
    total_tasks: int = 0
    approved_tasks: int = 0
    pending_tasks: int = 0
    total_cost_azn: float = 0.0


class FinanceOverviewOut(BaseModel):
    total_pending_azn: float = 0.0
    total_approved_azn: float = 0.0
    total_paid_azn: float = 0.0
    total_payable_azn: float = 0.0
    markers: list[MarkerFinanceRowOut] = Field(default_factory=list)
    by_course: list[FinanceCourseSummaryOut] = Field(default_factory=list)
    recent_transactions: list[MarkerWalletTxOut] = Field(default_factory=list)


class CreateMarkerPayoutIn(BaseModel):
    marker_user_id: int
    amount_azn: float = Field(gt=0.0)
    note: str | None = Field(default=None, max_length=500)


class CreateMarkerPayoutOut(BaseModel):
    tx_id: int
    marker_user_id: int
    amount_azn: float
    remaining_payable_azn: float
    message: str = ""


class MarkNotificationsReadIn(BaseModel):
    notification_id: int | None = None


class ExamPublishReadinessOut(BaseModel):
    exam_id: int
    exam_title: str
    course_name: str | None = None
    total_tasks: int = 0
    approved_tasks: int = 0
    published_tasks: int = 0
    pending_tasks: int = 0
    essay_grading_status: str = "in_review"
    essay_results_submitted_at: datetime | None = None
    can_publish: bool = False


class PublishExamResultsOut(BaseModel):
    exam_id: int
    published_tasks: int = 0
    essay_grading_status: str = "submitted"
    message: str = ""
