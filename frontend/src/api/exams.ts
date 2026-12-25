import { api } from "./client";

export type Exam = {
  id: number;
  course_id: number | null;
  session_id?: number | null;
  grade_level?: number | null;
  language_section?: string | null;
  answer_sheet_preset_id?: number | null;
  answer_sheet_preset?: { id: number; name: string } | null;
  stock_sheet_id?: number | null;
  stock_sheet?: { id: number; name: string; stock_uuid: string; max_question_count: number } | null;
  title: string;
  description: string | null;
  question_count: number;
  options_per_question: number;
  columns_count: number;
  negative_marking: boolean;
  negative_ratio: number;
  grading_config: Record<string, unknown>;
  grading_policy: Record<string, unknown>;
  exam_category?: string;
  scoring_profile_id?: number | null;
  scheduled_at: string | null;
  ends_at?: string | null;
  seat_quota: number | null;
  resale_enabled?: boolean;
  delivery_mode?: string;
  venue?: string | null;
  city?: string | null;
  created_at: string;
  is_active: boolean;
  lifecycle_status?: "draft" | "scheduled" | "live" | "ended" | string;
  is_locked?: boolean;
  effective_ends_at?: string | null;
  /** İmtahanlar siyahısı (GET /api/exams/) */
  questions_registered?: number;
  answer_key_rows?: number;
  confirmed_sheet_templates?: number;
  list_price_amount?: number;
  list_price_currency?: string;
  duration_minutes?: number | null;
  max_leave_count?: number | null;
  timing_mode?: string;
  max_attempts?: number;
  shuffle_questions?: boolean;
  shuffle_options?: boolean;
  navigation_mode?: string;
  results_policy?: string;
  results_published_at?: string | null;
  question_pool_size?: number | null;
  content_mode?: "questions" | "answer_key_only" | string;
  capacity_matrix?: Record<string, { az?: number; rus?: number }>;
  external_booklet_object_key?: string | null;
  b2c_sale_published?: boolean;
  essay_grading_status?: string;
  essay_results_submitted_at?: string | null;
};

export async function listExams(courseId?: number, opts?: { sessionId?: number; gradeLevel?: number }) {
  const { data } = await api.get<Exam[]>("/api/exams/", {
    params: {
      ...(courseId ? { course_id: courseId } : {}),
      ...(opts?.sessionId != null ? { session_id: opts.sessionId } : {}),
      ...(opts?.gradeLevel != null ? { grade_level: opts.gradeLevel } : {}),
    },
  });
  return data;
}

export type ExamTicketBundled = {
  title: string;
  description?: string;
  price_amount: number;
  currency?: string;
  quota?: number | null;
  starts_at?: string | null;
  ends_at?: string | null;
  is_active?: boolean;
};

export type ExamIntegrations = {
  exam_id: number;
  course_id: number | null;
  exam_title: string;
  linked_tickets: Array<{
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
    is_active: boolean;
    created_at: string;
  }>;
  answer_sheet_templates_count: number;
  scan_sessions_total: number;
  scan_sessions_active: number;
};

export async function createExam(payload: {
  course_id?: number | null;
  title: string;
  description?: string;
  question_count: number;
  options_per_question: number;
  columns_count: number;
  negative_marking: boolean;
  negative_ratio: number;
  is_active: boolean;
    scheduled_at?: string | null;
    ends_at?: string | null;
    seat_quota?: number | null;
    resale_enabled?: boolean;
    delivery_mode?: string;
    venue?: string | null;
    city?: string | null;
    bundled_ticket?: ExamTicketBundled | null;
    answer_sheet_preset_id?: number | null;
    list_price_amount?: number;
    list_price_currency?: string;
    duration_minutes?: number | null;
    max_leave_count?: number | null;
    timing_mode?: string;
    max_attempts?: number;
    shuffle_questions?: boolean;
    shuffle_options?: boolean;
    navigation_mode?: string;
    results_policy?: string;
    question_pool_size?: number | null;
    use_dim_preset?: boolean;
    exam_category?: string;
    grade_level?: number | null;
    score_rule_slug?: string | null;
    scoring_profile_id?: number | null;
    content_mode?: "questions" | "answer_key_only";
    capacity_matrix?: Record<string, { az?: number; rus?: number }>;
    subject_order?: string[];
    subjects?: {
      code: string;
      title: string;
      from_q?: number;
      to_q?: number;
      weight?: number;
      is_extra?: boolean;
    }[];
    kind_runs?: {
      from_q: number;
      to_q: number;
      qtype: string;
      parts?: number;
      choices?: number;
      lines?: number;
    }[];
    booklet_variants?: string[];
    initial_answer_keys?: BookletAnswerSeed[];
    initial_questions?: InitialQuestionSeed[];
    generate_booklet_pdf?: boolean;
}) {
  const { data } = await api.post<Exam>("/api/exams/", payload);
  return data;
}

export type InitialQuestionSeed = {
  order_index: number;
  qtype: string;
  stem: string;
  options?: Record<string, unknown> | null;
  points?: number;
  explanation_text?: string | null;
  difficulty?: string | null;
};

export type BookletSubjectDraft = {
  code: string;
  title: string;
  from_q: number;
  to_q: number;
};

export type BookletKindRun = {
  from_q: number;
  to_q: number;
  qtype: string;
  parts?: number;
  choices?: number;
  lines?: number;
};

export type BookletAnswerSeed = {
  variant: string;
  question_number: number;
  correct_answer: string;
  accepted_answers?: string[] | null;
};

export type BookletAnalysis = {
  question_count: number;
  options_per_question: number;
  variants: string[];
  subjects: BookletSubjectDraft[];
  kind_runs: BookletKindRun[];
  answers: BookletAnswerSeed[];
  answers_complete: boolean;
  warnings: string[];
};

export type ComposeExamDraft = BookletAnalysis & {
  questions: InitialQuestionSeed[];
  content_mode?: "questions" | "answer_key_only";
};

export async function analyzeBooklet(file: File, profileSubjects: { code: string; title: string }[]) {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("profile_subjects", JSON.stringify(profileSubjects));
  const { data } = await api.post<BookletAnalysis>("/api/exams/analyze-booklet", fd, {
    timeout: 300_000,
  });
  return data;
}

export async function composeExamFromMaterials(params: {
  prompt?: string;
  text?: string;
  count?: number;
  qtype?: "mcq" | "tf" | "grid_in" | "essay";
  difficulty?: string;
  source_type?: "prompt" | "text" | "pdf" | "image";
  profileSubjects: { code: string; title: string }[];
  file?: File | null;
}) {
  const fd = new FormData();
  if (params.prompt) fd.append("prompt", params.prompt);
  if (params.text) fd.append("text", params.text);
  fd.append("count", String(params.count ?? 10));
  fd.append("qtype", params.qtype ?? "mcq");
  fd.append("difficulty", params.difficulty ?? "medium");
  fd.append("source_type", params.source_type ?? "prompt");
  fd.append("profile_subjects", JSON.stringify(params.profileSubjects));
  if (params.file) fd.append("file", params.file);
  const { data } = await api.post<ComposeExamDraft>("/api/exams/compose-from-materials", fd, {
    timeout: 420_000,
  });
  return data;
}

export async function applyDimExamPreset(examId: number, forceQuestionCount = false) {
  const { data } = await api.post<{
    message: string;
    options_per_question: number;
    negative_marking: boolean;
    question_count: number;
    questions_updated: number;
    answer_keys_updated: number;
    grading_policy: Record<string, unknown>;
  }>(`/api/exams/${examId}/apply-dim-preset`, null, {
    params: { force_question_count: forceQuestionCount },
  });
  return data;
}

export async function getExamIntegrations(examId: number) {
  const { data } = await api.get<ExamIntegrations>(`/api/exams/${examId}/integrations`);
  return data;
}

export async function deleteExam(examId: number) {
  await api.delete(`/api/exams/${examId}`);
}

export async function getExam(examId: number) {
  const { data } = await api.get<Exam>(`/api/exams/${examId}`);
  return data;
}

export type ExamReadinessStep = {
  id: string;
  label: string;
  complete: boolean;
  detail?: string | null;
};

export type ExamReadiness = {
  exam_id: number;
  delivery_mode?: string;
  content_mode?: string;
  ready_for_scan: boolean;
  ready_for_online?: boolean;
  ready_for_results: boolean;
  steps: ExamReadinessStep[];
  missing: string[];
  counts: {
    questions_registered: number;
    answer_key_rows: number;
    confirmed_sheet_templates: number;
    course_students: number;
    question_count: number;
  };
};

export async function getExamReadiness(examId: number) {
  const { data } = await api.get<ExamReadiness>(`/api/exams/${examId}/readiness`);
  return data;
}

export async function updateExam(
  examId: number,
  payload: Partial<{
    title: string;
    description: string;
    question_count: number;
    options_per_question: number;
    columns_count: number;
    negative_marking: boolean;
    negative_ratio: number;
    is_active: boolean;
    grading_config: Record<string, unknown>;
    grading_policy: Record<string, unknown>;
    scheduled_at: string | null;
    ends_at: string | null;
    seat_quota: number | null;
    resale_enabled: boolean;
    delivery_mode: string;
    venue: string | null;
    city: string | null;
    answer_sheet_preset_id: number | null;
    stock_sheet_id: number | null;
    list_price_amount: number;
    list_price_currency: string;
    duration_minutes: number | null;
    max_leave_count: number | null;
    timing_mode: string;
    max_attempts: number;
    shuffle_questions: boolean;
    shuffle_options: boolean;
    navigation_mode: string;
    results_policy: string;
    question_pool_size: number | null;
  }>
) {
  const { data } = await api.put<Exam>(`/api/exams/${examId}`, payload);
  return data;
}

export type AnswerKeyRow = {
  question_number: number;
  correct_answer: string;
  points: number;
  accepted_answers?: string[] | null;
  tolerance?: number | null;
  variant?: string;
  block_scope?: string;
};

export async function getAnswerKey(examId: number, variant = "A", blockScope = "") {
  const { data } = await api.get<AnswerKeyRow[]>(`/api/exams/${examId}/answer-key`, {
    params: { variant, block_scope: blockScope },
  });
  return data;
}

export async function saveAnswerKey(examId: number, rows: AnswerKeyRow[], variant = "A", blockScope = "") {
  await api.post(`/api/exams/${examId}/answer-key`, rows, {
    params: { variant, block_scope: blockScope },
  });
}

function csvCell(value: string | number) {
  const text = String(value ?? "");
  if (/[;"\n\r]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
  return text;
}

/** Saxlanmış cavab açarını (bütün variantlar) Excel-in açdığı cədvəl kimi endirir. */
export async function downloadFilledAnswerKeys(examId: number, variants: string[]) {
  const lines = ["Sual;Variant;Cavab;Xal"];
  const list = variants.length > 0 ? variants : ["A"];
  for (const variant of list) {
    const rows = await getAnswerKey(examId, variant);
    for (const row of [...rows].sort((a, b) => a.question_number - b.question_number)) {
      lines.push(
        [row.question_number, variant, csvCell(row.correct_answer || ""), row.points].join(";"),
      );
    }
  }
  const blob = new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `cavab-acari-${examId}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function downloadAnswerKeyTemplate(examId: number) {
  const { data } = await api.get<Blob>(`/api/exams/${examId}/answer-key/template.xlsx`, {
    responseType: "blob",
  });
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = `cavab-acari-${examId}.xlsx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function importAnswerKeyExcel(examId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{
    message: string;
    saved: number;
    errors: string[];
    points_updated?: number;
    answer_key_complete?: boolean;
    answer_key_detail?: string | null;
    answer_key_rows?: number;
  }>(`/api/exams/${examId}/answer-key/import`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

function downloadBlob(data: Blob, filename: string) {
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function downloadExamBookletCover(
  examId: number,
  params?: {
    subtitle?: string;
    line1?: string;
    line2?: string;
    institution?: string;
    exam_code?: string;
    variant?: string;
    duration_minutes?: number;
    course_id?: number;
  },
) {
  const res = await api.get(`/api/exams/${examId}/documents/booklet-cover`, {
    params: params ?? {},
    responseType: "blob",
  });
  const v = params?.variant?.toUpperCase() ?? "A";
  downloadBlob(res.data, `imtahan-${examId}-v${v}-kitabc-qapaq.pdf`);
}

export type OnlineBookletImportResult = { created: number; updated: number; warnings: string[] };

/** Onlayn imtahan: kitabça PDF → növün formatında suallar (AI ilə oxunur). */
export async function importOnlineBooklet(examId: number, file: File) {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post<OnlineBookletImportResult>(
    `/api/exams/${examId}/questions/online-booklet`,
    fd,
    { timeout: 600_000 },
  );
  return data;
}

export async function uploadExternalBooklet(
  examId: number,
  file: File,
  onProgress?: (percent: number) => void,
) {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post<{ ok: boolean; object_key: string; bytes: number }>(
    `/api/exams/${examId}/documents/external-booklet`,
    fd,
    {
      onUploadProgress: (ev) => {
        if (!onProgress) return;
        const total = ev.total ?? file.size;
        if (!total) return;
        onProgress(Math.min(100, Math.round((ev.loaded / total) * 100)));
      },
    },
  );
  return data;
}

export async function fetchExternalBookletBlob(examId: number): Promise<Blob> {
  const res = await api.get<Blob>(`/api/exams/${examId}/documents/external-booklet`, {
    responseType: "blob",
  });
  const raw = res.data;
  if (raw.type === "application/pdf") return raw;
  return new Blob([raw], { type: "application/pdf" });
}

export async function downloadExternalBooklet(examId: number) {
  const res = await api.get(`/api/exams/${examId}/documents/external-booklet`, {
    responseType: "blob",
  });
  downloadBlob(res.data, `imtahan-${examId}-kitabca-external.pdf`);
}

export async function deleteExternalBooklet(examId: number) {
  await api.delete(`/api/exams/${examId}/documents/external-booklet`);
}

export type BookletDocParams = {
  cover_subtitle?: string;
  cover_line1?: string;
  cover_line2?: string;
  cover_institution?: string;
  exam_code?: string;
  variant?: string;
  duration_minutes?: number;
  columns?: number;
  shuffle_questions?: boolean;
  shuffle_choices?: boolean;
  engine?: "auto" | "chromium" | "reportlab";
};

export async function downloadExamQuestionBooklet(examId: number, params?: BookletDocParams) {
  const res = await api.get(`/api/exams/${examId}/documents/question-booklet`, {
    params: params ?? {},
    responseType: "blob",
  });
  const v = params?.variant?.toUpperCase() ?? "A";
  downloadBlob(res.data, `imtahan-${examId}-v${v}-sual-kitabcasi.pdf`);
}

/** Live HTML preview URL (auth cookie / bearer via fetch in component). */
export function questionBookletPreviewPath(examId: number, params?: BookletDocParams) {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v === undefined || v === null || v === "") continue;
      qs.set(k, String(v));
    }
  }
  const q = qs.toString();
  return `/api/exams/${examId}/documents/question-booklet.html${q ? `?${q}` : ""}`;
}

export async function downloadExamQuestionBookletDocx(
  examId: number,
  params?: {
    cover_subtitle?: string;
    cover_line1?: string;
    cover_line2?: string;
    cover_institution?: string;
    exam_code?: string;
    variant?: string;
    duration_minutes?: number;
  },
) {
  const res = await api.get(`/api/exams/${examId}/documents/question-booklet.docx`, {
    params: params ?? {},
    responseType: "blob",
  });
  const v = params?.variant?.toUpperCase() ?? "A";
  downloadBlob(res.data, `imtahan-${examId}-v${v}-sual-kitabcasi.docx`);
}

export type ExamBookletAudit = {
  booklet_config: Record<string, unknown>;
  dim_booklet_layout_mm_reference: Record<string, unknown>;
  print_checklist: string[];
  layout_warnings: string[];
  publishable: boolean;
};

export async function getExamBookletAudit(examId: number, variant = "A") {
  const { data } = await api.get<ExamBookletAudit>(`/api/exams/${examId}/booklet-audit`, {
    params: { variant },
    });
  return data;
}

export type ExamDashboard = {
  exam_id: number;
  title: string;
  course_id: number | null;
  course_name: string | null;
  question_count: number;
  scheduled_at: string | null;
  ends_at: string | null;
  effective_ends_at: string | null;
  lifecycle_status: string;
  is_locked: boolean;
  ops: {
    seat_quota: number | null;
    participation: number;
    attendance_rate: number | null;
    scan_rows: number;
    unresolved_sheets: number;
    manual_review: number;
    error_sheets: number;
    ok_sheets: number;
    scan_sessions_total: number;
    venue: string | null;
    city: string | null;
  };
  summary: {
    average: number;
    minimum: number;
    maximum: number;
    median_score?: number;
    average_percent: number | null;
    median_percent: number | null;
    pass_rate: number | null;
    pass_threshold_percent?: number;
    participation: number;
    unique_students: number;
    scan_rows: number;
    percent_histogram?: Array<{ from: number; to: number; count: number }>;
  };
  status_breakdown: Record<string, number>;
  results: Array<{
    rank: number | null;
    student_id: number;
    student_number: string | null;
    student_full_name: string | null;
    score: number | null;
    max_score: number | null;
    percent: number;
    status: string;
  }>;
  insights: Array<{ key: string; title: string; message: string; tone: string }>;
  essay_grading?: {
    status: string;
    submitted_at: string | null;
    submitted_by: number | null;
  };
};

export async function getExamDashboard(examId: number) {
  const { data } = await api.get<ExamDashboard>(`/api/exams/${examId}/dashboard`);
  return data;
}

export type ScoreRuleOption = {
  slug: string;
  name: string;
  category: string;
  grades: number[];
  question_count: number;
  answer_card?: string;
};

export async function listScoreRules() {
  const { data } = await api.get<ScoreRuleOption[]>("/api/exams/score-rules");
  return data;
}
