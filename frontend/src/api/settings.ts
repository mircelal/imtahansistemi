import { api } from "./client";

export type PublicSettings = {
  system_name: string;
  has_logo: boolean;
  about_text: string;
  booklet_course_sales_enabled?: boolean;
  course_exam_b2c_sales_enabled?: boolean;
};

export type AdminSettings = PublicSettings & {
  scan_price_per_sheet: number;
};

export async function getPublicSettings() {
  const { data } = await api.get<PublicSettings>("/api/settings/public");
  return data;
}

export async function getAdminSettings() {
  const { data } = await api.get<AdminSettings>("/api/settings/admin");
  return data;
}

export async function updateAdminSettings(payload: {
  system_name: string;
  about_text?: string;
  scan_price_per_sheet?: number;
}) {
  const { data } = await api.put<AdminSettings>("/api/settings/admin", payload);
  return data;
}

export async function uploadLogo(file: File) {
  const form = new FormData();
  form.append("file", file);
  await api.post("/api/settings/admin/logo", form);
}

export async function deleteLogo() {
  await api.delete("/api/settings/admin/logo");
}

/** İctimai logo; brauzer eyni origin + Vite proxy ilə yükləyir. */
export function publicLogoPath() {
  return "/api/settings/public/logo";
}

export type AIProviderInfo = {
  id: string;
  label: string;
  models: string[];
  default_model: string;
  default_base_url: string;
};

export type AISettings = {
  enabled: boolean;
  provider: string;
  model: string;
  base_url: string;
  api_key_hint: string | null;
  configured: boolean;
  providers: AIProviderInfo[];
};

export async function getAISettings() {
  const { data } = await api.get<AISettings>("/api/admin/settings/ai");
  return data;
}

export async function updateAISettings(payload: {
  enabled?: boolean;
  provider?: string;
  model?: string;
  api_key?: string | null;
  base_url?: string | null;
}) {
  const { data } = await api.put<AISettings>("/api/admin/settings/ai", payload);
  return data;
}
