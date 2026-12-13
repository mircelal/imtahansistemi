import { api } from "./client";

export type PublicResultItem = {
  exam_id: number;
  exam_title: string;
  exam_scope_label: string;
  score: number | null;
  max_score: number | null;
  percent: number | null;
  status: string;
  processed_at: string | null;
};

export type PublicResultLookup = {
  student_name: string;
  student_number: string;
  results: PublicResultItem[];
};

export async function lookupPublicResults(finCode: string) {
  const { data } = await api.post<PublicResultLookup>("/api/public/results/lookup", {
    fin_code: finCode.trim().toUpperCase(),
  });
  return data;
}
