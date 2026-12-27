import { api } from "./client";

export type BrainMessage = {
  role: "user" | "assistant";
  content: string;
  cards?: BrainCard[];
  used_ai?: boolean;
};

export type BrainCard = {
  kind: "menu" | "course" | "exam" | "student" | "student_result" | "top_student" | "stat" | string;
  title: string;
  subtitle: string;
  metric: string;
  to?: string;
};

export type BrainQuota = {
  used: number;
  limit: number | null;
  remaining: number | null;
};

export type BrainHistoryResponse = {
  messages: BrainMessage[];
  notes: string[];
  quota: BrainQuota;
};

export type BrainChatResponse = {
  answer: string;
  spoken_text?: string;
  navigate_to?: string | null;
  navigate_label?: string | null;
  cards?: BrainCard[];
  used_ai?: boolean;
  quota?: BrainQuota;
};

export async function brainHistory() {
  const { data } = await api.get<BrainHistoryResponse>("/api/system-brain/history");
  return data;
}

export async function brainChat(message: string) {
  const { data } = await api.post<BrainChatResponse>("/api/system-brain/chat", { message });
  return data;
}
