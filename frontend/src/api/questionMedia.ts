import { api } from "./client";

export async function uploadQuestionMedia(file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{
    ok: boolean;
    url: string;
    media_id: string;
    content_type: string;
    size: number;
  }>("/api/questions/media", form);
  return data;
}
