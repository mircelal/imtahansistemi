import { api } from "./client";

export type CourseExamEligible = {
  catalog_item_id: number;
  entitlement_id: number;
  session_id: number;
  session_title: string | null;
  exam_id: number;
  exam_type_slug: string;
  grade_level: number;
  language_section: string | null;
  title: string;
  listing_id: number | null;
  listed: boolean;
};

export type CourseExamGradePrice = {
  grade_level: number;
  price_amount: number;
  resolved_price_amount: number;
};

export type CourseExamListing = {
  id: number;
  course_id: number;
  catalog_item_id: number;
  session_id: number;
  exam_type_slug: string;
  default_price_amount: number;
  currency: string;
  is_active: boolean;
  created_by_id: number | null;
  created_at: string;
  updated_at: string;
  title: string | null;
  grade_level: number | null;
  language_section: string | null;
  session_title: string | null;
  grade_prices: CourseExamGradePrice[];
  entitlement_valid: boolean;
};

export function isCourseExamSalesDisabled(err: unknown): boolean {
  const status = (err as { response?: { status?: number } })?.response?.status;
  return status === 404;
}

export async function listEligibleCourseExams(
  courseId: number,
  params?: { session_id?: number; exam_type_slug?: string },
) {
  const { data } = await api.get<CourseExamEligible[]>(
    `/api/course-exam-sales/courses/${courseId}/eligible`,
    { params },
  );
  return data;
}

export async function listCourseExamListings(
  courseId: number,
  params?: { session_id?: number; exam_type_slug?: string },
) {
  const { data } = await api.get<CourseExamListing[]>(
    `/api/course-exam-sales/courses/${courseId}/listings`,
    { params },
  );
  return data;
}

export async function createCourseExamListing(
  courseId: number,
  payload: { catalog_item_id: number; default_price_amount: number; currency?: string; is_active?: boolean },
) {
  const { data } = await api.post<CourseExamListing>(
    `/api/course-exam-sales/courses/${courseId}/listings`,
    payload,
  );
  return data;
}

export async function patchCourseExamListing(
  listingId: number,
  payload: { default_price_amount?: number; currency?: string; is_active?: boolean },
) {
  const { data } = await api.patch<CourseExamListing>(
    `/api/course-exam-sales/listings/${listingId}`,
    payload,
  );
  return data;
}

export async function upsertCourseExamGradePrice(
  listingId: number,
  gradeLevel: number,
  priceAmount: number,
) {
  const { data } = await api.put<CourseExamListing>(
    `/api/course-exam-sales/listings/${listingId}/grade-prices/${gradeLevel}`,
    { price_amount: priceAmount },
  );
  return data;
}

export async function deleteCourseExamGradePrice(listingId: number, gradeLevel: number) {
  const { data } = await api.delete<CourseExamListing>(
    `/api/course-exam-sales/listings/${listingId}/grade-prices/${gradeLevel}`,
  );
  return data;
}
