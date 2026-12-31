import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  downloadAdminTicketBookletCovers,
  getAdminTicketOrdersSummary,
  listAdminCoursesSalesOverview,
  listAdminExamCatalog,
  listAdminTicketOrders,
  type AdminExamCatalogItem,
  type AdminTicketOrder,
} from "../../api/adminTicketOrders";
import { listCourses } from "../../api/courses";
import { listExams, updateExam } from "../../api/exams";
import {
  cancelOrder,
  confirmOrder,
  listCourseTickets,
  listFreeTicketAllowances,
  setFreeTicketAllowances,
} from "../../api/tickets";
import SalesPeriodPicker from "../../components/sales/SalesPeriodPicker";
import {
  applyPeriodToSearchParams,
  periodFromSearchParams,
  periodToApiParams,
  type SalesPeriodRange,
} from "../../components/sales/salesPeriod";
import TicketFinPos from "../../components/tickets/TicketFinPos";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { formatDateTime } from "../../utils/dateFormat";

type SalesTab = "katalog" | "kassa" | "sifarisler" | "odensiz";

const TABS: { id: SalesTab; label: string }[] = [
  { id: "sifarisler", label: "Satılanlar" },
  { id: "katalog", label: "Kataloq" },
  { id: "kassa", label: "Kassa" },
  { id: "odensiz", label: "Ödənişsiz" },
];

function formatMoney(n: number | undefined | null, currency = "AZN") {
  return `${(n ?? 0).toFixed(2)} ${currency}`;
}

function orderStatusLabel(status: string) {
  if (status === "pending") return "Gözləyir";
  if (status === "confirmed") return "Təsdiqlənib";
  if (status === "cancelled") return "Ləğv";
  return "—";
}

function orderStatusVariant(status: string): "success" | "warning" | "neutral" {
  if (status === "confirmed") return "success";
  if (status === "pending") return "warning";
  return "neutral";
}

function seatsLabel(item: AdminExamCatalogItem) {
  const quota = item.seat_quota == null ? "∞" : String(item.seat_quota);
  return `${item.seats_sold} / ${quota}`;
}

function groupCatalog(items: AdminExamCatalogItem[]) {
  const open: AdminExamCatalogItem[] = [];
  const closed: AdminExamCatalogItem[] = [];
  for (const item of items) {
    if (item.resale_enabled) open.push(item);
    else closed.push(item);
  }
  return [
    { key: "open", title: "Satış açıq", items: open },
    { key: "closed", title: "Satış bağlı", items: closed },
  ].filter((g) => g.items.length > 0);
}

function downloadOrdersCsv(rows: AdminTicketOrder[]) {
  const header = [
    "Tarix",
    "Kurs",
    "İmtahan",
    "Alıcı",
    "Say",
    "Status",
    "Cəmi",
    "Adminə (kursdan)",
    "Kurs payı",
    "Valyuta",
  ];
  const lines = rows.map((r) =>
    [
      r.created_at,
      r.course_name,
      r.exam_title ?? "",
      r.buyer_name,
      r.quantity,
      orderStatusLabel(r.status),
      r.line_total,
      r.platform_amount ?? 0,
      r.course_amount ?? 0,
      r.currency,
    ]
      .map((c) => `"${String(c).replace(/"/g, '""')}"`)
      .join(",")
  );
  const blob = new Blob([[header.join(","), ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "bilet-satislar.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export default function AdminTicketSalesPage() {
  const [params, setParams] = useSearchParams();
  const rawTab = params.get("tab");
  const tab: SalesTab =
    rawTab === "katalog" || rawTab === "kassa" || rawTab === "odensiz" ? rawTab : "sifarisler";

  const setTab = (next: SalesTab) => {
    setParams(
      (prev) => {
        const q = new URLSearchParams(prev);
        if (next === "sifarisler") q.delete("tab");
        else q.set("tab", next);
        return q;
      },
      { replace: true }
    );
  };

  return (
    <div className="page-container-wide space-y-6">
      <PageHeader
        title="Bilet satışları"
        subtitle="Rəsmi qiymət platformaya, fərq kursa. Kassa FIN ilə yerində satışdır."
      />

      <nav
        aria-label="Satış bölmələri"
        className="flex h-11 max-w-xl gap-1 rounded-[12px] bg-[#e8e8ed] p-1"
      >
        {TABS.map((t) => {
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`min-h-9 flex-1 rounded-[10px] px-3 text-center text-[15px] font-semibold transition ${
                active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
              }`}
            >
              {t.label}
            </button>
          );
        })}
      </nav>

      {tab === "katalog" ? (
        <CatalogPanel />
      ) : tab === "kassa" ? (
        <PosPanel />
      ) : tab === "odensiz" ? (
        <FreeTicketAllowancePanel />
      ) : (
        <OrdersPanel />
      )}
    </div>
  );
}

function PosPanel() {
  const qc = useQueryClient();
  const [courseId, setCourseId] = useState<number | "">("");
  const [ticketId, setTicketId] = useState<number | "">("");

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const ticketsQ = useQuery({
    queryKey: ["tickets", courseId],
    queryFn: () => listCourseTickets(Number(courseId)),
    enabled: courseId !== "",
  });

  const tickets = (ticketsQ.data ?? []).filter((t) => t.is_active);
  const selected = tickets.find((t) => t.id === ticketId) ?? null;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]">
      <div className="space-y-3 rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <label className="block">
          <span className="hig-label">Kurs</span>
          <select
            className="hig-input mt-1"
            value={courseId}
            onChange={(e) => {
              setCourseId(e.target.value === "" ? "" : Number(e.target.value));
              setTicketId("");
            }}
          >
            <option value="">Kurs seçin</option>
            {(coursesQ.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="hig-label">Bilet</span>
          <select
            className="hig-input mt-1"
            value={ticketId}
            disabled={courseId === ""}
            onChange={(e) => setTicketId(e.target.value === "" ? "" : Number(e.target.value))}
          >
            <option value="">Bilet seçin</option>
            {tickets.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} · {t.price_amount.toFixed(2)} {t.currency}
              </option>
            ))}
          </select>
        </label>
        {selected ? (
          <p className="text-[13px] text-[#6e6e73]">
            {selected.exam_title ?? "İmtahansız bilet"}
            {selected.remaining_quota != null ? ` · qalan: ${selected.remaining_quota}` : ""}
          </p>
        ) : null}
      </div>
      <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        {selected ? (
          <TicketFinPos
            ticketId={selected.id}
            ticketTitle={selected.title}
            onSold={() => {
              void qc.invalidateQueries({ queryKey: ["tickets", courseId] });
              void qc.invalidateQueries({ queryKey: ["admin-ticket-orders"] });
              void qc.invalidateQueries({ queryKey: ["admin-ticket-orders-summary"] });
              void qc.invalidateQueries({ queryKey: ["admin-exam-catalog"] });
            }}
          />
        ) : (
          <p className="text-[15px] text-[#6e6e73]">FIN ilə satış üçün kurs və bilet seçin.</p>
        )}
      </div>
    </div>
  );
}

function CatalogPanel() {
  const catalogQ = useQuery({
    queryKey: ["admin-exam-catalog"],
    queryFn: listAdminExamCatalog,
  });

  const items = catalogQ.data ?? [];
  const groups = useMemo(() => groupCatalog(items), [items]);

  if (catalogQ.isLoading) {
    return <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>;
  }

  if (items.length === 0) {
    return (
      <EmptyState
        title="Ümumi imtahan yaradın və rəsmi qiymət qoyun."
        description="Kataloq platforma imtahanlarıdır. Kurslar bu siyahıdan bilet satır."
        action={
          <Link
            to="/exams/yarat"
            className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
          >
            İmtahan yarat
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      {groups.map((group) => (
        <section key={group.key} className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <div className="flex items-center justify-between px-5 py-3">
            <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-[#6e6e73]">{group.title}</h2>
            <span className="text-[13px] tabular-nums text-[#6e6e73]">{group.items.length}</span>
          </div>
          <ul>
            {group.items.map((item) => (
              <CatalogRow key={item.exam_id} item={item} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function CatalogRow({ item }: { item: AdminExamCatalogItem }) {
  const qc = useQueryClient();
  const toggleMut = useMutation({
    mutationFn: (open: boolean) => updateExam(item.exam_id, { resale_enabled: open }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin-exam-catalog"] });
      void qc.invalidateQueries({ queryKey: ["exams"] });
    },
  });

  return (
    <li className="flex min-h-11 flex-wrap items-center gap-x-4 gap-y-2 border-t border-[rgb(60_60_67/0.12)] px-5 py-3">
      <div className="min-w-[12rem] flex-1">
        <p className="text-[17px] font-semibold text-[#1d1d1f]">{item.title}</p>
        <p className="mt-0.5 text-[13px] text-[#6e6e73]">
          {formatDateTime(item.scheduled_at)}
          {item.city ? ` · ${item.city}` : ""}
          {item.venue ? ` · ${item.venue}` : ""}
        </p>
      </div>
      <Meta label="Rəsmi qiymət" value={formatMoney(item.list_price_amount, item.list_price_currency)} />
      <Meta label="Yerlər" value={seatsLabel(item)} />
      <Meta label="Kurs bilet" value={String(item.ticket_count)} />
      <Badge variant={item.resale_enabled ? "success" : "neutral"}>
        {item.resale_enabled ? "Satış açıq" : "Satış bağlı"}
      </Badge>
      <button
        type="button"
        disabled={toggleMut.isPending}
        onClick={() => toggleMut.mutate(!item.resale_enabled)}
        className="inline-flex min-h-11 items-center text-[15px] font-medium text-[#007aff] disabled:opacity-50"
      >
        {item.resale_enabled ? "Satışı bağla" : "Satışı aç"}
      </button>
      <Link
        to={`/exams/yarat?exam=${item.exam_id}`}
        className="inline-flex min-h-11 items-center text-[15px] font-medium text-[#007aff]"
      >
        Ayarlar
      </Link>
    </li>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-[5.5rem]">
      <p className="text-[12px] font-medium text-[#6e6e73]">{label}</p>
      <p className="text-[15px] font-medium tabular-nums text-[#1d1d1f]">{value}</p>
    </div>
  );
}

function OrdersPanel() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const period = periodFromSearchParams(params);
  const setPeriod = (next: SalesPeriodRange) => {
    setParams((prev) => applyPeriodToSearchParams(prev, next), { replace: true });
  };
  const apiDates = periodToApiParams(period);

  const [courseId, setCourseId] = useState<number | "">("");
  const [examId, setExamId] = useState<number | "">("");
  const [status, setStatus] = useState<string>("");
  const [grade, setGrade] = useState<number | "">("");
  const [section, setSection] = useState<"" | "az" | "rus">("");
  const [search, setSearch] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [coverBusy, setCoverBusy] = useState(false);
  const [coverErr, setCoverErr] = useState<string | null>(null);

  const filterParams = useMemo(
    () => ({
      course_id: courseId === "" ? undefined : Number(courseId),
      exam_id: examId === "" ? undefined : Number(examId),
      status: status === "" ? undefined : status,
      grade_level: grade === "" ? undefined : Number(grade),
      language_section: section || undefined,
      search: search.trim() || undefined,
      limit: 500,
      ...apiDates,
    }),
    [courseId, examId, status, grade, section, search, apiDates]
  );

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const examsQ = useQuery({ queryKey: ["exams-admin-sales"], queryFn: () => listExams() });
  const overviewQ = useQuery({
    queryKey: ["admin-courses-sales-overview", apiDates],
    queryFn: () => listAdminCoursesSalesOverview(apiDates),
  });
  const ordersQ = useQuery({
    queryKey: ["admin-ticket-orders", filterParams],
    queryFn: () => listAdminTicketOrders(filterParams),
  });
  const summaryQ = useQuery({
    queryKey: ["admin-ticket-orders-summary", filterParams],
    queryFn: () => getAdminTicketOrdersSummary(filterParams),
  });

  const invalidateSales = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["admin-ticket-orders"] }),
      qc.invalidateQueries({ queryKey: ["admin-ticket-orders-summary"] }),
      qc.invalidateQueries({ queryKey: ["admin-courses-sales-overview"] }),
      qc.invalidateQueries({ queryKey: ["admin-exam-catalog"] }),
    ]);

  const confirmMut = useMutation({
    mutationFn: confirmOrder,
    onMutate: (id) => setBusyId(id),
    onSettled: () => setBusyId(null),
    onSuccess: () => invalidateSales(),
  });
  const cancelMut = useMutation({
    mutationFn: cancelOrder,
    onMutate: (id) => setBusyId(id),
    onSettled: () => setBusyId(null),
    onSuccess: () => invalidateSales(),
  });

  const summary = summaryQ.data;
  const platformRev = summary ? (summary.platform_revenue ?? summary.total_revenue) : 0;
  const courseRev = summary ? (summary.course_revenue ?? 0) : 0;
  const actionPending = confirmMut.isPending || cancelMut.isPending;
  const rows = ordersQ.data ?? [];
  const overview = overviewQ.data ?? [];
  const sellingCourses = overview.filter((c) => c.tickets > 0);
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
      await downloadAdminTicketBookletCovers(ids);
    } catch {
      setCoverErr("Üz qapağı PDF endirilmədi.");
    } finally {
      setCoverBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <SalesPeriodPicker value={period} onChange={setPeriod} />

      <div className="grid gap-3 sm:grid-cols-3">
        <SummaryCard label="Satılan bilet" value={summary?.total_tickets_sold ?? "—"} />
        <SummaryCard label="Gəlir" value={summary ? formatMoney(summary.total_revenue) : "—"} />
        <SummaryCard label="Adminə düşən" value={summary ? formatMoney(platformRev) : "—"} />
      </div>
      {summary ? (
        <p className="px-1 text-[15px] text-[#6e6e73]">
          Kursların payı: <span className="font-semibold text-[#1d1d1f]">{formatMoney(courseRev)}</span>
        </p>
      ) : null}

      <section className={hig.card} aria-label="Kurs üzrə">
        <div className="px-5 py-4">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Kurs üzrə</h2>
          <p className="text-[13px] text-[#6e6e73]">Toxunun — kursun satışlarına keçin</p>
        </div>
        {overviewQ.isLoading ? (
          <p className="border-t border-[#f2f2f7] px-5 py-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
        ) : sellingCourses.length === 0 ? (
          <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">Bu dövrdə satış yoxdur.</p>
        ) : (
          <ul className="divide-y divide-[#f2f2f7] border-t border-[#f2f2f7]">
            {sellingCourses.map((c) => (
              <li key={c.course_id}>
                <Link
                  to={`/courses/${c.course_id}?tab=sales`}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#f2f2f7]/70"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[17px] font-medium text-[#1d1d1f]">{c.course_name}</p>
                    <p className="text-[13px] text-[#6e6e73]">
                      {c.tickets} bilet · adminə {formatMoney(c.platform_amount)}
                      {c.last_sale_at ? ` · son ${formatDateTime(c.last_sale_at)}` : ""}
                    </p>
                  </div>
                  <p className="text-[17px] font-semibold tabular-nums text-[#1d1d1f]">{formatMoney(c.revenue)}</p>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3 px-1">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Bütün satışlar</h2>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" onClick={() => downloadOrdersCsv(rows)} disabled={!rows.length}>
              CSV
            </Button>
            <Button type="button" variant="secondary" disabled={!allIds.length} onClick={toggleAll}>
              {allSelected ? "Seçimi sil" : "Hamısını seç"}
            </Button>
            <Button type="button" disabled={!selected.size || coverBusy} onClick={() => void onPrintCovers()}>
              {coverBusy ? "Hazırlanır…" : `Üz qapağı çap (${selected.size})`}
            </Button>
          </div>
        </div>
        {coverErr ? <p className="px-1 text-[13px] text-[#ff3b30]">{coverErr}</p> : null}

        <div className="grid gap-2 rounded-[20px] bg-white p-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)] sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">Axtarış</span>
            <input
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              type="search"
              placeholder="Ad, FIN, kurs…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">Kurs</span>
            <select
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              value={courseId}
              onChange={(e) => setCourseId(e.target.value === "" ? "" : Number(e.target.value))}
            >
              <option value="">Bütün kurslar</option>
              {(coursesQ.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">İmtahan</span>
            <select
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              value={examId}
              onChange={(e) => setExamId(e.target.value === "" ? "" : Number(e.target.value))}
            >
              <option value="">Bütün imtahanlar</option>
              {(examsQ.data ?? []).map((e) => (
                <option key={e.id} value={e.id}>
                  {e.title}
                </option>
              ))}
            </select>
          </label>
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">Sinif</span>
            <select
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              value={grade === "" ? "" : String(grade)}
              onChange={(e) => setGrade(e.target.value === "" ? "" : Number(e.target.value))}
            >
              <option value="">Hamısı</option>
              {Array.from({ length: 11 }, (_, i) => i + 1).map((g) => (
                <option key={g} value={g}>
                  {g}-ci
                </option>
              ))}
            </select>
          </label>
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">Bölmə</span>
            <select
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              value={section}
              onChange={(e) => setSection(e.target.value as "" | "az" | "rus")}
            >
              <option value="">Hamısı</option>
              <option value="az">Azərbaycan</option>
              <option value="rus">Rus</option>
            </select>
          </label>
          <label className="min-w-0">
            <span className="text-[13px] font-medium text-[#6e6e73]">Status</span>
            <select
              className="mt-1 min-h-11 w-full rounded-[10px] bg-[#e8e8ed] px-3 text-[15px]"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="">Hamısı</option>
              <option value="confirmed">Təsdiqlənib</option>
              <option value="pending">Gözləyir</option>
              <option value="cancelled">Ləğv</option>
            </select>
          </label>
        </div>

        {ordersQ.isLoading ? (
          <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
        ) : rows.length === 0 ? (
          <EmptyState title="Satış yoxdur" description="Dövrü və ya filtrləri dəyişin." />
        ) : (
          <div className={`${hig.card} overflow-x-auto`}>
            <table className="w-full text-left text-[15px]">
              <thead className="text-[13px] text-[#6e6e73]">
                <tr className="border-b border-[#f2f2f7]">
                  <th className="px-3 py-2.5 font-medium">
                    <input
                      type="checkbox"
                      className="h-5 w-5 accent-[#007aff]"
                      checked={allSelected}
                      onChange={toggleAll}
                      aria-label="Hamısını seç"
                    />
                  </th>
                  <th className="px-5 py-2.5 font-medium">Tarix</th>
                  <th className="px-5 py-2.5 font-medium">Kurs</th>
                  <th className="px-5 py-2.5 font-medium">Şagird</th>
                  <th className="px-5 py-2.5 font-medium">İmtahan</th>
                  <th className="px-5 py-2.5 font-medium">Məbləğ</th>
                  <th className="px-5 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <OrderRow
                    key={r.id}
                    order={r}
                    selected={selected.has(r.id)}
                    onSelect={() => toggleOne(r.id)}
                    expanded={expandedId === r.id}
                    onToggle={() => setExpandedId((id) => (id === r.id ? null : r.id))}
                    busy={busyId === r.id}
                    disabled={actionPending}
                    onConfirm={() => confirmMut.mutate(r.id)}
                    onCancel={() => cancelMut.mutate(r.id)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function OrderRow({
  order,
  selected,
  onSelect,
  expanded,
  onToggle,
  busy,
  disabled,
  onConfirm,
  onCancel,
}: {
  order: AdminTicketOrder;
  selected: boolean;
  onSelect: () => void;
  expanded: boolean;
  onToggle: () => void;
  busy: boolean;
  disabled: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <>
      <tr className="cursor-pointer border-t border-[#f2f2f7] hover:bg-[#f2f2f7]/50" onClick={onToggle}>
        <td className="px-3 py-3" onClick={(e) => e.stopPropagation()}>
          <input
            type="checkbox"
            className="h-5 w-5 accent-[#007aff]"
            checked={selected}
            onChange={onSelect}
            aria-label={`${order.buyer_name} seç`}
          />
        </td>
        <td className="px-5 py-3 text-[13px] text-[#6e6e73]">{formatDateTime(order.created_at)}</td>
        <td className="px-5 py-3">
          <Link
            to={`/courses/${order.course_id}?tab=sales`}
            className="font-medium text-[#007aff]"
            onClick={(e) => e.stopPropagation()}
          >
            {order.course_name}
          </Link>
        </td>
        <td className="px-5 py-3 text-[#1d1d1f]">
          <div>{order.buyer_name}</div>
          <div className="text-[13px] text-[#6e6e73]">
            {order.grade_level != null ? `${order.grade_level}-ci · ` : ""}
            {order.language_section ? `${order.language_section.toUpperCase()} · ` : ""}
            {order.fin_code ? `FIN ${order.fin_code}` : ""}
          </div>
        </td>
        <td className="px-5 py-3 text-[#1d1d1f]">{order.exam_title ?? "—"}</td>
        <td className="px-5 py-3 font-medium tabular-nums text-[#1d1d1f]">
          {formatMoney(order.line_total, order.currency)}
        </td>
        <td className="px-5 py-3">
          <Badge variant={orderStatusVariant(order.status)}>{orderStatusLabel(order.status)}</Badge>
        </td>
      </tr>
      {expanded ? (
        <tr className="border-t border-[#f2f2f7] bg-[#fafafa]">
          <td colSpan={7} className="px-5 py-3 text-[13px] text-[#6e6e73]">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <span>Adminə {formatMoney(order.platform_amount, order.currency)}</span>
              <span>Kurs payı {formatMoney(order.course_amount, order.currency)}</span>
              <span>Say {order.quantity}</span>
              {order.status === "pending" ? (
                <span className="flex gap-2" onClick={(e) => e.stopPropagation()}>
                  <Button type="button" size="sm" disabled={disabled} onClick={onConfirm}>
                    {busy ? "…" : "Təsdiqlə"}
                  </Button>
                  <Button type="button" size="sm" variant="secondary" disabled={disabled} onClick={onCancel}>
                    Ləğv
                  </Button>
                </span>
              ) : null}
            </div>
          </td>
        </tr>
      ) : null}
    </>
  );
}

function FreeTicketAllowancePanel() {
  const qc = useQueryClient();
  const listQ = useQuery({ queryKey: ["free-ticket-allowances"], queryFn: listFreeTicketAllowances });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [quota, setQuota] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: () => setFreeTicketAllowances([...selected], Number(quota)),
    onSuccess: async () => {
      setError(null);
      await qc.invalidateQueries({ queryKey: ["free-ticket-allowances"] });
      await qc.invalidateQueries({ queryKey: ["free-ticket-allowance"] });
    },
    onError: () => setError("İcazə yazılmadı"),
  });
  const rows = listQ.data ?? [];
  const count = Number(quota);
  const canSave = selected.size > 0 && Number.isInteger(count) && count >= 0 && !save.isPending;

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  return (
    <section className={`${hig.card} overflow-hidden`}>
      <div className="border-b border-[#f2f2f7] px-5 py-4">
        <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Ödənişsiz bilet icazəsi</h2>
        <p className="mt-1 text-[13px] text-[#6e6e73]">
          Seçilmiş kursların meneceri bu say qədər şagirdə ödənişsiz bilet verə bilər. 0 icazəni bağlayır.
        </p>
      </div>
      <div className="flex flex-wrap items-end gap-3 px-5 py-4">
        <label>
          <span className="text-[13px] text-[#6e6e73]">Şagird sayı</span>
          <input
            className="mt-1 block min-h-11 w-28 rounded-[10px] bg-[#e8e8ed] px-3 text-[17px] tabular-nums"
            type="number"
            min={0}
            step={1}
            value={quota}
            onChange={(e) => setQuota(e.target.value)}
          />
        </label>
        <button
          type="button"
          disabled={!canSave}
          className="inline-flex min-h-11 items-center rounded-[12px] bg-[#0B5F5C] px-4 text-[15px] font-semibold text-white disabled:opacity-50"
          onClick={() => save.mutate()}
        >
          {save.isPending ? "Yazılır…" : "Seçilmiş kurslara ver"}
        </button>
        {error ? <p className="text-[13px] text-[#ff3b30]">{error}</p> : null}
      </div>
      {listQ.isLoading ? <p className="px-5 py-4 text-[15px] text-[#6e6e73]">Yüklənir…</p> : null}
      <ul className="divide-y divide-[#f2f2f7] border-t border-[#f2f2f7]">
        {rows.map((row) => (
          <li key={row.course_id} className="flex flex-wrap items-center gap-3 px-5 py-3">
            <input
              type="checkbox"
              className="h-5 w-5 accent-[#0B5F5C]"
              checked={selected.has(row.course_id)}
              onChange={() => toggle(row.course_id)}
              aria-label={`${row.course_name} seç`}
            />
            <div className="min-w-0 flex-1">
              <p className="truncate text-[16px] font-medium text-[#1d1d1f]">{row.course_name}</p>
              <p className="text-[13px] text-[#6e6e73]">
                İcazə {row.quota} · verilib {row.used} · qalıb {row.remaining}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SummaryCard({ label, value }: { label: string; value: number | string }) {
  return (
    <div className={`${hig.card} p-4`}>
      <p className="text-[13px] font-medium text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-[28px] font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
    </div>
  );
}
