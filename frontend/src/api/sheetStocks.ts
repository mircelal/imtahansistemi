import { assertPdfBlob } from "../utils/pdfBlob";
import { api } from "./client";

export type AnswerSheetStockOut = {
  id: number;
  stock_uuid: string;
  name: string;
  description: string | null;
  course_id: number | null;
  layout_preset_id: number | null;
  template_config: Record<string, unknown>;
  pdf_path: string | null;
  max_question_count: number;
  options_per_question: number;
  columns_count: number;
  paper_size: string;
  sheet_format: string;
  is_active: boolean;
  published_at: string;
  created_at: string;
  exams_linked_count: number;
};

export async function listAnswerSheetStocks(params?: {
  course_id?: number;
  scope?: "global_only";
  active_only?: boolean;
  compatible_exam_id?: number;
}) {
  const { data } = await api.get<AnswerSheetStockOut[]>("/api/answer-sheet-stocks/", {
    params: params ?? undefined,
  });
  return data;
}

export async function createAnswerSheetStock(payload: {
  name: string;
  description?: string | null;
  course_id?: number | null;
  layout_preset_id?: number | null;
  template_config?: Record<string, unknown> | null;
  max_question_count: number;
}) {
  const { data } = await api.post<AnswerSheetStockOut>("/api/answer-sheet-stocks/", payload);
  return data;
}

/** Nümunələrə uyğun hazır universal kartları (yoxdursa) nəşr edir — yalnız administrator. */
export async function ensureUniversalStocks() {
  const { data } = await api.post<AnswerSheetStockOut[]>("/api/answer-sheet-stocks/ensure-universal");
  return data;
}

/** `examId` verilərsə kart imtahana görə çap olunur: yalnız imtahandakı sual nömrələri göstərilir. */
export async function stockConfigForKinds(
  stockId: number,
  body: { kind_runs: unknown[]; question_count: number },
) {
  const { data } = await api.post<Record<string, unknown>>(
    `/api/answer-sheet-stocks/${stockId}/for-kinds`,
    body,
    { params: { output: "config" } },
  );
  return data;
}

export async function stockPdfForKinds(
  stockId: number,
  body: { kind_runs: unknown[]; question_count: number; session_id?: number | null },
) {
  const { data } = await api.post<Blob>(`/api/answer-sheet-stocks/${stockId}/for-kinds`, body, {
    params: { output: "pdf" },
    responseType: "blob",
  });
  return assertPdfBlob(data, "Hazır kart PDF yüklənmədi");
}

export async function catalogCardPdf(body: {
  card_name: string;
  kind_runs?: unknown[];
  question_count?: number;
  session_id?: number | null;
  header_title?: string;
  header_subtitle?: string;
}) {
  const { data } = await api.post<Blob>("/api/answer-sheet-stocks/catalog-pdf", body, {
    params: { output: "pdf" },
    responseType: "blob",
  });
  return assertPdfBlob(data, "Hazır kart PDF yüklənmədi");
}

export async function catalogCardConfig(body: {
  card_name: string;
  kind_runs?: unknown[];
  question_count?: number;
  session_id?: number | null;
  header_title?: string;
  header_subtitle?: string;
}) {
  const { data } = await api.post<Record<string, unknown>>("/api/answer-sheet-stocks/catalog-pdf", body, {
    params: { output: "config" },
  });
  return data;
}

export async function downloadAnswerSheetStockPdf(stockId: number, examId?: number) {
  const { data } = await api.get<Blob>(`/api/answer-sheet-stocks/${stockId}/pdf`, {
    params: examId != null ? { exam_id: examId } : undefined,
    responseType: "blob",
  });
  return assertPdfBlob(data, "Stok cavab kartı PDF yüklənmədi");
}

export async function updateAnswerSheetStock(
  id: number,
  payload: Partial<{ name: string; description: string | null; is_active: boolean }>,
) {
  const { data } = await api.put<AnswerSheetStockOut>(`/api/answer-sheet-stocks/${id}`, payload);
  return data;
}

export type StockCloneResult = {
  preset_id: number;
  name: string;
  course_id: number | null;
  max_question_count: number;
};

/** Stok kartı dizayn şablonu kimi kopyalayır (orijinal dəyişmir) — redaktə üçün. */
export async function cloneAnswerSheetStockToPreset(stockId: number) {
  const { data } = await api.post<StockCloneResult>(`/api/answer-sheet-stocks/${stockId}/clone-to-preset`);
  return data;
}

export async function getAnswerSheetStock(stockId: number) {
  const { data } = await api.get<AnswerSheetStockOut>(`/api/answer-sheet-stocks/${stockId}`);
  return data;
}
