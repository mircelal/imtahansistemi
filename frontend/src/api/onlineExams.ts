import { api } from "./client";

export type AdminOnlineAttempt = {
  id: number;
  exam_id: number;
  user_id: number;
  student_id: number | null;
  attempt_no?: number;
  status: string;
  started_at: string;
  deadline_at: string;
  submitted_at: string | null;
  score: number | null;
  max_score: number | null;
  leave_count: number;
  leave_seconds_total: number;
  close_reason?: string | null;
  essay_pending: number;
  buyer_name: string | null;
  buyer_email: string | null;
};

export type AdminOnlineAttemptDetail = AdminOnlineAttempt & {
  answers: Record<string, string | null>;
  proctor_events: Array<{ event: string; at?: string; leave_seconds?: number; meta?: Record<string, unknown> }>;
  score_breakdown: Record<string, unknown>;
  questions: Array<{
    id: number;
    order_index: number;
    display_no?: number;
    qtype: string;
    stem: string;
    options?: Record<string, unknown> | unknown[] | null;
    points: number;
    student_answer?: string | null;
  }>;
  essay_grades: Array<{
    id: number;
    question_id: number;
    question_number: number;
    awarded_points: number;
    max_points: number;
    notes: string | null;
    graded_at: string | null;
  }>;
};

export async function listOnlineAttempts(examId: number) {
  const { data } = await api.get<AdminOnlineAttempt[]>(`/api/admin/online-exams/${examId}/attempts`);
  return data;
}

export async function getOnlineAttempt(attemptId: number) {
  const { data } = await api.get<AdminOnlineAttemptDetail>(`/api/admin/online-exams/attempts/${attemptId}`);
  return data;
}

export async function gradeOnlineEssay(
  attemptId: number,
  payload: { question_id: number; awarded_points: number; notes?: string }
) {
  const { data } = await api.post(`/api/admin/online-exams/attempts/${attemptId}/grade-essay`, payload);
  return data as { ok: boolean; score: number; max_score: number };
}

export async function publishOnlineResults(examId: number) {
  const { data } = await api.post<{ ok: boolean; results_published_at: string; results_policy: string }>(
    `/api/admin/online-exams/${examId}/publish-results`
  );
  return data;
}
