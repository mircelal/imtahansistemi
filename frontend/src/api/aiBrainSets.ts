import { api } from "./client";
import { downloadBlob } from "./aiBrain";
import type { BookSector, BookSubject } from "./aiBrainBooks";

export type SetFormat = {
  slug: string;
  name: string;
  grades: number[];
  question_count: number;
  subjects: { code: string; title: string; subject: BookSubject | null; from_q: number; to_q: number }[];
  sections: { code: string; from_q: number; to_q: number; qtype: string; multi: boolean }[];
};

export type SetSubjectInput = {
  code: string;
  title?: string;
  subject?: BookSubject | null;
  count?: number;
  book_ids: number[];
  topic_ids: number[];
  mix: [number, number, number];
};

export type SetShares = { bank: number; variant: number; image: number; passage: number };

export type AiBrainSet = {
  id: number;
  title: string;
  format: string;
  sector: BookSector;
  grade_level: number;
  config: { subjects: (SetSubjectInput & { subject: BookSubject | null })[]; shares: SetShares } | null;
  status: "queued" | "processing" | "ready" | "error";
  status_message: string | null;
  n_items: number;
  n_done: number;
  n_flagged: number;
  cost_usd: number;
  created_at: string;
};

export type SetItemStatus = "pending" | "checking" | "draft" | "flagged" | "approved" | "rejected" | "error";

export type SetItem = {
  id: number;
  number: number;
  section: string;
  subject: BookSubject | null;
  qtype: "mcq" | "tf" | "grid_in" | "essay";
  multi: boolean;
  target: "easy" | "medium" | "hard";
  topic_id: number | null;
  topic_title: string | null;
  origin: "bank" | "variant" | "ai";
  group_no: number | null;
  source_question_id: number | null;
  asset_id: number | null;
  want_image: boolean;
  passage: string | null;
  stem: string | null;
  image_url: string | null;
  options: { choices?: { key: string; text: string }[]; correct_key?: string | null; model_answer?: string } | null;
  answer_1: string | null;
  answer_2: string | null;
  explanation: string | null;
  bloom: number | null;
  steps: number | null;
  difficulty: number | null;
  source_page: number | null;
  status: SetItemStatus;
  flag_reason: string | null;
};

export const ORIGIN_LABELS: Record<SetItem["origin"], string> = { bank: "Bankdan", variant: "Variant", ai: "Yeni" };
export const TARGET_LABELS: Record<SetItem["target"], string> = { easy: "asan", medium: "orta", hard: "çətin" };
export const QTYPE_LABELS: Record<string, string> = { mcq: "Qapalı", multi: "Çoxseçimli", tf: "D/Y", grid_in: "Kodlu", essay: "Yazılı" };

export async function listSetFormats(): Promise<SetFormat[]> {
  const { data } = await api.get<SetFormat[]>("/api/ai-brain/sets/formats");
  return data;
}

export async function listSets(): Promise<AiBrainSet[]> {
  const { data } = await api.get<AiBrainSet[]>("/api/ai-brain/sets");
  return data;
}

export async function createSet(body: {
  title: string;
  format: string;
  sector: BookSector;
  grade_level: number;
  subjects: SetSubjectInput[];
  shares: SetShares;
}): Promise<AiBrainSet> {
  const { data } = await api.post<AiBrainSet>("/api/ai-brain/sets", body);
  return data;
}

export async function getSet(id: number): Promise<{ set: AiBrainSet; items: SetItem[] }> {
  const { data } = await api.get<{ set: AiBrainSet; items: SetItem[] }>(`/api/ai-brain/sets/${id}`);
  return data;
}

export async function deleteSet(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/sets/${id}`);
}

export async function retrySet(id: number): Promise<AiBrainSet> {
  const { data } = await api.post<AiBrainSet>(`/api/ai-brain/sets/${id}/retry`);
  return data;
}

export async function updateSetItem(
  id: number,
  body: Partial<{ stem: string; choices: { key: string; text: string }[]; correct_key: string; explanation: string; passage: string; status: "draft" | "approved" | "rejected" }>,
): Promise<SetItem> {
  const { data } = await api.patch<SetItem>(`/api/ai-brain/sets/items/${id}`, body);
  return data;
}

export async function regenerateSetItem(id: number): Promise<SetItem> {
  const { data } = await api.post<SetItem>(`/api/ai-brain/sets/items/${id}/regenerate`);
  return data;
}

const safeName = (s: string) => s.replace(/[\\/:*?"<>|]+/g, " ").trim().slice(0, 80) || "dest";

export async function downloadSetDocx(set: AiBrainSet, teacher: boolean, onlyApproved: boolean): Promise<void> {
  const { data } = await api.get<Blob>(`/api/ai-brain/sets/${set.id}/export/docx`, {
    params: { teacher, only_approved: onlyApproved },
    responseType: "blob",
    timeout: 120_000,
  });
  downloadBlob(data, `${safeName(set.title)} - ${teacher ? "müəllim nüsxəsi" : "kitabça"}.docx`);
}

export async function downloadSetXlsx(set: AiBrainSet): Promise<void> {
  const { data } = await api.get<Blob>(`/api/ai-brain/sets/${set.id}/export/xlsx`, { responseType: "blob", timeout: 120_000 });
  downloadBlob(data, `${safeName(set.title)}.xlsx`);
}

export async function importSetXlsx(id: number, file: File): Promise<{ changed: number; errors: string[] }> {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{ changed: number; errors: string[] }>(`/api/ai-brain/sets/${id}/import/xlsx`, form);
  return data;
}

export async function commitSet(
  id: number,
  body: { subject_id: number | null; exam_id: number | null; only_approved: boolean },
): Promise<{ bank_created: number; exam_imported: number; errors: string[] }> {
  const { data } = await api.post<{ bank_created: number; exam_imported: number; errors: string[] }>(`/api/ai-brain/sets/${id}/commit`, body);
  return data;
}

export async function getMediaBlob(url: string): Promise<Blob> {
  const { data } = await api.get<Blob>(url, { responseType: "blob" });
  return data;
}
