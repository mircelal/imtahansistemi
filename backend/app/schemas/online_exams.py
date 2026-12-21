from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class OnlineAccessOut(BaseModel):
    exam_id: int
    title: str
    description: str | None = None
    delivery_mode: str
    is_free: bool
    price_amount: float
    currency: str = "AZN"
    scheduled_at: datetime | None = None
    ends_at: datetime | None = None
    duration_minutes: int | None = None
    max_leave_count: int | None = None
    timing_mode: str = "sync"
    max_attempts: int = 1
    attempts_used: int = 0
    attempts_left: int = 1
    navigation_mode: str = "free"
    results_policy: str = "immediate"
    results_available: bool = False
    shuffle_questions: bool = False
    shuffle_options: bool = False
    question_pool_size: int | None = None
    server_now: datetime
    window_phase: str  # before | open | after
    entitled: bool
    entitlement_reason: str | None = None
    # free | list_price | ticket
    payment_path: str = "free"
    has_paid_tickets: bool = False
    attempt_id: int | None = None
    attempt_status: str | None = None
    attempt_no: int | None = None
    question_count: int = 0
    can_start: bool = False
    can_resume: bool = False
    can_view_result: bool = False
    ready_for_start: bool = True
    ready_message: str | None = None


class OnlineQuestionOut(BaseModel):
    id: int
    order_index: int
    display_no: int = 1
    qtype: str
    stem: str
    options: dict | list | None = None
    points: float = 1.0
    multi: bool = False


class OnlineReviewQuestionOut(BaseModel):
    question_id: int
    display_no: int = 1
    order_index: int
    qtype: str
    stem: str
    options: dict | list | None = None
    points: float = 1.0
    verdict: str | None = None
    student_answer: str | int | float | bool | None = None
    correct_answer: str | None = None
    awarded: float | None = None
    max: float | None = None
    subject_code: str | None = None
    subject_name: str | None = None
    explanation: dict = Field(default_factory=dict)


class OnlineAttemptOut(BaseModel):
    id: int
    exam_id: int
    attempt_no: int = 1
    status: str
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None = None
    server_now: datetime
    seconds_remaining: int
    leave_count: int = 0
    leave_seconds_total: int = 0
    max_leave_count: int | None = None
    navigation_mode: str = "free"
    close_reason: str | None = None
    answers: dict = Field(default_factory=dict)
    questions: list[OnlineQuestionOut] = Field(default_factory=list)
    review_questions: list[OnlineReviewQuestionOut] = Field(default_factory=list)
    score: float | None = None
    max_score: float | None = None
    score_breakdown: dict = Field(default_factory=dict)
    show_results: bool = False


class SaveAnswersIn(BaseModel):
    answers: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class ProctorEventIn(BaseModel):
    event: str = Field(min_length=1, max_length=64)
    leave_seconds: int | None = Field(default=None, ge=0, le=86400)
    meta: dict | None = None


class HeartbeatIn(BaseModel):
    events: list[ProctorEventIn] = Field(default_factory=list)


class SubmitOut(BaseModel):
    attempt_id: int
    status: str
    score: float | None = None
    max_score: float | None = None
    essay_pending: int = 0
    leave_count: int = 0
    leave_seconds_total: int = 0
    close_reason: str | None = None
    score_breakdown: dict = Field(default_factory=dict)
    show_results: bool = False


class OnlineCheckoutOut(BaseModel):
    enrollment_id: int
    status: str
    checkout_url: str | None = None
    intent_public_id: str | None = None
    driver: str | None = None
    is_free: bool = False


class AdminAttemptListItem(ORMModel):
    id: int
    exam_id: int
    user_id: int
    student_id: int | None = None
    attempt_no: int = 1
    status: str
    started_at: datetime
    deadline_at: datetime
    submitted_at: datetime | None = None
    score: float | None = None
    max_score: float | None = None
    leave_count: int = 0
    leave_seconds_total: int = 0
    close_reason: str | None = None
    essay_pending: int = 0
    buyer_name: str | None = None
    buyer_email: str | None = None


class AdminAttemptDetailOut(AdminAttemptListItem):
    answers: dict = Field(default_factory=dict)
    proctor_events: list = Field(default_factory=list)
    score_breakdown: dict = Field(default_factory=dict)
    questions: list[dict] = Field(default_factory=list)
    essay_grades: list[dict] = Field(default_factory=list)


class GradeEssayIn(BaseModel):
    question_id: int
    awarded_points: float = Field(ge=0)
    notes: str | None = None
