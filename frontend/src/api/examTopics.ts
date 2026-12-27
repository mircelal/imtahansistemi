import { api } from "./client";

export type TopicSection = {
  subject: string;
  items: string[];
};

export type StructuredTopics = {
  headline: string;
  badge: string;
  sections: TopicSection[];
};

export type PosterThemeOption = {
  key: string;
  label: string;
  accent: string;
  bg: string;
};

export type AdminTopicPack = {
  id: number;
  title: string;
  subtitle: string | null;
  session_id: number | null;
  grade_level: number | null;
  exam_date_label: string | null;
  raw_text: string;
  structured_json: StructuredTopics;
  default_theme: string;
  target_all_courses: boolean;
  course_ids: number[];
  is_published_to_courses: boolean;
  opened_courses_count: number;
  created_at: string;
  updated_at: string;
};

export type CourseTopicPack = {
  id: number;
  title: string;
  subtitle: string | null;
  session_id: number | null;
  grade_level: number | null;
  exam_date_label: string | null;
  structured_json: StructuredTopics;
  default_theme: string;
  poster_theme: string;
  custom_note: string | null;
  is_open_to_students: boolean;
  opened_at: string | null;
  course_id: number;
  course_name: string;
  course_address: string | null;
  course_phone: string | null;
  course_has_logo: boolean;
  created_at: string;
};

export type StudentTopicPack = {
  id: number;
  title: string;
  subtitle: string | null;
  grade_level: number | null;
  exam_date_label: string | null;
  structured_json: StructuredTopics;
  poster_theme: string;
  custom_note: string | null;
  course_id: number;
  course_name: string;
  course_address: string | null;
  course_phone: string | null;
  course_has_logo: boolean;
  checked_keys: string[];
  opened_at: string | null;
};

export async function listPosterThemes() {
  const { data } = await api.get<PosterThemeOption[]>("/api/exam-topics/themes");
  return data;
}

export async function aiStructureTopics(payload: {
  raw_text: string;
  title?: string | null;
  grade_level?: number | null;
}) {
  const { data } = await api.post<{ structured: StructuredTopics; used_ai: boolean }>(
    "/api/exam-topics/ai-structure",
    payload
  );
  return data;
}

export async function adminListTopicPacks() {
  const { data } = await api.get<AdminTopicPack[]>("/api/exam-topics/admin/packs");
  return data;
}

export async function adminCreateTopicPack(payload: {
  title: string;
  subtitle?: string | null;
  session_id?: number | null;
  grade_level?: number | null;
  exam_date_label?: string | null;
  raw_text: string;
  structured_json?: StructuredTopics | null;
  default_theme: string;
  target_all_courses: boolean;
  course_ids: number[];
  is_published_to_courses: boolean;
}) {
  const { data } = await api.post<AdminTopicPack>("/api/exam-topics/admin/packs", payload);
  return data;
}

export async function adminUpdateTopicPack(
  packId: number,
  payload: Partial<{
    title: string;
    subtitle: string | null;
    session_id: number | null;
    grade_level: number | null;
    exam_date_label: string | null;
    raw_text: string;
    structured_json: StructuredTopics;
    default_theme: string;
    target_all_courses: boolean;
    course_ids: number[];
    is_published_to_courses: boolean;
  }>
) {
  const { data } = await api.patch<AdminTopicPack>(`/api/exam-topics/admin/packs/${packId}`, payload);
  return data;
}

export async function adminDeleteTopicPack(packId: number) {
  await api.delete(`/api/exam-topics/admin/packs/${packId}`);
}

export async function courseListTopicPacks(courseId?: number) {
  const { data } = await api.get<CourseTopicPack[]>("/api/exam-topics/course/packs", {
    params: courseId ? { course_id: courseId } : undefined,
  });
  return data;
}

export async function courseUpdateTopicPack(
  packId: number,
  payload: {
    is_open_to_students?: boolean;
    poster_theme?: string;
    custom_note?: string | null;
  },
  courseId?: number
) {
  const { data } = await api.patch<CourseTopicPack>(
    `/api/exam-topics/course/packs/${packId}`,
    payload,
    { params: courseId ? { course_id: courseId } : undefined }
  );
  return data;
}

export async function studentListTopicPacks() {
  const { data } = await api.get<StudentTopicPack[]>("/api/exam-topics/student/packs");
  return data;
}

export async function studentSaveTopicProgress(packId: number, checkedKeys: string[]) {
  const { data } = await api.put<{ checked_keys: string[] }>(
    `/api/exam-topics/student/packs/${packId}/progress`,
    { checked_keys: checkedKeys }
  );
  return data;
}

export async function fetchPosterHtml(
  role: "admin" | "course" | "student",
  packId: number,
  params: { course_id?: number; theme?: string; aspect?: "post" | "story"; note?: string }
) {
  const { data } = await api.get<string>(`/api/exam-topics/${role}/packs/${packId}/poster.html`, {
    params,
    responseType: "text",
  });
  return data;
}

export async function downloadPosterPng(
  role: "admin" | "course" | "student",
  packId: number,
  params: { course_id?: number; theme?: string; aspect?: "post" | "story"; note?: string },
  filename: string
) {
  const res = await api.get<Blob>(`/api/exam-topics/${role}/packs/${packId}/poster.png`, {
    params,
    responseType: "blob",
  });
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
