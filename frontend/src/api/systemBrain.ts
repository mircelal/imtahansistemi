import { api } from "./client";

export type BrainMessage = { role: "user" | "assistant"; content: string };

export async function brainHistory() {
  const { data } = await api.get<{ messages: BrainMessage[]; notes: string[] }>("/api/system-brain/history");
  return data;
}

export async function brainChat(message: string) {
  const { data } = await api.post<{ answer: string }>("/api/system-brain/chat", { message });
  return data;
}
