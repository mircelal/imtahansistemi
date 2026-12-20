import type { ReactNode } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import AuthBootScreen from "./AuthBootScreen";
import { useCourseMenuPermissions } from "./layout/courseMenu";

/** Menecer/operator: admin bu menyunu kursa açmayıbsa idarə panelinə qaytarır. */
export default function CourseMenuRoute({ menuKey, children }: { menuKey: string; children: ReactNode }) {
  const { ready, allowed } = useCourseMenuPermissions();
  if (!allowed) return <>{children}</>;
  if (!ready) return <AuthBootScreen />;
  if (!allowed.has(menuKey)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

/** /exams/yarat: AI ilə sual və online imtahan yalnız admin üçündür. */
export function ExamWizardMenuRoute({ children }: { children: ReactNode }) {
  const [params] = useSearchParams();
  const { allowed } = useCourseMenuPermissions();
  const intent = params.get("intent");
  if (allowed && (intent === "questions" || intent === "online")) return <Navigate to="/" replace />;
  return <>{children}</>;
}
