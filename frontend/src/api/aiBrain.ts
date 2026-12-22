import { api } from "./client";

export type AiBrainMaterial = {
  id: number;
  exam_kind: string;
  monitor_variant: string | null;
  title: string;
  grade_level: number | null;
  subject_name: string | null;
  material_date: string | null;
  notes: string | null;
  original_filename: string;
  content_type: string | null;
  byte_size: number;
  status: string;
  status_message: string | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
};

export async function listAiBrainMaterials(examKind?: string): Promise<AiBrainMaterial[]> {
  const { data } = await api.get<AiBrainMaterial[]>("/api/ai-brain/materials", {
    params: examKind ? { exam_kind: examKind } : undefined,
  });
  return data;
}

export async function uploadAiBrainMaterial(input: {
  file: File;
  exam_kind: string;
  title?: string;
  grade_level?: number | null;
  subject_name?: string;
  material_date?: string;
  notes?: string;
}): Promise<AiBrainMaterial> {
  const fd = new FormData();
  fd.append("file", input.file);
  fd.append("exam_kind", input.exam_kind);
  if (input.title) fd.append("title", input.title);
  if (input.grade_level != null) fd.append("grade_level", String(input.grade_level));
  if (input.subject_name) fd.append("subject_name", input.subject_name);
  if (input.material_date) fd.append("material_date", input.material_date);
  if (input.notes) fd.append("notes", input.notes);
  const { data } = await api.post<AiBrainMaterial>("/api/ai-brain/materials", fd);
  return data;
}

export async function updateAiBrainMaterial(
  id: number,
  patch: {
    title?: string;
    grade_level?: number | null;
    subject_name?: string | null;
    material_date?: string | null;
    notes?: string | null;
  },
): Promise<AiBrainMaterial> {
  const { data } = await api.patch<AiBrainMaterial>(`/api/ai-brain/materials/${id}`, patch);
  return data;
}

export async function deleteAiBrainMaterial(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/materials/${id}`);
}

export async function processAiBrainMaterial(id: number): Promise<AiBrainMaterial> {
  const { data } = await api.post<AiBrainMaterial>(`/api/ai-brain/materials/${id}/process`);
  return data;
}

export async function processPendingAiBrainMaterials(examKind?: string): Promise<AiBrainMaterial[]> {
  const { data } = await api.post<AiBrainMaterial[]>("/api/ai-brain/materials/process-pending", null, {
    params: examKind ? { exam_kind: examKind } : undefined,
  });
  return data;
}

export type AiBrainTopic = {
  id: number;
  exam_kind: string;
  grade_level: number | null;
  subject_name: string;
  topic_title: string;
  subtopic_title: string | null;
  sort_order: number;
  source: string | null;
  created_at: string;
  updated_at: string;
};

export async function listAiBrainTopics(examKind: string, gradeLevel?: number | null): Promise<AiBrainTopic[]> {
  const { data } = await api.get<AiBrainTopic[]>("/api/ai-brain/topics", {
    params: {
      exam_kind: examKind,
      ...(gradeLevel != null ? { grade_level: gradeLevel } : {}),
    },
  });
  return data;
}

export async function createAiBrainTopic(body: {
  exam_kind: string;
  grade_level?: number | null;
  subject_name: string;
  topic_title: string;
  subtopic_title?: string | null;
}): Promise<AiBrainTopic> {
  const { data } = await api.post<AiBrainTopic>("/api/ai-brain/topics", body);
  return data;
}

export async function updateAiBrainTopic(
  id: number,
  patch: {
    grade_level?: number | null;
    subject_name?: string;
    topic_title?: string;
    subtopic_title?: string | null;
  },
): Promise<AiBrainTopic> {
  const { data } = await api.patch<AiBrainTopic>(`/api/ai-brain/topics/${id}`, patch);
  return data;
}

export async function deleteAiBrainTopic(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/topics/${id}`);
}

export async function importAiBrainTopics(
  examKind: string,
  file: File,
): Promise<{ imported: number; skipped: number; message: string }> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("exam_kind", examKind);
  const { data } = await api.post<{ imported: number; skipped: number; message: string }>(
    "/api/ai-brain/topics/import",
    fd,
  );
  return data;
}

export type BrainGenerateSubjectSpec = {
  subject_name: string;
  topic_titles?: string[];
  count: number;
  difficulty: string;
  grade_level?: number | null;
  qtype?: string | null;
};

export type BrainGeneratedItem = {
  qtype: string;
  difficulty: string;
  stem: string;
  options: Record<string, unknown> | null;
  points: number;
  explanation_text: string | null;
  subject_name: string | null;
  topic_title: string | null;
  grade_level: number | null;
  metadata: Record<string, unknown> | null;
};

export type BrainGenerateResult = {
  questions: BrainGeneratedItem[];
  warnings: string[];
  context_chunks_used: number;
};

export async function generateFromAiBrain(body: {
  exam_kind: string;
  grades: number[];
  subjects: BrainGenerateSubjectSpec[];
  qtype?: string;
  options_per_question?: number;
}): Promise<BrainGenerateResult> {
  const { data } = await api.post<BrainGenerateResult>("/api/ai-brain/generate", body, {
    timeout: 180_000,
  });
  return data;
}

export function downloadBlob(data: Blob, filename: string) {
  const url = URL.createObjectURL(data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

type BrainBookletBody = {
  exam_kind: string;
  title?: string;
  options_per_question?: number;
  variant?: string;
  questions: BrainGeneratedItem[];
};

/** Draft suallardan Word kitabça (imtahan yazmadan). */
export async function downloadAiBrainBookletDocx(body: BrainBookletBody): Promise<void> {
  const { data } = await api.post<Blob>("/api/ai-brain/booklet.docx", body, {
    responseType: "blob",
    timeout: 120_000,
  });
  const kind = body.exam_kind.replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 40);
  downloadBlob(data, `ai-beyni-${kind}-kitabca.docx`);
}

/** Draft suallardan PDF kitabça (imtahan yazmadan). */
export async function downloadAiBrainBookletPdf(body: BrainBookletBody): Promise<void> {
  const { data } = await api.post<Blob>("/api/ai-brain/booklet.pdf", body, {
    responseType: "blob",
    timeout: 120_000,
  });
  const kind = body.exam_kind.replace(/[^a-zA-Z0-9_-]/g, "_").slice(0, 40);
  downloadBlob(data, `ai-beyni-${kind}-kitabca.pdf`);
}
