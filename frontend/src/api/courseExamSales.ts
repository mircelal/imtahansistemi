import { api } from "./client";

export type CourseExamEligible = {
  exam_id: number;
  catalog_item_id: number | null;
  entitlement_id: number | null;
  session_id: number;
  session_title: string | null;
  exam_type_slug: string;
  grade_level: number;
  language_section: string | null;
  title: string;
  list_price_amount?: number;
  list_price_currency?: string;
  has_pdf: boolean;
  listing_id: number | null;
  listed: boolean;
  starts_at?: string | null;
};

export async function setCourseExamTime(courseId: number, examId: number, startsAt: string) {
  await api.put(`/api/course-exam-sales/courses/${courseId}/exams/${examId}/time`, { starts_at: startsAt });
}

export type CourseExamGradePrice = {
  grade_level: number;
  price_amount: number;
  resolved_price_amount: number;
};

export type CourseExamListing = {
  id: number;
  course_id: number;
  exam_id: number;
  catalog_item_id: number | null;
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
  has_pdf: boolean;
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
  payload: { exam_id: number; default_price_amount: number; currency?: string; is_active?: boolean },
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

export type ExamSaleApplication = {
  id: number;
  listing_id: number;
  course_id: number;
  catalog_item_id: number | null;
  exam_id: number;
  user_id: number;
  student_id: number;
  student_full_name: string;
  fin_code: string | null;
  grade_level: number;
  price_amount: number;
  currency: string;
  status: string;
  reject_reason: string | null;
  cancel_reason: string | null;
  ticket_id: number | null;
  ticket_order_id: number | null;
  confirmed_at: string | null;
  rejected_at: string | null;
  cancelled_at: string | null;
  checked_in_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ExamSaleParticipant = {
  application_id: number;
  course_id: number;
  exam_id: number;
  student_id: number;
  student_full_name: string;
  fin_code: string | null;
  grade_level: number;
  price_amount: number;
  currency: string;
  ticket_order_id: number | null;
  confirmed_at: string | null;
  checked_in_at: string | null;
};

export async function listCourseExamApplications(courseId: number, status?: string) {
  const { data } = await api.get<ExamSaleApplication[]>(
    `/api/course-exam-sales/courses/${courseId}/applications`,
    { params: status ? { status } : undefined },
  );
  return data;
}

export async function confirmCourseExamApplication(applicationId: number) {
  const { data } = await api.post<ExamSaleApplication>(
    `/api/course-exam-sales/applications/${applicationId}/confirm`,
  );
  return data;
}

export async function rejectCourseExamApplication(applicationId: number, reason?: string) {
  const { data } = await api.post<ExamSaleApplication>(
    `/api/course-exam-sales/applications/${applicationId}/reject`,
    { reason: reason || null },
  );
  return data;
}

export async function cancelCourseExamApplication(applicationId: number, reason?: string) {
  const { data } = await api.post<ExamSaleApplication>(
    `/api/course-exam-sales/applications/${applicationId}/cancel`,
    { reason: reason || null },
  );
  return data;
}

export async function listCourseExamParticipants(courseId: number, examId?: number) {
  const { data } = await api.get<ExamSaleParticipant[]>(
    `/api/course-exam-sales/courses/${courseId}/participants`,
    { params: examId != null ? { exam_id: examId } : undefined },
  );
  return data;
}

export type MarketplaceCourse = {
  course_id: number;
  course_name: string;
  address: string | null;
  phone: string | null;
  region_id: number | null;
  region_name: string | null;
  area_id: number | null;
  area_name: string | null;
  active_listing_count: number;
  latitude: number | null;
  longitude: number | null;
  has_logo?: boolean;
  exam_ids?: number[];
};

export type MarketplaceListing = {
  listing_id: number;
  course_id: number;
  course_name: string;
  region_id: number | null;
  region_name: string | null;
  area_id: number | null;
  area_name: string | null;
  catalog_item_id: number | null;
  exam_id: number;
  exam_title: string;
  session_id: number;
  session_title: string | null;
  exam_type_slug: string;
  grade_level: number;
  scheduled_at: string | null;
  venue: string | null;
  city: string | null;
  price_amount: number;
  currency: string;
  price_source: string;
  application_status: string | null;
};

export async function listMarketplaceCourses(params?: { q?: string; region_id?: number; area_id?: number }) {
  const { data } = await api.get<MarketplaceCourse[]>("/api/course-exam-sales/marketplace/courses", {
    params,
  });
  return data;
}

export async function listMarketplaceCourseListings(courseId: number) {
  const { data } = await api.get<MarketplaceListing[]>(
    `/api/course-exam-sales/marketplace/courses/${courseId}/listings`,
  );
  return data;
}

export async function createStudentExamApplication(listingId: number) {
  const { data } = await api.post<ExamSaleApplication>("/api/course-exam-sales/applications", {
    listing_id: listingId,
  });
  return data;
}

export async function listMyExamApplications() {
  const { data } = await api.get<ExamSaleApplication[]>("/api/course-exam-sales/applications/mine");
  return data;
}
