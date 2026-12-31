import { api } from "./client";

export type CourseExamMode = "own" | "ticket" | "pdf_and_scan" | "scan_only";

export type CourseExam = {
  exam_id: number;
  course_id: number;
  title: string;
  session_id: number | null;
  session_title: string | null;
  question_count: number;
  sale_mode: CourseExamMode;
  can_check: boolean;
  can_card: boolean;
  can_pdf: boolean;
  can_edit_key: boolean;
  has_key: boolean;
  tickets: number;
  scan_price: number | null;
};

export type CourseExams = { course_id: number; can_create: boolean; exams: CourseExam[] };
export type CourseExamFormat = { slug: string; name: string; question_count: number };

export const COURSE_EXAM_MODE_LABEL: Record<CourseExamMode, string> = {
  own: "Öz imtahanım",
  ticket: "Biletə görə",
  pdf_and_scan: "PDF + skan",
  scan_only: "Yalnız skan",
};

export async function listCourseExams(courseId: number) {
  const { data } = await api.get<CourseExams>("/api/course-exams", { params: { course_id: courseId } });
  return data;
}

export async function listCheckableExams() {
  const { data } = await api.get<CourseExam[]>("/api/course-exams/checkable");
  return data;
}

export async function listCourseExamFormats() {
  const { data } = await api.get<CourseExamFormat[]>("/api/course-exams/formats");
  return data;
}

export async function createCourseExam(body: {
  course_id: number;
  title: string;
  format: string;
  subjects: { title: string; count: number }[];
}) {
  const { data } = await api.post<{ exam_id: number }>("/api/course-exams", body);
  return data;
}

export async function fetchCourseExamCard(exam: CourseExam, title = "", subtitle = "") {
  const ticket = exam.sale_mode === "ticket";
  const url = ticket ? `/api/courses/${exam.course_id}/sales/covers.pdf` : `/api/course-exams/${exam.exam_id}/card.pdf`;
  const params = ticket
    ? { exam_id: exam.exam_id, parts: "sheet" }
    : { course_id: exam.course_id, title, subtitle };
  try {
    const blob = (await api.get<Blob>(url, { params, responseType: "blob" })).data;
    return new Blob([blob], { type: "application/pdf" });
  } catch (err) {
    const data = (err as { response?: { data?: unknown } }).response?.data;
    if (data instanceof Blob) {
      let detail: unknown;
      try {
        detail = JSON.parse(await data.text()).detail;
      } catch {
        detail = null;
      }
      throw new Error(typeof detail === "string" ? detail : "Cavab kartı hazırlanmadı");
    }
    throw err;
  }
}

export function courseExamCardFileName(exam: CourseExam) {
  return `${exam.title.replace(/[\\/:*?"<>|]+/g, "-")} — cavab kartı.pdf`;
}
