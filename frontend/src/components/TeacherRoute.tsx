import type { ReactNode } from "react";
import ProtectedRoute from "./ProtectedRoute";

/** Müəllim yoxlama paneli — admin və menecer də eyni iş sahəsinə girə bilər. */
export default function TeacherRoute({ children }: { children: ReactNode }) {
  return <ProtectedRoute roles={["admin", "manager", "teacher"]} redirectTo="/">{children}</ProtectedRoute>;
}
