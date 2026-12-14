import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";
import { listAdminTicketOrders, type AdminTicketOrder } from "../../api/adminTicketOrders";
import { listCourses } from "../../api/courses";
import { EXAM_TYPE_LABELS_FALLBACK, examTypeLabelsMap, listExamTypes } from "../../api/examTypes";
import type { StudentListRow } from "../../api/studentsAdmin";
import { createAdminStudent, getAdminStudentProfile } from "../../api/studentsAdmin";
import { listCourseSales, type CourseSale } from "../../api/tickets";
import { SALE_EXAM_OPTIONS, formatSaleExamType, foreignLanguageLabel } from "../../components/tickets/saleProfile";
import StudentDetailDrawer from "../../components/students/StudentDetailDrawer";
import StudentsAddPanel from "../../components/students/StudentsAddPanel";
import StudentsFilters, { type StudentsFilterState } from "../../components/students/StudentsFilters";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";

type SoldStudentRow = {
  id: number;
  studentId: number | null;
  name: string;
  fin: string | null;
  examCategory: string | null;
  saleExamType: string | null;
  saleBlock: string | null;
  saleSubblock: string | null;
  grade: number | null;
  foreignLanguage: string | null;
  section: string | null;
  courseName: string | null;
};

function gradeText(n: number | null | undefined) {
  if (n == null) return "—";
  const suffix: Record<number, string> = { 3: "cü", 4: "cü", 6: "cı", 9: "cu", 10: "cu" };
  return `${n}-${suffix[n] ?? "ci"} sinif`;
}

function sectionText(code: string | null | undefined) {
  if (code === "az") return "Azərbaycan";
  if (code === "rus") return "Rus";
  return "—";
}

function examTypeText(
  row: Pick<SoldStudentRow, "saleExamType" | "saleBlock" | "saleSubblock" | "examCategory">,
  labels: Record<string, string>
) {
  return (
    formatSaleExamType(row.saleExamType, row.saleBlock, row.saleSubblock) ||
    (row.examCategory ? labels[row.examCategory] || row.examCategory : "—")
  );
}

function fromCourseSale(row: CourseSale): SoldStudentRow {
  return {
    id: row.id,
    studentId: row.student_id ?? null,
    name: row.buyer_name,
    fin: row.fin_code,
    examCategory: row.exam_category ?? null,
    saleExamType: row.sale_exam_type ?? null,
    saleBlock: row.sale_block ?? null,
    saleSubblock: row.sale_subblock ?? null,
    grade: row.grade_level,
    foreignLanguage: row.foreign_language ?? null,
    section: row.language_section ?? null,
    courseName: null,
  };
}

function fromAdminOrder(row: AdminTicketOrder): SoldStudentRow {
  return {
    id: row.id,
    studentId: row.student_id,
    name: row.buyer_name,
    fin: row.fin_code ?? null,
    examCategory: row.exam_category ?? null,
    saleExamType: row.sale_exam_type ?? null,
    saleBlock: row.sale_block ?? null,
    saleSubblock: row.sale_subblock ?? null,
    grade: row.grade_level ?? null,
    foreignLanguage: row.foreign_language ?? null,
    section: row.language_section ?? null,
    courseName: row.course_name,
  };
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
    pageSize: 50,
    examCategory: "",
    gradeLevel: "",
    foreignLanguage: "",
    section: "",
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

  const canList = isAdmin || (filters.courseId !== "" && Number(filters.courseId) > 0);
  const allCourses = isAdmin && filters.courseId === "";

  const examTypesQ = useQuery({
    queryKey: ["exam-types"],
    queryFn: () => listExamTypes({ active_only: true }),
  });
  const typeLabels = useMemo(() => examTypeLabelsMap(examTypesQ.data), [examTypesQ.data]);
  const examTypeOptions = useMemo(() => {
    const fromApi = examTypesQ.data?.length
      ? examTypesQ.data.map((t) => ({ slug: t.slug, label: t.label }))
      : Object.entries(EXAM_TYPE_LABELS_FALLBACK).map(([slug, label]) => ({ slug, label }));
    const extras = SALE_EXAM_OPTIONS.filter((o) => !fromApi.some((t) => t.slug === o.value)).map((o) => ({
      slug: o.value,
      label: o.label,
    }));
    return [...extras, ...fromApi];
  }, [examTypesQ.data]);

  const salesParams = useMemo(
    () => ({
      status: "confirmed" as const,
      search: debouncedSearch || undefined,
      grade_level: filters.gradeLevel === "" ? undefined : filters.gradeLevel,
      language_section: filters.section || undefined,
      exam_category: filters.examCategory || undefined,
      foreign_language: filters.foreignLanguage || undefined,
      limit: 500,
      offset: 0,
    }),
    [debouncedSearch, filters.gradeLevel, filters.section, filters.examCategory, filters.foreignLanguage]
  );

  const salesQ = useQuery({
    queryKey: ["sold-students", salesParams, filters.courseId, isAdmin],
    queryFn: async () => {
      if (allCourses) {
        const rows = await listAdminTicketOrders(salesParams);
        return rows.map(fromAdminOrder);
      }
      const rows = await listCourseSales(Number(filters.courseId), salesParams);
      return rows.map(fromCourseSale);
    },
    enabled: canList,
    placeholderData: keepPreviousData,
  });

  useEffect(() => {
    setPage(0);
  }, [
    filters.courseId,
    debouncedSearch,
    filters.hasLogin,
    filters.sort,
    filters.order,
    filters.pageSize,
    filters.examCategory,
    filters.gradeLevel,
    filters.foreignLanguage,
    filters.section,
  ]);

  const deepLinkStudentId = Number(searchParams.get("student"));
  const deepLinkQ = useQuery({
    queryKey: ["student-deeplink", deepLinkStudentId],
    queryFn: () => getAdminStudentProfile(deepLinkStudentId),
    enabled: Number.isFinite(deepLinkStudentId) && deepLinkStudentId > 0 && !selected
  });

  useEffect(() => {
    if (!deepLinkQ.data || selected) return;
    const sid = Number(searchParams.get("student"));
    if (!sid || deepLinkQ.data.student.id !== sid) return;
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
  }, [deepLinkQ.data, selected, searchParams, setSearchParams, isAdmin]);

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
      await qc.invalidateQueries({ queryKey: ["sold-students"] });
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

  const soldRows = salesQ.data ?? [];
  const pageRows = soldRows.slice(page * filters.pageSize, (page + 1) * filters.pageSize);
  const uniqueStudents = new Set(
    soldRows.map((r) => (r.studentId != null ? `id:${r.studentId}` : r.fin ? `fin:${r.fin}` : `name:${r.name}`))
  ).size;

  const exportCsv = () => {
    const header = ["Ad", "FIN", "İmtahan növü", "Sinif", "Xarici dil", "Bölmə", "Kurs"];
    const lines = soldRows.map((r) =>
      [
        r.name,
        r.fin ?? "",
        examTypeText(r, typeLabels) === "—" ? "" : examTypeText(r, typeLabels),
        r.grade ?? "",
        foreignLanguageLabel(r.foreignLanguage) || r.foreignLanguage || "",
        sectionText(r.section) === "—" ? "" : sectionText(r.section),
        r.courseName ?? "",
      ]
        .map((c) => `"${String(c).replace(/"/g, '""')}"`)
        .join(",")
    );
    const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bilet-satilmis-shagirdler.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const total = soldRows.length;
  const totalPages = Math.max(1, Math.ceil(total / filters.pageSize));
  const addCourseId = filters.courseId === "" ? courses[0]?.id : Number(filters.courseId);
  const inputCls =
    "min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:bg-white focus:ring-4 focus:ring-[#007aff]/20";

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Şagirdlər"
        subtitle="Bilet almış şagirdlər."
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
              disabled={!soldRows.length}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde] disabled:opacity-40"
            >
              CSV
            </button>
          </div>
        }
      />

      <StudentsFilters
        courses={courses}
        isAdmin={isAdmin}
        filters={filters}
        examTypeOptions={examTypeOptions}
        onChange={onFilterChange}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Satılmış bilet", salesQ.isLoading ? "…" : total],
          ["Fərqli şagird", salesQ.isLoading ? "…" : uniqueStudents],
          [
            "İmtahan növü",
            filters.examCategory ? typeLabels[filters.examCategory] || filters.examCategory : "Hamısı",
          ],
          ["Sinif", filters.gradeLevel === "" ? "Hamısı" : gradeText(filters.gradeLevel)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-[20px] bg-white px-4 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <p className="text-[13px] text-[#6e6e73]">{label}</p>
            <p className="mt-1 text-xl font-semibold tracking-tight text-[#1d1d1f]">{value}</p>
          </div>
        ))}
      </div>

      <div ref={addSectionRef}>
        {addCourseId && filters.courseId !== "" ? (
          <StudentsAddPanel courseId={addCourseId} onSuccess={() => void salesQ.refetch()} />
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

      {salesQ.isLoading && !salesQ.data ? (
        <p className="text-[15px] text-[#6e6e73]">Siyahı yüklənir…</p>
      ) : salesQ.isError ? (
        <p className="text-[15px] text-[#d70015]">Siyahı yüklənmədi.</p>
      ) : !canList ? null : (
        <section className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr className="border-y border-[#f2f2f7]">
                  <th className="px-5 py-2.5 font-medium">Ad</th>
                  <th className="px-5 py-2.5 font-medium">FIN</th>
                  <th className="px-5 py-2.5 font-medium">İmtahan növü</th>
                  <th className="px-5 py-2.5 font-medium">Sinif</th>
                  <th className="px-5 py-2.5 font-medium">Xarici dil</th>
                  <th className="px-5 py-2.5 font-medium">Bölmə</th>
                  {allCourses ? <th className="px-5 py-2.5 font-medium">Kurs</th> : null}
                  <th className="px-5 py-2.5 font-medium" />
                </tr>
              </thead>
              <tbody>
                {pageRows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={allCourses ? 8 : 7}
                      className="px-5 py-12 text-center text-[15px] text-[#6e6e73]"
                    >
                      Bu filtrə uyğun satılmış bilet tapılmadı.
                    </td>
                  </tr>
                ) : (
                  pageRows.map((r) => (
                    <tr key={r.id} className="border-b border-[#f2f2f7] last:border-0 hover:bg-[#f2f2f7]/70">
                      <td className="px-5 py-3 font-medium text-[#1d1d1f]">{r.name}</td>
                      <td className="whitespace-nowrap px-5 py-3 font-mono text-[13px] text-[#6e6e73]">
                        {r.fin || "—"}
                      </td>
                      <td className="px-5 py-3 text-[#1d1d1f]">
                        {examTypeText(r, typeLabels)}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3 text-[#1d1d1f]">{gradeText(r.grade)}</td>
                      <td className="px-5 py-3 text-[#1d1d1f]">
                        {foreignLanguageLabel(r.foreignLanguage) || r.foreignLanguage || "—"}
                      </td>
                      <td className="px-5 py-3 text-[#1d1d1f]">{sectionText(r.section)}</td>
                      {allCourses ? (
                        <td className="px-5 py-3 text-[13px] text-[#6e6e73]">{r.courseName || "—"}</td>
                      ) : null}
                      <td className="px-5 py-3 text-right">
                        {r.studentId ? (
                          <button
                            type="button"
                            className="text-[15px] font-medium text-[#007aff]"
                            onClick={() => {
                              const next = new URLSearchParams(searchParams);
                              next.set("student", String(r.studentId));
                              setSearchParams(next, { replace: true });
                              setSelected(null);
                            }}
                          >
                            Bax
                          </button>
                        ) : null}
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
            void salesQ.refetch();
          }}
        />
      ) : null}
    </div>
  );
}
