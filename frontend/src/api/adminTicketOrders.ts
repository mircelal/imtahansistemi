import { api } from "./client";

export type AdminTicketOrder = {
  id: number;
  ticket_id: number;
  ticket_title: string;
  course_id: number;
  course_name: string;
  exam_id: number | null;
  exam_title: string | null;
  exam_scope: string | null;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string | null;
  quantity: number;
  unit_price: number;
  line_total: number;
  currency: string;
  status: "pending" | "confirmed" | "cancelled";
  notes: string | null;
  student_id: number | null;
  fin_code?: string | null;
  grade_level?: number | null;
  language_section?: string | null;
  exam_category?: string | null;
  foreign_language?: string | null;
  sale_exam_type?: string | null;
  sale_block?: string | null;
  sale_subblock?: string | null;
  created_at: string;
  platform_amount?: number;
  course_amount?: number;
  list_price?: number;
};

export type AdminTicketOrdersSummary = {
  total_orders: number;
  total_tickets_sold: number;
  total_revenue: number;
  platform_revenue?: number;
  course_revenue?: number;
  by_course: Array<{
    course_id: number;
    course_name: string;
    orders: number;
    tickets: number;
    revenue: number;
    platform_revenue?: number;
    course_revenue?: number;
  }>;
};

export type AdminExamCatalogItem = {
  exam_id: number;
  title: string;
  scheduled_at: string | null;
  city: string | null;
  venue: string | null;
  list_price_amount: number;
  list_price_currency: string;
  resale_enabled: boolean;
  seat_quota: number | null;
  seats_sold: number;
  ticket_count: number;
  is_active: boolean;
};

export async function listAdminExamCatalog() {
  const { data } = await api.get<AdminExamCatalogItem[]>("/api/admin/exam-catalog");
  return data;
}

export type AdminTicketOrdersParams = {
  course_id?: number;
  exam_id?: number;
  status?: string;
  date_from?: string;
  date_to?: string;
  grade_level?: number;
  language_section?: "az" | "rus";
  exam_category?: string;
  foreign_language?: "ingilis" | "alman" | "fransiz" | "rus";
  search?: string;
  limit?: number;
  offset?: number;
};

export async function downloadAdminSoldExcel(params?: AdminTicketOrdersParams) {
  const res = await api.get("/api/admin/ticket-orders/export.xlsx", { params, responseType: "blob" });
  const blob = new Blob([res.data], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "bilet-alanlar.xlsx";
  a.click();
  URL.revokeObjectURL(url);
}

export async function fetchAdminSoldCovers(params: AdminTicketOrdersParams | undefined, parts: "cover" | "sheet" | "both") {
  const res = await api.get("/api/admin/ticket-orders/covers.pdf", { params: { ...params, parts }, responseType: "blob" });
  return new Blob([res.data], { type: "application/pdf" });
}

export async function downloadAdminSoldCovers(
  params?: AdminTicketOrdersParams,
  parts: "cover" | "sheet" | "both" = "both"
) {
  const blob = await fetchAdminSoldCovers(params, parts);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = parts === "cover" ? "kitabca-uzlukleri.pdf" : parts === "sheet" ? "cavab-kartlari.pdf" : "kitabca-ve-cavab-karti.pdf";
  a.click();
  URL.revokeObjectURL(url);
}

export async function listAdminTicketOrders(params?: AdminTicketOrdersParams) {
  const { data } = await api.get<AdminTicketOrder[]>("/api/admin/ticket-orders/", { params });
  return data;
}

export async function getAdminTicketOrdersSummary(
  params?: Omit<AdminTicketOrdersParams, "limit" | "offset">
) {
  const { data } = await api.get<AdminTicketOrdersSummary>("/api/admin/ticket-orders/summary", { params });
  return data;
}

export async function downloadAdminTicketBookletCovers(orderIds: number[], variant = "A") {
  const res = await api.post(
    "/api/admin/ticket-orders/booklet-covers.pdf",
    { order_ids: orderIds, variant },
    { responseType: "blob" }
  );
  const blob = new Blob([res.data], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `bilet-kitabca-uzluk-${orderIds.length}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
}

export type AdminCourseSalesOverview = {
  course_id: number;
  course_name: string;
  is_active: boolean;
  students_count: number;
  tickets: number;
  revenue: number;
  platform_amount: number;
  course_share: number;
  last_sale_at: string | null;
};

export async function listAdminCoursesSalesOverview(params?: {
  date_from?: string;
  date_to?: string;
}) {
  const { data } = await api.get<AdminCourseSalesOverview[]>("/api/admin/courses-sales-overview", { params });
  return data;
}
