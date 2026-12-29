import { api } from "./client";

export async function getBookletBackground(courseId: number): Promise<boolean> {
  const { data } = await api.get<{ has_background: boolean }>(`/api/courses/${courseId}/booklet-background`);
  return data.has_background;
}

export async function uploadBookletBackground(courseId: number, file: File): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  await api.post(`/api/courses/${courseId}/booklet-background`, form);
}

export async function deleteBookletBackground(courseId: number): Promise<void> {
  await api.delete(`/api/courses/${courseId}/booklet-background`);
}

export type BookletMode = "named" | "anonymous" | "both";
export type BookletEntryMode = "named" | "anonymous";
export type BookletSection = "az" | "rus";

export type Course = {
  id: number;
  name: string;
  description: string | null;
  manager_id: number;
  has_logo?: boolean;
  created_at: string;
  is_active: boolean;
  can_create_own_exams?: boolean;
  can_check_answers?: boolean;
  can_design_sheets?: boolean;
  menu_permissions?: string[];
  scan_price_cents?: number | null;
  booklet_mode?: BookletMode;
  booklet_unit_price?: number;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  map_url?: string | null;
  region_id?: number | null;
  area_id?: number | null;
};

export async function listCourses() {
  const { data } = await api.get<Course[]>("/api/courses/");
  return data;
}

export async function getCourse(courseId: number) {
  const { data } = await api.get<Course>(`/api/courses/${courseId}`);
  return data;
}

export type CourseDashboardStats = {
  students_count: number;
  operators_count: number;
  exams_own_count: number;
  tickets_active_count: number;
  orders_pending_count: number;
  orders_confirmed_today: number;
  wallet_balance: number;
  wallet_currency: string;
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
  scan_price_per_sheet?: number;
  estimated_sheets_remaining?: number | null;
};

export type CourseDashboardExamBrief = {
  id: number;
  title: string;
  scheduled_at: string | null;
  venue: string | null;
  city: string | null;
  delivery_mode: string;
  question_count: number;
  is_active: boolean;
  list_price_amount: number;
  list_price_currency: string;
};

export type CourseDashboardPlatformExam = {
  id: number;
  title: string;
  scheduled_at: string | null;
  venue: string | null;
  city: string | null;
  delivery_mode: string;
  seat_quota: number | null;
  seat_remaining: number | null;
  has_course_ticket: boolean;
  course_ticket_id: number | null;
  list_price_amount: number;
  list_price_currency: string;
  resale_enabled?: boolean;
  can_check?: boolean;
  grant_scan_price_cents?: number | null;
};

export type CourseDashboardTicketBrief = {
  id: number;
  title: string;
  exam_id: number | null;
  exam_title: string | null;
  exam_scope: string | null;
  price_amount: number;
  currency: string;
  quota: number | null;
  confirmed_count: number;
  remaining_quota: number | null;
  sale_status: string;
  is_active: boolean;
};

export type CourseDashboard = {
  course_id: number;
  course_name: string;
  course_description: string | null;
  has_logo: boolean;
  manager_id: number;
  manager_name: string | null;
  is_active: boolean;
  can_create_own_exams?: boolean;
  can_check_answers?: boolean;
  can_design_sheets?: boolean;
  menu_permissions?: string[];
  scan_price_cents?: number | null;
  booklet_mode?: BookletMode;
  booklet_unit_price?: number;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  map_url?: string | null;
  region_id?: number | null;
  area_id?: number | null;
  stats: CourseDashboardStats;
  exams_own: CourseDashboardExamBrief[];
  exams_platform_open: CourseDashboardPlatformExam[];
  tickets: CourseDashboardTicketBrief[];
};

export async function getCourseDashboard(courseId: number) {
  const { data } = await api.get<CourseDashboard>(`/api/courses/${courseId}/dashboard`);
  return data;
}

export async function listPlatformExams(courseId: number) {
  const { data } = await api.get<CourseDashboardPlatformExam[]>(`/api/courses/${courseId}/platform-exams`);
  return data;
}

export async function createCourse(payload: {
  name: string;
  description?: string;
  manager_id: number;
  is_active: boolean;
  can_create_own_exams?: boolean;
  can_check_answers?: boolean;
  can_design_sheets?: boolean;
  scan_price_cents?: number | null;
}) {
  const { data } = await api.post<Course>("/api/courses/", payload);
  return data;
}

export type CourseSetupPayload = {
  name: string;
  description?: string;
  is_active?: boolean;
  can_create_own_exams?: boolean;
  can_check_answers?: boolean;
  can_design_sheets?: boolean;
  menu_permissions?: string[];
  scan_price_cents?: number | null;
  booklet_mode?: BookletMode;
  booklet_unit_price?: number;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  map_url?: string | null;
  region_id?: number | null;
  area_id?: number | null;
  initial_wallet_amount?: number | null;
  manager_mode: "new" | "existing" | "self";
  manager_user_id?: number;
  manager?: {
    full_name: string;
    email: string;
    password: string;
    phone?: string;
  };
};

export type CourseSetup = Course & {
  manager_email: string | null;
  manager_name: string | null;
  manager_created: boolean;
};

export async function setupCourse(payload: CourseSetupPayload) {
  const { data } = await api.post<CourseSetup>("/api/courses/setup", payload);
  return data;
}

export async function updateCourse(
  courseId: number,
  payload: {
    name?: string;
    description?: string | null;
    manager_id?: number;
    is_active?: boolean;
    can_create_own_exams?: boolean;
    can_check_answers?: boolean;
    can_design_sheets?: boolean;
    menu_permissions?: string[];
    scan_price_cents?: number | null;
    booklet_mode?: BookletMode;
    booklet_unit_price?: number;
    address?: string | null;
    phone?: string | null;
    email?: string | null;
    map_url?: string | null;
    region_id?: number | null;
    area_id?: number | null;
  }
) {
  const { data } = await api.put<Course>(`/api/courses/${courseId}`, payload);
  return data;
}

export type CourseBookletEntry = {
  id: number;
  course_id: number;
  mode: BookletMode;
  grade_level: number;
  language_section: BookletSection;
  exam_type_slug: string;
  block_code: string | null;
  display_name: string | null;
  first_name: string | null;
  last_name: string | null;
  father_name: string | null;
  fin_code: string | null;
  unit_price: number;
  created_at: string;
  created_by_id: number | null;
};

export type CourseBookletEntryCreate = {
  mode?: BookletEntryMode;
  grade_level: number;
  language_section: BookletSection;
  exam_type_slug: string;
  block_code?: string | null;
  display_name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  father_name?: string | null;
  fin_code?: string | null;
};

export type CourseBookletSummaryCell = {
  language_section: BookletSection;
  grade_level: number;
  exam_type_slug: string;
  block_code: string | null;
  count: number;
};

export type CourseBookletSummary = {
  course_id: number;
  booklet_mode: BookletMode;
  booklet_unit_price: number;
  total: number;
  cells: CourseBookletSummaryCell[];
};

export async function listBookletEntries(
  courseId: number,
  params?: { grade?: number; section?: BookletSection }
) {
  const { data } = await api.get<CourseBookletEntry[]>(`/api/courses/${courseId}/booklet-entries`, {
    params,
  });
  return data;
}

export async function createBookletEntry(courseId: number, payload: CourseBookletEntryCreate) {
  const { data } = await api.post<CourseBookletEntry>(
    `/api/courses/${courseId}/booklet-entries`,
    payload
  );
  return data;
}

export async function getBookletSummary(courseId: number) {
  const { data } = await api.get<CourseBookletSummary>(
    `/api/courses/${courseId}/booklet-entries/summary`
  );
  return data;
}

export async function downloadBookletCoversPdf(
  courseId: number,
  params?: { grade?: number; section?: BookletSection }
) {
  const res = await api.get(`/api/courses/${courseId}/booklet-covers.pdf`, {
    params,
    responseType: "blob",
  });
  const blob = new Blob([res.data], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  const parts = [`kitabca-uzluk-kurs-${courseId}`];
  if (params?.grade != null) parts.push(`sinif-${params.grade}`);
  if (params?.section) parts.push(params.section);
  a.download = `${parts.join("-")}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
}

export type CourseSheetAssignment = {
  id: number;
  course_id: number;
  preset_id: number | null;
  preset_name: string | null;
  stock_id: number | null;
  stock_name: string | null;
  exam_id: number | null;
  exam_title: string | null;
  note: string | null;
  created_at: string | null;
};

export type CourseStudentResult = {
  result_id: number;
  session_id: number;
  exam_id: number;
  exam_title: string;
  exam_is_platform: boolean;
  student_id: number | null;
  student_number: string | null;
  student_name: string | null;
  score: number | null;
  status: string;
  created_at: string | null;
};

export async function listCourseSheetAssignments(courseId: number) {
  const { data } = await api.get<CourseSheetAssignment[]>(`/api/courses/${courseId}/sheet-assignments`);
  return data;
}

export type CourseRating = {
  active: boolean;
  starts_on: string;
  exam_title: string | null;
  held_on: string | null;
  groups: {
    kind: "course" | "grade" | "subject" | "category";
    title: string;
    total: number;
    rows: { student_id: number; full_name: string; student_number: string | null; points: number; rank: number }[];
  }[];
};

export async function getCourseRating(courseId: number) {
  const { data } = await api.get<CourseRating>(`/api/courses/${courseId}/rating`);
  return data;
}

export async function listCourseStudentResults(courseId: number, examId?: number) {
  const { data } = await api.get<CourseStudentResult[]>(`/api/courses/${courseId}/student-results`, {
    params: examId != null ? { exam_id: examId } : undefined,
  });
  return data;
}

export async function deleteCourse(courseId: number) {
  await api.delete(`/api/courses/${courseId}`);
}

export async function uploadCourseLogo(courseId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  await api.post(`/api/courses/${courseId}/logo`, form);
}

export async function deleteCourseLogo(courseId: number) {
  await api.delete(`/api/courses/${courseId}/logo`);
}

export type Student = {
  id: number;
  course_id: number;
  student_number: string;
  full_name: string;
  grade_level?: number | null;
  language_section?: string | null;
  created_at: string;
  login_user_id?: number | null;
  login_email?: string | null;
};

export type StudentsSummary = {
  total: number;
  with_cabinet: number;
  without_cabinet: number;
  with_results: number;
  avg_exams_per_student: number | null;
};

const STUDENTS_PAGE_MAX = 200;

export async function getCourseStudentsSummary(courseId: number) {
  const { data } = await api.get<StudentsSummary>(`/api/courses/${courseId}/students/summary`);
  return data;
}

/** Kurs şagirdlərini səhifələyərək gətirir (server limiti: 200/sorğu). */
export async function listStudents(courseId: number) {
  const items: Student[] = [];
  let offset = 0;
  let total = Number.POSITIVE_INFINITY;

  while (offset < total) {
    const { data } = await api.get<{ items: Student[]; total: number }>(
      `/api/courses/${courseId}/students?limit=${STUDENTS_PAGE_MAX}&offset=${offset}`,
    );
    items.push(...data.items);
    total = data.total;
    offset += STUDENTS_PAGE_MAX;
    if (data.items.length === 0) break;
  }

  return items;
}

export async function createStudent(
  courseId: number,
  payload: {
    student_number?: string | null;
    full_name: string;
    grade_level?: number | null;
    language_section?: string | null;
  },
) {
  const { data } = await api.post<Student>(`/api/courses/${courseId}/students`, payload);
  return data;
}

export async function createStudentLogin(
  courseId: number,
  studentId: number,
  payload: { email: string; password: string; full_name?: string }
) {
  const { data } = await api.post<{ id: number; email: string }>(
    `/api/courses/${courseId}/students/${studentId}/login`,
    payload
  );
  return data;
}

export async function uploadStudentsBulk(courseId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{ inserted: number }>(`/api/courses/${courseId}/students/bulk`, form);
  return data;
}

export type CourseOperatorMember = {
  user_id: number;
  email: string;
  full_name: string;
  menu_permissions?: string[];
};

export type CourseStaffMember = {
  user_id: number;
  email: string;
  full_name: string;
  phone?: string | null;
  role: string;
  kind: "manager" | "operator";
  menu_permissions?: string[];
};

export async function listCourseOperators(courseId: number) {
  const { data } = await api.get<CourseOperatorMember[]>(`/api/courses/${courseId}/operators`);
  return data;
}

export async function listCourseStaff(courseId: number) {
  const { data } = await api.get<CourseStaffMember[]>(`/api/courses/${courseId}/staff`);
  return data;
}

export async function updateCourseStaff(
  courseId: number,
  staffUserId: number,
  payload: { full_name?: string; email?: string; phone?: string | null; menu_permissions?: string[] }
) {
  const { data } = await api.put<CourseStaffMember>(
    `/api/courses/${courseId}/staff/${staffUserId}`,
    payload
  );
  return data;
}

export async function resetCourseStaffPassword(
  courseId: number,
  staffUserId: number,
  password: string
) {
  await api.post(`/api/courses/${courseId}/staff/${staffUserId}/reset-password`, { password });
}

export async function attachCourseOperator(
  courseId: number,
  operator_user_id: number,
  menu_permissions?: string[]
) {
  const { data } = await api.post<CourseOperatorMember>(`/api/courses/${courseId}/operators`, {
    operator_user_id,
    ...(menu_permissions !== undefined ? { menu_permissions } : {}),
  });
  return data;
}

export async function inviteCourseOperator(
  courseId: number,
  payload: { email: string; full_name: string; password: string; menu_permissions?: string[] }
) {
  const { data } = await api.post<CourseOperatorMember>(`/api/courses/${courseId}/operators/invite`, payload);
  return data;
}

export async function detachCourseOperator(courseId: number, operatorUserId: number) {
  await api.delete(`/api/courses/${courseId}/operators/${operatorUserId}`);
}

export type CourseOperatorSalesOverviewItem = {
  user_id: number;
  full_name: string;
  email: string;
  phone?: string | null;
  is_active: boolean;
  menu_permissions: string[];
  students_count: number;
  tickets: number;
  revenue: number;
  course_share: number;
  last_sale_at?: string | null;
};

export type CourseOperatorSaleOrderItem = {
  order_id: number;
  created_at: string;
  buyer_name: string;
  buyer_phone?: string | null;
  exam_title?: string | null;
  ticket_title: string;
  quantity: number;
  amount: number;
  course_share: number;
  currency: string;
};

export async function listCourseOperatorsSalesOverview(
  courseId: number,
  params?: { date_from?: string; date_to?: string }
) {
  const { data } = await api.get<CourseOperatorSalesOverviewItem[]>(
    `/api/courses/${courseId}/operators/sales-overview`,
    { params }
  );
  return data;
}

export async function listCourseOperatorSales(
  courseId: number,
  operatorUserId: number,
  params?: { date_from?: string; date_to?: string }
) {
  const { data } = await api.get<CourseOperatorSaleOrderItem[]>(
    `/api/courses/${courseId}/operators/${operatorUserId}/sales`,
    { params }
  );
  return data;
}

export async function listCourseOperatorActivity(
  courseId: number,
  operatorUserId: number,
  params?: {
    category?: string;
    date_from?: string;
    date_to?: string;
    limit?: number;
  }
) {
  const { data } = await api.get<import("./users").UserActivityItem[]>(
    `/api/courses/${courseId}/operators/${operatorUserId}/activity`,
    { params }
  );
  return data;
}
