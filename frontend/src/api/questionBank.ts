import { api } from "./client";

export type BankSubjectBrief = {
  id: number;
  name: string;
  short_code: string | null;
};

export type BankSubject = {
  id: number;
  name: string;
  short_code: string | null;
  description: string | null;
  sort_order: number;
  is_active: boolean;
  created_at: string;
};

export type BankQuestion = {
  id: number;
  subject_id: number | null;
  subject: BankSubjectBrief | null;
  difficulty: string;
  qtype: "mcq" | "tf" | "grid_in" | "essay";
  stem: string;
  options: unknown;
  points: number;
  explanation_text: string | null;
  explanation_audio_url: string | null;
  explanation_video_url: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export async function listBankSubjects(activeOnly = false) {
  const { data } = await api.get<BankSubject[]>("/api/question-bank/subjects", {
    params: { active_only: activeOnly }
  });
  return data;
}

export async function createBankSubject(payload: {
  name: string;
  short_code?: string | null;
  description?: string | null;
  sort_order?: number;
  is_active?: boolean;
}) {
  const { data } = await api.post<BankSubject>("/api/question-bank/subjects", payload);
  return data;
}

export async function updateBankSubject(
  id: number,
  payload: Partial<{
    name: string;
    short_code: string | null;
    description: string | null;
    sort_order: number;
    is_active: boolean;
  }>
) {
  const { data } = await api.put<BankSubject>(`/api/question-bank/subjects/${id}`, payload);
  return data;
}

export async function deleteBankSubject(id: number) {
  await api.delete(`/api/question-bank/subjects/${id}`);
}

export type BankQuestionPage = {
  items: BankQuestion[];
  total: number;
  limit: number;
  offset: number;
};

export async function listQuestionBank(params?: {
  subject_id?: number;
  difficulty?: string;
  qtype?: string;
  search?: string;
  limit?: number;
  offset?: number;
}) {
  const { data } = await api.get<BankQuestionPage>("/api/question-bank/", {
    params: {
      ...params,
      limit: params?.limit ?? 50,
      offset: params?.offset ?? 0,
    },
  });
  return data;
}

export async function getBankQuestion(id: number) {
  const { data } = await api.get<BankQuestion>(`/api/question-bank/${id}`);
  return data;
}

export async function createBankQuestion(payload: {
  subject_id?: number | null;
  difficulty?: string | null;
  qtype: "mcq" | "tf" | "grid_in" | "essay";
  stem: string;
  points?: number;
  options?: unknown;
  metadata?: Record<string, unknown>;
  explanation_text?: string | null;
  explanation_audio_url?: string | null;
  explanation_video_url?: string | null;
}) {
  const { data } = await api.post<BankQuestion>("/api/question-bank/", payload);
  return data;
}

export async function updateBankQuestion(
  id: number,
  payload: Partial<{
    subject_id: number | null;
    difficulty: string | null;
    qtype: "mcq" | "tf" | "grid_in" | "essay";
    stem: string;
    points: number;
    options: unknown;
    metadata: Record<string, unknown>;
    explanation_text: string | null;
    explanation_audio_url: string | null;
    explanation_video_url: string | null;
  }>
) {
  const { data } = await api.put<BankQuestion>(`/api/question-bank/${id}`, payload);
  return data;
}

export async function deleteBankQuestion(id: number) {
  await api.delete(`/api/question-bank/${id}`);
}

export type BankBulkDeleteResult = {
  deleted: number;
  skipped_in_use: number[];
};

export async function bulkDeleteBankQuestions(payload: {
  ids?: number[];
  delete_all_matching?: boolean;
  subject_id?: number;
  difficulty?: string;
  search?: string;
}) {
  const { data } = await api.post<BankBulkDeleteResult>("/api/question-bank/bulk-delete", payload);
  return data;
}

export type AiSourceType = "prompt" | "text" | "pdf" | "image";

export type AiGeneratedDraft = {
  qtype: "mcq" | "tf" | "grid_in" | "essay";
  difficulty: string;
  stem: string;
  options: unknown;
  points: number;
  explanation_text: string | null;
  metadata?: Record<string, unknown> | null;
};

export type AiGenerateResult = {
  questions: AiGeneratedDraft[];
  warnings: string[];
  source_excerpt: string | null;
  dim_model?: string | null;
  dim_subject?: string | null;
  dim_block?: string | null;
};

export type DimBlock = {
  id: string;
  title: string;
  count: number;
  item_kind: string;
  qtype: "mcq" | "tf" | "grid_in" | "essay";
};

export type DimSubject = {
  id: string;
  title: string;
  item_count: number;
  blocks: DimBlock[];
};

export type DimModel = {
  id: string;
  title: string;
  short_title: string;
  year: number;
  level: string;
  total_items: number;
  duration_minutes: number | null;
  max_score: number | null;
  negative_marking: boolean;
  closed_options: number;
  source_note: string;
  subjects: DimSubject[];
};

export type AiCommitResult = {
  bank_created: number;
  exam_imported: number;
  skipped: number;
  errors: string[];
  bank_questions: BankQuestion[];
};

export async function fetchDimModels(): Promise<DimModel[]> {
  const { data } = await api.get<{ models: DimModel[] }>("/api/question-bank/ai/dim-models");
  return data.models ?? [];
}

export async function generateAiQuestions(params: {
  source_type: AiSourceType;
  prompt?: string;
  text?: string;
  count?: number;
  qtype?: "mcq" | "tf" | "grid_in" | "essay";
  difficulty?: string;
  subject_id?: number | null;
  dim_model?: string | null;
  dim_subject?: string | null;
  dim_block?: string | null;
  file?: File | null;
}): Promise<AiGenerateResult> {
  const fd = new FormData();
  fd.append("source_type", params.source_type);
  if (params.prompt) fd.append("prompt", params.prompt);
  if (params.text) fd.append("text", params.text);
  fd.append("count", String(params.count ?? 5));
  fd.append("qtype", params.qtype ?? "mcq");
  fd.append("difficulty", params.difficulty ?? "medium");
  if (params.subject_id != null) fd.append("subject_id", String(params.subject_id));
  if (params.dim_model) fd.append("dim_model", params.dim_model);
  if (params.dim_subject) fd.append("dim_subject", params.dim_subject);
  if (params.dim_block) fd.append("dim_block", params.dim_block);
  if (params.file) fd.append("file", params.file);
  const { data } = await api.post<AiGenerateResult>("/api/question-bank/ai/generate", fd, {
    timeout: 180_000,
  });
  return data;
}

export async function commitAiQuestions(payload: {
  questions: AiGeneratedDraft[];
  subject_id?: number | null;
  exam_id?: number | null;
  start_order_index?: number | null;
}): Promise<AiCommitResult> {
  const { data } = await api.post<AiCommitResult>("/api/question-bank/ai/commit", {
    questions: payload.questions.map((q) => ({
      qtype: q.qtype,
      difficulty: q.difficulty,
      stem: q.stem,
      options: q.options,
      points: q.points,
      explanation_text: q.explanation_text,
      metadata: { ...(q.metadata && typeof q.metadata === "object" ? q.metadata : {}), source: "ai" },
    })),
    subject_id: payload.subject_id ?? null,
    exam_id: payload.exam_id ?? null,
    start_order_index: payload.start_order_index ?? null,
  });
  return data;
}
