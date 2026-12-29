import re
from datetime import datetime

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.common import ORMModel

_STUDENT_CODE_RE = re.compile(r"^\d{6}$")


BookletMode = Literal["named", "anonymous", "both"]
BookletEntryMode = Literal["named", "anonymous"]
BookletSection = Literal["az", "rus"]


class CourseCreate(BaseModel):
    name: str
    description: str | None = None
    manager_id: int
    is_active: bool = True
    can_create_own_exams: bool = True
    can_check_answers: bool = True
    can_design_sheets: bool = True
    scan_price_cents: int | None = Field(default=None, ge=0)
    booklet_mode: BookletMode = "anonymous"
    booklet_unit_price: float = Field(default=0.0, ge=0)
    address: str | None = Field(default=None, max_length=512)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    map_url: str | None = Field(default=None, max_length=1024)
    region_id: int | None = None
    area_id: int | None = None


class CourseUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    manager_id: int | None = None
    is_active: bool | None = None
    can_create_own_exams: bool | None = None
    can_check_answers: bool | None = None
    can_design_sheets: bool | None = None
    menu_permissions: list[str] | None = None
    scan_price_cents: int | None = Field(default=None, ge=0)
    booklet_mode: BookletMode | None = None
    booklet_unit_price: float | None = Field(default=None, ge=0)
    address: str | None = Field(default=None, max_length=512)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    map_url: str | None = Field(default=None, max_length=1024)
    region_id: int | None = None
    area_id: int | None = None


class CourseOut(ORMModel):
    id: int
    name: str
    description: str | None
    manager_id: int
    has_logo: bool = False
    created_at: datetime
    is_active: bool
    can_create_own_exams: bool = True
    can_check_answers: bool = True
    can_design_sheets: bool = True
    menu_permissions: list[str] = Field(default_factory=list)
    scan_price_cents: int | None = None
    booklet_mode: BookletMode = "anonymous"
    booklet_unit_price: float = 0.0
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    map_url: str | None = None
    region_id: int | None = None
    area_id: int | None = None


class CourseSetupManagerNew(BaseModel):
    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    phone: str | None = Field(default=None, max_length=64)


class CourseSetupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None)
    is_active: bool = True
    can_create_own_exams: bool = True
    can_check_answers: bool = True
    can_design_sheets: bool = True
    menu_permissions: list[str] = Field(default_factory=list)
    scan_price_cents: int | None = Field(default=None, ge=0)
    booklet_mode: BookletMode = "anonymous"
    booklet_unit_price: float = Field(default=0.0, ge=0)
    address: str | None = Field(default=None, max_length=512)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    map_url: str | None = Field(default=None, max_length=1024)
    region_id: int | None = None
    area_id: int | None = None
    # Admin: yaradılandan dərhal sonra kisəyə mədaxil (AZN); backend qəpiyə çevirir
    initial_wallet_amount: float | None = Field(default=None, ge=0)
    manager_mode: Literal["new", "existing", "self"] = "new"
    manager_user_id: int | None = None
    manager: CourseSetupManagerNew | None = None

    @model_validator(mode="after")
    def manager_fields_match_mode(self):
        if self.manager_mode == "new" and self.manager is None:
            raise ValueError("Yeni menecer üçün ad, e-poçt və şifrə lazımdır")
        if self.manager_mode == "existing" and not self.manager_user_id:
            raise ValueError("Mövcud menecer seçin")
        return self


class CourseSetupOut(CourseOut):
    manager_email: str | None = None
    manager_name: str | None = None
    manager_created: bool = False


class StudentCreate(BaseModel):
    student_number: str | None = None
    full_name: str = Field(min_length=1, max_length=255)
    grade_level: int | None = Field(default=None, ge=1, le=11)
    language_section: str | None = Field(default=None, max_length=8)

    @field_validator("full_name")
    @classmethod
    def full_name_trim(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Ad boş ola bilməz")
        return s

    @field_validator("student_number")
    @classmethod
    def student_number_six_digits(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        s = str(v).strip()
        if not _STUDENT_CODE_RE.match(s):
            raise ValueError("student_number must be exactly 6 digits")
        return s

    @field_validator("language_section")
    @classmethod
    def language_section_ok(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        s = str(v).strip().lower()
        if s not in ("az", "rus"):
            raise ValueError("language_section must be az or rus")
        return s


class AdminStudentCreate(BaseModel):
    """Admin: kurssuz və ya kurs ilə şagird; istəyə bağlı kabinet."""

    full_name: str = Field(min_length=1, max_length=255)
    student_number: str | None = None
    course_id: int | None = None
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)
    fin_code: str | None = Field(default=None, min_length=7, max_length=7)

    @field_validator("student_number")
    @classmethod
    def student_number_optional_digits(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        s = str(v).strip()
        if not _STUDENT_CODE_RE.match(s):
            raise ValueError("student_number must be exactly 6 digits")
        return s

    @field_validator("fin_code")
    @classmethod
    def fin_optional(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        from app.services.fin_identity import normalize_fin

        return normalize_fin(v)


class StudentAssignCourse(BaseModel):
    course_id: int = Field(ge=1)


class StudentOut(ORMModel):
    id: int
    course_id: int | None
    student_number: str
    full_name: str
    grade_level: int | None = None
    language_section: str | None = None
    created_at: datetime
    login_user_id: int | None = None
    login_email: str | None = None


class StudentLoginCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str | None = Field(None, min_length=1, max_length=255)


class StudentUpdate(BaseModel):
    student_number: str | None = None
    full_name: str | None = None
    grade_level: int | None = Field(default=None, ge=1, le=11)
    language_section: str | None = Field(default=None, max_length=8)

    @field_validator("student_number")
    @classmethod
    def student_number_six_digits(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not _STUDENT_CODE_RE.match(s):
            raise ValueError("student_number must be exactly 6 digits")
        return s

    @field_validator("language_section")
    @classmethod
    def language_section_ok(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        s = str(v).strip().lower()
        if s not in ("az", "rus"):
            raise ValueError("language_section must be az or rus")
        return s


class AdminStudentUpdate(BaseModel):
    """Admin: Student + User (Flutter profil) sahələrini birlikdə yenilə."""

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    student_number: str | None = None
    course_id: int | None = Field(default=None, ge=1)
    email: EmailStr | None = None
    fin_code: str | None = Field(default=None, max_length=7)
    phone: str | None = Field(default=None, max_length=64)
    bio: str | None = Field(default=None, max_length=512)
    school_name: str | None = Field(default=None, max_length=255)
    grade_label: str | None = Field(default=None, max_length=64)
    grade_level: int | None = Field(default=None, ge=1, le=11)
    language_section: Literal["az", "rus"] | None = None
    foreign_language: Literal["ingilis", "alman", "fransiz", "rus"] | None = None
    preferred_region_id: int | None = None
    preferred_area_id: int | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)

    @field_validator("student_number")
    @classmethod
    def student_number_six_digits(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not _STUDENT_CODE_RE.match(s):
            raise ValueError("student_number must be exactly 6 digits")
        return s

    @field_validator("fin_code")
    @classmethod
    def fin_optional(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        from app.services.fin_identity import normalize_fin

        return normalize_fin(v)


class StudentPasswordReset(BaseModel):
    password: str = Field(..., min_length=6, max_length=128)


class StudentListRowOut(BaseModel):
    id: int
    course_id: int | None
    course_name: str
    student_number: str
    full_name: str
    created_at: datetime
    login_user_id: int | None = None
    login_email: str | None = None
    fin_code: str | None = None
    has_login: bool = False
    exam_count: int = 0
    last_percent: float | None = None
    last_graded_at: datetime | None = None


class StudentListPageOut(BaseModel):
    items: list[StudentListRowOut]
    total: int


class StudentsSummaryOut(BaseModel):
    total: int = 0
    with_cabinet: int = 0
    without_cabinet: int = 0
    with_results: int = 0
    avg_exams_per_student: float | None = None


class CourseOperatorMemberOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    menu_permissions: list[str] = Field(default_factory=list)


class CourseStaffMemberOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    phone: str | None = None
    role: str
    kind: Literal["manager", "operator"]
    menu_permissions: list[str] = Field(default_factory=list)


class CourseStaffUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    menu_permissions: list[str] | None = None


class CourseStaffPasswordReset(BaseModel):
    password: str = Field(..., min_length=6, max_length=128)


class CourseOperatorAttachRequest(BaseModel):
    operator_user_id: int = Field(ge=1)
    menu_permissions: list[str] | None = None


class CourseOperatorInviteRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    menu_permissions: list[str] | None = None


class CourseOperatorSalesOverviewItem(BaseModel):
    user_id: int
    full_name: str
    email: str
    phone: str | None = None
    is_active: bool = True
    menu_permissions: list[str] = Field(default_factory=list)
    students_count: int = 0
    tickets: int = 0
    revenue: float = 0.0
    course_share: float = 0.0
    last_sale_at: datetime | None = None


class CourseOperatorSaleOrderItem(BaseModel):
    order_id: int
    created_at: datetime
    buyer_name: str
    buyer_phone: str | None = None
    exam_title: str | None = None
    ticket_title: str
    quantity: int
    amount: float
    course_share: float
    currency: str = "AZN"


class CourseDashboardStats(BaseModel):
    students_count: int = 0
    operators_count: int = 0
    exams_own_count: int = 0
    tickets_active_count: int = 0
    orders_pending_count: int = 0
    orders_confirmed_today: int = 0
    wallet_balance: float = 0
    wallet_currency: str = "AZN"
    gross_turnover_total: float = 0
    gross_turnover_today: float = 0
    system_fee_total: float = 0
    system_fee_today: float = 0
    net_profit_total: float = 0
    net_profit_today: float = 0
    booklet_fee_total: float = 0
    scan_fee_total: float = 0
    revenue_total: float = 0
    revenue_today: float = 0
    platform_owed_total: float = 0
    platform_owed_today: float = 0
    tickets_sold_total: int = 0
    scan_price_per_sheet: float = 0
    estimated_sheets_remaining: int | None = None


class CourseWalletTransactionOut(BaseModel):
    id: int
    amount: float
    amount_cents: int
    tx_type: str
    ref_type: str | None
    ref_id: int | None
    note: str | None
    created_at: datetime
    created_by_name: str | None = None


class CourseWalletOut(BaseModel):
    course_id: int
    balance: float
    currency: str
    gross_turnover_total: float = 0
    gross_turnover_today: float = 0
    system_fee_total: float = 0
    system_fee_today: float = 0
    net_profit_total: float = 0
    net_profit_today: float = 0
    booklet_fee_total: float = 0
    scan_fee_total: float = 0
    revenue_total: float
    revenue_today: float
    platform_owed_total: float = 0
    platform_owed_today: float = 0
    tickets_sold_total: int
    updated_at: datetime | None = None
    scan_price_per_sheet: float = 0
    estimated_sheets_remaining: int | None = None


class CourseWalletAdjustRequest(BaseModel):
    amount: float = Field(description="Müsbət və ya mənfi AZN məbləği")
    note: str = Field(min_length=1, max_length=500)


class CourseDashboardExamBrief(BaseModel):
    id: int
    title: str
    scheduled_at: datetime | None
    venue: str | None
    city: str | None
    delivery_mode: str
    question_count: int
    is_active: bool
    list_price_amount: float = 0
    list_price_currency: str = "AZN"


class CourseDashboardPlatformExam(BaseModel):
    id: int
    title: str
    scheduled_at: datetime | None
    venue: str | None
    city: str | None
    delivery_mode: str
    seat_quota: int | None
    seat_remaining: int | None
    has_course_ticket: bool
    course_ticket_id: int | None
    list_price_amount: float = 0
    list_price_currency: str = "AZN"
    resale_enabled: bool = False
    can_check: bool = False
    grant_scan_price_cents: int | None = None


class CourseDashboardTicketBrief(BaseModel):
    id: int
    title: str
    exam_id: int | None
    exam_title: str | None
    exam_scope: str | None
    price_amount: float
    currency: str
    quota: int | None
    confirmed_count: int
    remaining_quota: int | None
    sale_status: str
    is_active: bool


class CourseExamGrantOut(BaseModel):
    id: int
    course_id: int
    course_name: str | None = None
    exam_id: int
    exam_title: str | None = None
    can_check: bool
    scan_price_cents: int | None = None
    created_at: datetime | None = None


class CourseExamGrantSet(BaseModel):
    course_id: int = Field(ge=1)
    can_check: bool = True
    scan_price_cents: int | None = Field(default=None, ge=0)


class CourseSheetAssignmentOut(BaseModel):
    id: int
    course_id: int
    preset_id: int | None = None
    preset_name: str | None = None
    stock_id: int | None = None
    stock_name: str | None = None
    exam_id: int | None = None
    exam_title: str | None = None
    note: str | None = None
    created_at: datetime | None = None


class CourseSheetAssignmentCreate(BaseModel):
    preset_id: int | None = Field(default=None, ge=1)
    stock_id: int | None = Field(default=None, ge=1)
    exam_id: int | None = Field(default=None, ge=1)
    note: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def require_sheet(self):
        if self.preset_id is None and self.stock_id is None:
            raise ValueError("preset_id və ya stock_id lazımdır")
        return self


class CourseStudentResultOut(BaseModel):
    result_id: int
    session_id: int
    exam_id: int
    exam_title: str
    exam_is_platform: bool = False
    student_id: int | None = None
    student_number: str | None = None
    student_name: str | None = None
    score: float | None = None
    status: str
    created_at: datetime | None = None


class CourseDashboardOut(BaseModel):
    course_id: int
    course_name: str
    course_description: str | None
    has_logo: bool
    manager_id: int
    manager_name: str | None
    is_active: bool
    can_create_own_exams: bool = True
    can_check_answers: bool = True
    can_design_sheets: bool = True
    menu_permissions: list[str] = Field(default_factory=list)
    scan_price_cents: int | None = None
    booklet_mode: BookletMode = "anonymous"
    booklet_unit_price: float = 0.0
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    map_url: str | None = None
    region_id: int | None = None
    area_id: int | None = None
    stats: CourseDashboardStats
    exams_own: list[CourseDashboardExamBrief]
    exams_platform_open: list[CourseDashboardPlatformExam]
    tickets: list[CourseDashboardTicketBrief]


class CourseBookletEntryCreate(BaseModel):
    mode: BookletEntryMode | None = None
    grade_level: int = Field(ge=1, le=11)
    language_section: BookletSection
    exam_type_slug: str = Field(min_length=1, max_length=32)
    block_code: str | None = Field(default=None, max_length=32)
    display_name: str | None = Field(default=None, max_length=255)
    first_name: str | None = Field(default=None, max_length=128)
    last_name: str | None = Field(default=None, max_length=128)
    father_name: str | None = Field(default=None, max_length=128)
    fin_code: str | None = Field(default=None, min_length=7, max_length=7)

    @field_validator("fin_code")
    @classmethod
    def _fin(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        from app.services.fin_identity import normalize_fin

        return normalize_fin(v)

    @field_validator("exam_type_slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        return (v or "").strip().lower()

    @field_validator("block_code")
    @classmethod
    def _block(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        return s or None

    @field_validator("display_name", "first_name", "last_name", "father_name")
    @classmethod
    def _trim_optional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        return s or None


class CourseBookletEntryOut(ORMModel):
    id: int
    course_id: int
    mode: BookletMode
    grade_level: int
    language_section: BookletSection
    exam_type_slug: str
    block_code: str | None = None
    display_name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    father_name: str | None = None
    fin_code: str | None = None
    unit_price: float = 0.0
    created_at: datetime
    created_by_id: int | None = None


class CourseBookletSummaryCell(BaseModel):
    language_section: BookletSection
    grade_level: int
    exam_type_slug: str
    block_code: str | None = None
    count: int


class CourseBookletSummaryOut(BaseModel):
    course_id: int
    booklet_mode: BookletMode
    booklet_unit_price: float
    total: int
    cells: list[CourseBookletSummaryCell]
