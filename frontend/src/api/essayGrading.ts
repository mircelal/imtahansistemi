import { api } from "./client";

export type GradingCounts = {
  total: number;
  graded: number;
  pending: number;
  doubtful?: number;
};

export type GraderBrief = {
  assignment_id: number;
  teacher_id: number;
  full_name: string;
  email: string;
  assigned_at: string | null;
};

export type ExamGradingSummary = {
  exam_id: number;
  exam_title: string;
  essay_grading_status: string;
  essay_results_submitted_at: string | null;
  essay_results_submitted_by: number | null;
  graders: GraderBrief[];
  counts: GradingCounts;
  can_submit: boolean;
  can_reopen: boolean;
};

export type GradingQueueExam = {
  exam_id: number;
  title: string;
  course_id: number | null;
  delivery_mode: string | null;
  essay_grading_status: string;
  essay_results_submitted_at: string | null;
  assigned_at: string | null;
  counts: GradingCounts;
};

export type GradingItem = {
  item_id: string;
  source: string;
  exam_id: number;
  question_id: number;
  question_number: number;
  stem: string;
  rubric: string | null;
  model_answer?: string | null;
  max_points: number;
  scale?: number | null;
  student_id: number | null;
  student_name: string;
  student_number: string | null;
  student_answer: string | null;
  has_crop: boolean;
  crop_url: string | null;
  awarded_points: number | null;
  notes: string | null;
  graded_at: string | null;
  graded_by: number | null;
  is_graded: boolean;
  ai_status?: string | null;
  ai_confidence?: number | null;
  ai_reason?: string | null;
  ai_suggested_points?: number | null;
  ai_ocr_text?: string | null;
  prev_item_id: string | null;
  next_item_id: string | null;
};

export type GradingItemsList = {
  exam_id: number;
  exam_title: string;
  essay_grading_status: string;
  counts: GradingCounts;
  items: GradingItem[];
  can_submit: boolean;
};

export async function listTeachers() {
  const { data } = await api.get<Array<{ id: number; email: string; full_name: string; role: string }>>(
    "/api/users/teachers"
  );
  return data;
}

export async function getExamGradingSummary(examId: number) {
  const { data } = await api.get<ExamGradingSummary>(`/api/exams/${examId}/grading-summary`);
  return data;
}

export async function putExamGraders(examId: number, teacherIds: number[]) {
  const { data } = await api.put<ExamGradingSummary>(`/api/exams/${examId}/graders`, {
    teacher_ids: teacherIds
  });
  return data;
}

export async function reopenExamGrading(examId: number) {
  const { data } = await api.post<ExamGradingSummary>(`/api/exams/${examId}/grading/reopen`);
  return data;
}

export async function fetchGradingQueue(status: "active" | "done" = "active") {
  const { data } = await api.get<GradingQueueExam[]>("/api/teacher/grading-queue", { params: { status } });
  return data;
}

export async function fetchGradingItems(
  examId: number,
  opts?: { questionNumber?: number; pendingOnly?: boolean; doubtfulOnly?: boolean }
) {
  const { data } = await api.get<GradingItemsList>(`/api/teacher/exams/${examId}/items`, {
    params: {
      ...(opts?.questionNumber != null ? { question_number: opts.questionNumber } : {}),
      ...(opts?.pendingOnly ? { pending_only: true } : {}),
      ...(opts?.doubtfulOnly ? { doubtful_only: true } : {})
    }
  });
  return data;
}

export async function fetchGradingItem(examId: number, itemId: string) {
  const { data } = await api.get<GradingItem>(
    `/api/teacher/exams/${examId}/items/${encodeURIComponent(itemId)}`
  );
  return data;
}

export async function saveGradingItem(
  examId: number,
  itemId: string,
  payload: { awarded_points: number; notes?: string | null }
) {
  const { data } = await api.put<GradingItem>(
    `/api/teacher/exams/${examId}/items/${encodeURIComponent(itemId)}`,
    payload
  );
  return data;
}

export async function submitExamGrading(examId: number) {
  const { data } = await api.post<{
    exam_id: number;
    essay_grading_status: string;
    essay_results_submitted_at: string | null;
    counts: GradingCounts;
  }>(`/api/teacher/exams/${examId}/submit`);
  return data;
}

export function gradingItemCropPath(examId: number, itemId: string) {
  return `/api/teacher/exams/${examId}/items/${encodeURIComponent(itemId)}/crop`;
}
