import { api } from "./client";
import { downloadBlob } from "./aiBrain";
import { BOOK_SUBJECTS, subjectLabel, type BookSector, type BookSubject } from "./aiBrainBooks";
import type { KindRun } from "../pages/Exams/kindRuns";

export type SetFormat = {
  slug: string;
  name: string;
  summary: string;
  available: boolean;
  free: boolean;
  pick_subjects: boolean;
  grades: number[];
  question_count: number;
  subjects: { code: string; title: string; subject: BookSubject | null; from_q: number; to_q: number }[];
  sections: { code: string; from_q: number; to_q: number; qtype: string; multi: boolean }[];
  runs: KindRun[];
};

export type SetSubjectInput = {
  code: string;
  title?: string;
  subject?: string | null;
  count?: number;
  from_q?: number;
  to_q?: number;
  book_ids: number[];
  topic_ids: number[];
  mix: [number, number, number];
};

export type SetShares = { bank: number; variant: number; image: number; passage: number };

export type CardSource = "all" | "book" | "exam" | "ai";
export type BankCard = { format: string | null; grade: number | null; source: CardSource; sources?: AssetSource[]; counts: Record<string, number> };
export type AssetSource = "book" | "exam" | "ai";
export type ImageCard = { source: AssetSource | "all"; sources?: AssetSource[]; counts: Record<string, number>; schemes?: Record<string, number> };
export type PassagePer = { texts: number; sentences: number; questions: number; items?: { sentences: number; questions: number }[] };
export type PassageCard = { source: AssetSource | "all"; sources?: AssetSource[]; per: Record<string, PassagePer> };
export type SetCards = { bank: BankCard; variant: BankCard; images: ImageCard; passages: PassageCard };

export async function availableCounts(params: {
  sector: BookSector;
  kind?: "questions" | "image" | "passage";
  format?: string | null;
  grade?: number | null;
  source: CardSource;
  sources?: string;
}): Promise<Record<string, number>> {
  const { data } = await api.get<Record<string, number>>("/api/ai-brain/sets/available", {
    params: { ...params, format: params.format || undefined, grade: params.grade || undefined, sources: params.sources || undefined },
  });
  return data;
}

export type AiBrainSet = {
  id: number;
  title: string;
  format: string;
  sector: BookSector;
  grade_level: number;
  config: { subjects: (SetSubjectInput & { subject: string | null })[]; shares: SetShares } | null;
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
  set_id?: number | null;
  number: number;
  section: string;
  subject: BookSubject | null;
  qtype: "mcq" | "choice_group" | "tf" | "grid_in" | "essay";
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
  options: { choices?: { key: string; text: string }[]; correct_key?: string | null; model_answer?: string; parts?: number; letters?: number } | null;
  answer_1: string | null;
  answer_2: string | null;
  explanation: string | null;
  bloom: number | null;
  steps: number | null;
  difficulty: number | null;
  source_page: number | null;
  status: SetItemStatus;
  flag_reason: string | null;
  book_title?: string | null;
  book_id?: number | null;
  topic_start_page?: number | null;
  topic_end_page?: number | null;
};

export const ORIGIN_LABELS: Record<SetItem["origin"], string> = { bank: "Bankdan", variant: "Variant", ai: "Yeni" };
export const TARGET_LABELS: Record<SetItem["target"], string> = { easy: "asan", medium: "orta", hard: "çətin" };
export const QTYPE_LABELS: Record<string, string> = { mcq: "Qapalı", multi: "Çoxseçimli", tf: "D/Y", grid_in: "Kodlu", essay: "Yazılı", choice_group: "Uyğunluq" };

export const EXTRA_SUBJECTS: Record<string, string> = {
  fizika: "Fizika",
  kimya: "Kimya",
  biologiya: "Biologiya",
  tarix: "Tarix",
  cografiya: "Coğrafiya",
  edebiyyat: "Ədəbiyyat",
  informatika: "İnformatika",
};
export const BLOK_DEFAULTS = ["riyaziyyat", "fizika", "kimya"];
export const ALL_SUBJECTS = [...BOOK_SUBJECTS, ...Object.keys(EXTRA_SUBJECTS).filter((s) => !(BOOK_SUBJECTS as string[]).includes(s))];
export const subjectName = (s: string, sector: BookSector) =>
  (BOOK_SUBJECTS as string[]).includes(s) ? subjectLabel(s as BookSubject, sector) : EXTRA_SUBJECTS[s] ?? s;

/** Formatın standart fənləri (BLOK-da seçilən fənlər üçün standart dəst). */
export function formatSubjects(f: SetFormat): string[] {
  const codes = f.pick_subjects ? BLOK_DEFAULTS : f.subjects.map((s) => s.subject).filter((s): s is BookSubject => !!s);
  return [...new Set(codes)];
}

export async function listSetFormats(): Promise<SetFormat[]> {
  const { data } = await api.get<SetFormat[]>("/api/ai-brain/sets/formats");
  return data;
}

export async function listSets(): Promise<AiBrainSet[]> {
  const { data } = await api.get<AiBrainSet[]>("/api/ai-brain/sets");
  return data;
}

export type SetOrder = "difficulty" | "topic" | "mixed";

export async function createSet(body: {
  title: string;
  format: string;
  sector: BookSector;
  grade_level: number;
  subjects: SetSubjectInput[];
  runs: KindRun[];
  shares?: SetShares;
  cards?: SetCards;
  order: SetOrder;
  sample_id?: number | null;
}): Promise<AiBrainSet> {
  const { data } = await api.post<AiBrainSet>("/api/ai-brain/sets", body);
  return data;
}

export async function getSet(id: number): Promise<{ set: AiBrainSet; items: SetItem[] }> {
  const { data } = await api.get<{ set: AiBrainSet; items: SetItem[] }>(`/api/ai-brain/sets/${id}`);
  return data;
}

export async function getBookPageImage(bookId: number, page: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/api/ai-brain/books/${bookId}/pages/${page}/image`, { responseType: "blob" });
  return data;
}

export async function getSetItems(ids: number[]): Promise<SetItem[]> {
  const { data } = await api.get<SetItem[]>("/api/ai-brain/sets/items/by-ids", { params: { ids: ids.join(",") } });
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

export type SetPdfKind = "student" | "teacher" | "key";

const PDF_NAMES: Record<SetPdfKind, string> = { student: "kitabça", teacher: "müəllim nüsxəsi", key: "cavab açarı" };

export async function downloadSetPdf(set: AiBrainSet, kind: SetPdfKind, onlyApproved: boolean): Promise<void> {
  const started = await api.post<{ id: string }>(`/api/ai-brain/sets/${set.id}/export/pdf`, null, {
    params: { kind, only_approved: onlyApproved },
    timeout: 30_000,
  });
  const until = Date.now() + 300_000;
  while (Date.now() < until) {
    await new Promise((r) => setTimeout(r, 1500));
    const st = await api.get<{ status: string; error?: string | null }>(`/api/ai-brain/sets/${set.id}/export/pdf/${started.data.id}`, { timeout: 30_000 });
    if (st.data.status === "error") throw new Error(st.data.error || "PDF yaradılmadı");
    if (st.data.status === "ready") {
      const { data } = await api.get<Blob>(`/api/ai-brain/sets/${set.id}/export/pdf/${started.data.id}/file`, { responseType: "blob", timeout: 60_000 });
      downloadBlob(data, `${safeName(set.title)} - ${PDF_NAMES[kind]}.pdf`);
      return;
    }
  }
  throw new Error("PDF hazırlanması uzandı. Bir az sonra yenidən basın.");
}

export type SetCommitResult = { bank_created: number; bank_linked: number; exam_imported: number; errors: string[] };

export async function commitSet(
  id: number,
  body: { course_id: number | null; subject_id: number | null; exam_id: number | null; only_approved: boolean },
): Promise<SetCommitResult> {
  const { data } = await api.post<SetCommitResult>(`/api/ai-brain/sets/${id}/commit`, body);
  return data;
}

export async function listBankTargetSubjects(courseId: number | null): Promise<{ id: number; name: string; short_code: string | null }[]> {
  const { data } = await api.get(`/api/ai-brain/sets/bank-targets/subjects`, { params: courseId ? { course_id: courseId } : {} });
  return data;
}

export async function getMediaBlob(url: string): Promise<Blob> {
  const { data } = await api.get<Blob>(url, { responseType: "blob" });
  return data;
}
