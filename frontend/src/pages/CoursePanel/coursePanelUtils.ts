import { formatDateTime, formatDateTimeShort } from "../../utils/dateFormat";

export function formatTicketDt(iso: string | null | undefined) {
  return formatDateTimeShort(iso, "");
}

export function formatExamDt(iso: string | null | undefined) {
  return formatDateTime(iso);
}

export const COURSE_PANEL_TABS = [
  { id: "overview", label: "Xülasə" },
  { id: "tickets", label: "Bilet satışı" },
  { id: "bilets", label: "Biletlər" },
  { id: "sales", label: "Satışlar" },
  { id: "exams", label: "İmtahanlar" },
  { id: "students", label: "Şagirdlər" },
] as const;

export const COURSE_PANEL_MORE_TABS = [
  { id: "booklet", label: "Kitabça" },
  { id: "pdf-booklets", label: "Sual PDF" },
  { id: "exam-sales", label: "İmtahan satışları" },
  { id: "sheets", label: "Kartlar" },
  { id: "results", label: "Nəticələr" },
  { id: "finance", label: "Maliyyə" },
  { id: "operators", label: "İstifadəçilər" },
] as const;

export type CoursePanelTabId =
  | (typeof COURSE_PANEL_TABS)[number]["id"]
  | (typeof COURSE_PANEL_MORE_TABS)[number]["id"]
  | "tickets";

export function saleStatusLabel(status: string | undefined) {
  switch (status) {
    case "active":
      return "Aktiv";
    case "upcoming":
      return "Gözləyir";
    case "ended":
      return "Bitib";
    case "sold_out":
      return "Satılıb";
    default:
      return status ?? "—";
  }
}

export function saleStatusVariant(status: string | undefined): "success" | "warning" | "error" | "info" | "neutral" {
  switch (status) {
    case "active":
      return "success";
    case "upcoming":
      return "info";
    case "sold_out":
      return "warning";
    case "ended":
      return "neutral";
    default:
      return "neutral";
  }
}

export function orderStatusLabel(status: string | undefined) {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "cancelled") return "Ləğv";
  return "—";
}

export function scopeLabel(scope: string | null | undefined) {
  if (scope === "platform") return "Platform";
  if (scope === "course") return "Kurs";
  return "—";
}

export function lifecycleOf(e: { scheduled_at?: string | null; ends_at?: string | null; is_active?: boolean }) {
  if (e.is_active === false) return "draft";
  const now = Date.now();
  const start = e.scheduled_at ? new Date(e.scheduled_at).getTime() : null;
  const end = e.ends_at ? new Date(e.ends_at).getTime() : null;
  if (end != null && end < now) return "ended";
  if (start != null && start > now) return "scheduled";
  if (start != null || end != null) return "live";
  return "draft";
}

export function lifecycleLabel(life: string) {
  switch (life) {
    case "live":
      return "Keçirilir";
    case "scheduled":
      return "Planlaşdırılıb";
    case "ended":
      return "Bitib";
    default:
      return "Tarixsiz";
  }
}

export function kassaSittingLine(exam: {
  event_starts_at?: string | null;
  scheduled_at?: string | null;
  event_city?: string | null;
  city?: string | null;
  event_venue?: string | null;
  venue?: string | null;
}) {
  const when = formatExamDt(exam.event_starts_at ?? exam.scheduled_at);
  const place = [exam.event_city ?? exam.city, exam.event_venue ?? exam.venue].filter(Boolean).join(" · ");
  return [when, place].filter(Boolean).join(" · ");
}
