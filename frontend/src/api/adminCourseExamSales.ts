import { api } from "./client";

export type ExamSaleAdminStats = {
  active_listings: number;
  selling_courses: number;
  applications_total: number;
  confirmed_participants: number;
  pending_applications: number;
  rejected_applications: number;
  cancelled_applications: number;
  source: string;
};

export type ExamSaleAdminGradePrice = {
  grade_level: number;
  price_amount: number;
  resolved_price_amount: number;
};

export type ExamSaleAdminListing = {
  listing_id: number;
  course_id: number;
  course_name?: string | null;
  region_id?: number | null;
  region_name?: string | null;
  area_id?: number | null;
  area_name?: string | null;
  catalog_item_id: number | null;
  exam_id?: number | null;
  exam_title?: string | null;
  session_id: number;
  session_title?: string | null;
  exam_type_slug: string;
  grade_level?: number | null;
  default_price_amount: number;
  currency: string;
  is_active: boolean;
  entitlement_valid: boolean;
  grade_prices: ExamSaleAdminGradePrice[];
  created_by_id?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export type ExamSaleAdminApplication = {
  id: number;
  listing_id: number;
  course_id: number;
  course_name?: string | null;
  region_id?: number | null;
  region_name?: string | null;
  area_id?: number | null;
  area_name?: string | null;
  exam_id: number;
  exam_title?: string | null;
  session_id?: number | null;
  session_title?: string | null;
  student_id: number;
  student_full_name: string;
  fin_code?: string | null;
  grade_level: number;
  price_amount: number;
  currency: string;
  status: string;
  reject_reason?: string | null;
  cancel_reason?: string | null;
  ticket_id?: number | null;
  ticket_order_id?: number | null;
  confirmed_at?: string | null;
  confirmed_by_id?: number | null;
  confirmed_by_name?: string | null;
  rejected_at?: string | null;
  rejected_by_id?: number | null;
  rejected_by_name?: string | null;
  cancelled_at?: string | null;
  cancelled_by_id?: number | null;
  cancelled_by_name?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  source: string;
};

export async function getAdminExamSaleStats() {
  const { data } = await api.get<ExamSaleAdminStats>("/api/admin/course-exam-sales/stats");
  return data;
}

export async function listAdminExamSaleListings(params: {
  course_id?: number;
  session_id?: number;
  exam_id?: number;
  region_id?: number;
  area_id?: number;
  exam_type_slug?: string;
  grade_level?: number;
  is_active?: boolean;
  q?: string;
  limit?: number;
}) {
  const { data } = await api.get<ExamSaleAdminListing[]>("/api/admin/course-exam-sales/listings", {
    params,
  });
  return data;
}

export async function listAdminExamSaleApplications(params: {
  status?: string;
  course_id?: number;
  exam_id?: number;
  session_id?: number;
  region_id?: number;
  area_id?: number;
  date_from?: string;
  date_to?: string;
  q?: string;
  include_fin?: boolean;
  limit?: number;
}) {
  const { data } = await api.get<ExamSaleAdminApplication[]>(
    "/api/admin/course-exam-sales/applications",
    { params },
  );
  return data;
}
