import { api } from "./client";

export type BookSector = "az" | "ru";
export type BookSubject = "ana_dili" | "riyaziyyat" | "ingilis" | "tebiet";

export type AiBrainBook = {
  id: number;
  title: string;
  sector: BookSector;
  subject: BookSubject;
  grade_level: number | null;
  source: string;
  source_url: string | null;
  original_filename: string | null;
  byte_size: number;
  page_count: number;
  pages_done: number;
  status: "queued" | "downloading" | "processing" | "ready" | "partial" | "error";
  status_message: string | null;
  n_text: number;
  n_tesseract: number;
  n_claude: number;
  n_empty: number;
  n_failed: number;
  cost_usd: number;
  created_at: string;
  updated_at: string;
};

export type AiBrainBookPage = {
  page_no: number;
  method: "text" | "tesseract" | "claude" | "empty" | "failed";
  quality: number | null;
  weak: boolean;
  cost_usd: number;
  chars: number;
  content?: string | null;
};

export const SECTOR_LABELS: Record<BookSector, string> = { az: "Azərbaycan bölməsi", ru: "Rus bölməsi" };

export function subjectLabel(subject: BookSubject, sector: BookSector): string {
  const ru = sector === "ru";
  switch (subject) {
    case "ana_dili":
      return ru ? "Русский язык" : "Azərbaycan dili";
    case "riyaziyyat":
      return ru ? "Математика" : "Riyaziyyat";
    case "tebiet":
      return ru ? "Природа" : "Təbiət";
    default:
      return "İngilis dili";
  }
}

const ORDINAL: Record<number, string> = { 1: "ci", 2: "ci", 3: "cü", 4: "cü", 5: "ci", 6: "cı", 7: "ci", 8: "ci", 9: "cu", 10: "cu", 11: "ci" };

export function gradeLabel(grade: number | null): string {
  return grade ? `${grade}-${ORDINAL[grade] ?? "ci"} sinif` : "Sinif yoxdur";
}

export const METHOD_LABELS: Record<AiBrainBookPage["method"], string> = {
  text: "Mətn",
  tesseract: "Tesseract",
  claude: "Claude",
  empty: "Boş",
  failed: "Oxunmadı",
};

export const BOOK_STATUS_LABELS: Record<AiBrainBook["status"], string> = {
  queued: "Növbədə",
  downloading: "Yüklənir",
  processing: "Oxunur",
  ready: "Hazır",
  partial: "Qismən hazır",
  error: "Xəta",
};

export async function listBooks(): Promise<AiBrainBook[]> {
  const { data } = await api.get<AiBrainBook[]>("/api/ai-brain/books");
  return data;
}

export async function uploadBook(input: {
  file: File;
  title: string;
  sector: BookSector;
  subject: BookSubject;
  grade_level: number;
}): Promise<AiBrainBook> {
  const fd = new FormData();
  fd.append("file", input.file);
  fd.append("title", input.title);
  fd.append("sector", input.sector);
  fd.append("subject", input.subject);
  fd.append("grade_level", String(input.grade_level));
  const { data } = await api.post<AiBrainBook>("/api/ai-brain/books", fd);
  return data;
}

export async function updateBook(
  id: number,
  body: Partial<Pick<AiBrainBook, "title" | "sector" | "subject" | "grade_level">>,
): Promise<AiBrainBook> {
  const { data } = await api.patch<AiBrainBook>(`/api/ai-brain/books/${id}`, body);
  return data;
}

export async function deleteBook(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/books/${id}`);
}

export async function retryBook(id: number): Promise<AiBrainBook> {
  const { data } = await api.post<AiBrainBook>(`/api/ai-brain/books/${id}/retry`);
  return data;
}

export async function listBookPages(id: number): Promise<AiBrainBookPage[]> {
  const { data } = await api.get<AiBrainBookPage[]>(`/api/ai-brain/books/${id}/pages`);
  return data;
}

export async function getBookPage(id: number, pageNo: number): Promise<AiBrainBookPage> {
  const { data } = await api.get<AiBrainBookPage>(`/api/ai-brain/books/${id}/pages/${pageNo}`);
  return data;
}

export async function rereadBookPage(id: number, pageNo: number, claude: boolean): Promise<AiBrainBookPage> {
  const { data } = await api.post<AiBrainBookPage>(`/api/ai-brain/books/${id}/pages/${pageNo}/reread`, null, {
    params: { claude },
  });
  return data;
}
