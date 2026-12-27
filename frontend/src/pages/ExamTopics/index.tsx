import { useAuthStore } from "../../store/authStore";
import AdminExamTopicsView from "./AdminExamTopicsView";
import ManagerExamTopicsView from "./ManagerExamTopicsView";

export default function ExamTopicsPage() {
  const role = useAuthStore((s) => s.user?.role);
  if (role === "admin") return <AdminExamTopicsView />;
  return <ManagerExamTopicsView />;
}
