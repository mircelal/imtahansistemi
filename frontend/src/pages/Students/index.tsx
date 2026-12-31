import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  downloadAdminSoldCovers,
  downloadAdminSoldExcel,
  fetchAdminSoldCovers,
  listAdminTicketOrders,
  type AdminTicketOrder,
} from "../../api/adminTicketOrders";
import {
  deleteBookletBackground,
  getBookletBackground,
  listCourses,
  uploadBookletBackground,
} from "../../api/courses";
import { EXAM_TYPE_LABELS_FALLBACK, examTypeLabelsMap, listExamTypes } from "../../api/examTypes";
import type { StudentListRow } from "../../api/studentsAdmin";
import { getAdminStudentProfile } from "../../api/studentsAdmin";
import {
  cancelOrder,
  downloadCourseSoldCovers,
  downloadCourseSoldExcel,
  downloadCourseSalePack,
  fetchCourseCoverUrl,
  fetchCourseSalePack,
  fetchCourseSoldCovers,
  listCourseSales,
  soldPdfName,
  type CourseSale,
} from "../../api/tickets";
import { SALE_EXAM_OPTIONS, formatSaleExamType, foreignLanguageLabel } from "../../components/tickets/saleProfile";
import StudentDetailDrawer from "../../components/students/StudentDetailDrawer";
import StudentsFilters, { type StudentsFilterState } from "../../components/students/StudentsFilters";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import AnswerCardPrintSheet from "../../components/AnswerCardPrintSheet";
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
  courseId: number | null;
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

function fromCourseSale(row: CourseSale, courseId: number): SoldStudentRow {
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
    courseId,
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
    courseId: row.course_id,
    courseName: row.course_name,
  };
}

async function readExportError(e: unknown) {
  if (typeof e === "object" && e && "response" in e) {
    const data = (e as { response?: { data?: unknown } }).response?.data;
    if (data instanceof Blob) {
      try {
        const parsed = JSON.parse(await data.text()) as { detail?: unknown };
        if (typeof parsed.detail === "string") return parsed.detail;
      } catch {
        /* cavab mətn deyil */
      }
    }
  }
  return "Fayl hazırlanmadı.";
}

export default function StudentsPage() {
  const user = useAuthStore((s) => s.user);
  const qc = useQueryClient();
  const isAdmin = user?.role === "admin";
  const canDeleteSold = Boolean(user && (user.role === "admin" || user.role === "manager" || user.role === "operator"));
  const [searchParams, setSearchParams] = useSearchParams();
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<StudentListRow | null>(null);
  const [selectedOrderIds, setSelectedOrderIds] = useState<Set<number>>(() => new Set());
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [cover, setCover] = useState<{ name: string; url: string } | null>(null);
  const [cardPrint, setCardPrint] = useState<{ title: string; url: string; file: string } | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"excel" | "pdf-cover" | "sheet" | "both" | "cover" | null>(null);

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
  const bgCourseId = Number(filters.courseId) > 0 ? Number(filters.courseId) : 0;
  const bgQ = useQuery({
    queryKey: ["booklet-bg", bgCourseId],
    queryFn: () => getBookletBackground(bgCourseId),
    enabled: bgCourseId > 0,
  });

  const onBackgroundFile = async (file: File | undefined) => {
    if (!file || !bgCourseId) return;
    setExportError(null);
    try {
      await uploadBookletBackground(bgCourseId, file);
      await qc.invalidateQueries({ queryKey: ["booklet-bg", bgCourseId] });
    } catch (e) {
      setExportError(await readExportError(e));
    }
  };

  const onBackgroundDelete = async () => {
    if (!bgCourseId) return;
    setExportError(null);
    try {
      await deleteBookletBackground(bgCourseId);
      await qc.invalidateQueries({ queryKey: ["booklet-bg", bgCourseId] });
    } catch (e) {
      setExportError(await readExportError(e));
    }
  };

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

  const exportParams = useMemo(
    () => ({
      status: "confirmed" as const,
      search: debouncedSearch || undefined,
      grade_level: filters.gradeLevel === "" ? undefined : filters.gradeLevel,
      language_section: (filters.section || undefined) as "az" | "rus" | undefined,
      exam_category: filters.examCategory || undefined,
      foreign_language: (filters.foreignLanguage || undefined) as
        | "ingilis"
        | "alman"
        | "fransiz"
        | "rus"
        | undefined,
    }),
    [debouncedSearch, filters.gradeLevel, filters.section, filters.examCategory, filters.foreignLanguage]
  );
  const salesParams = useMemo(() => ({ ...exportParams, limit: 500, offset: 0 }), [exportParams]);

  const salesQ = useQuery({
    queryKey: ["sold-students", salesParams, filters.courseId, isAdmin],
    queryFn: async () => {
      if (allCourses) {
        const rows = await listAdminTicketOrders(salesParams);
        return rows.map(fromAdminOrder);
      }
      const rows = await listCourseSales(Number(filters.courseId), salesParams);
      return rows.map((row) => fromCourseSale(row, Number(filters.courseId)));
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

  const allPageSelected = pageRows.length > 0 && pageRows.every((r) => selectedOrderIds.has(r.id));

  const toggleOrder = (id: number) => {
    setSelectedOrderIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const togglePageAll = () => {
    setSelectedOrderIds((prev) => {
      if (pageRows.length > 0 && pageRows.every((r) => prev.has(r.id))) {
        const next = new Set(prev);
        pageRows.forEach((r) => next.delete(r.id));
        return next;
      }
      const next = new Set(prev);
      pageRows.forEach((r) => next.add(r.id));
      return next;
    });
  };

  const deleteSoldMut = useMutation({
    mutationFn: async (ids: number[]) => {
      const errors: string[] = [];
      for (const id of ids) {
        try {
          await cancelOrder(id);
        } catch (err) {
          const name = soldRows.find((r) => r.id === id)?.name ?? `#${id}`;
          const detail =
            typeof err === "object" &&
            err &&
            "response" in err &&
            typeof (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail === "string"
              ? (err as { response: { data: { detail: string } } }).response.data.detail
              : "silinmədi";
          errors.push(`«${name}»: ${detail}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedOrderIds(new Set());
      await qc.invalidateQueries({ queryKey: ["sold-students"] });
    },
    onError: (err: unknown) => {
      window.alert(err instanceof Error ? err.message : "Bilet alanlar silinmədi");
      void qc.invalidateQueries({ queryKey: ["sold-students"] });
    },
  });

  const openCardPrint = (blob: Blob, title: string, file: string) => {
    setCardPrint((prev) => {
      if (prev) URL.revokeObjectURL(prev.url);
      return { title, url: URL.createObjectURL(blob), file };
    });
  };

  const runExport = async (kind: "excel" | "cover" | "sheet" | "both") => {
    if (!canList) return;
    setBusy(kind === "cover" ? "pdf-cover" : kind);
    setExportError(null);
    try {
      if (kind === "sheet" || kind === "both") {
        const blob = allCourses
          ? await fetchAdminSoldCovers(exportParams, kind)
          : await fetchCourseSoldCovers(Number(filters.courseId), exportParams, kind);
        openCardPrint(blob, kind === "sheet" ? "Cavab kartları" : "Kitabça üzlükləri və cavab kartları", soldPdfName(kind));
      } else if (allCourses) {
        if (kind === "excel") await downloadAdminSoldExcel(exportParams);
        else await downloadAdminSoldCovers(exportParams, kind);
      } else {
        const courseId = Number(filters.courseId);
        if (kind === "excel") await downloadCourseSoldExcel(courseId, exportParams);
        else await downloadCourseSoldCovers(courseId, exportParams, kind);
      }
    } catch (e) {
      setExportError(await readExportError(e));
    } finally {
      setBusy(null);
    }
  };

  const openCover = async (row: SoldStudentRow) => {
    if (!row.courseId) return;
    setBusy("cover");
    setExportError(null);
    try {
      const url = await fetchCourseCoverUrl(row.courseId, row.id);
      setCover((prev) => {
        if (prev) URL.revokeObjectURL(prev.url);
        return { name: row.name, url };
      });
    } catch (e) {
      setExportError(await readExportError(e));
    } finally {
      setBusy(null);
    }
  };

  const saveCover = (name: string, url: string) => {
    const a = document.createElement("a");
    a.href = url;
    a.download = `${name} — kitabça üzlüyü.jpg`;
    a.click();
  };

  const downloadCover = async (row: SoldStudentRow, parts: "cover" | "sheet" | "both") => {
    if (!row.courseId) return;
    setBusy("cover");
    setExportError(null);
    try {
      if (parts === "cover") {
        await downloadCourseSalePack(row.courseId, row.id, row.name, parts);
        return;
      }
      const blob = await fetchCourseSalePack(row.courseId, row.id, parts);
      const file = `${row.name} — ${parts === "sheet" ? "cavab kartı" : "kitabça və cavab kartı"}.pdf`;
      openCardPrint(blob, `${row.name} — cavab kartı`, file);
    } catch (e) {
      setExportError(await readExportError(e));
    } finally {
      setBusy(null);
    }
  };

  const closeCover = () => {
    setCover((prev) => {
      if (prev) URL.revokeObjectURL(prev.url);
      return null;
    });
  };

  const total = soldRows.length;
  const totalPages = Math.max(1, Math.ceil(total / filters.pageSize));

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Şagirdlər"
        subtitle="Bilet almış şagirdlər."
        action={
          <div className="flex flex-wrap gap-2">
            {bgCourseId ? (
              <>
                <label className="inline-flex min-h-11 cursor-pointer items-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]">
                  {bgQ.data ? "Fonu dəyiş" : "Fon şəkli yüklə"}
                  <input
                    type="file"
                    accept="image/png,image/jpeg"
                    className="hidden"
                    onChange={(e) => {
                      void onBackgroundFile(e.target.files?.[0]);
                      e.target.value = "";
                    }}
                  />
                </label>
                {bgQ.data ? (
                  <button
                    type="button"
                    onClick={() => void onBackgroundDelete()}
                    className="inline-flex min-h-11 items-center rounded-[12px] px-3 text-[15px] font-semibold text-[#d70015]"
                  >
                    Fonu sil
                  </button>
                ) : null}
              </>
            ) : null}
            <button
              type="button"
              onClick={() => void runExport("excel")}
              disabled={!canList || busy != null}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde] disabled:opacity-40"
            >
              {busy === "excel" ? "Hazırlanır…" : "Excel"}
            </button>
            {(
              [
                ["cover", "Üzlük"],
                ["sheet", "Cavab kartı"],
                ["both", "Hər ikisi"],
              ] as const
            ).map(([kind, label]) => (
              <button
                key={kind}
                type="button"
                onClick={() => void runExport(kind)}
                disabled={!canList || busy != null}
                className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white disabled:opacity-40"
              >
                {busy === (kind === "cover" ? "pdf-cover" : kind) ? "Hazırlanır…" : label}
              </button>
            ))}
          </div>
        }
      />

      {exportError ? <p className="text-[15px] text-[#d70015]">{exportError}</p> : null}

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
            filters.examCategory
              ? SALE_EXAM_OPTIONS.find((o) => o.value === filters.examCategory)?.label ||
                typeLabels[filters.examCategory] ||
                filters.examCategory
              : "Hamısı",
          ],
          ["Sinif", filters.gradeLevel === "" ? "Hamısı" : gradeText(filters.gradeLevel)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-[20px] bg-white px-4 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <p className="text-[13px] text-[#6e6e73]">{label}</p>
            <p className="mt-1 text-xl font-semibold tracking-tight text-[#1d1d1f]">{value}</p>
          </div>
        ))}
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
          {canDeleteSold && pageRows.length > 0 ? (
            <div className="flex flex-wrap items-center gap-3 border-b border-[#f2f2f7] bg-[#f2f2f7]/60 px-5 py-3">
              <label className="inline-flex items-center gap-2 text-[14px] text-[#1d1d1f]">
                <input
                  type="checkbox"
                  className="h-5 w-5 accent-[#007aff]"
                  checked={allPageSelected}
                  onChange={togglePageAll}
                />
                Səhifədəkiləri seç
              </label>
              <span className="text-[13px] text-[#6e6e73]">{selectedOrderIds.size} seçildi</span>
              <button
                type="button"
                className="ml-auto inline-flex min-h-10 items-center justify-center rounded-[10px] bg-[#ff3b30] px-3 text-[14px] font-semibold text-white disabled:opacity-40"
                disabled={selectedOrderIds.size === 0 || deleteSoldMut.isPending}
                onClick={() => {
                  const n = selectedOrderIds.size;
                  if (
                    window.confirm(
                      `${n} bilet alan silinsin? (sifariş ləğv olunur, təsdiqlənmişdirsə kurs payı geri qaytarılır)`
                    )
                  ) {
                    deleteSoldMut.mutate(Array.from(selectedOrderIds));
                  }
                }}
              >
                {deleteSoldMut.isPending ? "Silinir…" : "Seçilənləri sil"}
              </button>
            </div>
          ) : null}
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr className="border-y border-[#f2f2f7]">
                  {canDeleteSold ? <th className="w-12 px-5 py-2.5 font-medium" /> : null}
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
                      colSpan={(allCourses ? 8 : 7) + (canDeleteSold ? 1 : 0)}
                      className="px-5 py-12 text-center text-[15px] text-[#6e6e73]"
                    >
                      Bu filtrə uyğun satılmış bilet tapılmadı.
                    </td>
                  </tr>
                ) : (
                  pageRows.map((r) => (
                    <tr key={r.id} className="border-b border-[#f2f2f7] last:border-0 hover:bg-[#f2f2f7]/70">
                      {canDeleteSold ? (
                        <td className="px-5 py-3">
                          <input
                            type="checkbox"
                            className="h-5 w-5 accent-[#007aff]"
                            checked={selectedOrderIds.has(r.id)}
                            onChange={() => toggleOrder(r.id)}
                            aria-label={`${r.name} seç`}
                          />
                        </td>
                      ) : null}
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
                      <td className="whitespace-nowrap px-5 py-3 text-right">
                        <button
                          type="button"
                          className="text-[15px] font-medium text-[#007aff] disabled:opacity-40"
                          disabled={!r.courseId || busy != null}
                          onClick={() => void openCover(r)}
                        >
                          Bax
                        </button>
                        {(
                          [
                            ["cover", "Üzlük"],
                            ["sheet", "Cavab kartı"],
                            ["both", "Hər ikisi"],
                          ] as const
                        ).map(([parts, label]) => (
                          <button
                            key={parts}
                            type="button"
                            className="ml-3 text-[15px] font-medium text-[#007aff] disabled:opacity-40"
                            disabled={!r.courseId || busy != null}
                            onClick={() => void downloadCover(r, parts)}
                          >
                            {label}
                          </button>
                        ))}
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

      {cardPrint ? (
        <AnswerCardPrintSheet
          title={cardPrint.title}
          url={cardPrint.url}
          downloadName={cardPrint.file}
          onClose={() => {
            URL.revokeObjectURL(cardPrint.url);
            setCardPrint(null);
          }}
        />
      ) : null}

      {cover ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={closeCover}>
          <div
            className="max-h-[92vh] w-full max-w-3xl overflow-auto rounded-[20px] bg-white p-4 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-3">
              <h2 className="text-[17px] font-semibold text-[#1d1d1f]">{cover.name} — kitabça üzlüyü</h2>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => saveCover(cover.name, cover.url)}
                  className="min-h-11 rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
                >
                  Yüklə
                </button>
                <button
                  type="button"
                  onClick={closeCover}
                  className="min-h-11 rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f]"
                >
                  Bağla
                </button>
              </div>
            </div>
            <img src={cover.url} alt={`${cover.name} kitabça üzlüyü`} className="w-full rounded-[12px]" />
          </div>
        </div>
      ) : null}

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
