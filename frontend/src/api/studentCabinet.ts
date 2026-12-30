import { api } from "./client";

export type SeasonRating = {
  active: boolean;
  starts_on: string;
  points: number;
  exam_count: number;
  rank: number | null;
  total: number;
  points_to_next: number | null;
  extra: { kind: string; title: string; unit: string; points: number; rank: number; total: number }[];
};

export type CatalogExam = {
  id: number;
  title: string;
  description?: string | null;
  scheduled_at: string | null;
  lifecycle_status: string;
  delivery_mode: string;
  city: string | null;
  venue: string | null;
  venue_name: string | null;
  region_name: string | null;
  area_name: string | null;
  exam_category: string;
  duration_minutes: number | null;
  list_price_amount: number;
  min_ticket_price: number | null;
  list_price_currency: string;
  tickets_available: number;
  latitude: number | null;
  longitude: number | null;
  distance_km: number | null;
};

export type CatalogExamDetail = CatalogExam & {
  description: string | null;
  tickets: { id: number; title: string; price_amount: number; currency: string; sale_status: string; remaining_quota?: number | null }[];
};

export type OnlineSessions = {
  student_grade: number | null;
  student_language: string | null;
  sessions: {
    title: string;
    scheduled_at: string | null;
    lifecycle_status: string;
    kinds: { label: string; exams: { exam_id: number; grade_level: number | null; language_section: string | null }[] }[];
  }[];
};

export type OnlineAccess = {
  exam_id: number;
  title: string;
  description: string | null;
  is_free: boolean;
  price_amount: number;
  currency: string;
  scheduled_at: string | null;
  duration_minutes: number | null;
  window_phase: string;
  entitled: boolean;
  entitlement_reason: string | null;
  payment_path: string;
  attempt_id: number | null;
  can_start: boolean;
  can_resume: boolean;
  can_view_result: boolean;
  ready_message: string | null;
};

export type OnlineQuestion = {
  id: number;
  display_no: number;
  qtype: string;
  stem: string;
  options: Record<string, string> | string[] | null;
  multi: boolean;
};

export type OnlineAttempt = {
  id: number;
  exam_id: number;
  status: string;
  seconds_remaining: number;
  navigation_mode: string;
  answers: Record<string, string | null>;
  questions: OnlineQuestion[];
  score: number | null;
  max_score: number | null;
  show_results: boolean;
};

export type SelfCheckExam = {
  exam_id: number;
  title: string;
  available: boolean;
  has_answer_key: boolean;
};

export type SelfCheckForm = {
  exam_id: number;
  title: string;
  variants: string[];
  options: string[];
  questions: { n: number; type: string }[];
  note: string;
};

export type SelfCheckResult = {
  score: number;
  max_score: number;
  note: string;
  questions: { n: number; answer: string; status: string; earned: number; max: number }[];
};

export type StudentNote = {
  id: number;
  kind: string;
  title: string;
  body: string;
  data: Record<string, unknown>;
  is_read: boolean;
  created_at: string;
};

export async function fetchSeasonRating() {
  const { data } = await api.get<SeasonRating>("/api/me/student/rating");
  return data;
}

export async function fetchCatalogExams(opts?: { lat?: number; lng?: number; region_id?: number; area_id?: number; radius_km?: number }) {
  const { data } = await api.get<CatalogExam[]>("/api/student/exams", {
    params: {
      near_lat: opts?.lat,
      near_lng: opts?.lng,
      region_id: opts?.region_id,
      area_id: opts?.area_id,
      radius_km: opts?.radius_km,
    },
  });
  return data;
}

export async function fetchCatalogExam(id: number) {
  const { data } = await api.get<CatalogExamDetail>(`/api/student/exams/${id}`);
  return data;
}

export async function fetchOnlineSessions() {
  const { data } = await api.get<OnlineSessions>("/api/student/online-sessions");
  return data;
}

export async function fetchSelfCheckExams() {
  const { data } = await api.get<{ exams: SelfCheckExam[]; note: string }>("/api/student/self-check/exams");
  return data;
}

export async function fetchSelfCheckForm(examId: number) {
  const { data } = await api.get<SelfCheckForm>(`/api/student/self-check/exams/${examId}`);
  return data;
}

export async function submitSelfCheck(examId: number, variant: string | null, answers: Record<string, string>) {
  const { data } = await api.post<SelfCheckResult>(`/api/student/self-check/exams/${examId}/check`, { variant, answers });
  return data;
}

export async function readSelfCheckPhotos(examId: number, files: File[]) {
  const form = new FormData();
  for (const file of files) form.append("files", file);
  const { data } = await api.post<{ variant: string | null; answers: Record<string, string> }>(
    `/api/student/self-check/exams/${examId}/read`,
    form,
  );
  return data;
}

export async function fetchOnlineAccess(examId: number) {
  const { data } = await api.get<OnlineAccess>(`/api/student/online-exams/${examId}/access`);
  return data;
}

export async function enrollOnlineExam(examId: number) {
  const { data } = await api.post<{ checkout_url: string | null; is_free: boolean }>(`/api/student/online-exams/${examId}/enroll`);
  return data;
}

export async function startOnlineExam(examId: number) {
  const { data } = await api.post<OnlineAttempt>(`/api/student/online-exams/${examId}/start`);
  return data;
}

export async function fetchOnlineAttempt(attemptId: number) {
  const { data } = await api.get<OnlineAttempt>(`/api/student/online-exams/attempts/${attemptId}`);
  return data;
}

export async function saveOnlineAnswers(attemptId: number, answers: Record<string, string>) {
  await api.put(`/api/student/online-exams/attempts/${attemptId}/answers`, { answers });
}

export async function heartbeatOnlineAttempt(attemptId: number) {
  const { data } = await api.post<{ auto_submitted: boolean; seconds_remaining: number }>(
    `/api/student/online-exams/attempts/${attemptId}/heartbeat`,
    { events: [] },
  );
  return data;
}

export async function submitOnlineAttempt(attemptId: number) {
  const { data } = await api.post<{ score: number | null; max_score: number | null; show_results: boolean; essay_pending: number }>(
    `/api/student/online-exams/attempts/${attemptId}/submit`,
  );
  return data;
}

export async function fetchUnreadCount() {
  const { data } = await api.get<{ unread_count: number }>("/api/me/student/notifications/unread-count");
  return data.unread_count;
}

export async function fetchStudentNotes() {
  const { data } = await api.get<StudentNote[]>("/api/me/student/notifications");
  return data;
}

export async function markNotesRead() {
  await api.post("/api/me/student/notifications/read-all");
}

export async function markNoteRead(id: number) {
  await api.post(`/api/me/student/notifications/${id}/read`);
}
