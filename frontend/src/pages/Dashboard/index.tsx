import { useQuery } from "@tanstack/react-query";
import { Link, Navigate } from "react-router-dom";
import { fetchDashboardOverview } from "../../api/dashboard";
import { getPublicSettings } from "../../api/settings";
import { useAuthStore } from "../../store/authStore";
import StudentCabinetHome from "../Student/cabinet/StudentCabinetHome";
import StaffDashboard from "./components/StaffDashboard";

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const token = useAuthStore((s) => s.token);
  const enabled = Boolean(token);
  const isStudent = user?.role === "student";
  const isTeacher = user?.role === "teacher";

  const brandingQuery = useQuery({
    queryKey: ["settings", "public"],
    queryFn: getPublicSettings,
    staleTime: 60_000,
  });
  const systemName = brandingQuery.data?.system_name ?? "OMR imtahan sistemi";

  const dashboardQuery = useQuery({
    queryKey: ["dashboard-overview"],
    queryFn: fetchDashboardOverview,
    enabled: enabled && !isStudent && !isTeacher,
    staleTime: 30_000,
  });

  if (isTeacher) {
    return <Navigate to="/yoxlama" replace />;
  }

  if (isStudent) {
    return <StudentCabinetHome />;
  }

  if (!token) {
    return (
      <div className="page-container pb-8">
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <Link className="font-semibold text-[#007aff]" to="/login">
            Giriş
          </Link>{" "}
          — idarə paneli üçün autentifikasiya lazımdır.
        </div>
      </div>
    );
  }

  if (dashboardQuery.isLoading) {
    return (
      <div className="page-container space-y-5 pb-8">
        <div className="h-14 w-64 animate-pulse rounded-[12px] bg-[#e8e8ed]" />
        <div className="h-[380px] animate-pulse rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]" />
        <div className="grid gap-5 lg:grid-cols-5">
          <div className="h-64 animate-pulse rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)] lg:col-span-2" />
          <div className="h-64 animate-pulse rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)] lg:col-span-3" />
        </div>
      </div>
    );
  }

  if (dashboardQuery.isError || !dashboardQuery.data) {
    return (
      <div className="page-container pb-8">
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          İdarə paneli yüklənmədi. Səhifəni yeniləyin və ya bir az sonra təkrar cəhd edin.
        </div>
      </div>
    );
  }

  return (
    <StaffDashboard
      data={dashboardQuery.data}
      userName={user?.full_name ?? "İstifadəçi"}
      userRole={user?.role ?? "operator"}
    />
  );
}
