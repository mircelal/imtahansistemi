import { useQuery } from "@tanstack/react-query";
import { listCourses } from "../../api/courses";
import { getOpenQuestionAccess } from "../../api/openQuestions";
import { useAuthStore } from "../../store/authStore";

export type CourseMenuKey =
  | "courses"
  | "students"
  | "ticket_sell"
  | "answers"
  | "scan"
  | "reports"
  | "ticket_check"
  | "exam_structure"
  | "question_booklets"
  | "sales"
  | "answer_sheet"
  | "question_bank"
  | "scoring"
  | "essay_grading"
  | "certificates";

export const COURSE_MENU_GROUPS: { id: string; label: string; items: { key: CourseMenuKey; label: string }[] }[] = [
  {
    id: "main",
    label: "Ana Bölmələr",
    items: [
      { key: "courses", label: "Kurslar" },
      { key: "students", label: "Şagirdlər" },
      { key: "ticket_sell", label: "Bilet sat" },
      { key: "answers", label: "Cavablar" },
    ],
  },
  {
    id: "tools",
    label: "Alətlər",
    items: [
      { key: "scan", label: "Skan" },
      { key: "reports", label: "Nəticələr" },
      { key: "ticket_check", label: "Bilet yoxla" },
      { key: "exam_structure", label: "Cavab kağızı quruluşu" },
      { key: "question_booklets", label: "Sual kitabçaları" },
      { key: "sales", label: "Satış" },
      { key: "answer_sheet", label: "Cavab vərəqi" },
      { key: "question_bank", label: "Sual bazası" },
      { key: "scoring", label: "Hesablama" },
      { key: "essay_grading", label: "Açıq sual yoxlaması" },
      { key: "certificates", label: "Sertifikatlar" },
    ],
  },
];

export function isCourseStaffRole(role: string | undefined) {
  return role === "manager" || role === "operator";
}

/** Menecer/operatorun kurslarında açılmış menyular (birləşmə). Admin üçün null — məhdudiyyət yoxdur. */
export function useCourseMenuPermissions(): { ready: boolean; allowed: Set<string> | null } {
  const user = useAuthStore((s) => s.user);
  const role = user?.role;
  const scoped = isCourseStaffRole(role);
  const q = useQuery({ queryKey: ["courses"], queryFn: listCourses, enabled: scoped, staleTime: 30_000 });
  const oq = useQuery({
    queryKey: ["open-q-access", user?.id],
    queryFn: getOpenQuestionAccess,
    enabled: role === "operator",
    staleTime: 60_000,
  });
  if (!scoped) return { ready: true, allowed: null };
  if (!q.data || (role === "operator" && oq.isLoading)) return { ready: false, allowed: new Set() };
  const allowed = new Set<string>();
  for (const course of q.data) for (const key of course.menu_permissions ?? []) allowed.add(key);
  if (oq.data?.is_operator) allowed.add("essay_grading");
  return { ready: true, allowed };
}
