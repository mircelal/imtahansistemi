import { api } from "./client";

export type CourseWallet = {
  course_id: number;
  balance: number;
  currency: string;
  gross_turnover_total?: number;
  gross_turnover_today?: number;
  system_fee_total?: number;
  system_fee_today?: number;
  net_profit_total?: number;
  net_profit_today?: number;
  booklet_fee_total?: number;
  scan_fee_total?: number;
  revenue_total: number;
  revenue_today: number;
  platform_owed_total?: number;
  platform_owed_today?: number;
  tickets_sold_total: number;
  updated_at: string | null;
  scan_price_per_sheet?: number;
  estimated_sheets_remaining?: number | null;
};

export type CourseWalletTransaction = {
  id: number;
  amount: number;
  amount_cents: number;
  tx_type: string;
  ref_type: string | null;
  ref_id: number | null;
  note: string | null;
  created_at: string;
  created_by_name: string | null;
};

export type AdminFinanceCourseRow = {
  course_id: number;
  course_name: string;
  wallet_balance: number;
  currency: string;
  revenue_total: number;
  tickets_sold: number;
  b2b_ticket_revenue: number;
  b2b_ticket_count: number;
  b2b_pdf_revenue: number;
  b2b_pdf_orders_count: number;
  b2b_pdf_scan_revenue: number;
  b2b_pdf_scan_sheets: number;
  b2b_pdf_plus_scan_total: number;
  b2b_scan_only_revenue: number;
  b2b_scan_only_sheets: number;
  b2b_total_revenue: number;
  student_gross_sales: number;
  student_sales_count: number;
  student_avg_price: number;
  b2c_sales_revenue: number;
  b2c_sales_count: number;
  course_ticket_share: number;
  course_total_income: number;
};

export type AdminFinanceOverview = {
  total_wallet_balance: number;
  total_revenue: number;
  revenue_today: number;
  tickets_sold_total: number;
  pending_orders: number;
  platform_revenue?: number;
  course_revenue?: number;
  system_total_revenue: number;
  system_today_revenue: number;
  b2b: {
    total_revenue: number;
    today_revenue: number;
    ticket_revenue: number;
    ticket_count: number;
    pdf_revenue: number;
    pdf_orders_count: number;
    pdf_scan_revenue: number;
    pdf_scan_sheets: number;
    pdf_plus_scan_total: number;
    scan_only_revenue: number;
    scan_only_sheets: number;
  };
  online: {
    total_revenue: number;
    today_revenue: number;
    participants_count: number;
    exams: Array<{
      exam_id: number;
      exam_title: string;
      participants_count: number;
      unit_price: number;
      revenue: number;
    }>;
  };
  course_control: {
    student_gross_sales: number;
    course_total_income: number;
    today_course_income: number;
    sales_count: number;
    b2c_sales_revenue: number;
    b2c_sales_count: number;
    ticket_course_share: number;
  };
  courses: AdminFinanceCourseRow[];
};

export async function fetchCourseWallet(courseId: number) {
  const { data } = await api.get<CourseWallet>(`/api/courses/${courseId}/wallet`);
  return data;
}

export async function fetchCourseWalletTransactions(courseId: number, limit = 50) {
  const { data } = await api.get<CourseWalletTransaction[]>(`/api/courses/${courseId}/wallet/transactions`, {
    params: { limit },
  });
  return data;
}

export async function adjustCourseWallet(courseId: number, payload: { amount: number; note: string }) {
  const { data } = await api.post<CourseWallet>(`/api/courses/${courseId}/wallet/adjust`, payload);
  return data;
}

export async function fetchAdminFinanceOverview() {
  const { data } = await api.get<AdminFinanceOverview>("/api/admin/finance/overview");
  return data;
}
