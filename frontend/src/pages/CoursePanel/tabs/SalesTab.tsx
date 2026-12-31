import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  downloadCourseSalesBookletCovers,
  getCourseSalesSummary,
  listCourseSales,
  listKassaExams,
  type CourseSale,
} from "../../../api/tickets";
import SalesPeriodPicker from "../../../components/sales/SalesPeriodPicker";
import {
  applyPeriodToSearchParams,
  periodFromSearchParams,
  periodToApiParams,
  type SalesPeriodRange,
} from "../../../components/sales/salesPeriod";
import Button from "../../../components/ui/Button";
import { hig } from "../../../design/tokens";
import { formatDateTime } from "../../../utils/dateFormat";
import { useAuthStore } from "../../../store/authStore";
import CourseKassaPanel from "./CourseKassaPanel";
import { TicketManagePanel } from "./TicketsTab";

type Props = {
  courseId: number;
  preselectExamId?: number;
  initialView?: SalesView;
};

type SalesView = "siyahi" | "kassa" | "tenzimle";

const STATUS: Record<string, string> = {
  confirmed: "Satılıb",
  pending: "Gözləyir",
  cancelled: "Ləğv",
};

function money(n: number | null | undefined, currency = "AZN") {
  return `${Number(n ?? 0).toFixed(2)} ${currency}`;
}

function dayKey(iso: string) {
  return iso.slice(0, 10);
}

function dayLabel(ymd: string) {
  const today = new Date();
  const baku = new Date(today.getTime() + 4 * 60 * 60 * 1000);
  const y = baku.getUTCFullYear();
  const m = String(baku.getUTCMonth() + 1).padStart(2, "0");
  const d = String(baku.getUTCDate()).padStart(2, "0");
  const todayStr = `${y}-${m}-${d}`;
  const yest = new Date(Date.UTC(y, Number(m) - 1, Number(d) - 1));
  const yestStr = `${yest.getUTCFullYear()}-${String(yest.getUTCMonth() + 1).padStart(2, "0")}-${String(yest.getUTCDate()).padStart(2, "0")}`;
  if (ymd === todayStr) return "Bu gün";
  if (ymd === yestStr) return "Dünən";
  return ymd;
}

function downloadCsv(rows: CourseSale[]) {
  const header = ["Tarix", "Şagird", "Sinif", "Bölmə", "FIN", "İmtahan", "Status", "Məbləğ"];
  const lines = rows.map((r) =>
    [
      r.created_at,
      r.buyer_name,
      r.grade_level ?? "",
      r.language_section ?? "",
      r.fin_code ?? "",
      r.exam_title ?? "",
      STATUS[r.status] ?? r.status,
      r.unit_price_amount ?? "",
    ]
      .map((c) => `"${String(c).replace(/"/g, '""')}"`)
      .join(",")
  );
  const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "kurs-satislar.csv";
  a.click();
  URL.revokeObjectURL(url);
}

const selectClass =
  "min-h-11 w-full rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30";

export default function SalesTab({ courseId, preselectExamId, initialView }: Props) {
  const user = useAuthStore((s) => s.user);
  const canWrite = Boolean(
    user && (user.role === "admin" || user.role === "manager" || user.role === "operator")
  );
  const [params, setParams] = useSearchParams();
  const period = periodFromSearchParams(params);
  const setPeriod = (next: SalesPeriodRange) => {
    setParams((prev) => applyPeriodToSearchParams(prev, next), { replace: true });
  };
  const apiDates = periodToApiParams(period);
  const [view, setView] = useState<SalesView>(initialView ?? (preselectExamId ? "kassa" : "siyahi"));
  const [q, setQ] = useState("");
  const [examId, setExamId] = useState<number | "">(preselectExamId ?? "");
  const [grade, setGrade] = useState<number | "">("");
  const [section, setSection] = useState<"" | "az" | "rus">("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [coverBusy, setCoverBusy] = useState(false);
  const [coverErr, setCoverErr] = useState<string | null>(null);

  const filterParams = useMemo(
    () => ({
      ...apiDates,
      exam_id: examId === "" ? undefined : Number(examId),
      grade_level: grade === "" ? undefined : Number(grade),
      language_section: section || undefined,
      search: q.trim() || undefined,
      limit: 500,
    }),
    [apiDates, examId, grade, section, q]
  );

  const summaryQ = useQuery({
    queryKey: ["course-sales-summary", courseId, filterParams],
    queryFn: () => getCourseSalesSummary(courseId, filterParams),
  });
  const salesQ = useQuery({
    queryKey: ["course-sales", courseId, filterParams],
    queryFn: () => listCourseSales(courseId, filterParams),
  });
  const examsQ = useQuery({
    queryKey: ["kassa-exams", courseId],
    queryFn: () => listKassaExams(courseId),
  });
  const examOptions = useMemo(() => {
    const rows = examsQ.data ?? [];
    if (examId === "" || rows.some((ex) => ex.exam_id === examId)) return rows;
    const title = salesQ.data?.find((row) => row.exam_id === examId)?.exam_title;
    return [...rows, { exam_id: Number(examId), title: title || `İmtahan №${examId}` } as (typeof rows)[number]];
  }, [examsQ.data, examId, salesQ.data]);

  const summary = summaryQ.data;
  const rows = salesQ.data ?? [];
  const grouped = useMemo(() => {
    const map = new Map<string, CourseSale[]>();
    for (const r of rows) {
      const k = dayKey(r.created_at);
      const list = map.get(k) ?? [];
      list.push(r);
      map.set(k, list);
    }
    return [...map.entries()];
  }, [rows]);

  const allIds = useMemo(() => rows.map((r) => r.id), [rows]);
  const allSelected = allIds.length > 0 && allIds.every((id) => selected.has(id));

  const toggleOne = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAll = () => {
    setSelected((prev) => {
      if (allIds.every((id) => prev.has(id))) return new Set();
      return new Set(allIds);
    });
  };

  const onPrintCovers = async () => {
    const ids = [...selected];
    if (!ids.length) return;
    setCoverBusy(true);
    setCoverErr(null);
    try {
      await downloadCourseSalesBookletCovers(courseId, ids);
    } catch {
      setCoverErr("Üz qapağı PDF endirilmədi.");
    } finally {
      setCoverBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <nav aria-label="Satış bölmələri" className="flex h-11 max-w-md gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
        {(
          [
            { id: "siyahi" as const, label: "Siyahı" },
            { id: "kassa" as const, label: "Kassa" },
            { id: "tenzimle" as const, label: "Tənzimlə" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setView(t.id)}
            className={`min-h-9 flex-1 rounded-[10px] px-3 text-[15px] font-semibold ${
              view === t.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {view === "kassa" ? (
        <CourseKassaPanel courseId={courseId} preselectExamId={preselectExamId} canWrite={canWrite} />
      ) : view === "tenzimle" ? (
        <TicketManagePanel courseId={courseId} canWrite={canWrite} highlightExamId={preselectExamId} />
      ) : (
        <>
          <SalesPeriodPicker value={period} onChange={setPeriod} />
          <div className="grid gap-3 sm:grid-cols-3">
            <div className={`${hig.card} p-4`}>
              <p className="text-[13px] text-[#6e6e73]">Satılan bilet</p>
              <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
                {summary?.tickets_sold ?? "—"}
              </p>
            </div>
            <div className={`${hig.card} p-4`}>
              <p className="text-[13px] text-[#6e6e73]">Gəlir</p>
              <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
                {summary ? money(summary.revenue_total) : "—"}
              </p>
            </div>
            <div className={`${hig.card} p-4`}>
              <p className="text-[13px] text-[#6e6e73]">Kurs payı</p>
              <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
                {summary ? money(summary.course_amount) : "—"}
              </p>
            </div>
          </div>
          {summary && summary.platform_amount > 0 ? (
            <p className="px-1 text-[15px] text-[#6e6e73]">
              Adminə: <span className="font-semibold text-[#1d1d1f]">{money(summary.platform_amount)}</span>
            </p>
          ) : null}

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <input
              type="search"
              className={selectClass}
              placeholder="Ad və ya FIN axtar…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <select
              className={selectClass}
              value={examId === "" ? "" : String(examId)}
              onChange={(e) => setExamId(e.target.value === "" ? "" : Number(e.target.value))}
              aria-label="İmtahan"
            >
              <option value="">Bütün imtahanlar</option>
              {examOptions.map((ex) => (
                <option key={ex.exam_id} value={ex.exam_id}>
                  {ex.title}
                </option>
              ))}
            </select>
            <select
              className={selectClass}
              value={grade === "" ? "" : String(grade)}
              onChange={(e) => setGrade(e.target.value === "" ? "" : Number(e.target.value))}
              aria-label="Sinif"
            >
              <option value="">Bütün siniflər</option>
              {Array.from({ length: 11 }, (_, i) => i + 1).map((g) => (
                <option key={g} value={g}>
                  {g}-ci sinif
                </option>
              ))}
            </select>
            <select
              className={selectClass}
              value={section}
              onChange={(e) => setSection(e.target.value as "" | "az" | "rus")}
              aria-label="Bölmə"
            >
              <option value="">Bütün bölmələr</option>
              <option value="az">Azərbaycan</option>
              <option value="rus">Rus</option>
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="secondary" disabled={!rows.length} onClick={() => downloadCsv(rows)}>
              CSV
            </Button>
            <Button type="button" variant="secondary" disabled={!allIds.length} onClick={toggleAll}>
              {allSelected ? "Seçimi sil" : "Hamısını seç"}
            </Button>
            <Button
              type="button"
              disabled={!selected.size || coverBusy}
              onClick={() => void onPrintCovers()}
            >
              {coverBusy ? "Hazırlanır…" : `Üz qapağı çap (${selected.size})`}
            </Button>
            {coverErr ? <p className="text-[13px] text-[#ff3b30]">{coverErr}</p> : null}
          </div>

          {salesQ.isLoading ? (
            <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : grouped.length === 0 ? (
            <p className={`${hig.card} px-5 py-8 text-center text-[15px] text-[#6e6e73]`}>Bu dövrdə satış yoxdur.</p>
          ) : (
            <div className="space-y-4">
              {grouped.map(([day, list]) => (
                <section key={day} className={hig.card}>
                  <div className="px-5 py-3">
                    <h3 className="text-[13px] font-semibold text-[#6e6e73]">{dayLabel(day)}</h3>
                  </div>
                  <ul className="divide-y divide-[#f2f2f7] border-t border-[#f2f2f7]">
                    {list.map((r) => (
                      <li key={r.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                        <label className="flex min-h-11 items-center">
                          <input
                            type="checkbox"
                            className="h-5 w-5 accent-[#007aff]"
                            checked={selected.has(r.id)}
                            onChange={() => toggleOne(r.id)}
                            aria-label={`${r.buyer_name} seç`}
                          />
                        </label>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-[17px] font-medium text-[#1d1d1f]">{r.buyer_name}</p>
                          <p className="text-[13px] text-[#6e6e73]">
                            {r.grade_level != null ? `${r.grade_level}-ci · ` : ""}
                            {r.language_section ? `${r.language_section.toUpperCase()} · ` : ""}
                            {r.fin_code ? `FIN ${r.fin_code} · ` : ""}
                            {r.exam_title ?? "İmtahan"}
                          </p>
                        </div>
                        <div className="text-right">
                          <p className="text-[15px] font-semibold tabular-nums text-[#1d1d1f]">
                            {r.payment_method === "free" ? "Ödənişsiz" : money(r.unit_price_amount, r.currency ?? "AZN")}
                          </p>
                          <p className="text-[13px] text-[#6e6e73]">
                            {STATUS[r.status] ?? r.status} · {formatDateTime(r.created_at)}
                          </p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
