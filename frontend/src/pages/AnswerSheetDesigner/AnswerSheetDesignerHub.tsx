import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { listCourses } from "../../api/courses";
import { listExams } from "../../api/exams";
import {
  createAnswerSheetPreset,
  deleteAnswerSheetPreset,
  duplicateAnswerSheetPreset,
  fetchAnswerSheetPresetPdf,
  listAnswerSheetPresets,
  updateAnswerSheetPreset,
  type AnswerSheetPresetOut,
} from "../../api/sheetPresets";
import {
  freshTemplateFromExam,
  mergeStructureIntoTemplate,
  paperLabel,
  structureFingerprint,
} from "../ExamStructure/answerSheetFormat";
import { getApiErrorMessage } from "../../api/answerSheets";
import {
  cloneAnswerSheetStockToPreset,
  createAnswerSheetStock,
  downloadAnswerSheetStockPdf,
  listAnswerSheetStocks,
  updateAnswerSheetStock,
  type AnswerSheetStockOut,
} from "../../api/sheetStocks";
import { IconCopy, IconEye, IconLayout, IconPencil, IconPlus, IconTrash } from "../../components/icons";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import DropdownMenu from "../../components/ui/DropdownMenu";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { useAuthStore } from "../../store/authStore";
import { DEFAULT_SHEET_CONFIG } from "./hooks/useSheetConfig";
import { dimStandardTemplate, fieldsToApiPayload } from "./layoutBlockModel";
import { formatDate } from "../../utils/dateFormat";

type StatCardProps = {
  label: string;
  value: number | string;
  hint?: string;
  accent?: string;
};

function StatCard({ label, value, hint, accent = "from-slate-50 to-white" }: StatCardProps) {
  return (
    <div
      className={`rounded-2xl border border-slate-200/80 bg-gradient-to-br ${accent} p-5 shadow-sm ring-1 ring-slate-100`}
    >
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-bold tabular-nums tracking-tight text-slate-900">{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

/**
 * /designer — şablon seçilməyəndə: cavab kartı şablonlarının idarə paneli.
 */
export default function AnswerSheetDesignerHub({ embedded = false }: { embedded?: boolean } = {}) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const user = useAuthStore((s) => s.user);

  const examFromUrl = Number(params.get("examId") || params.get("exam_id") || "");
  const initialExam = Number.isFinite(examFromUrl) && examFromUrl > 0 ? examFromUrl : null;

  const [courseFilter, setCourseFilter] = useState<number | "">("");
  const [search, setSearch] = useState("");
  const [previewExamId, setPreviewExamId] = useState<number | null>(initialExam);
  const [newName, setNewName] = useState("");
  const [newCourseId, setNewCourseId] = useState<number | "">("");
  const [showCreate, setShowCreate] = useState(false);
  const [stockPresetId, setStockPresetId] = useState<number | "">("");
  const [stockMaxQ, setStockMaxQ] = useState(100);
  const [stockName, setStockName] = useState("");
  const [stockCourseId, setStockCourseId] = useState<number | "">("");
  const [cloningStockId, setCloningStockId] = useState<number | null>(null);
  const [deletingStockId, setDeletingStockId] = useState<number | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const highlightId = Number(params.get("highlight") || "");
  const [toast, setToast] = useState<string | null>(params.get("created") === "1" ? "Cavab kağızı yaradıldı" : null);
  const [refreshingId, setRefreshingId] = useState<number | null>(null);
  const [pdfModal, setPdfModal] = useState<{
    preset: AnswerSheetPresetOut;
    url: string | null;
    loading: boolean;
    error: string | null;
  } | null>(null);

  const closePdfModal = () => {
    setPdfModal((prev) => {
      if (prev?.url) URL.revokeObjectURL(prev.url);
      return null;
    });
  };

  useEffect(() => {
    if (!pdfModal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closePdfModal();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pdfModal]);

  const openPresetPdf = async (preset: AnswerSheetPresetOut) => {
    setPdfModal((prev) => {
      if (prev?.url) URL.revokeObjectURL(prev.url);
      return { preset, url: null, loading: true, error: null };
    });
    try {
      const blob = await fetchAnswerSheetPresetPdf(preset.id);
      const url = URL.createObjectURL(blob);
      setPdfModal((prev) => {
        if (!prev || prev.preset.id !== preset.id) {
          URL.revokeObjectURL(url);
          return prev;
        }
        return { preset, url, loading: false, error: null };
      });
    } catch (err) {
      setPdfModal((prev) =>
        prev && prev.preset.id === preset.id
          ? { preset, url: null, loading: false, error: getApiErrorMessage(err) }
          : prev,
      );
    }
  };

  const downloadPresetPdf = async (preset: AnswerSheetPresetOut) => {
    try {
      const blob = await fetchAnswerSheetPresetPdf(preset.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `sablon-${preset.id}.pdf`;
      a.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      window.alert(getApiErrorMessage(err));
    }
  };

  const stocksQuery = useQuery({
    queryKey: ["sheet-stocks", courseFilter],
    queryFn: () =>
      listAnswerSheetStocks(
        courseFilter === "" ? undefined : { course_id: Number(courseFilter) },
      ),
  });

  const examsQuery = useQuery({
    queryKey: ["exams-hub-picker"],
    queryFn: () => listExams(),
  });

  const presetsQuery = useQuery({
    queryKey: ["sheet-presets", courseFilter],
    queryFn: () =>
      listAnswerSheetPresets(courseFilter === "" ? undefined : { course_id: Number(courseFilter) }),
  });

  const coursesQuery = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: user?.role !== "student",
  });

  // Manager/operator: kurs seçimi boşdursa ilk kursu təyin et
  useEffect(() => {
    if (user?.role === "admin" || user?.role === "student") return;
    if (stockCourseId !== "") return;
    const list = coursesQuery.data ?? [];
    if (list.length === 1) setStockCourseId(list[0].id);
  }, [user?.role, coursesQuery.data, stockCourseId]);

  const allPresets = presetsQuery.data ?? [];

  const filteredPresets = useMemo(() => {
    const q = search.trim().toLowerCase();
    const rows = !q ? allPresets : allPresets.filter((p) => p.name.toLowerCase().includes(q));
    if (!Number.isFinite(highlightId) || highlightId <= 0) return rows;
    return [...rows].sort((a, b) => (a.id === highlightId ? -1 : b.id === highlightId ? 1 : 0));
  }, [allPresets, search, highlightId]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const stats = useMemo(() => {
    const globalCount = allPresets.filter((p) => p.course_id == null).length;
    const courseCount = allPresets.length - globalCount;
    const linkedExams = allPresets.reduce((sum, p) => sum + p.exams_linked_count, 0);
    const activeCount = allPresets.filter((p) => p.is_active).length;
    return { total: allPresets.length, globalCount, courseCount, linkedExams, activeCount };
  }, [allPresets]);

  const courseName = (courseId: number | null) => {
    if (courseId == null) return "Ümumi";
    return (coursesQuery.data ?? []).find((c) => c.id === courseId)?.name ?? `Kurs №${courseId}`;
  };

  /** İmtahan məcburi deyil — yalnız önizləmə/PDF üçün əlavə olunur. */
  const designerHref = (presetId: number, view: boolean) => {
    const q = new URLSearchParams();
    q.set("presetId", String(presetId));
    if (previewExamId != null) q.set("examId", String(previewExamId));
    if (view) q.set("view", "1");
    return `/designer?${q.toString()}`;
  };

  const examsForPicker = useMemo(() => {
    const all = examsQuery.data ?? [];
    if (courseFilter === "") return all;
    return all.filter((ex) => ex.course_id === Number(courseFilter));
  }, [examsQuery.data, courseFilter]);

  const createMut = useMutation({
    mutationFn: async () => {
      const name = newName.trim();
      if (!name) throw new Error("Ad daxil edin");
      let cid: number | null = null;
      if (user?.role === "admin") {
        cid = newCourseId === "" ? null : Number(newCourseId);
      } else {
        if (newCourseId === "") throw new Error("Kurs seçin");
        cid = Number(newCourseId);
      }
      const { fields, mcqGridPos } = dimStandardTemplate(DEFAULT_SHEET_CONFIG);
      const seed: Record<string, unknown> = {
        identity_section: true,
        layout_mode: "freeform",
        identity_fields: fieldsToApiPayload(fields),
        mcq_grid: { top_mm: mcqGridPos.top_mm, left_mm: mcqGridPos.left_mm },
        paper_size: "A4",
        title: "CAVAB KARTI",
        question_count: 30,
        options_per_question: 5,
        columns_count: 4,
      };
      return createAnswerSheetPreset({
        course_id: cid,
        name,
        template_config: seed,
      });
    },
    onSuccess: async (row) => {
      setNewName("");
      setShowCreate(false);
      await qc.invalidateQueries({ queryKey: ["sheet-presets"] });
      navigate(designerHref(row.id, false));
    },
  });

  const dupMut = useMutation({
    mutationFn: (row: AnswerSheetPresetOut) => duplicateAnswerSheetPreset(row.id),
    onSuccess: async () => qc.invalidateQueries({ queryKey: ["sheet-presets"] }),
  });

  const delMut = useMutation({
    mutationFn: deleteAnswerSheetPreset,
    onSuccess: async (_data, id) => {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(id);
        return next;
      });
      await qc.invalidateQueries({ queryKey: ["sheet-presets"] });
    },
  });

  const bulkDelMut = useMutation({
    mutationFn: async (ids: number[]) => {
      const errors: string[] = [];
      for (const id of ids) {
        try {
          await deleteAnswerSheetPreset(id);
        } catch (err) {
          const name = allPresets.find((p) => p.id === id)?.name ?? `#${id}`;
          errors.push(`«${name}»: ${getApiErrorMessage(err)}`);
        }
      }
      if (errors.length) throw new Error(errors.join("\n"));
    },
    onSuccess: async () => {
      setSelectedIds(new Set());
      await qc.invalidateQueries({ queryKey: ["sheet-presets"] });
    },
    onError: (err: unknown) => {
      window.alert(err instanceof Error ? err.message : "Şablonlar silinmədi");
      setSelectedIds(new Set());
      void qc.invalidateQueries({ queryKey: ["sheet-presets"] });
    },
  });

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const allFilteredSelected =
    filteredPresets.length > 0 && filteredPresets.every((p) => selectedIds.has(p.id));

  const toggleAllFiltered = () => {
    setSelectedIds((prev) => {
      if (filteredPresets.length > 0 && filteredPresets.every((p) => prev.has(p.id))) {
        const next = new Set(prev);
        filteredPresets.forEach((p) => next.delete(p.id));
        return next;
      }
      const next = new Set(prev);
      filteredPresets.forEach((p) => next.add(p.id));
      return next;
    });
  };

  const confirmBulkDelete = () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    if (window.confirm(`${ids.length} şablon silinsin?`)) bulkDelMut.mutate(ids);
  };

  const deleteStockMut = useMutation({
    mutationFn: (id: number) => updateAnswerSheetStock(id, { is_active: false }),
    onMutate: (id) => setDeletingStockId(id),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["sheet-stocks"] });
    },
    onError: (e) => window.alert(getApiErrorMessage(e)),
    onSettled: () => setDeletingStockId(null),
  });

  const publishStockMut = useMutation({
    mutationFn: async () => {
      const name = stockName.trim();
      if (!name) throw new Error("Stok adı daxil edin");
      if (stockPresetId === "") throw new Error("Şablon seçin");
      let cid: number | null = null;
      if (user?.role === "admin") {
        cid = stockCourseId === "" ? null : Number(stockCourseId);
      } else {
        if (stockCourseId === "") throw new Error("Kurs seçin");
        cid = Number(stockCourseId);
      }
      return createAnswerSheetStock({
        name,
        course_id: cid,
        layout_preset_id: Number(stockPresetId),
        max_question_count: stockMaxQ,
      });
    },
    onSuccess: async () => {
      setStockName("");
      await qc.invalidateQueries({ queryKey: ["sheet-stocks"] });
    },
  });

  const menuItems = (p: AnswerSheetPresetOut) => {
    const viewTo = designerHref(p.id, true);
    const editTo = designerHref(p.id, false);
    return [
      {
        type: "action" as const,
        label: "Tam bax (PDF)",
        icon: <IconEye />,
        onClick: () => void openPresetPdf(p),
      },
      {
        type: "action" as const,
        label: "PDF endir",
        icon: <IconLayout />,
        onClick: () => void downloadPresetPdf(p),
      },
      { type: "divider" as const },
      { type: "link" as const, label: "Dizaynerdə bax", icon: <IconEye />, to: viewTo },
      { type: "link" as const, label: "Dizaynerdə redaktə et", icon: <IconPencil />, to: editTo },
      { type: "divider" as const },
      {
        type: "action" as const,
        label: "Surət çıxart",
        icon: <IconCopy />,
        onClick: () => dupMut.mutate(p),
        disabled: dupMut.isPending,
      },
      {
        type: "action" as const,
        label: "Sil",
        icon: <IconTrash />,
        variant: "danger" as const,
        onClick: () => {
          if (window.confirm(`«${p.name}» silinsin?`)) delMut.mutate(p.id);
        },
        disabled: delMut.isPending,
      },
    ];
  };

  function structureExamId(preset: AnswerSheetPresetOut): number | null {
    const raw = Number(preset.template_config?.structure_exam_id);
    return Number.isFinite(raw) && raw > 0 ? raw : null;
  }

  function paperOutOfDate(preset: AnswerSheetPresetOut): boolean {
    const examId = structureExamId(preset);
    const saved = String(preset.template_config?.structure_fingerprint ?? "");
    if (!examId || !saved) return false;
    const exam = (examsQuery.data ?? []).find((item) => item.id === examId);
    if (!exam || !exam.grading_config) return false;
    return structureFingerprint(exam.grading_config) !== saved;
  }

  async function refreshPaper(preset: AnswerSheetPresetOut) {
    const examId = structureExamId(preset);
    const exam = (examsQuery.data ?? []).find((item) => item.id === examId);
    if (!exam) return;
    setRefreshingId(preset.id);
    try {
      const merged = mergeStructureIntoTemplate(preset.template_config, freshTemplateFromExam(exam));
      await updateAnswerSheetPreset(preset.id, { template_config: merged });
      await qc.invalidateQueries({ queryKey: ["sheet-presets"] });
    } catch (err) {
      window.alert(getApiErrorMessage(err));
    } finally {
      setRefreshingId(null);
    }
  }

  return (
    <div className={embedded ? "space-y-5" : "page-container-wide"}>
      {toast ? (
        <p className="rounded-[12px] bg-[#248a3d]/10 px-4 py-3 text-[14px] font-semibold text-[#248a3d]">{toast}</p>
      ) : null}
      {embedded ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[14px] text-[#6e6e73]">
            Şablonları redaktə edin, PDF çıxarın və universal (stok) kartları idarə edin.
          </p>
          <Button type="button" onClick={() => setShowCreate((v) => !v)}>
            <IconPlus size={16} />
            Yeni şablon
          </Button>
        </div>
      ) : (
        <PageHeader
          title="Cavab vərəqi"
          subtitle="Şablonu birbaşa redaktə edin. Önizləmə və PDF üçün imtahanı burada və ya dizaynerdə seçə bilərsiniz."
          action={
            <Button type="button" onClick={() => setShowCreate((v) => !v)}>
              <IconPlus size={16} />
              Yeni şablon
            </Button>
          }
        />
      )}

      {/* Statistika */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Şablon statistikası">
        <StatCard label="Cəmi şablon" value={stats.total} hint={`${stats.activeCount} aktiv`} accent="from-sky-50/80 to-white" />
        <StatCard label="Ümumi şablon" value={stats.globalCount} hint="Bütün kurslar üçün" accent="from-violet-50/80 to-white" />
        <StatCard label="Kurs şablonu" value={stats.courseCount} hint="Kursa bağlı" accent="from-amber-50/80 to-white" />
        <StatCard label="Bağlı imtahan" value={stats.linkedExams} hint="Şablon istifadəsi" accent="from-emerald-50/80 to-white" />
      </section>

      {/* Filtr toolbar */}
      <Card padding="sm" className="!p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="grid flex-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-medium text-slate-600">Axtarış</span>
              <input
                type="search"
                placeholder="Şablon adı…"
                className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm outline-none ring-brand/30 transition focus:border-brand focus:bg-white focus:ring-2"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-medium text-slate-600">Kurs filtri</span>
              <select
                className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm outline-none ring-brand/30 focus:border-brand focus:bg-white focus:ring-2"
                value={courseFilter === "" ? "" : String(courseFilter)}
                onChange={(e) => setCourseFilter(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="">Bütün kurslar</option>
                {(coursesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-xs font-medium text-slate-600">
                İmtahan <span className="font-normal text-slate-400">(istəyə bağlı)</span>
              </span>
              <select
                className="rounded-xl border border-slate-200 bg-slate-50/50 px-3.5 py-2.5 text-sm outline-none ring-brand/30 focus:border-brand focus:bg-white focus:ring-2"
                value={previewExamId ?? ""}
                onChange={(e) => {
                  const n = Number(e.target.value);
                  setPreviewExamId(Number.isFinite(n) && n > 0 ? n : null);
                }}
              >
                <option value="">Sonra dizaynerdə seçin</option>
                {examsForPicker.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    №{ex.id} — {ex.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p className="text-xs leading-relaxed text-slate-500 lg:max-w-xs lg:text-right">
            Seçsəniz, «Redaktə»/«Bax» ilə birlikdə açılır. Seçməsəniz də şablonu redaktə edə bilərsiniz.
          </p>
        </div>
      </Card>

      {/* Yeni şablon paneli */}
      {showCreate ? (
        <Card className="border-brand/20 bg-gradient-to-br from-brand/[0.04] to-white">
          <h2 className="text-base font-semibold text-slate-900">Yeni şablon yarat</h2>
          <p className="mt-1 text-sm text-slate-600">Ad və kurs seçdikdən sonra birbaşa dizaynerə yönləndiriləcəksiniz.</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_auto]">
            <input
              className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none ring-brand/30 focus:border-brand focus:ring-2"
              placeholder="Şablon adı"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
            {user?.role === "admin" ? (
              <select
                className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none ring-brand/30 focus:border-brand focus:ring-2"
                value={newCourseId === "" ? "" : String(newCourseId)}
                onChange={(e) => setNewCourseId(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="">Ümumi (bütün kurslar)</option>
                {(coursesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            ) : (
              <select
                className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none ring-brand/30 focus:border-brand focus:ring-2"
                value={newCourseId === "" ? "" : String(newCourseId)}
                onChange={(e) => setNewCourseId(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="">Kurs seçin</option>
                {(coursesQuery.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}
            <div className="flex flex-wrap gap-2 sm:col-span-2 lg:col-span-1">
              <Button type="button" disabled={createMut.isPending} onClick={() => createMut.mutate()}>
                {createMut.isPending ? "Yaradılır…" : "Yarat"}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setShowCreate(false)}>
                Ləğv
              </Button>
            </div>
          </div>
          {createMut.isError ? (
            <p className="mt-3 text-sm text-red-600">
              {createMut.error instanceof Error ? createMut.error.message : "Xəta baş verdi"}
            </p>
          ) : null}
        </Card>
      ) : null}

      {filteredPresets.length > 0 ? (
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-100 px-4 py-3">
          <label className="inline-flex items-center gap-2 text-sm text-slate-800">
            <input
              type="checkbox"
              className="h-5 w-5 accent-brand"
              checked={allFilteredSelected}
              onChange={toggleAllFiltered}
            />
            Hamısını seç
          </label>
          <span className="text-sm text-slate-500">{selectedIds.size} seçildi</span>
          <Button
            type="button"
            variant="danger"
            className="ml-auto"
            disabled={selectedIds.size === 0 || bulkDelMut.isPending}
            onClick={confirmBulkDelete}
          >
            {bulkDelMut.isPending ? "Silinir…" : "Seçilənləri sil"}
          </Button>
        </div>
      ) : null}

      {/* Cədvəl */}
      <Card padding="none" className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Şablonlar</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {filteredPresets.length} nəticə
              {search.trim() ? ` · «${search.trim()}» üzrə` : ""}
            </p>
          </div>
        </div>

        {presetsQuery.isLoading ? (
          <div className="space-y-2 p-6">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-14 animate-pulse rounded-xl bg-slate-100" />
            ))}
          </div>
        ) : filteredPresets.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={<IconLayout size={22} />}
              title="Hələ şablon yoxdur"
              description="Yeni cavab kartı şablonu yaradın və OMR dizaynına başlayın."
              action={
                <Button type="button" onClick={() => setShowCreate(true)}>
                  <IconPlus size={16} />
                  İlk şablonu yarat
                </Button>
              }
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="table-base">
              <thead className="table-head">
                <tr>
                  <th className="w-12 px-5 py-3.5" aria-label="Seç" />
                  <th className="px-5 py-3.5 font-semibold">Şablon</th>
                  <th className="hidden px-5 py-3.5 font-semibold md:table-cell">Kurs</th>
                  <th className="px-5 py-3.5 font-semibold">İmtahan</th>
                  <th className="hidden px-5 py-3.5 font-semibold md:table-cell">Format</th>
                  <th className="hidden px-5 py-3.5 font-semibold lg:table-cell">Yaradılıb</th>
                  <th className="hidden px-5 py-3.5 font-semibold sm:table-cell">Status</th>
                  <th className="w-36 px-3 py-3.5 text-right" aria-label="Əməliyyatlar" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredPresets.map((p) => (
                  <tr
                    key={p.id}
                    className={`group transition hover:bg-slate-50/80 ${p.id === highlightId ? "bg-[#007aff]/10" : ""}`}
                  >
                    <td className="px-5 py-4">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-brand"
                        checked={selectedIds.has(p.id)}
                        onChange={() => toggleOne(p.id)}
                        aria-label={`${p.name} seç`}
                      />
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex items-start gap-3">
                        <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-600 ring-1 ring-slate-200/80">
                          <IconLayout size={18} />
                        </div>
                        <div className="min-w-0">
                          <button
                            type="button"
                            className="truncate text-left font-semibold text-slate-900 hover:text-brand hover:underline"
                            onClick={() => navigate(designerHref(p.id, false))}
                          >
                            {p.name}
                          </button>
                          <p className="mt-0.5 font-mono text-[11px] text-slate-400">#{p.id}</p>
                          {p.description ? (
                            <p className="mt-1 line-clamp-1 text-xs text-slate-500">{p.description}</p>
                          ) : null}
                          {paperOutOfDate(p) ? (
                            <p className="mt-1 text-[12px] font-medium text-[#d70015]">
                              Strukturla uyğunsuzdur, yenilə{" "}
                              <button
                                type="button"
                                className="font-semibold text-[#007aff]"
                                disabled={refreshingId === p.id}
                                onClick={() => void refreshPaper(p)}
                              >
                                {refreshingId === p.id ? "Yenilənir…" : "Yenilə"}
                              </button>
                            </p>
                          ) : null}
                        </div>
                      </div>
                    </td>
                    <td className="hidden px-5 py-4 md:table-cell">
                      {p.course_id == null ? (
                        <Badge variant="info">Ümumi</Badge>
                      ) : (
                        <span className="text-sm text-slate-700">{courseName(p.course_id)}</span>
                      )}
                    </td>
                    <td className="px-5 py-4">
                      {structureExamId(p) ? (
                        <span className="text-sm text-slate-800">
                          {(examsQuery.data ?? []).find((item) => item.id === structureExamId(p))?.title ??
                            `İmtahan #${structureExamId(p)}`}
                        </span>
                      ) : (
                        <span className="inline-flex min-w-[2rem] items-center justify-center rounded-lg bg-slate-100 px-2.5 py-1 text-sm font-semibold tabular-nums text-slate-800">
                          {p.exams_linked_count}
                        </span>
                      )}
                    </td>
                    <td className="hidden px-5 py-4 text-sm text-slate-700 md:table-cell">
                      {paperLabel(p.template_config?.answer_sheet_format ?? p.template_config?.paper_size)}
                    </td>
                    <td className="hidden whitespace-nowrap px-5 py-4 text-sm text-slate-500 lg:table-cell">
                      {formatDate(p.created_at)}
                    </td>
                    <td className="hidden px-5 py-4 sm:table-cell">
                      <Badge variant={p.is_active ? "success" : "neutral"}>
                        {p.is_active ? "Aktiv" : "Deaktiv"}
                      </Badge>
                    </td>
                    <td className="px-3 py-4 text-right">
                      <div className="inline-flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => void openPresetPdf(p)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-[#007aff] hover:text-[#007aff]"
                          title="Dizaynerə keçmədən cavab kağızının tam PDF formasına bax"
                        >
                          <IconEye size={14} />
                          Tam bax
                        </button>
                        <DropdownMenu items={menuItems(p)} ariaLabel={`${p.name} əməliyyatları`} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="border-violet-200/80">
        <h2 className="text-base font-semibold text-violet-950">Stok (universal) kartlar</h2>
        <p className="mt-1 text-sm text-violet-900/80">
          Bir dəfə nəşr edib çap edin — eyni blankı uyğun bütün imtahanlarda skan edin. Fənn adları çapda olmur;
          skan zamanı operator imtahanı seçir.
        </p>
        <div className="mt-4 grid gap-3 lg:grid-cols-[1fr_1fr_120px_auto]">
          <input
            className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            placeholder="Stok adı (məs. DİM 100 sual A4)"
            value={stockName}
            onChange={(e) => setStockName(e.target.value)}
          />
          <select
            className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            value={stockPresetId === "" ? "" : String(stockPresetId)}
            onChange={(e) => setStockPresetId(e.target.value === "" ? "" : Number(e.target.value))}
          >
            <option value="">Dizayn şablonu seçin</option>
            {filteredPresets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          <input
            type="number"
            min={1}
            max={200}
            className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            value={stockMaxQ}
            onChange={(e) => setStockMaxQ(Number(e.target.value) || 100)}
            title="Maksimum sual sayı"
          />
          <Button type="button" disabled={publishStockMut.isPending} onClick={() => publishStockMut.mutate()}>
            {publishStockMut.isPending ? "Nəşr…" : "Stok nəşr et"}
          </Button>
        </div>
        {user?.role === "admin" || user?.role === "manager" || user?.role === "operator" ? (
          <select
            className="mt-3 w-full max-w-md rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            value={stockCourseId === "" ? "" : String(stockCourseId)}
            onChange={(e) => setStockCourseId(e.target.value === "" ? "" : Number(e.target.value))}
          >
            {user?.role === "admin" ? (
              <option value="">Ümumi stok (bütün kurslar)</option>
            ) : (
              <option value="">Kurs seçin…</option>
            )}
            {(coursesQuery.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        ) : null}
        {publishStockMut.isError ? (
          <p className="mt-2 text-sm text-red-600">
            {publishStockMut.error instanceof Error ? publishStockMut.error.message : "Nəşr xətası"}
          </p>
        ) : null}
        {publishStockMut.isSuccess ? (
          <p className="mt-2 text-sm font-medium text-emerald-700">Stok kart nəşr olundu — aşağıdan PDF endirin.</p>
        ) : null}
        <ul className="mt-4 divide-y divide-violet-100 rounded-xl border border-violet-100 bg-white text-sm">
          {(stocksQuery.data ?? []).map((s: AnswerSheetStockOut) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
              <div>
                <span className="font-medium text-slate-900">{s.name}</span>
                <span className="ml-2 text-xs text-slate-500">
                  max {s.max_question_count} sual · {s.options_per_question} variant
                </span>
                <code className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px]">{s.stock_uuid.slice(0, 8)}…</code>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="neutral">{s.exams_linked_count} imtahan</Badge>
                <button
                  type="button"
                  className="text-sm font-medium text-violet-700 hover:text-violet-900"
                  onClick={async () => {
                    const blob = await downloadAnswerSheetStockPdf(s.id);
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `stok-kart-${s.stock_uuid.slice(0, 8)}.pdf`;
                    a.click();
                    URL.revokeObjectURL(url);
                  }}
                >
                  PDF endir
                </button>
                <button
                  type="button"
                  className="text-sm font-medium text-slate-600 hover:text-slate-900 disabled:opacity-50"
                  title="Orijinala toxunmadan surət açılır; redaktədən sonra yeni kart kimi nəşr olunur"
                  disabled={cloningStockId === s.id}
                  onClick={async () => {
                    setCloningStockId(s.id);
                    try {
                      const r = await cloneAnswerSheetStockToPreset(s.id);
                      navigate(`/designer?presetId=${r.preset_id}&fromStock=${s.id}`);
                    } catch (e) {
                      window.alert(getApiErrorMessage(e));
                    } finally {
                      setCloningStockId(null);
                    }
                  }}
                >
                  {cloningStockId === s.id ? "Açılır…" : "Redaktə (yeni kart)"}
                </button>
                {(user?.role === "admin" ||
                  (s.course_id != null && (user?.role === "manager" || user?.role === "operator"))) && (
                  <button
                    type="button"
                    className="text-sm font-medium text-red-600 hover:text-red-800 disabled:opacity-50"
                    disabled={deletingStockId === s.id}
                    onClick={() => {
                      if (window.confirm(`«${s.name}» stok kartı silinsin?`)) {
                        deleteStockMut.mutate(s.id);
                      }
                    }}
                  >
                    {deletingStockId === s.id ? "Silinir…" : "Sil"}
                  </button>
                )}
              </div>
            </li>
          ))}
          {!stocksQuery.isLoading && (stocksQuery.data ?? []).length === 0 && (
            <li className="px-4 py-6 text-center text-slate-500">Hələ stok kart yoxdur.</li>
          )}
        </ul>
      </Card>

      {pdfModal ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-3 sm:p-5"
          role="dialog"
          aria-modal="true"
          aria-label={pdfModal.preset.name}
          onClick={closePdfModal}
        >
          <div
            className="flex h-[92vh] w-[96vw] max-w-6xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-900">{pdfModal.preset.name}</p>
                <p className="text-xs text-slate-500">
                  #{pdfModal.preset.id} ·{" "}
                  {paperLabel(
                    pdfModal.preset.template_config?.answer_sheet_format ??
                      pdfModal.preset.template_config?.paper_size,
                  )}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {pdfModal.url ? (
                  <>
                    <a
                      href={pdfModal.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      Yeni tabda aç
                    </a>
                    <a
                      href={pdfModal.url}
                      download={`sablon-${pdfModal.preset.id}.pdf`}
                      className="rounded-lg bg-[#007aff] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0066d6]"
                    >
                      PDF endir
                    </a>
                  </>
                ) : null}
                <button
                  type="button"
                  onClick={closePdfModal}
                  className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  Bağla
                </button>
              </div>
            </div>
            <div className="relative flex-1 bg-slate-100">
              {pdfModal.loading ? (
                <div className="flex h-full items-center justify-center text-sm text-slate-500">
                  Cavab kağızı hazırlanır…
                </div>
              ) : pdfModal.error ? (
                <div className="flex h-full items-center justify-center p-6 text-center text-sm text-red-600">
                  {pdfModal.error}
                </div>
              ) : pdfModal.url ? (
                <iframe
                  src={`${pdfModal.url}#view=FitH`}
                  title={pdfModal.preset.name}
                  className="h-full w-full border-0 bg-white"
                />
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
