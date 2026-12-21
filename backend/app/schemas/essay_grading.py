from datetime import datetime

from pydantic import BaseModel, Field


class GraderBriefOut(BaseModel):
    assignment_id: int
    teacher_id: int
    full_name: str
    email: str
    assigned_at: datetime | None = None


class ExamGradersPutIn(BaseModel):
    teacher_ids: list[int] = Field(default_factory=list)


class GradingCountsOut(BaseModel):
    total: int = 0
    graded: int = 0
    pending: int = 0
    doubtful: int = 0


class ExamGradingSummaryOut(BaseModel):
    exam_id: int
    exam_title: str
    essay_grading_status: str
    essay_results_submitted_at: datetime | None = None
    essay_results_submitted_by: int | None = None
    graders: list[GraderBriefOut] = Field(default_factory=list)
    counts: GradingCountsOut = Field(default_factory=GradingCountsOut)
    can_submit: bool = False
    can_reopen: bool = False


class GradingQueueExamOut(BaseModel):
    exam_id: int
    title: str
    course_id: int | None = None
    delivery_mode: str | None = None
    essay_grading_status: str
    essay_results_submitted_at: datetime | None = None
    assigned_at: datetime | None = None
    counts: GradingCountsOut = Field(default_factory=GradingCountsOut)


class GradeItemSaveIn(BaseModel):
    awarded_points: float = Field(..., ge=0)
    notes: str | None = Field(default=None, max_length=4000)


class GradingItemOut(BaseModel):
    item_id: str
    source: str
    exam_id: int
    question_id: int
    question_number: int
    stem: str
    rubric: str | None = None
    model_answer: str | None = None
    max_points: float
    scale: int | None = None
    student_id: int | None = None
    student_name: str
    student_number: str | None = None
    student_answer: str | None = None
    has_crop: bool = False
    crop_url: str | None = None
    awarded_points: float | None = None
    notes: str | None = None
    graded_at: datetime | None = None
    graded_by: int | None = None
    is_graded: bool = False
    ai_status: str | None = None
    ai_confidence: float | None = None
    ai_reason: str | None = None
    ai_suggested_points: float | None = None
    ai_ocr_text: str | None = None
    prev_item_id: str | None = None
    next_item_id: str | None = None


class GradingItemsListOut(BaseModel):
    exam_id: int
    exam_title: str
    essay_grading_status: str
    counts: GradingCountsOut
    items: list[GradingItemOut]
    can_submit: bool = False


class EssaySubmitOut(BaseModel):
    exam_id: int
    essay_grading_status: str
    essay_results_submitted_at: datetime | None = None
    counts: GradingCountsOut
