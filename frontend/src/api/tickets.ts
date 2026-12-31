import { api } from "./client";

export type ExamTicket = {
  id: number;
  course_id: number;
  exam_id: number | null;
  title: string;
  description: string | null;
  price_amount: number;
  currency: string;
  quota: number | null;
  starts_at: string | null;
  ends_at: string | null;
  event_starts_at?: string | null;
  event_venue?: string | null;
  event_city?: string | null;
  is_active: boolean;
  created_at: string;
  confirmed_count?: number;
  remaining_quota?: number | null;
  sale_status?: string;
  exam_title?: string | null;
  exam_scope?: string | null;
  list_price_amount?: number;
  checkout_url?: string | null;
};

export type TicketOrder = {
  id: number;
  ticket_id: number;
  buyer_name: string;
  buyer_email: string;
  buyer_phone: string | null;
  quantity: number;
  status: "pending" | "confirmed" | "cancelled";
  notes: string | null;
  student_id?: number | null;
  payment_method?: string | null;
  created_at: string;
  unit_price_amount?: number | null;
  list_price_amount?: number | null;
  platform_amount?: number | null;
  course_amount?: number | null;
  currency?: string | null;
  admit_token?: string | null;
  admit_url?: string | null;
};

export type StudentFinLookup = {
  found: boolean;
  fin_code: string;
  user_id?: number | null;
  student_id?: number | null;
  full_name?: string | null;
  phone?: string | null;
  email?: string | null;
  student_number?: string | null;
  course_id?: number | null;
  course_name?: string | null;
  grade_level?: number | null;
  language_section?: string | null;
  foreign_language?: string | null;
};

export type SellingCourse = {
  course_id: number;
  course_name: string;
  address: string | null;
  phone: string | null;
  email: string | null;
  map_url: string | null;
  ticket_id: number;
  ticket_title: string;
  price_amount: number;
  currency: string;
  remaining_quota: number | null;
  list_price_amount: number;
  exam_id: number | null;
  exam_title: string | null;
};

export type TicketBulkOrderResult = {
  created: number;
  order_ids: number[];
  skipped: Array<{ student_id: number; reason: string }>;
};

export async function listCourseTickets(courseId: number, examId?: number) {
  const { data } = await api.get<ExamTicket[]>(`/api/courses/${courseId}/tickets`, {
    params: examId != null ? { exam_id: examId } : undefined
  });
  return data;
}

export async function createTicket(
  courseId: number,
  payload: {
    title: string;
    description?: string;
    price_amount: number;
    currency?: string;
    quota?: number | null;
    starts_at?: string | null;
    ends_at?: string | null;
    event_starts_at?: string | null;
    event_venue?: string | null;
    event_city?: string | null;
    is_active?: boolean;
    exam_id?: number | null;
  }
) {
  const { data } = await api.post<ExamTicket>(`/api/courses/${courseId}/tickets`, payload);
  return data;
}

export async function updateTicket(
  ticketId: number,
  payload: Partial<{
    title: string;
    description: string | null;
    price_amount: number;
    currency: string;
    quota: number | null;
    starts_at: string | null;
    ends_at: string | null;
    event_starts_at?: string | null;
    event_venue?: string | null;
    event_city?: string | null;
    is_active: boolean;
    exam_id: number | null;
  }>
) {
  const { data } = await api.put<ExamTicket>(`/api/tickets/${ticketId}`, payload);
  return data;
}

export async function deleteTicket(ticketId: number) {
  await api.delete(`/api/tickets/${ticketId}`);
}

export async function listTicketOrders(ticketId: number) {
  const { data } = await api.get<TicketOrder[]>(`/api/tickets/${ticketId}/orders`);
  return data;
}

export async function createTicketOrder(
  ticketId: number,
  payload: {
    buyer_name: string;
    buyer_email: string;
    buyer_phone?: string;
    quantity: number;
    notes?: string;
    student_id?: number;
  }
) {
  const { data } = await api.post<TicketOrder>(`/api/tickets/${ticketId}/orders`, payload);
  return data;
}

export async function createBulkTicketOrders(
  ticketId: number,
  payload: {
    student_ids: number[];
    auto_confirm?: boolean;
    notes?: string;
    buyer_email?: string;
  }
) {
  const { data } = await api.post<TicketBulkOrderResult>(
    `/api/tickets/${ticketId}/orders/bulk`,
    payload
  );
  return data;
}

export async function confirmOrder(orderId: number) {
  const { data } = await api.post<TicketOrder>(`/api/ticket-orders/${orderId}/confirm`);
  return data;
}

export async function cancelOrder(orderId: number) {
  const { data } = await api.post<TicketOrder>(`/api/ticket-orders/${orderId}/cancel`);
  return data;
}

export async function lookupStudentByFin(fin: string) {
  const { data } = await api.get<StudentFinLookup>("/api/students/lookup", { params: { fin } });
  return data;
}

export async function createInPersonTicketOrder(
  ticketId: number,
  payload: {
    fin_code: string;
    full_name?: string;
    buyer_phone?: string;
    buyer_email?: string;
    student_number?: string;
    notes?: string;
  }
) {
  const { data } = await api.post<TicketOrder>(`/api/tickets/${ticketId}/orders/in-person`, payload);
  return data;
}

export type KassaExam = {
  exam_id: number;
  title: string;
  grade_level?: number | null;
  language_section?: string | null;
  exam_category?: string | null;
  scheduled_at: string | null;
  ends_at: string | null;
  city: string | null;
  venue: string | null;
  event_starts_at?: string | null;
  event_venue?: string | null;
  event_city?: string | null;
  scope: "course" | "platform" | string;
  list_price_amount: number;
  list_price_currency: string;
  retail_price_amount: number;
  currency: string;
  remaining_quota: number | null;
  ticket_id: number | null;
  checkout_url: string | null;
  can_sell: boolean;
};

export type CourseSale = {
  id: number;
  student_id?: number | null;
  buyer_name: string;
  fin_code: string | null;
  grade_level: number | null;
  language_section?: string | null;
  exam_id?: number | null;
  exam_title: string | null;
  exam_category?: string | null;
  foreign_language?: string | null;
  sale_exam_type?: string | null;
  sale_block?: string | null;
  sale_subblock?: string | null;
  status: string;
  unit_price_amount: number | null;
  platform_amount?: number | null;
  course_amount?: number | null;
  currency: string | null;
  payment_method?: string | null;
  cashier_name?: string | null;
  created_at: string;
};

export type CourseSalesSummary = {
  tickets_sold: number;
  revenue_total: number;
  platform_amount: number;
  course_amount: number;
  orders_count: number;
  by_exam: Array<{
    exam_id: number | null;
    exam_title: string;
    tickets: number;
    revenue: number;
  }>;
};

export type CourseSalesListParams = {
  date_from?: string;
  date_to?: string;
  exam_id?: number;
  grade_level?: number;
  language_section?: "az" | "rus";
  exam_category?: string;
  foreign_language?: "ingilis" | "alman" | "fransiz" | "rus";
  search?: string;
  status?: string;
  limit?: number;
  offset?: number;
};

async function saveGet(url: string, params: object | undefined, filename: string, mime: string) {
  const res = await api.get(url, { params, responseType: "blob" });
  const blob = new Blob([res.data], { type: mime });
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(objectUrl);
}

export async function downloadCourseSoldExcel(courseId: number, params?: CourseSalesListParams) {
  await saveGet(
    `/api/courses/${courseId}/sales/export.xlsx`,
    params,
    "bilet-alanlar.xlsx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
  );
}

export type SoldPdfParts = "cover" | "sheet" | "both";

const SOLD_PDF_NAME: Record<SoldPdfParts, string> = {
  cover: "kitabca-uzlukleri.pdf",
  sheet: "cavab-kartlari.pdf",
  both: "kitabca-ve-cavab-karti.pdf",
};

export function soldPdfName(parts: SoldPdfParts) {
  return SOLD_PDF_NAME[parts];
}

export async function downloadCourseSoldCovers(
  courseId: number,
  params?: CourseSalesListParams,
  parts: SoldPdfParts = "both"
) {
  await saveGet(`/api/courses/${courseId}/sales/covers.pdf`, { ...params, parts }, SOLD_PDF_NAME[parts], "application/pdf");
}

export async function fetchCourseSoldCovers(courseId: number, params: CourseSalesListParams, parts: SoldPdfParts) {
  const res = await api.get(`/api/courses/${courseId}/sales/covers.pdf`, {
    params: { ...params, parts },
    responseType: "blob",
  });
  return new Blob([res.data], { type: "application/pdf" });
}

export async function fetchCourseCoverUrl(courseId: number, orderId: number) {
  const res = await api.get(`/api/courses/${courseId}/sales/${orderId}/cover.jpg`, { responseType: "blob" });
  return URL.createObjectURL(res.data);
}

export async function fetchCourseSalePack(courseId: number, orderId: number, parts: SoldPdfParts = "both") {
  const res = await api.get(`/api/courses/${courseId}/sales/${orderId}/cover.pdf`, {
    params: { parts },
    responseType: "blob",
  });
  return new Blob([res.data], { type: "application/pdf" });
}

export async function downloadCourseSalePack(
  courseId: number,
  orderId: number,
  name: string,
  parts: SoldPdfParts = "both"
) {
  const suffix = parts === "cover" ? "üzlük" : parts === "sheet" ? "cavab kartı" : "kitabça və cavab kartı";
  await saveGet(
    `/api/courses/${courseId}/sales/${orderId}/cover.pdf`,
    { parts },
    `${name} — ${suffix}.pdf`,
    "application/pdf"
  );
}

export async function listCourseSales(courseId: number, params?: CourseSalesListParams) {
  const { data } = await api.get<CourseSale[]>(`/api/courses/${courseId}/sales`, { params });
  return data;
}

export async function getCourseSalesSummary(
  courseId: number,
  params?: Omit<CourseSalesListParams, "limit" | "offset" | "status">
) {
  const { data } = await api.get<CourseSalesSummary>(`/api/courses/${courseId}/sales/summary`, { params });
  return data;
}

export async function downloadCourseSalesBookletCovers(
  courseId: number,
  orderIds: number[],
  variant = "A"
) {
  const res = await api.post(
    `/api/courses/${courseId}/sales/booklet-covers.pdf`,
    { order_ids: orderIds, variant },
    { responseType: "blob" }
  );
  const blob = new Blob([res.data], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `kurs-${courseId}-kitabca-uzluk-${orderIds.length}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
}

export type FreeTicketAllowance = {
  course_id: number;
  course_name: string;
  quota: number;
  used: number;
  remaining: number;
};

export async function listFreeTicketAllowances() {
  const { data } = await api.get<FreeTicketAllowance[]>("/api/admin/free-ticket-allowances");
  return data;
}

export async function setFreeTicketAllowances(courseIds: number[], quota: number) {
  const { data } = await api.put<FreeTicketAllowance[]>("/api/admin/free-ticket-allowances", {
    course_ids: courseIds,
    quota,
  });
  return data;
}

export async function getCourseFreeTicketAllowance(courseId: number) {
  const { data } = await api.get<FreeTicketAllowance>(`/api/courses/${courseId}/free-ticket-allowance`);
  return data;
}

export async function listKassaExams(courseId: number) {
  const { data } = await api.get<KassaExam[]>(`/api/courses/${courseId}/kassa/exams`);
  return data;
}

export async function ensureKassaTicket(
  courseId: number,
  payload: { exam_id: number; price_amount?: number | null }
) {
  const { data } = await api.post<ExamTicket>(`/api/courses/${courseId}/kassa/ensure`, payload);
  return data;
}

export async function sellKassaTicket(
  courseId: number,
  payload: {
    exam_id: number;
    fin_code: string;
    full_name?: string;
    buyer_phone?: string;
    buyer_email?: string;
    student_number?: string;
    grade_level?: number | null;
    notes?: string;
    price_amount?: number | null;
    language_section?: "az" | "rus";
    foreign_language?: "ingilis" | "alman" | "fransiz" | "rus";
    sale_exam_type?: "sinif_1_8" | "monitorinq_4" | "monitorinq_6" | "buraxilis" | "blok";
    sale_block?: "1" | "2" | "3" | "4" | null;
    sale_subblock?: "informatika" | "cografiya" | null;
    complimentary?: boolean;
  }
) {
  const { data } = await api.post<TicketOrder>(`/api/courses/${courseId}/kassa/sell`, payload);
  return data;
}

export async function fetchSellingCourses(ticketId: number) {
  const { data } = await api.get<SellingCourse[]>(`/api/public/tickets/${ticketId}/selling-courses`);
  return data;
}

export type ExamCoursePrice = {
  course_id: number;
  course_name: string;
  ticket_id: number | null;
  price_amount: number;
  currency: string;
  list_price_amount: number;
  is_active: boolean;
  has_ticket: boolean;
  can_check?: boolean;
  grant_id?: number | null;
  grant_scan_price_cents?: number | null;
};

export async function listExamCoursePrices(examId: number) {
  const { data } = await api.get<ExamCoursePrice[]>(`/api/exams/${examId}/course-prices`);
  return data;
}

export async function setExamCoursePrice(
  examId: number,
  payload: {
    course_id: number;
    price_amount: number;
    is_active?: boolean | null;
    can_check?: boolean | null;
    grant_scan_price_cents?: number | null;
  },
) {
  const { data } = await api.put<ExamCoursePrice>(`/api/exams/${examId}/course-prices`, payload);
  return data;
}
