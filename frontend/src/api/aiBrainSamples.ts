import { api } from "./client";
import type { BookSector } from "./aiBrainBooks";

export type AiBrainSample = {
  id: number;
  title: string;
  format: string;
  subjects: string[] | null;
  sector: BookSector;
  grade_level: number | null;
  original_filename: string;
  byte_size: number;
  page_count: number;
  status: "queued" | "processing" | "ready" | "error";
  status_message: string | null;
  n_questions: number;
  cost_usd: number;
  created_at: string;
};

export type AiBrainSampleQuestion = {
  id: number;
  number: number;
  kind: string | null;
  text: string;
  pages: number[] | null;
};

export const SAMPLE_KIND_LABELS: Record<string, string> = {
  mcq: "Qapalı",
  multi: "Çoxseçimli",
  choice_group: "Uyğunluq",
  grid_in: "Kodlu",
  essay: "Yazılı",
  tf: "D/Y",
  other: "Digər",
};

export async function listSamples(format?: string): Promise<AiBrainSample[]> {
  const { data } = await api.get<AiBrainSample[]>("/api/ai-brain/samples", { params: format ? { format } : {} });
  return data;
}

export async function uploadSample(input: {
  file: File;
  title: string;
  format: string;
  sector: BookSector;
  grade_level: number | null;
  subjects: string[];
}): Promise<AiBrainSample> {
  const fd = new FormData();
  fd.append("file", input.file);
  fd.append("title", input.title);
  fd.append("format", input.format);
  fd.append("sector", input.sector);
  if (input.grade_level) fd.append("grade_level", String(input.grade_level));
  fd.append("subjects", input.subjects.join(","));
  const { data } = await api.post<AiBrainSample>("/api/ai-brain/samples", fd);
  return data;
}

export async function deleteSample(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/samples/${id}`);
}

export async function retrySample(id: number): Promise<AiBrainSample> {
  const { data } = await api.post<AiBrainSample>(`/api/ai-brain/samples/${id}/retry`);
  return data;
}

export async function listSampleQuestions(id: number): Promise<AiBrainSampleQuestion[]> {
  const { data } = await api.get<AiBrainSampleQuestion[]>(`/api/ai-brain/samples/${id}/questions`);
  return data;
}

export async function getSamplePage(id: number, page: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/api/ai-brain/samples/${id}/pages/${page}`, { responseType: "blob" });
  return data;
}
