import { api } from "./client";
import { assertPdfBlob } from "../utils/pdfBlob";

export type BookletCatalogItem = {
  id: number;
  session_id: number;
  exam_id: number;
  exam_type_slug: string;
  grade_level: number;
  language_section: string | null;
  title: string;
  has_pdf: boolean;
  is_published: boolean;
  created_at: string;
  updated_at: string;
};

export type BookletCourseOffer = {
  id: number;
  catalog_item_id: number;
  course_id: number;
  price_amount: number;
  currency: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  title?: string | null;
  grade_level?: number | null;
  exam_type_slug?: string | null;
  session_id?: number | null;
  language_section?: string | null;
};

export type BookletOrder = {
  id: number;
  course_id: number;
  catalog_item_id: number;
  offer_id: number | null;
  unit_price_amount: number;
  currency: string;
  status: string;
  payment_method: string | null;
  created_by_id: number | null;
  confirmed_at: string | null;
  created_at: string;
};

export type BookletEntitlement = {
  id: number;
  course_id: number;
  catalog_item_id: number;
  order_id: number;
  acquired_at: string;
  title?: string | null;
  grade_level?: number | null;
  exam_type_slug?: string | null;
  language_section?: string | null;
};

export type BookletConfirmResult = {
  order: BookletOrder;
  entitlement: BookletEntitlement;
};

export type BookletViewToken = {
  token: string;
  expires_in_seconds: number;
  entitlement_id: number;
};

function isModuleDisabledError(err: unknown): boolean {
  const status = (err as { response?: { status?: number } })?.response?.status;
  return status === 404;
}

export async function listBookletCatalog(params?: {
  session_id?: number;
  published_only?: boolean;
}) {
  const { data } = await api.get<BookletCatalogItem[]>("/api/booklets/catalog", { params });
  return data;
}

export async function patchBookletCatalogPublish(catalogItemId: number, is_published: boolean) {
  const { data } = await api.patch<BookletCatalogItem>(`/api/booklets/catalog/${catalogItemId}`, {
    is_published,
  });
  return data;
}

export async function archiveBookletCatalog(catalogItemId: number) {
  const { data } = await api.post<BookletCatalogItem>(
    `/api/booklets/catalog/${catalogItemId}/archive`,
  );
  return data;
}

export async function listBookletOffers(params?: {
  course_id?: number;
  catalog_item_id?: number;
  active_only?: boolean;
}) {
  const { data } = await api.get<BookletCourseOffer[]>("/api/booklets/offers", { params });
  return data;
}

export async function listMyBookletOffers(courseId: number, activeOnly = true) {
  const { data } = await api.get<BookletCourseOffer[]>("/api/booklets/offers/mine", {
    params: { course_id: courseId, active_only: activeOnly },
  });
  return data;
}

export async function upsertBookletOffer(payload: {
  catalog_item_id: number;
  course_id: number;
  price_amount: number;
  currency?: string;
  is_active?: boolean;
}) {
  const { data } = await api.put<BookletCourseOffer>("/api/booklets/offers", payload);
  return data;
}

export async function patchBookletOffer(
  offerId: number,
  payload: { price_amount?: number; currency?: string; is_active?: boolean },
) {
  const { data } = await api.patch<BookletCourseOffer>(`/api/booklets/offers/${offerId}`, payload);
  return data;
}

export async function createBookletOrder(courseId: number, offerId: number) {
  const { data } = await api.post<BookletOrder>("/api/booklets/orders", {
    course_id: courseId,
    offer_id: offerId,
  });
  return data;
}

export async function confirmBookletOrder(orderId: number, paymentMethod?: string) {
  const { data } = await api.post<BookletConfirmResult>(`/api/booklets/orders/${orderId}/confirm`, {
    payment_method: paymentMethod ?? null,
  });
  return data;
}

export async function cancelBookletOrder(orderId: number) {
  const { data } = await api.post<BookletOrder>(`/api/booklets/orders/${orderId}/cancel`);
  return data;
}

export async function listBookletOrders(courseId: number) {
  const { data } = await api.get<BookletOrder[]>("/api/booklets/orders", {
    params: { course_id: courseId },
  });
  return data;
}

export async function listMyBookletEntitlements(courseId: number) {
  const { data } = await api.get<BookletEntitlement[]>("/api/booklets/entitlements/mine", {
    params: { course_id: courseId },
  });
  return data;
}

export async function issueBookletViewToken(entitlementId: number) {
  const { data } = await api.post<BookletViewToken>(
    `/api/booklets/entitlements/${entitlementId}/view-token`,
  );
  return data;
}

/** Təhlükəsiz inline baxış — download endpoint istifadə olunmur. */
export async function fetchBookletViewPdfBlob(entitlementId: number, token?: string) {
  const { data } = await api.get<Blob>(`/api/booklets/entitlements/${entitlementId}/view`, {
    params: token ? { token } : undefined,
    responseType: "blob",
  });
  return assertPdfBlob(data, "PDF açıla bilmədi");
}

export async function openBookletPdfViewer(entitlementId: number) {
  const tok = await issueBookletViewToken(entitlementId);
  const blob = await fetchBookletViewPdfBlob(entitlementId, tok.token);
  const url = URL.createObjectURL(blob);
  const w = window.open(url, "_blank", "noopener,noreferrer");
  if (!w) {
    URL.revokeObjectURL(url);
    throw new Error("Brauzer pop-up blokladı — çap üçün icazə verin");
  }
  // URL-i bir qədər sonra təmizlə
  window.setTimeout(() => URL.revokeObjectURL(url), 120_000);
}

export type CourseBooklet = {
  exam_id: number;
  title: string;
  session_id: number | null;
  session_title: string | null;
  exam_type_slug: string;
  grade_level: number | null;
  language_section: string | null;
  print_count?: number;
  view_count?: number;
};

export type CourseBookletCourseStat = {
  course_id: number;
  course_name: string;
  print_count: number;
  view_count: number;
  last_printed_at: string | null;
  last_actor_name: string | null;
};

export type CourseBookletExamStat = {
  exam_id: number;
  print_count: number;
  view_count: number;
  last_printed_at: string | null;
  courses: CourseBookletCourseStat[];
};

export type CourseBookletMeta = {
  exam_id: number;
  title: string;
  page_count: number;
  course_name: string;
  viewer_label: string;
};

export async function listCourseBooklets(courseId: number) {
  const { data } = await api.get<CourseBooklet[]>("/api/course-booklets", {
    params: { course_id: courseId },
  });
  return data;
}

export async function getCourseBookletStats(params: { session_id?: number; course_id?: number }) {
  const { data } = await api.get<CourseBookletExamStat[]>("/api/course-booklets/stats", {
    params,
  });
  return data;
}

export async function recordCourseBookletPrint(courseId: number, examId: number) {
  const { data } = await api.post<{ ok: boolean; print_count: number }>(
    `/api/course-booklets/${examId}/print`,
    null,
    { params: { course_id: courseId } },
  );
  return data;
}

export async function getCourseBookletMeta(courseId: number, examId: number) {
  const { data } = await api.get<CourseBookletMeta>(`/api/course-booklets/${examId}/meta`, {
    params: { course_id: courseId },
  });
  return data;
}

export async function fetchCourseBookletPageBlob(
  courseId: number,
  examId: number,
  pageNumber: number,
  dpi = 150,
): Promise<Blob> {
  const { data } = await api.get<Blob>(`/api/course-booklets/${examId}/pages/${pageNumber}`, {
    params: { course_id: courseId, dpi },
    responseType: "blob",
  });
  return data;
}

/** Tab klikdə dərhal açılır ki, PDF hazırlanana qədər pop-up bloklanmasın. */
export async function openCourseBookletViewer(courseId: number, examId: number) {
  const w = window.open("", "_blank");
  try {
    const { data } = await api.get<Blob>(`/api/course-booklets/${examId}/view`, {
      params: { course_id: courseId },
      responseType: "blob",
    });
    const blob = await assertPdfBlob(data, "PDF açıla bilmədi");
    const url = URL.createObjectURL(blob);
    if (w) {
      w.location.href = url;
    } else {
      const a = document.createElement("a");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener";
      a.click();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 120_000);
  } catch (e) {
    w?.close();
    throw e;
  }
}

export { isModuleDisabledError };
