import type { ReactNode } from "react";
import ProtectedRoute from "./ProtectedRoute";

/** Müəllim yoxlama paneli — admin, menecer və açıq sual operatoru da eyni iş sahəsinə girə bilər. */
export default function TeacherRoute({ children }: { children: ReactNode }) {
  return <ProtectedRoute roles={["admin", "manager", "operator", "teacher"]} redirectTo="/">{children}</ProtectedRoute>;
}
