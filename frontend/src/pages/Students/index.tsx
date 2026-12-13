import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";
import { listCourses } from "../../api/courses";
import type { StudentListRow } from "../../api/studentsAdmin";
import {
  createAdminStudent,
  getAdminStudentProfile,
  getAdminStudentsSummary,
  getCourseStudentsSummary,
  listAdminStudents,
  listCourseStudentsPaginated
} from "../../api/studentsAdmin";
import StudentDetailDrawer from "../../components/students/StudentDetailDrawer";
import StudentsAddPanel from "../../components/students/StudentsAddPanel";
import StudentsFilters, { type StudentsFilterState } from "../../components/students/StudentsFilters";
import StudentsStats from "../../components/students/StudentsStats";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";
import { formatDate } from "../../utils/dateFormat";

function formatDt(iso: string | null | undefined) {
  return formatDate(iso);
}

export default function StudentsPage() {
  const user = useAuthStore((s) => s.user);
  const isAdmin = user?.role === "admin";
  const [searchParams, setSearchParams] = useSearchParams();
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<StudentListRow | null>(null);
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const addSectionRef = useRef<HTMLDivElement>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = coursesQ.data ?? [];

  const initialCourse = useMemo(() => {
    const raw = searchParams.get("course");
    const n = raw ? Number(raw) : NaN;
    if (Number.isFinite(n) && n > 0) return n;
    if (isAdmin) return "" as const;
    return courses[0]?.id ?? ("" as const);
  }, [searchParams, isAdmin, courses]);

  const [filters, setFilters] = useState<StudentsFilterState>({
    courseId: initialCourse,
    search: "",
    hasLogin: "",
    sort: "full_name",
    order: "asc",
    pageSize: 50
  });

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(filters.search), 300);
    return () => clearTimeout(t);
  }, [filters.search]);

  useEffect(() => {
    setFilters((f) => {
      if (f.courseId === initialCourse) return f;
      // Kurs siyahısı hələ yüklənməyib — mövcud filtri silmə
      if (!isAdmin && initialCourse === "" && f.courseId !== "") return f;
      return { ...f, courseId: initialCourse };
    });
  }, [initialCourse, isAdmin]);

  const listParams = useMemo(
    () => ({
      search: debouncedSearch || undefined,
      has_login: filters.hasLogin === "yes" ? true : filters.hasLogin === "no" ? false : undefined,
      sort: filters.sort,
      order: filters.order,
      limit: filters.pageSize,
      offset: page * filters.pageSize,
      course_id: filters.courseId === "" ? undefined : Number(filters.courseId)
    }),
    [
      debouncedSearch,
      filters.hasLogin,
      filters.sort,
      filters.order,
      filters.pageSize,
      filters.courseId,
      page
    ]
  );

  const canList = isAdmin || (filters.courseId !== "" && Number(filters.courseId) > 0);

  const listQ = useQuery({
    queryKey: ["students-list", listParams, isAdmin],
    queryFn: () => {
      if (isAdmin && filters.courseId === "") {
        return listAdminStudents(listParams);
      }
      const cid = Number(filters.courseId);
      return listCourseStudentsPaginated(cid, listParams);
    },
    enabled: canList,
    placeholderData: keepPreviousData
  });

  const summaryQ = useQuery({
    queryKey: ["students-summary", filters.courseId, isAdmin],
    queryFn: () => {
      if (isAdmin && filters.courseId === "") {
        return getAdminStudentsSummary();
      }
      return getCourseStudentsSummary(Number(filters.courseId));
    },
    enabled: canList,
    placeholderData: keepPreviousData
  });

  useEffect(() => {
    setPage(0);
  }, [filters.courseId, debouncedSearch, filters.hasLogin, filters.sort, filters.order, filters.pageSize]);

  useEffect(() => {
    const sid = Number(searchParams.get("student"));
    if (!sid || !listQ.data?.items.length || selected?.id === sid) return;
    const cidRaw = searchParams.get("course");
    const cid = cidRaw ? Number(cidRaw) : NaN;
    const row = listQ.data.items.find(
      (r) => r.id === sid && (!Number.isFinite(cid) || cid <= 0 || r.course_id === cid)
    );
    if (row) setSelected(row);
  }, [searchParams, listQ.data, selected?.id]);

  const deepLinkStudentId = Number(searchParams.get("student"));
  const deepLinkQ = useQuery({
    queryKey: ["student-deeplink", deepLinkStudentId],
    queryFn: () => getAdminStudentProfile(deepLinkStudentId),
    enabled: Number.isFinite(deepLinkStudentId) && deepLinkStudentId > 0 && !selected
  });

  useEffect(() => {
    if (!deepLinkQ.data || selected) return;
    const already = listQ.data?.items.some((r) => r.id === deepLinkQ.data!.student.id);
    if (already) return;
    const p = deepLinkQ.data;
    setSelected({
      id: p.student.id,
      course_id: p.student.course_id,
      course_name: p.student.course_name,
      student_number: p.student.student_number,
      full_name: p.student.full_name,
      created_at: p.account.member_since,
      login_user_id: p.account.user_id,
      login_email: p.account.email !== "—" ? p.account.email : null,
      fin_code: p.account.fin_code,
      has_login: Boolean(p.account.user_id),
      exam_count: p.stats.distinct_exams,
      last_percent: p.stats.best_percent,
      last_graded_at: p.stats.last_graded_at
    });
    // Admin «Bütün kurslar» filtrini pozma; yalnız kurs məcburi olan rollar üçün URL-ə kurs yaz
    if (!isAdmin && p.student.course_id && !searchParams.get("course")) {
      const next = new URLSearchParams(searchParams);
      next.set("course", String(p.student.course_id));
      setSearchParams(next, { replace: true });
    }
  }, [deepLinkQ.data, selected, listQ.data, searchParams, setSearchParams, isAdmin]);

  const qc = useQueryClient();
  const adminForm = useForm<{
    full_name: string;
    student_number: string;
    fin_code: string;
    email: string;
    password: string;
  }>({
    defaultValues: { full_name: "", student_number: "", fin_code: "", email: "", password: "" },
  });
  const adminCreateMut = useMutation({
    mutationFn: (v: {
      full_name: string;
      student_number: string;
      fin_code: string;
      email: string;
      password: string;
    }) =>
      createAdminStudent({
        full_name: v.full_name.trim(),
        student_number: v.student_number.trim() || undefined,
        fin_code: v.fin_code.trim().toUpperCase() || undefined,
        email: v.email.trim() || undefined,
        password: v.password || undefined,
      }),
    onSuccess: async () => {
      adminForm.reset();
      await qc.invalidateQueries({ queryKey: ["students-list"] });
      await qc.invalidateQueries({ queryKey: ["students-summary"] });
    },
  });

  const onFilterChange = (next: Partial<StudentsFilterState>) => {
    setFilters((f) => {
      const merged = { ...f, ...next };
      if (next.courseId !== undefined) {
        if (merged.courseId === "") {
          searchParams.delete("course");
        } else {
          searchParams.set("course", String(merged.courseId));
        }
        setSearchParams(searchParams, { replace: true });
      }
      return merged;
    });
  };

  const exportCsv = () => {
    const rows = listQ.data?.items ?? [];
    const header = ["Kod", "Ad", "FIN", "Kurs", "Kabinet", "İmtahan", "Son faiz", "Son tarix"];
    const lines = rows.map((r) =>
      [
        r.student_number,
        r.full_name,
        r.fin_code ?? "",
        r.course_name,
        r.login_email ?? "",
        r.exam_count,
        r.last_percent ?? "",
        r.last_graded_at ?? ""
      ]
        .map((c) => `"${String(c).replace(/"/g, '""')}"`)
        .join(",")
    );
    const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "shagirdler.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const total = listQ.data?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / filters.pageSize));
  const addCourseId = filters.courseId === "" ? courses[0]?.id : Number(filters.courseId);
  const inputCls =
    "min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Şagirdlər"
        subtitle="Axtarın, əlavə edin, nəticəyə baxın."
        action={
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => addSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" })}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              Əlavə et
            </button>
            <button
              type="button"
              onClick={exportCsv}
              disabled={!listQ.data?.items.length}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde] disabled:opacity-40"
            >
              CSV
            </button>
          </div>
        }
      />

      <StudentsFilters courses={courses} isAdmin={isAdmin} filters={filters} onChange={onFilterChange} />

      <StudentsStats summary={summaryQ.data} loading={summaryQ.isLoading} />

      <div ref={addSectionRef}>
        {addCourseId && filters.courseId !== "" ? (
          <StudentsAddPanel courseId={addCourseId} onSuccess={() => listQ.refetch()} />
        ) : isAdmin && filters.courseId === "" ? (
          <section className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Kurssuz şagird yarat</h2>
            <p className="mt-0.5 text-[13px] text-[#6e6e73]">
              Kurs məcburi deyil. FIN və ya e-poçt + şifrə versəniz kabinet açılır.
            </p>
            <form
              className="mt-4 space-y-3"
              onSubmit={adminForm.handleSubmit((v) => adminCreateMut.mutate(v))}
            >
              <div className="flex flex-wrap items-end gap-2">
                <input
                  className={`min-w-[160px] flex-1 ${inputCls}`}
                  placeholder="Ad Soyad"
                  {...adminForm.register("full_name", { required: true })}
                />
                <button
                  type="submit"
                  disabled={adminCreateMut.isPending}
                  className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
                >
                  Yarat
                </button>
              </div>
              <details className="group">
                <summary className="flex cursor-pointer list-none items-center justify-between text-[13px] font-medium text-[#6e6e73] [&::-webkit-details-marker]:hidden">
                  Əlavə sahələr
                  <span className="text-[#8e8e93] transition group-open:rotate-90">›</span>
                </summary>
                <div className="mt-3 flex flex-wrap items-end gap-2">
                  <input
                    className={`w-28 font-mono uppercase ${inputCls}`}
                    placeholder="FIN"
                    maxLength={7}
                    {...adminForm.register("fin_code")}
                  />
                  <input
                    className={`w-28 font-mono ${inputCls}`}
                    placeholder="OMR kod"
                    maxLength={6}
                    {...adminForm.register("student_number")}
                  />
                  <input
                    type="email"
                    className={`min-w-[140px] flex-1 ${inputCls}`}
                    placeholder="E-poçt (opsional)"
                    {...adminForm.register("email")}
                  />
                  <input
                    type="password"
                    className={`w-36 ${inputCls}`}
                    placeholder="Şifrə"
                    {...adminForm.register("password")}
                  />
                </div>
              </details>
            </form>
            {adminCreateMut.isError ? (
              <p className="mt-2 text-[13px] text-[#d70015]">Yaradılmadı — kod və ya e-poçt təkrarlanır.</p>
            ) : null}
          </section>
        ) : (
          <p className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            Yeni şagird əlavə etmək üçün kurs seçin.
          </p>
        )}
      </div>

      {!canList && !coursesQ.isLoading ? (
        <EmptyState
          title="Kurs yoxdur"
          description="Əvvəlcə kurs yaradın və ya giriş hüququnuzu yoxlayın."
          action={
            <Link to="/courses" className="text-[15px] font-medium text-[#007aff]">
              Kurslar
            </Link>
          }
        />
      ) : null}

      {listQ.isLoading && !listQ.data ? (
        <p className="text-[15px] text-[#6e6e73]">Siyahı yüklənir…</p>
      ) : listQ.isError ? (
        <p className="text-[15px] text-[#d70015]">Siyahı yüklənmədi.</p>
      ) : !canList ? null : (
        <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr className="border-y border-[#f2f2f7]">
                  <th className="px-5 py-2.5 font-medium">Kod</th>
                  <th className="px-5 py-2.5 font-medium">Ad</th>
                  <th className="px-5 py-2.5 font-medium">FIN</th>
                  {isAdmin && filters.courseId === "" ? <th className="px-5 py-2.5 font-medium">Kurs</th> : null}
                  <th className="px-5 py-2.5 font-medium">Kabinet</th>
                  <th className="px-5 py-2.5 font-medium">İmtahan</th>
                  <th className="px-5 py-2.5 font-medium">Son faiz</th>
                  <th className="px-5 py-2.5 font-medium">Son tarix</th>
                  <th className="px-5 py-2.5 font-medium" />
                </tr>
              </thead>
              <tbody>
                {(listQ.data?.items ?? []).length === 0 ? (
                  <tr>
                    <td
                      colSpan={isAdmin && filters.courseId === "" ? 9 : 8}
                      className="px-5 py-12 text-center text-[15px] text-[#6e6e73]"
                    >
                      Filtrə uyğun şagird tapılmadı.
                    </td>
                  </tr>
                ) : (
                  listQ.data!.items.map((r) => (
                    <tr
                      key={r.id}
                      className={`border-b border-[#f2f2f7] last:border-0 hover:bg-[#f2f2f7]/70 ${
                        selected?.id === r.id ? "bg-[#007aff]/5" : ""
                      }`}
                    >
                      <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px] font-semibold text-[#1d1d1f]">
                        {r.student_number}
                      </td>
                      <td className="px-5 py-3 font-medium text-[#1d1d1f]">{r.full_name}</td>
                      <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px] text-[#6e6e73]">
                        {r.fin_code || "—"}
                      </td>
                      {isAdmin && filters.courseId === "" ? (
                        <td className="px-5 py-3 text-[13px] text-[#6e6e73]">
                          {r.course_name || "Kurs təyin olunmayıb"}
                        </td>
                      ) : null}
                      <td className="px-5 py-3">
                        {r.has_login ? (
                          <span className="inline-flex rounded-full bg-[#e8f8ee] px-2 py-0.5 text-[12px] font-medium text-[#248a3d]">
                            {r.login_email}
                          </span>
                        ) : (
                          <span className="inline-flex rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[12px] font-medium text-[#6e6e73]">
                            Yoxdur
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 tabular-nums text-[#1d1d1f]">{r.exam_count}</td>
                      <td className="px-5 py-3 tabular-nums text-[#1d1d1f]">
                        {r.last_percent != null ? `${r.last_percent}%` : "—"}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3 text-[13px] text-[#86868b]">
                        {formatDt(r.last_graded_at)}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <button
                          type="button"
                          className="text-[15px] font-medium text-[#007aff]"
                          onClick={() => setSelected(r)}
                        >
                          Bax
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f2f2f7] px-5 py-3 text-[13px] text-[#6e6e73]">
            <span>
              Cəmi: <strong className="font-semibold text-[#1d1d1f]">{total}</strong> · Səhifə {page + 1} / {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 0}
                className="inline-flex min-h-11 items-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] disabled:opacity-40"
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                Əvvəl
              </button>
              <button
                type="button"
                disabled={page + 1 >= totalPages}
                className="inline-flex min-h-11 items-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] disabled:opacity-40"
                onClick={() => setPage((p) => p + 1)}
              >
                Sonra
              </button>
            </div>
          </div>
        </section>
      )}

      {selected ? (
        <StudentDetailDrawer
          row={selected}
          onClose={() => {
            setSelected(null);
            searchParams.delete("student");
            setSearchParams(searchParams, { replace: true });
          }}
          onUpdated={() => {
            void listQ.refetch();
            void summaryQ.refetch();
          }}
        />
      ) : null}
    </div>
  );
}
