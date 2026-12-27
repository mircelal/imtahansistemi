from __future__ import annotations

from pydantic import BaseModel, Field


class AdminFinanceCourseRow(BaseModel):
    course_id: int
    course_name: str
    wallet_balance: float
    currency: str = "AZN"
    # Legacy fields kept for compatibility
    revenue_total: float = 0.0
    tickets_sold: int = 0
    # 1. Kursa satış (B2B sistem gəliri)
    b2b_ticket_revenue: float = 0.0
    b2b_ticket_count: int = 0
    b2b_pdf_revenue: float = 0.0
    b2b_pdf_orders_count: int = 0
    b2b_pdf_scan_revenue: float = 0.0
    b2b_pdf_scan_sheets: int = 0
    b2b_pdf_plus_scan_total: float = 0.0
    b2b_scan_only_revenue: float = 0.0
    b2b_scan_only_sheets: int = 0
    b2b_total_revenue: float = 0.0
    # 3. Kursun şagirdlərə satışı (Nəzarət)
    student_gross_sales: float = 0.0
    student_sales_count: int = 0
    student_avg_price: float = 0.0
    b2c_sales_revenue: float = 0.0
    b2c_sales_count: int = 0
    course_ticket_share: float = 0.0
    course_total_income: float = 0.0


class AdminFinanceB2BSummary(BaseModel):
    total_revenue: float = 0.0
    today_revenue: float = 0.0
    ticket_revenue: float = 0.0
    ticket_count: int = 0
    pdf_revenue: float = 0.0
    pdf_orders_count: int = 0
    pdf_scan_revenue: float = 0.0
    pdf_scan_sheets: int = 0
    pdf_plus_scan_total: float = 0.0
    scan_only_revenue: float = 0.0
    scan_only_sheets: int = 0


class AdminFinanceOnlineExamRow(BaseModel):
    exam_id: int
    exam_title: str
    participants_count: int = 0
    unit_price: float = 0.0
    revenue: float = 0.0


class AdminFinanceOnlineSummary(BaseModel):
    total_revenue: float = 0.0
    today_revenue: float = 0.0
    participants_count: int = 0
    exams: list[AdminFinanceOnlineExamRow] = Field(default_factory=list)


class AdminFinanceCourseControlSummary(BaseModel):
    student_gross_sales: float = 0.0
    course_total_income: float = 0.0
    today_course_income: float = 0.0
    sales_count: int = 0
    b2c_sales_revenue: float = 0.0
    b2c_sales_count: int = 0
    ticket_course_share: float = 0.0


class AdminFinanceOverviewOut(BaseModel):
    # Legacy fields kept for compatibility
    total_wallet_balance: float = 0.0
    total_revenue: float = 0.0
    revenue_today: float = 0.0
    tickets_sold_total: int = 0
    pending_orders: int = 0
    platform_revenue: float = 0.0
    course_revenue: float = 0.0
    # 3 satış mənbəyi üzrə detallı maliyyə
    system_total_revenue: float = 0.0
    system_today_revenue: float = 0.0
    b2b: AdminFinanceB2BSummary = Field(default_factory=AdminFinanceB2BSummary)
    online: AdminFinanceOnlineSummary = Field(default_factory=AdminFinanceOnlineSummary)
    course_control: AdminFinanceCourseControlSummary = Field(default_factory=AdminFinanceCourseControlSummary)
    courses: list[AdminFinanceCourseRow] = Field(default_factory=list)
