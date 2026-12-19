import { api } from "./client";

export type AdminSaleExam = {
  exam_id: number;
  title: string;
  session_id: number | null;
  session_title: string | null;
  exam_type_slug: string;
  grade_level: number | null;
  language_section: string | null;
  has_pdf: boolean;
  b2c_sale_published: boolean;
  b2c_sale_all_courses: boolean;
  course_ids: number[];
  is_active: boolean;
};

export type AdminSalePublishScope = {
  all_courses: boolean;
  course_ids: number[];
};

export async function listAdminSaleExams(params?: { session_id?: number; exam_type_slug?: string }) {
  const { data } = await api.get<AdminSaleExam[]>("/api/admin/course-exam-sales/publish-exams", { params });
  return data;
}

export async function patchAdminSaleExamPublish(
  examId: number,
  published: boolean,
  scope?: AdminSalePublishScope,
) {
  const { data } = await api.patch<AdminSaleExam>(`/api/admin/course-exam-sales/exams/${examId}/publish`, {
    published,
    all_courses: scope?.all_courses ?? false,
    course_ids: scope?.course_ids ?? [],
  });
  return data;
}
