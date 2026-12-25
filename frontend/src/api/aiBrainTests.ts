import { api } from "./client";
import type { BookSector } from "./aiBrainBooks";

export type AiBrainTest = {
  id: number;
  title: string;
  sector: BookSector;
  subject: string;
  subjects: string[] | null;
  format: string | null;
  grade_level: number | null;
  original_filename: string;
  byte_size: number;
  status: "queued" | "processing" | "ready" | "error" | "recheck" | "rechecking" | "solve" | "solving";
  status_message: string | null;
  assets_status?: string | null;
  assets_message?: string | null;
  n_questions: number;
  n_flagged: number;
  cost_usd: number;
  created_at: string;
};

export type TestQuestionStatus = "draft" | "flagged" | "approved" | "rejected" | "duplicate";

export type AiBrainTestQuestion = {
  id: number;
  order_no: number;
  subject: string | null;
  qtype: "mcq" | "tf" | "grid_in" | "essay";
  stem: string;
  options: { choices?: { key: string; text: string }[]; correct_key?: string } | null;
  answer_1: string | null;
  answer_2: string | null;
  explanation: string | null;
  topic_id: number | null;
  topic_title: string | null;
  bloom: number | null;
  steps: number | null;
  difficulty: number | null;
  has_image: boolean;
  status: TestQuestionStatus;
  flag_reason: string | null;
  bank_question_id: number | null;
};

export type TestQuestionPatch = Partial<{
  correct_key: string | null;
  topic_id: number | null;
  status: "draft" | "approved" | "rejected";
  explanation: string;
  stem: string;
}>;

export const TEST_QUESTION_STATUS: Record<TestQuestionStatus, { label: string; cls: string }> = {
  draft: { label: "Hazır", cls: "bg-sky-100 text-sky-800" },
  flagged: { label: "Yoxlanmalı", cls: "bg-rose-100 text-rose-800" },
  approved: { label: "Bankda", cls: "bg-emerald-100 text-emerald-800" },
  rejected: { label: "Rədd edilib", cls: "bg-slate-200 text-slate-600" },
  duplicate: { label: "Təkrar", cls: "bg-amber-100 text-amber-900" },
};

export const QTYPE_LABELS: Record<AiBrainTestQuestion["qtype"], string> = {
  mcq: "Qapalı",
  tf: "Doğru/Yanlış",
  grid_in: "Rəqəm",
  essay: "Yazılı",
};

export async function listTests(): Promise<AiBrainTest[]> {
  const { data } = await api.get<AiBrainTest[]>("/api/ai-brain/tests");
  return data;
}

export async function uploadTest(input: {
  file: File;
  title: string;
  sector: BookSector;
  subjects: string[];
  format: string | null;
  grade_level: number;
}): Promise<AiBrainTest> {
  const fd = new FormData();
  fd.append("file", input.file);
  fd.append("title", input.title);
  fd.append("sector", input.sector);
  fd.append("subjects", input.subjects.join(","));
  if (input.format) fd.append("format", input.format);
  fd.append("grade_level", String(input.grade_level));
  const { data } = await api.post<AiBrainTest>("/api/ai-brain/tests", fd);
  return data;
}

export async function deleteTest(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/tests/${id}`);
}

export async function updateTest(id: number, body: { format?: string | null; grade_level?: number; subjects?: string[] }): Promise<AiBrainTest> {
  const { data } = await api.patch<AiBrainTest>(`/api/ai-brain/tests/${id}`, body);
  return data;
}

export async function sendTestToSample(id: number): Promise<{ id: number }> {
  const { data } = await api.post<{ id: number }>(`/api/ai-brain/tests/${id}/sample`);
  return data;
}

export async function retryTest(id: number): Promise<AiBrainTest> {
  const { data } = await api.post<AiBrainTest>(`/api/ai-brain/tests/${id}/retry`);
  return data;
}

export async function recheckTest(id: number): Promise<AiBrainTest> {
  const { data } = await api.post<AiBrainTest>(`/api/ai-brain/tests/${id}/recheck`);
  return data;
}

export async function listTestQuestions(id: number): Promise<AiBrainTestQuestion[]> {
  const { data } = await api.get<AiBrainTestQuestion[]>(`/api/ai-brain/tests/${id}/questions`);
  return data;
}

export async function updateTestQuestion(id: number, body: TestQuestionPatch): Promise<AiBrainTestQuestion> {
  const { data } = await api.patch<AiBrainTestQuestion>(`/api/ai-brain/tests/questions/${id}`, body);
  return data;
}

export async function commitTestQuestions(id: number, questionIds: number[]): Promise<{ created: number; skipped: string[] }> {
  const { data } = await api.post<{ created: number; skipped: string[] }>(`/api/ai-brain/tests/${id}/commit`, {
    question_ids: questionIds,
  });
  return data;
}

export async function listTopicOptions(params: {
  sector: BookSector;
  subject: string;
  grade_level: number;
}): Promise<{ id: number; label: string }[]> {
  const { data } = await api.get<{ id: number; label: string }[]>("/api/ai-brain/tests/topic-options", { params });
  return data;
}
