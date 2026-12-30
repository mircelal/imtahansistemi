import { api } from "./client";
import type { Exam } from "./exams";

export type SessionGradeSpec = {
  grade_level: number;
  language_section: "az" | "rus";
  /** Per sinif×dil; yoxdursa session `question_count` default. */
  question_count?: number;
  exam_category?: string;
  scoring_mode?:
    | "manual"
    | "buraxilis"
    | "monitorinq_iv"
    | "monitorinq_vi"
    | "monitorinq_4"
    | "monitorinq_6";
  score_rule_slug?: string | null;
  options_per_question?: number;
  use_dim_preset?: boolean;
  label?: string;
};

export type ExamSession = {
  id: number;
  title: string;
  description: string | null;
  course_id: number | null;
  scheduled_at: string | null;
  ends_at: string | null;
  venue: string | null;
  city: string | null;
  exam_category: string;
  delivery_mode: string;
  list_price_amount: number;
  list_price_currency: string;
  resale_enabled: boolean;
  /** Sinif tutumu + alət meta (`_visible_course_ids`, `_sales_fee_plan`, …) */
  capacity_matrix: Record<string, unknown>;
  created_by_id: number | null;
  is_active: boolean;
  created_at: string;
  children_count: number;
  children_ready: number;
};

export type ExamSessionDetail = ExamSession & {
  children: Exam[];
};

export type ExamSessionCreatePayload = {
  title: string;
  description?: string;
  course_id?: number | null;
  scheduled_at?: string | null;
  ends_at?: string | null;
  venue?: string;
  city?: string;
  exam_category?: string;
  delivery_mode?: string;
  list_price_amount?: number;
  resale_enabled?: boolean;
  capacity_matrix?: Record<string, unknown>;
  grades?: SessionGradeSpec[];
  scoring_mode?:
    | "manual"
    | "buraxilis"
    | "monitorinq_iv"
    | "monitorinq_vi"
    | "monitorinq_4"
    | "monitorinq_6";
  use_dim_preset?: boolean;
  question_count?: number;
  options_per_question?: number;
  columns_count?: number;
  content_mode?: "questions" | "answer_key_only";
  answer_sheet_preset_id?: number | null;
  duration_minutes?: number | null;
};

export async function listExamSessions(courseId?: number) {
  const { data } = await api.get<ExamSession[]>("/api/exam-sessions/", {
    params: courseId != null ? { course_id: courseId } : undefined,
  });
  return data;
}

export async function getExamSession(sessionId: number) {
  const { data } = await api.get<ExamSessionDetail>(`/api/exam-sessions/${sessionId}`);
  return data;
}

export async function createExamSession(payload: ExamSessionCreatePayload) {
  const { data } = await api.post<{ session: ExamSession; children: Exam[] }>(
    "/api/exam-sessions/",
    payload,
  );
  return data;
}

export async function addExamSessionChildren(
  sessionId: number,
  payload: {
    grades: SessionGradeSpec[];
    use_dim_preset?: boolean;
    question_count?: number;
  },
) {
  const { data } = await api.post<Exam[]>(`/api/exam-sessions/${sessionId}/children`, payload);
  return data;
}

export async function updateExamSession(
  sessionId: number,
  payload: Partial<ExamSessionCreatePayload> & {
    is_active?: boolean;
    propagate_schedule?: boolean;
  },
) {
  const { data } = await api.put<ExamSession>(`/api/exam-sessions/${sessionId}`, payload);
  return data;
}

export type SessionCourseSoldExam = {
  exam_id: number;
  exam_title: string;
  sale_types: string[];
  ticket_count: number;
  ticket_platform_amount: number;
  has_pdf: boolean;
  pdf_amount: number;
  scan_sheets: number;
  scan_amount: number;
  has_check_grant: boolean;
};

export type SessionCourse = {
  course_id: number;
  course_name?: string | null;
  per_ticket_amount: number | null;
  per_scan_amount: number | null;
  effective_mode?: string;
  check_enabled?: boolean | null;
  sold_ticket_count?: number;
  sold_pdf_count?: number;
  sold_scan_sheets?: number;
  total_platform_revenue?: number;
  detected_sale_types?: string[];
  sold_exams?: SessionCourseSoldExam[];
};

export type CoursePricingRow = {
  key: string;
  course_id: number | null;
  course_name: string;
  scope_type: "session" | "pdf_offer" | "scan_grant";
  session_id: number | null;
  exam_id: number | null;
  title: string;
  sale_type: "ticket" | "pdf_and_scan" | "scan_only";
  ticket_price: number | null;
  pdf_price: number | null;
  scan_price: number | null;
  currency: string;
  is_custom_price: boolean;
  updated_at: string | null;
};

export async function getCoursePricingSummary(courseId?: number) {
  const { data } = await api.get<CoursePricingRow[]>("/api/exam-sessions/course-pricing-summary", {
    params: courseId ? { course_id: courseId } : undefined,
  });
  return data;
}

export async function getSessionCourses(sessionId: number) {
  const { data } = await api.get<SessionCourse[]>(`/api/exam-sessions/${sessionId}/courses`);
  return data;
}

export async function putSessionCourses(sessionId: number, rows: SessionCourse[]) {
  const { data } = await api.put<SessionCourse[]>(`/api/exam-sessions/${sessionId}/courses`, rows);
  return data;
}

export async function patchSessionCourse(
  sessionId: number,
  courseId: number,
  payload: {
    per_ticket_amount: number | null;
    per_scan_amount: number | null;
    effective_mode?: string | null;
  }
) {
  const { data } = await api.patch<SessionCourse>(
    `/api/exam-sessions/${sessionId}/courses/${courseId}`,
    payload
  );
  return data;
}

export async function deleteExamSession(sessionId: number) {
  await api.delete(`/api/exam-sessions/${sessionId}`);
}

export type ReapplyFormatResult = {
  updated: string[];
  skipped: { title: string; reason: string }[];
};

export async function reapplySessionFormat(sessionId: number) {
  const { data } = await api.post<ReapplyFormatResult>(
    `/api/exam-sessions/${sessionId}/reapply-format`,
  );
  return data;
}

export async function downloadSessionAnswerKeyTemplate(sessionId: number) {
  const { data } = await api.get<Blob>(`/api/exam-sessions/${sessionId}/answer-key/template.xlsx`, {
    responseType: "blob",
  });
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = `cavab-acari-sessiya-${sessionId}.xlsx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function importSessionAnswerKeyExcel(sessionId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{
    message: string;
    results: Array<{ grade: number; language: string; exam_id: number; saved: number; errors: string[] }>;
    missing_children: string[];
  }>(`/api/exam-sessions/${sessionId}/answer-key/import`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}
