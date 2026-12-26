import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { listCourses } from "../../api/courses";
import EmptyState from "../../components/ui/EmptyState";
import { hig } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import OperatorsTab from "./tabs/OperatorsTab";

export default function ManagerOperatorsPage() {
  const user = useAuthStore((s) => s.user);
  const canManage = user?.role === "manager" || user?.role === "admin";
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);

  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: canManage,
  });

  const courses = coursesQ.data ?? [];

  useEffect(() => {
    if (courses.length === 0) return;
    if (selectedCourseId == null || !courses.some((c) => c.id === selectedCourseId)) {
      setSelectedCourseId(courses[0]!.id);
    }
  }, [courses, selectedCourseId]);

  if (!canManage) {
    return <Navigate to="/" replace />;
  }

  const activeCourse = courses.find((c) => c.id === selectedCourseId) ?? courses[0] ?? null;

  return (
    <div className="page-container-wide space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className={hig.title}>Operatorlar</h1>
          <p className="mt-1 text-[15px] text-[#6e6e73]">
            Özünüzə tabe olan operatorları yaradın və onlara açıq menyuları tənzimləyin.
          </p>
        </div>
        {courses.length > 1 && activeCourse ? (
          <label className="flex items-center gap-2 text-[14px] text-[#6e6e73]">
            <span>Kurs:</span>
            <select
              className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-3 text-[15px] font-medium text-[#1d1d1f]"
              value={activeCourse.id}
              onChange={(e) => setSelectedCourseId(Number(e.target.value))}
            >
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </header>

      {coursesQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : !activeCourse ? (
        <EmptyState
          title="Kurs tapılmadı"
          description="Operator yaratmaq üçün hesabınıza bağlı aktiv kurs olmalıdır."
        />
      ) : (
        <OperatorsTab
          courseId={activeCourse.id}
          canManage={canManage}
          courseMenuPermissions={activeCourse.menu_permissions ?? []}
        />
      )}
    </div>
  );
}
