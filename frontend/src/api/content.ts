import { api } from "./client";

export type ContentKind = "blog" | "announcement" | "promo";

export type ContentPost = {
  id: number;
  kind: ContentKind | string;
  title: string;
  summary: string | null;
  body: string;
  cover_image_url: string | null;
  cta_label: string | null;
  cta_url: string | null;
  badge: string | null;
  is_published: boolean;
  is_pinned: boolean;
  sort_order: number;
  published_at: string | null;
  created_at: string;
  updated_at: string | null;
  likes_count?: number;
  comments_count?: number;
};

export type HomeFeed = {
  announcements: ContentPost[];
  promos: ContentPost[];
  posts: ContentPost[];
};

export type ContentPayload = {
  kind: ContentKind;
  title: string;
  summary?: string | null;
  body?: string;
  cover_image_url?: string | null;
  cta_label?: string | null;
  cta_url?: string | null;
  badge?: string | null;
  is_published?: boolean;
  is_pinned?: boolean;
  sort_order?: number;
  send_push?: boolean | null;
};

export type ContentListParams = {
  kind?: ContentKind | "";
  q?: string;
  published?: "all" | "yes" | "no";
  pinned?: boolean;
};

export async function listAdminContent(params: ContentListParams = {}) {
  const qs = new URLSearchParams();
  if (params.kind) qs.set("kind", params.kind);
  if (params.q?.trim()) qs.set("q", params.q.trim());
  if (params.published && params.published !== "all") qs.set("published", params.published);
  if (params.pinned === true) qs.set("pinned", "true");
  if (params.pinned === false) qs.set("pinned", "false");
  const q = qs.toString();
  const { data } = await api.get<ContentPost[]>(`/api/admin/content${q ? `?${q}` : ""}`);
  return data;
}

export async function createContent(payload: ContentPayload) {
  const { data } = await api.post<ContentPost>("/api/admin/content", payload);
  return data;
}

export async function updateContent(id: number, payload: Partial<ContentPayload>) {
  const { data } = await api.put<ContentPost>(`/api/admin/content/${id}`, payload);
  return data;
}

export async function deleteContent(id: number) {
  await api.delete(`/api/admin/content/${id}`);
}

export async function seedDemoContent() {
  const { data } = await api.post<ContentPost[]>("/api/admin/content/seed-demo");
  return data;
}

/** Örtük şəkli yüklə — relative public URL qaytarır (məs. /api/public/content/media/…). */
export async function uploadContentCover(file: File) {
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post<{ ok: boolean; url: string; content_type: string }>(
    "/api/admin/content/upload-cover",
    form
  );
  return data;
}

/** Admin önbaxış / img src üçün absolute URL. */
export function contentMediaSrc(url: string | null | undefined): string {
  if (!url) return "";
  const u = url.trim();
  if (!u) return "";
  if (u.startsWith("http://") || u.startsWith("https://") || u.startsWith("blob:")) return u;
  if (u.startsWith("/")) return u;
  return `/${u}`;
}

export async function fetchPublicFeed() {
  const { data } = await api.get<HomeFeed>("/api/public/feed");
  return data;
}
