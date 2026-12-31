from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.entities import TicketOrderStatus
from app.schemas.common import ORMModel
from app.services.fin_identity import normalize_fin


class ExamCoursePriceOut(BaseModel):
    """Admin: ümumi imtahan üzrə kurs bilet qiyməti."""

    course_id: int
    course_name: str
    ticket_id: int | None = None
    price_amount: float
    currency: str = "AZN"
    list_price_amount: float = 0
    is_active: bool = False
    has_ticket: bool = False
    can_check: bool = False
    grant_id: int | None = None
    grant_scan_price_cents: int | None = None


class ExamCoursePriceSet(BaseModel):
    course_id: int
    price_amount: float = Field(ge=0)
    is_active: bool | None = None
    can_check: bool | None = None
    grant_scan_price_cents: int | None = Field(default=None, ge=0)


class ExamTicketCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    price_amount: float = Field(ge=0, default=0)
    currency: str = Field(default="AZN", max_length=8)
    quota: int | None = Field(default=None, ge=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    event_starts_at: datetime | None = None
    event_venue: str | None = Field(default=None, max_length=255)
    event_city: str | None = Field(default=None, max_length=128)
    is_active: bool = True
    exam_id: int | None = None


class ExamTicketUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    price_amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    quota: int | None = Field(default=None, ge=1)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    event_starts_at: datetime | None = None
    event_venue: str | None = Field(default=None, max_length=255)
    event_city: str | None = Field(default=None, max_length=128)
    is_active: bool | None = None
    exam_id: int | None = None


class ExamTicketOut(ORMModel):
    id: int
    course_id: int
    exam_id: int | None
    title: str
    description: str | None
    price_amount: float
    currency: str
    quota: int | None
    starts_at: datetime | None
    ends_at: datetime | None
    event_starts_at: datetime | None = None
    event_venue: str | None = None
    event_city: str | None = None
    is_active: bool
    created_at: datetime
    confirmed_count: int = 0
    remaining_quota: int | None = None
    sale_status: str = "active"
    exam_title: str | None = None
    exam_scope: str | None = None
    list_price_amount: float = 0
    checkout_url: str | None = None


class AdminTicketOrderOut(ORMModel):
    id: int
    ticket_id: int
    ticket_title: str
    course_id: int
    course_name: str
    exam_id: int | None
    exam_title: str | None
    exam_scope: str | None
    buyer_name: str
    buyer_email: str
    buyer_phone: str | None
    quantity: int
    unit_price: float
    line_total: float
    currency: str
    status: TicketOrderStatus
    notes: str | None
    student_id: int | None = None
    fin_code: str | None = None
    grade_level: int | None = None
    language_section: str | None = None
    exam_category: str | None = None
    foreign_language: str | None = None
    sale_exam_type: str | None = None
    sale_block: str | None = None
    sale_subblock: str | None = None
    created_at: datetime
    platform_amount: float = 0
    course_amount: float = 0
    list_price: float = 0


class TicketOrderCoversRequest(BaseModel):
    order_ids: list[int] = Field(min_length=1, max_length=500)
    variant: str = Field(default="A", max_length=8)


class AdminTicketOrdersSummary(BaseModel):
    total_orders: int
    total_tickets_sold: int
    total_revenue: float
    platform_revenue: float = 0
    course_revenue: float = 0
    by_course: list[dict]


class AdminExamCatalogItem(BaseModel):
    exam_id: int
    title: str
    scheduled_at: datetime | None = None
    city: str | None = None
    venue: str | None = None
    list_price_amount: float = 0
    list_price_currency: str = "AZN"
    resale_enabled: bool = False
    seat_quota: int | None = None
    seats_sold: int = 0
    ticket_count: int = 0
    is_active: bool = True


class TicketOrderCreate(BaseModel):
    buyer_name: str = Field(min_length=1, max_length=255)
    buyer_email: EmailStr
    buyer_phone: str | None = Field(default=None, max_length=64)
    quantity: int = Field(ge=1, default=1)
    notes: str | None = None
    student_id: int | None = None


class TicketBulkOrderCreate(BaseModel):
    """Xüsusi sifariş — sinif üzrə seçilmiş şagirdlər üçün toplu bilet."""

    student_ids: list[int] = Field(min_length=1, max_length=2000)
    auto_confirm: bool = False
    notes: str | None = None
    buyer_email: EmailStr | None = None


class TicketBulkOrderOut(BaseModel):
    created: int
    order_ids: list[int]
    skipped: list[dict] = Field(default_factory=list)


class TicketOrderOut(ORMModel):
    id: int
    ticket_id: int
    buyer_name: str
    buyer_email: str
    buyer_phone: str | None
    quantity: int
    status: TicketOrderStatus
    notes: str | None
    student_id: int | None = None
    payment_method: str | None = None
    payment_intent_id: int | None = None
    created_at: datetime
    unit_price_amount: float | None = None
    list_price_amount: float | None = None
    platform_amount: float | None = None
    course_amount: float | None = None
    currency: str | None = None
    admit_token: str | None = None
    admit_url: str | None = None


class AdmitTicketOut(BaseModel):
    order_id: int
    course_name: str
    course_address: str | None = None
    course_phone: str | None = None
    student_name: str
    fin_code: str | None = None
    grade_label: str | None = None
    section_label: str | None = None
    foreign_language_label: str | None = None
    exam_type_label: str | None = None
    block_label: str | None = None
    subblock_label: str | None = None
    exam_title: str | None = None
    sitting: str | None = None
    seat_label: str | None = None
    checked_in: bool = False
    status: str


class StudentFinLookupOut(BaseModel):
    found: bool
    fin_code: str
    user_id: int | None = None
    student_id: int | None = None
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    student_number: str | None = None
    course_id: int | None = None
    course_name: str | None = None
    grade_level: int | None = None
    language_section: str | None = None
    foreign_language: str | None = None


class InPersonTicketSaleCreate(BaseModel):
    fin_code: str = Field(min_length=7, max_length=7)
    full_name: str | None = Field(default=None, max_length=255)
    buyer_phone: str | None = Field(default=None, max_length=64)
    buyer_email: EmailStr | None = None
    student_number: str | None = Field(default=None, max_length=64)
    grade_level: int | None = Field(default=None, ge=1, le=11)
    notes: str | None = None

    @field_validator("fin_code")
    @classmethod
    def fin_ok(cls, v: str) -> str:
        return normalize_fin(v)

    @field_validator("full_name")
    @classmethod
    def name_trim(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None

    @field_validator("buyer_email", mode="before")
    @classmethod
    def email_empty(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v

    @field_validator("student_number")
    @classmethod
    def sn_ok(cls, v: str | None) -> str | None:
        if v is None or not str(v).strip():
            return None
        s = str(v).strip()
        if len(s) != 6 or not s.isdigit():
            raise ValueError("Şagird kodu 6 rəqəm olmalıdır")
        return s


class SellingCourseOut(BaseModel):
    course_id: int
    course_name: str
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    map_url: str | None = None
    ticket_id: int
    ticket_title: str
    price_amount: float
    currency: str
    remaining_quota: int | None = None
    list_price_amount: float = 0
    exam_id: int | None = None
    exam_title: str | None = None


class KassaExamOut(BaseModel):
    exam_id: int
    title: str
    grade_level: int | None = None
    language_section: str | None = None
    exam_category: str | None = None
    scheduled_at: datetime | None = None
    ends_at: datetime | None = None
    city: str | None = None
    venue: str | None = None
    event_starts_at: datetime | None = None
    event_venue: str | None = None
    event_city: str | None = None
    scope: str
    list_price_amount: float = 0
    list_price_currency: str = "AZN"
    retail_price_amount: float = 0
    currency: str = "AZN"
    remaining_quota: int | None = None
    ticket_id: int | None = None
    checkout_url: str | None = None
    can_sell: bool = True


class KassaEnsureIn(BaseModel):
    exam_id: int
    price_amount: float | None = Field(default=None, ge=0)


class CourseSaleOut(BaseModel):
    id: int
    student_id: int | None = None
    buyer_name: str
    fin_code: str | None = None
    grade_level: int | None = None
    language_section: str | None = None
    exam_id: int | None = None
    exam_title: str | None = None
    exam_category: str | None = None
    foreign_language: str | None = None
    sale_exam_type: str | None = None
    sale_block: str | None = None
    sale_subblock: str | None = None
    status: str
    unit_price_amount: float | None = None
    platform_amount: float | None = None
    course_amount: float | None = None
    currency: str | None = None
    payment_method: str | None = None
    cashier_name: str | None = None
    created_at: datetime


class CourseSalesExamBreakdown(BaseModel):
    exam_id: int | None = None
    exam_title: str
    tickets: int = 0
    revenue: float = 0


class CourseSalesSummaryOut(BaseModel):
    tickets_sold: int = 0
    revenue_total: float = 0
    platform_amount: float = 0
    course_amount: float = 0
    orders_count: int = 0
    by_exam: list[CourseSalesExamBreakdown] = Field(default_factory=list)


class AdminCourseSalesOverviewItem(BaseModel):
    course_id: int
    course_name: str
    is_active: bool = True
    students_count: int = 0
    tickets: int = 0
    revenue: float = 0
    platform_amount: float = 0
    course_share: float = 0
    last_sale_at: datetime | None = None


class KassaSaleCreate(InPersonTicketSaleCreate):
    exam_id: int
    price_amount: float | None = Field(default=None, ge=0)
    language_section: str = Field(pattern="^(az|rus)$")
    foreign_language: str | None = Field(default=None, pattern="^(ingilis|alman|fransiz|rus)$")
    sale_exam_type: str = Field(pattern="^(sinif_1_8|monitorinq_4|monitorinq_6|buraxilis|blok)$")
    sale_block: str | None = Field(default=None, pattern="^(1|2|3|4)$")
    sale_subblock: str | None = Field(default=None, pattern="^(informatika|cografiya)$")
    complimentary: bool = False

    @model_validator(mode="after")
    def sale_profile_ok(self):
        grade = self.grade_level
        if grade is None:
            raise ValueError("Sinif seçin")
        if self.sale_exam_type == "buraxilis" and not self.foreign_language:
            raise ValueError("Buraxılış üçün xarici dili seçin")
        if self.sale_exam_type == "sinif_1_8" and not 1 <= grade <= 8:
            raise ValueError("1–8 sinif imtahanı üçün sinif 1–8 olmalıdır")
        if self.sale_exam_type == "blok":
            if grade not in (8, 9, 10, 11):
                raise ValueError("Blok imtahanı 8, 9, 10 və 11-ci siniflər üçündür")
            if self.sale_block not in ("1", "2", "3", "4"):
                raise ValueError("Blok seçin")
            if self.sale_subblock == "informatika" and self.sale_block != "1":
                raise ValueError("İnformatika yalnız 1-ci blokdadır")
            if self.sale_subblock == "cografiya" and self.sale_block != "3":
                raise ValueError("Coğrafiya yalnız 3-cü blokdadır")
        else:
            self.sale_block = None
            self.sale_subblock = None
        return self


class FreeTicketAllowanceOut(BaseModel):
    course_id: int
    course_name: str
    quota: int
    used: int
    remaining: int


class FreeTicketAllowanceSet(BaseModel):
    course_ids: list[int] = Field(min_length=1, max_length=500)
    quota: int = Field(ge=0, le=100000)
