import { api } from "./client";

export type BookSector = "az" | "ru";
export type BookSubject =
  | "ana_dili"
  | "dovlet_dili"
  | "riyaziyyat"
  | "ingilis"
  | "rus_dili"
  | "alman"
  | "fransiz"
  | "ereb"
  | "fars"
  | "tebiet"
  | "hayat_bilgisi"
  | "informatika"
  | "edebiyyat"
  | "az_tarixi"
  | "umumi_tarix"
  | "turk_tarixi"
  | "zefer_tarixi"
  | "cografiya"
  | "fizika"
  | "kimya"
  | "biologiya"
  | "musiqi"
  | "tesviri"
  | "texnologiya"
  | "fiziki_terbiye"
  | "cagiris"
  | "talis"
  | "saxur"
  | "xinaliq"
  | "haput"
  | "tat"
  | "buduq"
  | "udi"
  | "qriz";

export const BOOK_SUBJECTS: BookSubject[] = [
  "ana_dili",
  "dovlet_dili",
  "riyaziyyat",
  "ingilis",
  "rus_dili",
  "alman",
  "fransiz",
  "ereb",
  "fars",
  "tebiet",
  "hayat_bilgisi",
  "informatika",
  "edebiyyat",
  "az_tarixi",
  "umumi_tarix",
  "turk_tarixi",
  "zefer_tarixi",
  "cografiya",
  "fizika",
  "kimya",
  "biologiya",
  "musiqi",
  "tesviri",
  "texnologiya",
  "fiziki_terbiye",
  "cagiris",
  "talis",
  "saxur",
  "xinaliq",
  "haput",
  "tat",
  "buduq",
  "udi",
  "qriz",
];

const SUBJECT_LABELS: Record<BookSubject, string> = {
  ana_dili: "Azərbaycan dili",
  dovlet_dili: "Dövlət dili",
  riyaziyyat: "Riyaziyyat",
  ingilis: "İngilis dili",
  rus_dili: "Rus dili",
  alman: "Alman dili",
  fransiz: "Fransız dili",
  ereb: "Ərəb dili",
  fars: "Fars dili",
  tebiet: "Təbiət",
  hayat_bilgisi: "Həyat bilgisi",
  informatika: "İnformatika",
  edebiyyat: "Ədəbiyyat",
  az_tarixi: "Azərbaycan tarixi",
  umumi_tarix: "Ümumi tarix",
  turk_tarixi: "Ortaq türk tarixi",
  zefer_tarixi: "Zəfər tarixi",
  cografiya: "Coğrafiya",
  fizika: "Fizika",
  kimya: "Kimya",
  biologiya: "Biologiya",
  musiqi: "Musiqi",
  tesviri: "Təsviri incəsənət",
  texnologiya: "Texnologiya",
  fiziki_terbiye: "Fiziki tərbiyə",
  cagiris: "Çağırışaqədərki hazırlıq",
  talis: "Talış dili",
  saxur: "Saxur dili",
  xinaliq: "Xınalıq dili",
  haput: "Haput dili",
  tat: "Tat dili",
  buduq: "Buduq dili",
  udi: "Udi dili",
  qriz: "Qrız dili",
};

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
  topics_status: "pending" | "processing" | "ready" | "error";
  topics_message: string | null;
  analysis_status: "pending" | "processing" | "ready" | "error";
  analysis_message: string | null;
  difficulty: number | null;
  assets_status: "pending" | "processing" | "ready" | "error";
  assets_message: string | null;
  created_at: string;
  updated_at: string;
};

export type TopicMetrics = {
  words: number;
  sentence_len: number;
  long_ratio: number;
  concepts: number;
  concept_list: string[];
  concept_density: number;
  tasks: number;
  bloom: number[];
  bloom_avg: number | null;
  steps_avg: number | null;
};

export type DifficultyRow = {
  sector: BookSector;
  subject: BookSubject;
  grade_level: number | null;
  books: number;
  topics: number;
  difficulty: number;
  bloom: number[];
  bloom_avg: number | null;
  sentence_len: number | null;
  concept_density: number | null;
  steps_avg: number | null;
};

export const BLOOM_LABELS = ["Xatırlama", "Anlama", "Tətbiq", "Təhlil", "Qiymətləndirmə", "Yaratma"];

export function difficultyTone(score: number): { label: string; cls: string } {
  if (score < 35) return { label: "asan", cls: "bg-emerald-100 text-emerald-800" };
  if (score < 60) return { label: "orta", cls: "bg-amber-100 text-amber-900" };
  return { label: "çətin", cls: "bg-rose-100 text-rose-800" };
}

export async function getDifficultySummary(): Promise<DifficultyRow[]> {
  const { data } = await api.get<DifficultyRow[]>("/api/ai-brain/books/difficulty-summary");
  return data;
}

export async function reanalyzeBook(id: number): Promise<AiBrainBook> {
  const { data } = await api.post<AiBrainBook>(`/api/ai-brain/books/${id}/analysis`);
  return data;
}

export type BookAsset = {
  id: number;
  kind: "image" | "passage";
  page_no: number;
  topic_id: number | null;
  topic_title: string | null;
  category: string | null;
  title: string | null;
  caption: string | null;
  description: string | null;
  text: string | null;
  word_count: number;
  width: number | null;
  height: number | null;
  hidden: boolean;
};

export const ASSET_CATEGORY_LABELS: Record<string, string> = {
  photo: "Foto",
  illustration: "Rəsm",
  diagram: "Sxem",
  chart: "Qrafik",
  map: "Xəritə",
  table: "Cədvəl",
  text: "Mətn qutusu",
  decoration: "Bəzək",
  other: "Digər",
};

export async function listBookAssets(id: number): Promise<BookAsset[]> {
  const { data } = await api.get<BookAsset[]>(`/api/ai-brain/books/${id}/assets`);
  return data;
}

export async function getAssetImage(assetId: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/api/ai-brain/books/assets/${assetId}/image`, { responseType: "blob" });
  return data;
}

export async function updateAsset(assetId: number, body: { hidden?: boolean; description?: string; title?: string }): Promise<void> {
  await api.patch(`/api/ai-brain/books/assets/${assetId}`, body);
}

export async function reextractAssets(id: number): Promise<AiBrainBook> {
  const { data } = await api.post<AiBrainBook>(`/api/ai-brain/books/${id}/assets/extract`);
  return data;
}

export type AiBrainBookTopic = {
  id: number;
  order_no: number;
  section: string | null;
  title: string;
  printed_page: number | null;
  start_page: number | null;
  end_page: number | null;
  source: "toc" | "ai" | "manual";
  difficulty: number | null;
  metrics: TopicMetrics | null;
};

export type BookTopicInput = Pick<AiBrainBookTopic, "section" | "title" | "start_page" | "end_page">;

export async function listBookTopics(id: number): Promise<AiBrainBookTopic[]> {
  const { data } = await api.get<AiBrainBookTopic[]>(`/api/ai-brain/books/${id}/topics`);
  return data;
}

export async function saveBookTopics(id: number, items: BookTopicInput[]): Promise<AiBrainBookTopic[]> {
  const { data } = await api.put<AiBrainBookTopic[]>(`/api/ai-brain/books/${id}/topics`, { items });
  return data;
}

export async function extractBookTopics(id: number): Promise<AiBrainBook> {
  const { data } = await api.post<AiBrainBook>(`/api/ai-brain/books/${id}/topics/extract`);
  return data;
}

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
  if (sector === "ru") {
    if (subject === "ana_dili") return "Русский язык";
    if (subject === "riyaziyyat") return "Математика";
    if (subject === "tebiet") return "Природа";
  }
  return SUBJECT_LABELS[subject] ?? subject;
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

export type AiBrainSource = {
  id: number;
  name: string;
  url: string;
  kind: "trims" | "page" | "pdf" | "telegram";
  item_count: number;
  status_message: string | null;
  scanned_at: string | null;
  created_at: string;
};

export type AiBrainSourceItem = {
  id: number;
  url: string;
  title: string;
  sector: BookSector | null;
  subject: BookSubject | null;
  grade_level: number | null;
  part: number | null;
  file_name: string | null;
  book_id: number | null;
  book_status: AiBrainBook["status"] | null;
  test_id?: number | null;
  sample_id?: number | null;
};

export type ImportPick = { id: number; sector: BookSector; subject: BookSubject; grade_level: number };

export async function listSources(): Promise<AiBrainSource[]> {
  const { data } = await api.get<AiBrainSource[]>("/api/ai-brain/sources");
  return data;
}

export async function addSource(url: string, name?: string): Promise<AiBrainSource> {
  const { data } = await api.post<AiBrainSource>("/api/ai-brain/sources", { url, name: name || null });
  return data;
}

export async function rescanSource(id: number): Promise<AiBrainSource> {
  const { data } = await api.post<AiBrainSource>(`/api/ai-brain/sources/${id}/scan`);
  return data;
}

export async function deleteSource(id: number): Promise<void> {
  await api.delete(`/api/ai-brain/sources/${id}`);
}

export async function listSourceItems(id: number): Promise<AiBrainSourceItem[]> {
  const { data } = await api.get<AiBrainSourceItem[]>(`/api/ai-brain/sources/${id}/items`);
  return data;
}

export async function importSourceItems(
  id: number,
  items: ImportPick[],
  target: "book" | "test" | "sample" = "book",
  format?: string,
): Promise<{ created: number; skipped: number }> {
  const { data } = await api.post<{ created: number; skipped: number }>(`/api/ai-brain/sources/${id}/import`, { items, target, format });
  return data;
}

export type TelegramStatus = { configured: boolean; status: "none" | "code" | "password" | "ready"; phone: string | null; account: string | null };

export async function telegramStatus(): Promise<TelegramStatus> {
  const { data } = await api.get<TelegramStatus>("/api/ai-brain/telegram/status");
  return data;
}

export async function telegramSendCode(phone: string): Promise<TelegramStatus> {
  const { data } = await api.post<TelegramStatus>("/api/ai-brain/telegram/send-code", { phone });
  return data;
}

export async function telegramSignIn(code: string): Promise<TelegramStatus> {
  const { data } = await api.post<TelegramStatus>("/api/ai-brain/telegram/sign-in", { code });
  return data;
}

export async function telegramPassword(password: string): Promise<TelegramStatus> {
  const { data } = await api.post<TelegramStatus>("/api/ai-brain/telegram/password", { password });
  return data;
}

export async function telegramLogout(): Promise<TelegramStatus> {
  const { data } = await api.post<TelegramStatus>("/api/ai-brain/telegram/logout");
  return data;
}

export async function rereadBookPage(id: number, pageNo: number, claude: boolean): Promise<AiBrainBookPage> {
  const { data } = await api.post<AiBrainBookPage>(`/api/ai-brain/books/${id}/pages/${pageNo}/reread`, null, {
    params: { claude },
  });
  return data;
}
