import { api } from "./client";

export type OpenQuestionAccess = {
  is_admin: boolean;
  is_manager: boolean;
  is_operator: boolean;
  is_marker: boolean;
  can_view_courses: boolean;
  can_assign_tasks: boolean;
  can_manage_markers: boolean;
  can_approve_results: boolean;
  can_view_finance: boolean;
  can_pay_markers: boolean;
  allowed_course_ids: number[];
  allowed_subjects: string[];
};

export type OpenQuestionDashboardActivity = {
  exam_id: number;
  exam_title: string;
  course_name: string;
  total: number;
  graded: number;
  pending: number;
  status: string;
};

export type OpenQuestionDashboard = {
  total_questions: number;
  in_progress_questions: number;
  awaiting_approval_questions: number;
  completed_questions: number;
  ai_graded_count: number;
  marker_graded_count: number;
  active_markers_count: number;
  active_operators_count: number;
  exams_with_open_questions: number;
  pending_wallet_azn: number;
  approved_unpaid_azn: number;
  paid_total_azn: number;
  recent_exams: OpenQuestionDashboardActivity[];
};

export type OpenQuestionCourse = {
  course_id: number;
  course_name: string;
  exams_count: number;
  total_items: number;
  graded_items: number;
  pending_items: number;
};

export type OpenQuestionCourseExam = {
  exam_id: number;
  title: string;
  grade_level: number | null;
  open_question_count: number;
  total_items: number;
  graded_items: number;
  pending_items: number;
  doubtful_items: number;
  grading_mode: string;
  essay_grading_status: string;
  assigned_markers: { user_id: number; full_name: string; subjects: string[] }[];
};

export type MarkerProfile = {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  phone: string | null;
  subjects: string[];
  grades: number[];
  default_rate_azn: number;
  subject_rates: Record<string, number>;
  daily_limit: number;
  is_active: boolean;
  notes: string | null;
  graded_count: number;
  pending_count: number;
  pending_balance_azn: number;
  approved_balance_azn: number;
  paid_total_azn: number;
  created_at: string | null;
};

export type MarkerProfileCreatePayload = {
  full_name: string;
  email: string;
  phone?: string | null;
  password: string;
  subjects: string[];
  grades: number[];
  default_rate_azn: number;
  subject_rates: Record<string, number>;
  daily_limit: number;
  is_active: boolean;
  notes?: string | null;
};

export type MarkerProfileUpdatePayload = {
  full_name?: string;
  phone?: string | null;
  password?: string;
  subjects?: string[];
  grades?: number[];
  default_rate_azn?: number;
  subject_rates?: Record<string, number>;
  daily_limit?: number;
  is_active?: boolean;
  notes?: string | null;
};

export type EssayOperator = {
  id: number;
  user_id: number;
  full_name: string;
  email: string;
  phone: string | null;
  course_ids: number[];
  subjects: string[];
  can_view_courses: boolean;
  can_assign_tasks: boolean;
  can_manage_markers: boolean;
  can_approve_results: boolean;
  can_view_finance: boolean;
  can_pay_markers: boolean;
  is_active: boolean;
  created_at: string | null;
};

export type EssayOperatorCreatePayload = {
  full_name: string;
  email: string;
  phone?: string | null;
  password: string;
  course_ids: number[];
  subjects: string[];
  can_view_courses: boolean;
  can_assign_tasks: boolean;
  can_manage_markers: boolean;
  can_approve_results: boolean;
  can_view_finance: boolean;
  can_pay_markers: boolean;
  is_active: boolean;
};

export type EssayOperatorUpdatePayload = Partial<Omit<EssayOperatorCreatePayload, "email">>;

export const COMMON_SUBJECTS = [
  "Riyaziyyat",
  "Azərbaycan dili",
  "İngilis dili",
  "Rus dili",
  "Fizika",
  "Kimya",
  "Biologiya",
  "Tarix",
  "Coğrafiya",
  "Ədəbiyyat",
  "İnformatika",
];

export async function getOpenQuestionAccess() {
  const { data } = await api.get<OpenQuestionAccess>("/api/open-questions/me/access");
  return data;
}

export async function getOpenQuestionDashboard() {
  const { data } = await api.get<OpenQuestionDashboard>("/api/open-questions/dashboard");
  return data;
}

export async function listOpenQuestionCourses() {
  const { data } = await api.get<OpenQuestionCourse[]>("/api/open-questions/courses");
  return data;
}

export async function listOpenQuestionCourseExams(courseId: number) {
  const { data } = await api.get<OpenQuestionCourseExam[]>(
    `/api/open-questions/courses/${courseId}/exams`
  );
  return data;
}

export async function configureExamGrading(
  examId: number,
  payload: { mode: "ai" | "marker" | "mixed"; marker_user_ids: number[]; run_ai_now?: boolean }
) {
  const { data } = await api.post<{
    exam_id: number;
    mode: string;
    assigned_markers_count: number;
    tasks_synced: number;
    ai_graded_count: number;
    message: string;
  }>(`/api/open-questions/exams/${examId}/configure-grading`, payload);
  return data;
}

export async function listMarkers() {
  const { data } = await api.get<MarkerProfile[]>("/api/open-questions/markers");
  return data;
}

export async function createMarker(payload: MarkerProfileCreatePayload) {
  const { data } = await api.post<MarkerProfile>("/api/open-questions/markers", payload);
  return data;
}

export async function updateMarker(markerId: number, payload: MarkerProfileUpdatePayload) {
  const { data } = await api.patch<MarkerProfile>(`/api/open-questions/markers/${markerId}`, payload);
  return data;
}

export async function listEssayOperators() {
  const { data } = await api.get<EssayOperator[]>("/api/open-questions/operators");
  return data;
}

export async function createEssayOperator(payload: EssayOperatorCreatePayload) {
  const { data } = await api.post<EssayOperator>("/api/open-questions/operators", payload);
  return data;
}

export async function updateEssayOperator(operatorId: number, payload: EssayOperatorUpdatePayload) {
  const { data } = await api.patch<EssayOperator>(
    `/api/open-questions/operators/${operatorId}`,
    payload
  );
  return data;
}

export type EssayTaskItem = {
  id: number;
  exam_id: number;
  exam_title: string;
  course_id: number | null;
  course_name: string;
  item_id: string;
  subject_name: string | null;
  grade_level: number | null;
  question_number: number;
  grading_mode: string;
  distribution_mode: string;
  marker_user_id: number | null;
  marker_name: string | null;
  status: string;
  rate_azn: number;
  marker_points: number | null;
  ai_points: number | null;
  approved_points: number | null;
  assigned_at: string | null;
  graded_at: string | null;
};

export type DistributeTasksPayload = {
  exam_id: number;
  distribution_mode: "manual" | "auto" | "mixed";
  grading_mode: "marker" | "mixed" | "ai";
  subject_name?: string | null;
  marker_user_ids: number[];
  quantity?: number | null;
};

export type DistributeTasksResult = {
  exam_id: number;
  total_synced: number;
  assigned_count: number;
  remaining_unassigned: number;
  allocations: { marker_user_id: number; marker_name: string; assigned_count: number; rate_azn: number }[];
  message: string;
};

export type AiExamSummary = {
  exam_id: number;
  exam_title: string;
  course_name: string;
  total: number;
  pending: number;
  confirmed: number;
  doubtful: number;
  mismatch: number;
  error: number;
  skipped: number;
};

export type AiReviewAlert = {
  exam_id: number;
  exam_title: string;
  item_id: string;
  question_number: number;
  student_name: string;
  ai_status: string;
  ai_confidence: number | null;
  ai_suggested_points: number | null;
  max_points: number;
  ai_reason: string | null;
};

export type AiOverview = {
  total_items: number;
  pending: number;
  confirmed: number;
  doubtful: number;
  mismatch: number;
  error: number;
  skipped: number;
  exams: AiExamSummary[];
  alerts: AiReviewAlert[];
};

export async function listOpenQuestionTasks(params?: {
  exam_id?: number;
  course_id?: number;
  subject_name?: string;
  marker_user_id?: number;
  status?: string;
  limit?: number;
}) {
  const { data } = await api.get<EssayTaskItem[]>("/api/open-questions/tasks", { params });
  return data;
}

export async function distributeOpenQuestionTasks(payload: DistributeTasksPayload) {
  const { data } = await api.post<DistributeTasksResult>("/api/open-questions/tasks/distribute", payload);
  return data;
}

export async function reassignOpenQuestionTask(
  taskId: number,
  payload: { marker_user_id: number | null; status?: "pending" | "assigned" | "revision_requested" }
) {
  const { data } = await api.patch<EssayTaskItem>(`/api/open-questions/tasks/${taskId}/reassign`, payload);
  return data;
}

export async function getAiOverview() {
  const { data } = await api.get<AiOverview>("/api/open-questions/ai/overview");
  return data;
}

export async function runExamAiGrading(examId: number, retryErrors = false) {
  const { data } = await api.post<{ exam_id: number; graded_count: number; message: string }>(
    `/api/open-questions/ai/run/${examId}`,
    { retry_errors: retryErrors }
  );
  return data;
}

// ─────────────────────────────────────────────────────────────────────────────
// M3: Marker şəxsi kabineti və anonim sürətli yoxlama
// ─────────────────────────────────────────────────────────────────────────────

export type MarkerWalletTx = {
  id: number;
  marker_user_id?: number | null;
  marker_name?: string | null;
  tx_type: string;
  amount_azn: number;
  exam_id: number | null;
  exam_title: string | null;
  subject_name: string | null;
  question_count: number;
  rate_azn: number;
  note: string | null;
  created_at: string;
};

export type MarkerNotification = {
  id: number;
  kind: string;
  title: string;
  body: string;
  exam_id: number | null;
  task_id: number | null;
  is_read: boolean;
  created_at: string;
};

export type MarkerCabinetSummary = {
  user_id: number;
  full_name: string;
  email: string;
  is_active: boolean;
  has_profile: boolean;
  subjects: string[];
  grades: number[];
  default_rate_azn: number;
  subject_rates: Record<string, number>;
  daily_limit: number;
  assigned_count: number;
  pending_count: number;
  revision_count: number;
  graded_count: number;
  approved_count: number;
  today_graded_count: number;
  pending_balance_azn: number;
  approved_balance_azn: number;
  paid_out_azn: number;
  unread_notifications_count: number;
  notifications: MarkerNotification[];
  recent_transactions: MarkerWalletTx[];
};

export type MarkerTaskListItem = {
  task_id: number;
  anonymous_code: string;
  exam_id: number;
  exam_title: string;
  course_name: string | null;
  item_id: string;
  source: string;
  question_number: number;
  subject_name: string | null;
  grade_level: number | null;
  status: string;
  rate_azn: number;
  max_points: number;
  scale: number | null;
  marker_points: number | null;
  approved_points: number | null;
  has_crop: boolean;
  assigned_at: string | null;
  graded_at: string | null;
  review_notes: string | null;
};

export type MarkerTaskDetail = MarkerTaskListItem & {
  stem: string;
  rubric: string | null;
  model_answer: string | null;
  student_answer: string | null;
  notes: string | null;
  crop_url: string | null;
  prev_task_id: number | null;
  next_task_id: number | null;
  next_pending_task_id: number | null;
};

export type MarkerGradeTaskResult = {
  task_id: number;
  status: string;
  awarded_points: number;
  rate_azn: number;
  pending_balance_azn: number;
  next_pending_task_id: number | null;
};

export async function getMarkerCabinet() {
  const { data } = await api.get<MarkerCabinetSummary>("/api/open-questions/marker/cabinet");
  return data;
}

export async function listMyMarkerTasks(params?: {
  status?: string;
  subject_name?: string;
  exam_id?: number;
  limit?: number;
}) {
  const { data } = await api.get<MarkerTaskListItem[]>("/api/open-questions/marker/tasks", { params });
  return data;
}

export async function getMyMarkerTaskDetail(taskId: number) {
  const { data } = await api.get<MarkerTaskDetail>(`/api/open-questions/marker/tasks/${taskId}`);
  return data;
}

export function markerTaskCropPath(taskId: number) {
  return `/api/open-questions/marker/tasks/${taskId}/crop`;
}

export async function gradeMyMarkerTask(
  taskId: number,
  payload: { awarded_points: number; notes?: string | null }
) {
  const { data } = await api.post<MarkerGradeTaskResult>(
    `/api/open-questions/marker/tasks/${taskId}/grade`,
    payload
  );
  return data;
}

// ─────────────────────────────────────────────────────────────────────────────
// M4: Mərkəzi təsdiq, ödənişlər və maliyyə hesabatları
// ─────────────────────────────────────────────────────────────────────────────

export type ApprovalQueueItem = {
  task_id: number;
  anonymous_code: string;
  exam_id: number;
  exam_title: string;
  course_id: number | null;
  course_name: string | null;
  item_id: string;
  source: string;
  question_number: number;
  subject_name: string | null;
  grade_level: number | null;
  student_name: string;
  marker_user_id: number | null;
  marker_name: string | null;
  grading_mode: string;
  status: string;
  max_points: number;
  scale: number | null;
  marker_points: number | null;
  ai_points: number | null;
  approved_points: number | null;
  points_diff: number | null;
  ai_status: string | null;
  ai_confidence: number | null;
  ai_reason: string | null;
  student_answer: string | null;
  marker_notes: string | null;
  review_notes: string | null;
  rate_azn: number;
  has_crop: boolean;
  graded_at: string | null;
  reviewed_at: string | null;
  reviewed_by_name: string | null;
};

export type ReviewTaskActionPayload = {
  action: "approve" | "edit_approve" | "return_revision" | "reject";
  approved_points?: number | null;
  review_notes?: string | null;
};

export type BulkApproveResult = {
  approved_count: number;
  skipped_count: number;
  total_credited_azn: number;
  message: string;
};

export type MarkerFinanceRow = {
  marker_user_id: number;
  full_name: string;
  email: string;
  subjects: string[];
  default_rate_azn: number;
  graded_count: number;
  approved_count: number;
  pending_approval_count: number;
  pending_balance_azn: number;
  approved_total_azn: number;
  paid_out_azn: number;
  payable_balance_azn: number;
};

export type FinanceCourseSummary = {
  course_id: number | null;
  course_name: string;
  total_tasks: number;
  approved_tasks: number;
  pending_tasks: number;
  total_cost_azn: number;
};

export type FinanceOverview = {
  total_pending_azn: number;
  total_approved_azn: number;
  total_paid_azn: number;
  total_payable_azn: number;
  markers: MarkerFinanceRow[];
  by_course: FinanceCourseSummary[];
  recent_transactions: MarkerWalletTx[];
};

export type CreateMarkerPayoutResult = {
  tx_id: number;
  marker_user_id: number;
  amount_azn: number;
  remaining_payable_azn: number;
  message: string;
};

export async function listApprovalQueue(params?: {
  exam_id?: number;
  course_id?: number;
  marker_user_id?: number;
  status?: string;
  discrepancy_only?: boolean;
  limit?: number;
}) {
  const { data } = await api.get<ApprovalQueueItem[]>("/api/open-questions/approvals", { params });
  return data;
}

export function approvalTaskCropPath(taskId: number) {
  return `/api/open-questions/approvals/${taskId}/crop`;
}

export async function reviewApprovalTask(taskId: number, payload: ReviewTaskActionPayload) {
  const { data } = await api.post<ApprovalQueueItem>(
    `/api/open-questions/approvals/${taskId}/decision`,
    payload
  );
  return data;
}

export async function bulkApproveOpenQuestionTasks(taskIds: number[], reviewNotes?: string) {
  const { data } = await api.post<BulkApproveResult>("/api/open-questions/approvals/bulk-approve", {
    task_ids: taskIds,
    review_notes: reviewNotes || null,
  });
  return data;
}

export async function getFinanceOverview() {
  const { data } = await api.get<FinanceOverview>("/api/open-questions/finance/overview");
  return data;
}

export async function createMarkerPayout(payload: {
  marker_user_id: number;
  amount_azn: number;
  note?: string | null;
}) {
  const { data } = await api.post<CreateMarkerPayoutResult>(
    "/api/open-questions/finance/payouts",
    payload
  );
  return data;
}

export async function downloadFinanceCsv(kind: "markers" | "courses" | "transactions") {
  const res = await api.get<Blob>("/api/open-questions/finance/export.csv", {
    params: { kind },
    responseType: "blob",
  });
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download =
    kind === "courses"
      ? "aciq-suallar-kurs-xercleri.csv"
      : kind === "transactions"
        ? "aciq-suallar-emeliyyatlar.csv"
        : "aciq-suallar-marker-balanslari.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function markMarkerNotificationsRead(notificationId?: number) {
  const { data } = await api.post<{ marked_read: number }>(
    "/api/open-questions/marker/notifications/read",
    { notification_id: notificationId ?? null }
  );
  return data;
}

export type ExamPublishReadiness = {
  exam_id: number;
  exam_title: string;
  course_name: string | null;
  total_tasks: number;
  approved_tasks: number;
  published_tasks: number;
  pending_tasks: number;
  essay_grading_status: string;
  essay_results_submitted_at: string | null;
  can_publish: boolean;
};

export async function listExamPublishReadiness() {
  const { data } = await api.get<ExamPublishReadiness[]>("/api/open-questions/approvals/exams-readiness");
  return data;
}

export async function publishExamOpenResults(examId: number) {
  const { data } = await api.post<{
    exam_id: number;
    published_tasks: number;
    essay_grading_status: string;
    message: string;
  }>(`/api/open-questions/exams/${examId}/publish-results`);
  return data;
}
