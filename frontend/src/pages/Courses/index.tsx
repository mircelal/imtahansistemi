import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { listAdminCoursesSalesOverview } from "../../api/adminTicketOrders";
import { deleteCourse, listCourses, type Course } from "../../api/courses";
import { getCourseSalesSummary } from "../../api/tickets";
import SalesPeriodPicker from "../../components/sales/SalesPeriodPicker";
import {
  applyPeriodToSearchParams,
  periodFromSearchParams,
  periodToApiParams,
  type SalesPeriodRange,
} from "../../components/sales/salesPeriod";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { useAuthStore } from "../../store/authStore";
import { formatDateTime } from "../../utils/dateFormat";

const VIEW_KEY = "courses_view_mode";
type ViewMode = "cards" | "table";

const fieldClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none transition placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

type CourseSalesStats = {
  students: number;
  tickets: number;
  revenue: number;
  last_sale_at: string | null;
};

function readViewMode(): ViewMode {
  try {
    const v = localStorage.getItem(VIEW_KEY);
    if (v === "table" || v === "cards") return v;
  } catch {
    /* ignore */
  }
  return "cards";
}

function money(n: number) {
  return `${n.toFixed(2)} AZN`;
}

function CourseAvatar({ course }: { course: Course }) {
  if (course.has_logo) {
    return (
      <img
        src={`/api/courses/${course.id}/logo?t=${course.id}`}
        alt=""
        className="h-12 w-12 shrink-0 rounded-[14px] object-cover"
      />
    );
  }
  return (
    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[14px] bg-[#e8e8ed] text-[17px] font-semibold text-[#1d1d1f]">
      {course.name.charAt(0).toUpperCase()}
    </div>
  );
}

function StatusPill({ active }: { active: boolean }) {
  return active ? (
    <span className="inline-flex items-center rounded-full bg-[#e8f8ee] px-2 py-0.5 text-[11px] font-medium text-[#248a3d]">
      Aktiv
    </span>
  ) : (
    <span className="inline-flex items-center rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[11px] font-medium text-[#6e6e73]">
      Qeyri-aktiv
    </span>
  );
}

function CourseCard({
  course,
  stats,
  canSelect,
  selected,
  onToggle,
}: {
  course: Course;
  stats?: CourseSalesStats;
  canSelect: boolean;
  selected: boolean;
  onToggle: () => void;
}) {
  return (
    <article
      className={`${hig.card} group overflow-hidden transition hover:shadow-[0_4px_20px_rgb(0_0_0/0.06)] ${
        selected ? "ring-2 ring-[#007aff]/40" : ""
      }`}
    >
      <div className="flex items-start gap-2 p-5 pb-0">
        {canSelect ? (
          <input
            type="checkbox"
            className="mt-1 h-5 w-5 shrink-0 accent-[#007aff]"
            checked={selected}
            onChange={onToggle}
            aria-label={`${course.name} seç`}
          />
        ) : null}
        <Link to={`/courses/${course.id}`} className="min-w-0 flex-1 pb-5">
          <div className="flex items-start gap-3.5">
            <CourseAvatar course={course} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="truncate text-[17px] font-semibold tracking-tight text-[#1d1d1f] group-hover:text-[#007aff]">
                  {course.name}
                </h3>
                <StatusPill active={course.is_active} />
              </div>
              {stats?.last_sale_at ? (
                <p className="mt-1 text-[13px] text-[#6e6e73]">Son satış {formatDateTime(stats.last_sale_at)}</p>
              ) : (
                <p className="mt-1 text-[13px] text-[#aeaeb2]">Bu dövrdə satış yoxdur</p>
              )}
            </div>
          </div>
          <div className="mt-5 grid grid-cols-3 gap-2 rounded-[12px] bg-[#f2f2f7]/80 px-3 py-3">
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Şagird</p>
              <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">
                {stats ? stats.students : "—"}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Bilet</p>
              <p className="mt-0.5 text-[18px] font-semibold tabular-nums text-[#1d1d1f]">
                {stats ? stats.tickets : "—"}
              </p>
            </div>
            <div>
              <p className="text-[11px] font-medium uppercase tracking-[0.04em] text-[#86868b]">Gəlir</p>
              <p className="mt-0.5 text-[15px] font-semibold tabular-nums text-[#1d1d1f]">
                {stats ? money(stats.revenue) : "—"}
              </p>
            </div>
          </div>
        </Link>
      </div>
    </article>
  );
}

export default function CoursesPage() {
  const queryClient = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");
  const [sortBySales, setSortBySales] = useState(true);
  const [view, setView] = useState<ViewMode>(readViewMode);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [params, setParams] = useSearchParams();
  const period = periodFromSearchParams(params);
  const setPeriod = (next: SalesPeriodRange) => {
    setParams((prev) => applyPeriodToSearchParams(prev, next), { replace: true });
  };
  const apiDates = periodToApiParams(period);

  useEffect(() => {
    try {
      localStorage.setItem(VIEW_KEY, view);
    } catch {
      /* ignore */
    }
  }, [view]);

  const isAdmin = user?.role === "admin";
  const canManage = Boolean(user && (user.role === "admin" || user.role === "manager"));

  const coursesQuery = useQuery({ queryKey: ["courses"], queryFn: listCourses });

  const overviewQ = useQuery({
    queryKey: ["admin-courses-sales-overview", apiDates],
    queryFn: () => listAdminCoursesSalesOverview(apiDates),
    enabled: isAdmin,
  });

  const managerCourseId = !isAdmin ? coursesQuery.data?.[0]?.id : undefined;
  const managerSummaryQ = useQuery({
    queryKey: ["course-sales-summary", managerCourseId, apiDates],
    queryFn: () => getCourseSalesSummary(managerCourseId as number, apiDates),
    enabled: !isAdmin && managerCourseId != null,
  });

  const statsByCourse = useMemo(() => {
    const map = new Map<number, CourseSalesStats>();
    if (isAdmin) {
      for (const row of overviewQ.data ?? []) {
        map.set(row.course_id, {
          students: row.students_count,
          tickets: row.tickets,
          revenue: row.revenue,
          last_sale_at: row.last_sale_at,
        });
      }
    } else if (managerCourseId != null && managerSummaryQ.data) {
      const s = managerSummaryQ.data;
      const course = coursesQuery.data?.find((c) => c.id === managerCourseId);
      map.set(managerCourseId, {
        students: 0,
        tickets: s.tickets_sold,
        revenue: s.revenue_total,
        last_sale_at: null,
      });
      // students from list is unknown without dashboard — keep 0 or patch from overview-like
      void course;
    }
    return map;
  }, [isAdmin, overviewQ.data, managerCourseId, managerSummaryQ.data, coursesQuery.data]);

  // Fill students for manager via lightweight: leave as-is; admin has overview students

  const aggregate = useMemo(() => {
    const courses = coursesQuery.data ?? [];
    let students = 0;
    let tickets = 0;
    let revenue = 0;
    statsByCourse.forEach((s) => {
      students += s.students;
      tickets += s.tickets;
      revenue += s.revenue;
    });
    return {
      total: courses.length,
      active: courses.filter((c) => c.is_active).length,
      students,
      tickets,
      revenue,
    };
  }, [coursesQuery.data, statsByCourse]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = (coursesQuery.data ?? []).filter((c) => {
      if (statusFilter === "active" && !c.is_active) return false;
      if (statusFilter === "inactive" && c.is_active) return false;
      if (!q) return true;
      return c.name.toLowerCase().includes(q) || (c.description ?? "").toLowerCase().includes(q);
    });
    if (sortBySales) {
      list = [...list].sort((a, b) => (statsByCourse.get(b.id)?.tickets ?? 0) - (statsByCourse.get(a.id)?.tickets ?? 0));
    }
    return list;
  }, [coursesQuery.data, search, statusFilter, sortBySales, statsByCourse]);

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const allFilteredSelected =
    filtered.length > 0 && filtered.every((c) => selectedIds.has(c.id));

  const toggleAllFiltered = () => {
    setSelectedIds((prev) => {
      if (filtered.length > 0 && filtered.every((c) => prev.has(c.id))) {
        const next = new Set(prev);
        filtered.forEach((c) => next.delete(c.id));
        return next;
      }
      const next = new Set(prev);
      filtered.forEach((c) => next.add(c.id));
      return next;
    });
  };

  const deleteMutation = useMutation({
    mutationFn: async (ids: number[]) => {
      const errors: string[] = [];
      for (const id of ids) {
        try {
          await deleteCourse(id);
        } catch (err) {
          const name = (coursesQuery.data ?? []).find((c) => c.id === id)?.name ?? `#${id}`;
          let detail = "silinmədi";
          if (typeof err === "object" && err && "response" in err) {
            const d = (err as { response?: { data?: { detail?: unknown }; status?: number } }).response;
            if (typeof d?.data?.detail === "string") detail = d.data.detail;
            else if (d?.status) detail = `xəta ${d.status}`;
          } else if (err instanceof Error && err.message) {
            detail = err.message;
          }
          errors.push(`«${name}»: ${detail}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      await queryClient.invalidateQueries({ queryKey: ["courses"] });
      await queryClient.invalidateQueries({ queryKey: ["admin-courses-sales-overview"] });
    },
    onError: (err: unknown) => {
      window.alert(err instanceof Error ? err.message : "Kurslar silinmədi");
      void queryClient.invalidateQueries({ queryKey: ["courses"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-courses-sales-overview"] });
    },
  });

  const confirmBulkDelete = () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    if (window.confirm(`${ids.length} kurs silinsin? Menecerin başqa kursu yoxdursa hesabı da silinəcək.`)) {
      deleteMutation.mutate(ids);
    }
  };

  return (
    <div className="page-container-wide space-y-6 pb-8">
      <PageHeader
        title="Kurslar"
        subtitle="Satış və şagirdlər — ətraflı ayarlar kursun içindədir."
        action={
          isAdmin ? (
            <Link
              to="/courses/new"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              Yeni kurs
            </Link>
          ) : null
        }
      />

      <SalesPeriodPicker value={period} onChange={setPeriod} />

      <div className={`${hig.card} grid grid-cols-2 divide-x divide-[rgb(60_60_67/0.12)] sm:grid-cols-4`}>
        <QuietStat label="Kurs" value={aggregate.total} />
        <QuietStat label="Şagird" value={aggregate.students} />
        <QuietStat label="Bilet" value={aggregate.tickets} />
        <QuietStat label="Gəlir" value={money(aggregate.revenue)} />
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <input
          type="search"
          placeholder="Kurs axtar…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className={`${fieldClass} max-w-md`}
        />
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-3 text-[15px]"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as typeof statusFilter)}
          >
            <option value="all">Hamısı</option>
            <option value="active">Aktiv</option>
            <option value="inactive">Qeyri-aktiv</option>
          </select>
          <button
            type="button"
            className={`min-h-11 rounded-[12px] px-3 text-[15px] font-semibold ${
              sortBySales ? "bg-[#007aff] text-white" : "bg-[#e8e8ed] text-[#1d1d1f]"
            }`}
            onClick={() => setSortBySales((v) => !v)}
          >
            Ən çox satan
          </button>
          <ViewToggle value={view} onChange={setView} />
        </div>
      </div>

      {canManage && filtered.length > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-[12px] bg-[#f2f2f7] px-4 py-3">
          <label className="inline-flex items-center gap-2 text-[14px] text-[#1d1d1f]">
            <input
              type="checkbox"
              className="h-5 w-5 accent-[#007aff]"
              checked={allFilteredSelected}
              onChange={toggleAllFiltered}
            />
            Hamısını seç
          </label>
          <span className="text-[13px] text-[#6e6e73]">{selectedIds.size} seçildi</span>
          <button
            type="button"
            className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
            disabled={selectedIds.size === 0 || deleteMutation.isPending}
            onClick={confirmBulkDelete}
          >
            {deleteMutation.isPending ? "Silinir…" : "Seçilənləri sil"}
          </button>
        </div>
      ) : null}

      {coursesQuery.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : filtered.length === 0 ? (
        <EmptyState title="Kurs yoxdur" description="Yeni kurs yaradın və ya axtarışı dəyişin." />
      ) : view === "cards" ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {filtered.map((c) => (
            <CourseCard
              key={c.id}
              course={c}
              stats={statsByCourse.get(c.id)}
              canSelect={canManage}
              selected={selectedIds.has(c.id)}
              onToggle={() => toggleOne(c.id)}
            />
          ))}
        </div>
      ) : (
        <div className={`${hig.card} overflow-x-auto`}>
          <table className="min-w-full text-left text-[15px]">
            <thead>
              <tr className="border-b border-[#f2f2f7] text-[12px] font-medium uppercase tracking-[0.04em] text-[#86868b]">
                {canManage ? <th className="w-12 px-5 py-3 font-medium" /> : null}
                <th className="px-5 py-3 font-medium">Kurs</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium text-right">Şagird</th>
                <th className="px-5 py-3 font-medium text-right">Bilet</th>
                <th className="px-5 py-3 font-medium text-right">Gəlir</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => {
                const s = statsByCourse.get(c.id);
                return (
                  <tr key={c.id} className="border-t border-[#f2f2f7]">
                    {canManage ? (
                      <td className="px-5 py-3">
                        <input
                          type="checkbox"
                          className="h-5 w-5 accent-[#007aff]"
                          checked={selectedIds.has(c.id)}
                          onChange={() => toggleOne(c.id)}
                          aria-label={`${c.name} seç`}
                        />
                      </td>
                    ) : null}
                    <td className="px-5 py-3">
                      <Link to={`/courses/${c.id}`} className="font-medium text-[#007aff]">
                        {c.name}
                      </Link>
                    </td>
                    <td className="px-5 py-3">
                      <StatusPill active={c.is_active} />
                    </td>
                    <td className="px-5 py-3 text-right tabular-nums">{s?.students ?? "—"}</td>
                    <td className="px-5 py-3 text-right tabular-nums">{s?.tickets ?? "—"}</td>
                    <td className="px-5 py-3 text-right tabular-nums">{s ? money(s.revenue) : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function QuietStat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="px-5 py-4">
      <p className="text-[13px] text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-[22px] font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
    </div>
  );
}

function ViewToggle({ value, onChange }: { value: ViewMode; onChange: (v: ViewMode) => void }) {
  return (
    <div className="inline-flex rounded-[10px] bg-[#e8e8ed] p-0.5" role="group" aria-label="Görünüş">
      <button
        type="button"
        onClick={() => onChange("cards")}
        className={`min-h-9 rounded-[8px] px-3 text-[13px] font-semibold ${
          value === "cards" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
        }`}
      >
        Kartlar
      </button>
      <button
        type="button"
        onClick={() => onChange("table")}
        className={`min-h-9 rounded-[8px] px-3 text-[13px] font-semibold ${
          value === "table" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
        }`}
      >
        Cədvəl
      </button>
    </div>
  );
}
