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
  analysis: SampleAnalysis | null;
  created_at: string;
};

export type SampleAnalysis = {
  questions: number;
  chars: number;
  words: number;
  symbols: number;
  avg_chars: number;
  difficulty: { easy: number; medium: number; hard: number };
  kinds: Record<string, number>;
  features: Record<string, number>;
  avg_distractor: number | null;
  hardest: { number: number; chars: number; difficulty: string | null; reason: string | null } | null;
  easy_example: { number: number; chars: number; reason: string | null } | null;
};

export type AiBrainSampleQuestion = {
  id: number;
  number: number;
  kind: string | null;
  text: string;
  pages: number[] | null;
  analysis: {
    chars?: number;
    words?: number;
    symbols?: number;
    difficulty?: string | null;
    reason?: string | null;
    distractor?: number | null;
    distractor_reason?: string | null;
    features?: string[];
  } | null;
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

export async function updateSample(
  id: number,
  body: { title: string; format: string; sector: BookSector; grade_level: number | null; subjects: string[] },
): Promise<AiBrainSample> {
  const { data } = await api.patch<AiBrainSample>(`/api/ai-brain/samples/${id}`, body);
  return data;
}

export async function deleteSample(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/samples/${id}`);
}

export async function retrySample(id: number): Promise<AiBrainSample> {
  const { data } = await api.post<AiBrainSample>(`/api/ai-brain/samples/${id}/retry`);
  return data;
}

export async function sendSampleToBase(id: number): Promise<{ id: number }> {
  const { data } = await api.post<{ id: number }>(`/api/ai-brain/samples/${id}/base`);
  return data;
}

export type SampleCardPlan = {
  images: number[];
  schemes?: number[];
  passages: { from_q: number; to_q: number; questions: number; sentences: number }[];
  sections?: {
    subject: string;
    count: number;
    from_q: number;
    to_q: number;
    images: number;
    pictures?: number;
    schemes?: number;
    passages: { sentences: number; questions: number }[];
  }[];
};

export async function getSampleCards(id: number): Promise<SampleCardPlan> {
  const { data } = await api.get<SampleCardPlan>(`/api/ai-brain/samples/${id}/cards`);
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
