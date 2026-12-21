import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { listCourses } from "../../../api/courses";
import { listEligibleCourseExams } from "../../../api/courseExamSales";
import { listKassaExams } from "../../../api/tickets";
import { examTypeLabel } from "../../bookletSales/hierarchy";
import { KassaSaleDialog } from "../../CoursePanel/tabs/CourseKassaPanel";
import { useAuthStore } from "../../../store/authStore";
import { Area, AreaChart, ResponsiveContainer, Tooltip } from "recharts";
import type { DashboardQuickAction, PlatformDashboard } from "../../../api/dashboard";
import { hig } from "../../../design/tokens";
import PageHeader from "../../../components/ui/PageHeader";
import { useCourseMenuPermissions } from "../../../components/layout/courseMenu";
import { formatDt, formatShortDate, sessionStatusLabel } from "../dashboardFormat";
import DashboardKpiRadial from "./DashboardKpiRadial";

type DashTab = "baxis" | "satish";

const SHOW_HEADER_ACTIONS = false;

type Props = {
  data: PlatformDashboard;
  userName: string;
  userRole: string;
};

function actionByKey(actions: DashboardQuickAction[], key: string) {
  return actions.find((a) => a.key === key);
}

function alertDot(tone: string) {
  if (tone === "negative") return "bg-[#ff3b30]";
  if (tone === "warning") return "bg-[#ff9500]";
  if (tone === "positive") return "bg-[#34c759]";
  return "bg-[#007aff]";
}

function sessionPill(status: string) {
  const k = status.toLowerCase();
  if (k === "done") return "bg-[#e8f8ee] text-[#248a3d]";
  if (k === "error") return "bg-[#ffecec] text-[#d70015]";
  if (k === "processing") return "bg-[#e8f1ff] text-[#007aff]";
  return "bg-[#e8e8ed] text-[#6e6e73]";
}

function formatMoney(n: number) {
  return `${n.toLocaleString("az-AZ", { minimumFractionDigits: 0, maximumFractionDigits: 2 })} ₼`;
}

function formatCompact(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString("az-AZ");
}

export default function StaffDashboard({ data, userName, userRole }: Props) {
  const role = useAuthStore((s) => s.user?.role);
  const menu = useCourseMenuPermissions();
  const canSell =
    role === "admin" ||
    ((role === "manager" || role === "operator") && Boolean(menu.allowed?.has("ticket_sell")));
  const [params, setParams] = useSearchParams();
  const tab: DashTab = params.get("tab") === "satish" && canSell ? "satish" : "baxis";
  const setTab = (next: DashTab) => {
    setParams(
      (prev) => {
        const q = new URLSearchParams(prev);
        if (next === "baxis") q.delete("tab");
        else q.set("tab", next);
        return q;
      },
      { replace: true }
    );
  };
  const [sellExamId, setSellExamId] = useState<number | null>(null);
  const [pickedCourseId, setPickedCourseId] = useState<number | null>(null);
  const [sellQ, setSellQ] = useState("");
  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
    enabled: canSell,
  });
  const courses = coursesQ.data ?? [];
  const sellCourseId = pickedCourseId ?? courses[0]?.id ?? null;
  const kassaQ = useQuery({
    queryKey: ["kassa-exams", sellCourseId],
    queryFn: () => listKassaExams(sellCourseId as number),
    enabled: canSell && sellCourseId != null && tab === "satish",
  });
  const showPublished = userRole === "manager" || userRole === "operator";
  const publishedQ = useQuery({
    queryKey: ["course-exam-eligible", sellCourseId],
    queryFn: () => listEligibleCourseExams(sellCourseId as number),
    enabled: showPublished && sellCourseId != null,
    retry: false,
  });
  const publishedExams = useMemo(() => {
    return [...(publishedQ.data ?? [])].sort((a, b) => b.session_id - a.session_id || b.exam_id - a.exam_id);
  }, [publishedQ.data]);
  const sellableExams = useMemo(() => {
    const needle = sellQ.trim().toLowerCase();
    return (kassaQ.data ?? [])
      .filter((e) => e.can_sell)
      .filter((e) => {
        if (!needle) return true;
        return (
          e.title.toLowerCase().includes(needle) ||
          (e.city ?? "").toLowerCase().includes(needle) ||
          String(e.exam_id).includes(needle)
        );
      });
  }, [kassaQ.data, sellQ]);
  const { totals, alerts, recent_sessions, exam_activity, exams_needing_attention, scan_activity, quick_actions } =
    data;

  const chartData = scan_activity.map((d) => ({
    label: formatShortDate(d.date),
    count: d.count,
    fullDate: d.date,
  }));
  const weekScans = chartData.reduce((s, d) => s + d.count, 0);
  const hasChart = chartData.some((d) => d.count > 0);

  const resultsPct =
    totals.exams_total > 0 ? Math.round((totals.exams_with_results / totals.exams_total) * 100) : 0;
  const readyPct =
    totals.exams_total > 0 ? Math.round((totals.exams_ready_for_scan / totals.exams_total) * 100) : 0;
  const scanPct =
    totals.scan_sessions_total > 0
      ? Math.round((totals.scan_sessions_done / totals.scan_sessions_total) * 100)
      : 0;

  const kpiRadial = [
    {
      name: "Nəticəli",
      value: resultsPct,
      fill: "#30d158",
      detail: `${totals.exams_with_results}/${totals.exams_total} imtahan`,
    },
    {
      name: "Skana hazır",
      value: readyPct,
      fill: "#0a84ff",
      detail: `${totals.exams_ready_for_scan} hazır`,
    },
    {
      name: "Bitmiş skan",
      value: scanPct,
      fill: "#ff9f0a",
      detail: `${totals.scan_sessions_done}/${totals.scan_sessions_total} partiya`,
    },
  ];

  const scanAction = actionByKey(quick_actions, "scan");
  const studentsAction = actionByKey(quick_actions, "students");
  const headerKeys = new Set(["scan", "students"]);
  const moreActions = quick_actions.filter((a) => !headerKeys.has(a.key));

  const hasAttention = alerts.length > 0 || exams_needing_attention.length > 0;
  const attentionCount = alerts.length + exams_needing_attention.length;

  const primaryStats = [
    { label: "İmtahanlar", value: formatCompact(totals.exams_total), hint: `${totals.exams_active} aktiv`, href: "/exams" },
    { label: "Şagirdlər", value: formatCompact(totals.students_total), hint: `${formatCompact(totals.students_with_cabinet)} kabinet`, href: "/students" },
    { label: "Skan", value: formatCompact(totals.scan_sessions_total), hint: `${totals.scans_today} bu gün`, href: "/scan" },
    {
      label: "Yoxlama",
      value: formatCompact(totals.manual_review_pending),
      hint: "gözləyən",
      href: "/scan?step=3",
      warn: totals.manual_review_pending > 0,
    },
  ];

  return (
    <div className="page-container space-y-6 pb-8">
      <PageHeader
        title="İdarə paneli"
        subtitle={`Salam, ${userName}.`}
        action={
          SHOW_HEADER_ACTIONS ? (
          <div className="flex flex-wrap gap-2">
            <Link
              to="/exams/yarat"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              Yeni imtahan
            </Link>
            {scanAction ? (
              <Link
                to={scanAction.href}
                className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
              >
                {scanAction.title}
              </Link>
            ) : null}
            {studentsAction ? (
              <Link
                to={studentsAction.href}
                className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
              >
                {studentsAction.title}
              </Link>
            ) : null}
          </div>
          ) : undefined
        }
      />

      {canSell ? (
        <nav aria-label="İdarə paneli bölmələri" className="flex h-11 max-w-sm gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
          {(
            [
              { id: "baxis" as const, label: "Baxış" },
              { id: "satish" as const, label: "Bilet sat" },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`min-h-9 flex-1 rounded-[10px] px-3 text-[15px] font-semibold transition ${
                tab === t.id ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      ) : null}

      {tab === "satish" && canSell ? (
        <section className={hig.card} aria-label="Bilet sat">
          <div className="flex flex-wrap items-end justify-between gap-3 px-5 py-4">
            <div>
              <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Bilet sat</h2>
              <p className="text-[13px] text-[#6e6e73]">İmtahan seçin — kassa açılır</p>
            </div>
            <div className="flex flex-wrap items-end gap-2">
              {courses.length > 1 ? (
                <label className="text-[13px] text-[#6e6e73]">
                  Kurs
                  <select
                    className="ml-2 min-h-11 rounded-[10px] bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f]"
                    value={sellCourseId ?? ""}
                    onChange={(ev) => setPickedCourseId(Number(ev.target.value))}
                  >
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <input
                type="search"
                className="min-h-11 min-w-[12rem] rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                placeholder="İmtahan axtar…"
                value={sellQ}
                onChange={(e) => setSellQ(e.target.value)}
              />
            </div>
          </div>
          {kassaQ.isLoading ? (
            <p className="border-t border-[#f2f2f7] px-5 py-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : sellableExams.length === 0 ? (
            <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">
              Satışa açıq aktiv imtahan yoxdur.
            </p>
          ) : (
            <ul className="max-h-[min(70vh,560px)] divide-y divide-[#f2f2f7] overflow-y-auto border-t border-[#f2f2f7]">
              {sellableExams.map((e) => (
                <li key={e.exam_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                  <button type="button" className="min-w-0 text-left" onClick={() => setSellExamId(e.exam_id)}>
                    <span className="block truncate text-[15px] font-medium text-[#1d1d1f]">{e.title}</span>
                    <span className="text-[13px] text-[#6e6e73]">
                      {e.retail_price_amount > 0 ? `${e.retail_price_amount} ${e.currency}` : "Qiymət kassada"}
                      {e.city ? ` · ${e.city}` : ""}
                    </span>
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
                    onClick={() => setSellExamId(e.exam_id)}
                  >
                    Sat
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      {tab === "baxis" ? (
        <>
      {showPublished ? (
        <section className={hig.card} aria-label="Satışa yayımlanan imtahanlar">
          <div className="px-5 py-4">
            <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Satışa yayımlanan imtahanlar</h2>
            <p className="text-[13px] text-[#6e6e73]">Adminin bu kursa açdığı imtahanlar və tarif</p>
          </div>
          {publishedQ.isLoading ? (
            <p className="border-t border-[#f2f2f7] px-5 py-4 text-[15px] text-[#6e6e73]">Yüklənir…</p>
          ) : publishedExams.length === 0 ? (
            <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">
              Satışa yayımlanmış imtahan yoxdur.
            </p>
          ) : (
            <ul className="max-h-[min(50vh,420px)] divide-y divide-[#f2f2f7] overflow-y-auto border-t border-[#f2f2f7]">
              {publishedExams.map((exam) => (
                <li key={exam.exam_id} className="px-5 py-3">
                  <p className="truncate text-[15px] font-medium text-[#1d1d1f]">{exam.title}</p>
                  <p className="text-[13px] text-[#6e6e73]">
                    {exam.session_title || `Sessiya #${exam.session_id}`}
                    {` · ${examTypeLabel(exam.exam_type_slug)}`}
                    {` · Admin tarifi: ${Number(exam.list_price_amount ?? 0).toFixed(2)} ${exam.list_price_currency || "AZN"}`}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
      {/* One calm overview card */}
      <section className={hig.card} aria-label="Ümumi baxış">
        <div className="grid gap-0 lg:grid-cols-2">
          <div className="border-b border-[rgb(60_60_67/0.08)] px-5 py-5 sm:px-6 lg:border-b-0 lg:border-r">
            <p className="text-[13px] font-medium text-[#86868b]">İrəliləyiş</p>
            <div className="mt-2">
              <DashboardKpiRadial items={kpiRadial} centerCaption="orta" />
            </div>
          </div>

          <div className="flex flex-col px-6 py-6">
            <p className="text-[13px] font-medium text-[#86868b]">Əsas rəqəmlər</p>
            <div className="mt-4 grid flex-1 grid-cols-2 gap-x-6 gap-y-5">
              {primaryStats.map((s) => (
                <Link key={s.label} to={s.href} className="group min-w-0">
                  <p className="text-[13px] text-[#86868b] group-hover:text-[#6e6e73]">{s.label}</p>
                  <p
                    className={`mt-1 text-[28px] font-semibold tabular-nums tracking-tight leading-none ${
                      s.warn ? "text-[#ff9f0a]" : "text-[#1d1d1f]"
                    }`}
                  >
                    {s.value}
                  </p>
                  <p className="mt-1 text-[12px] text-[#aeaeb2]">{s.hint}</p>
                </Link>
              ))}
            </div>

            <div className="mt-6 border-t border-[rgb(60_60_67/0.08)] pt-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[13px]">
                <span className="text-[#86868b]">
                  Gəlir{" "}
                  <span className="font-semibold tabular-nums text-[#1d1d1f]">
                    {formatMoney(totals.total_revenue ?? 0)}
                  </span>
                  <span className="text-[#aeaeb2]"> · bu gün {formatMoney(totals.revenue_today ?? 0)}</span>
                </span>
                {userRole === "admin" ? (
                  <Link to="/admin/finance" className="font-medium text-[#007aff]">
                    Maliyyə
                  </Link>
                ) : null}
              </div>
              {(totals.pending_ticket_orders ?? 0) > 0 ? (
                <Link
                  to={userRole === "admin" ? "/admin/ticket-sales" : "/courses"}
                  className="mt-2 inline-block text-[13px] text-[#ff9f0a]"
                >
                  {totals.pending_ticket_orders} sifariş gözləyir
                </Link>
              ) : null}
            </div>

            <div className="mt-4">
              <div className="mb-1 flex items-center justify-between">
                <p className="text-[12px] text-[#86868b]">
                  7 gün · <span className="tabular-nums text-[#1d1d1f]">{weekScans}</span> skan
                </p>
              </div>
              <div className="h-14">
                {hasChart ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={chartData} margin={{ top: 2, right: 0, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="scanFillQuiet" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#0a84ff" stopOpacity={0.18} />
                          <stop offset="100%" stopColor="#0a84ff" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <Tooltip
                        cursor={false}
                        labelFormatter={(_, p) => formatShortDate(p?.[0]?.payload?.fullDate ?? "")}
                        contentStyle={{
                          borderRadius: 10,
                          border: "none",
                          boxShadow: "0 4px 16px rgb(0 0 0 / 0.08)",
                          fontSize: 12,
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="count"
                        stroke="#0a84ff"
                        strokeWidth={1.5}
                        fill="url(#scanFillQuiet)"
                        dot={false}
                        activeDot={{ r: 3, fill: "#0a84ff", strokeWidth: 0 }}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="flex h-full items-center text-[12px] text-[#aeaeb2]">Skan aktivliyi yoxdur</p>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-5">
        <section className={`lg:col-span-2 ${hig.card}`} aria-label="Diqqət tələb edir">
          <div className="flex items-center justify-between gap-2 px-5 py-4">
            <div>
              <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Diqqət</h2>
              <p className="mt-0.5 text-[13px] text-[#6e6e73]">
                {hasAttention ? `${attentionCount} məsələ` : "Hər şey qaydasındadır"}
              </p>
            </div>
            {hasAttention ? (
              <span className="inline-flex h-7 min-w-7 items-center justify-center rounded-full bg-[#ff3b30] px-2 text-[13px] font-semibold text-white">
                {attentionCount}
              </span>
            ) : null}
          </div>
          {!hasAttention ? (
            <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">
              Bütün imtahanlar hazır və ya skanlanıb.
            </p>
          ) : (
            <ul className="max-h-[300px] divide-y divide-[#f2f2f7] overflow-y-auto">
              {alerts.map((a) => (
                <li key={a.key}>
                  {a.href ? (
                    <Link to={a.href} className="flex items-start gap-3 px-5 py-3.5 hover:bg-[#f2f2f7]/70">
                      <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${alertDot(a.tone)}`} aria-hidden />
                      <span className="min-w-0">
                        <span className="block text-[15px] font-medium text-[#1d1d1f]">{a.title}</span>
                        <span className="mt-0.5 block text-[13px] leading-snug text-[#6e6e73]">{a.message}</span>
                      </span>
                    </Link>
                  ) : (
                    <div className="flex items-start gap-3 px-5 py-3.5">
                      <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${alertDot(a.tone)}`} aria-hidden />
                      <span className="min-w-0">
                        <span className="block text-[15px] font-medium text-[#1d1d1f]">{a.title}</span>
                        <span className="mt-0.5 block text-[13px] leading-snug text-[#6e6e73]">{a.message}</span>
                      </span>
                    </div>
                  )}
                </li>
              ))}
              {exams_needing_attention.map((e) => (
                <li key={`exam-${e.exam_id}`}>
                  <Link
                    to={e.ready_for_scan ? `/scan?exam=${e.exam_id}` : `/exams/yarat?exam=${e.exam_id}`}
                    className="flex items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#f2f2f7]/70"
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-[15px] font-medium text-[#1d1d1f]">{e.title}</span>
                      <span className="text-[13px] text-[#6e6e73]">{e.course_name ?? "İmtahan"}</span>
                    </span>
                    <span className="flex shrink-0 items-center gap-3">
                      {canSell && sellCourseId ? (
                        <button
                          type="button"
                          className="text-[15px] font-semibold text-[#007aff]"
                          onClick={(ev) => {
                            ev.preventDefault();
                            ev.stopPropagation();
                            setSellExamId(e.exam_id);
                          }}
                        >
                          Sat
                        </button>
                      ) : null}
                      <span className="text-[13px] text-[#86868b]">
                        {e.ready_for_scan ? "skan yox" : "hazır deyil"}
                      </span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className={`lg:col-span-3 ${hig.card}`}>
          <div className="px-5 py-4">
            <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Son skanlar</h2>
            <p className="text-[13px] text-[#6e6e73]">Ən son partiyalar</p>
          </div>
          {recent_sessions.length === 0 ? (
            <div className="border-t border-[#f2f2f7] px-5 py-8 text-center">
              <p className="text-[15px] text-[#6e6e73]">Hələ skan partiyası yoxdur.</p>
              {userRole !== "manager" ? (
              <Link
                to="/scan"
                className="mt-4 inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
              >
                Skana başla
              </Link>
              ) : null}
            </div>
          ) : (
            <ul className="divide-y divide-[#f2f2f7]">
              {recent_sessions.slice(0, 5).map((s) => (
                <li key={s.id}>
                  <Link
                    to={`/scan?exam=${s.exam_id}&session=${s.id}`}
                    className="flex items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#f2f2f7]/70"
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-[15px] font-medium text-[#1d1d1f]">
                        {s.exam_title ?? `İmtahan #${s.exam_id}`}
                      </span>
                      <span className="text-[13px] text-[#86868b]">
                        #{s.id} · {s.processed_images}/{s.total_images} · {formatDt(s.created_at)}
                      </span>
                    </span>
                    <span className={`shrink-0 rounded-full px-2 py-0.5 text-[12px] font-medium ${sessionPill(s.status)}`}>
                      {sessionStatusLabel(s.status)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {exam_activity.length > 0 ? (
        <details className={hig.card}>
          <summary className="cursor-pointer list-none px-5 py-4 [&::-webkit-details-marker]:hidden">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h2 className="text-[17px] font-semibold text-[#1d1d1f]">İmtahan performansı</h2>
                <p className="text-[13px] text-[#6e6e73]">İştirak və orta bal — açmaq üçün toxun</p>
              </div>
              <span className="text-[13px] font-medium text-[#007aff]">Aç</span>
            </div>
          </summary>
          <div className="overflow-x-auto border-t border-[#f2f2f7]">
            <table className="min-w-full text-[15px]">
              <thead className="text-left text-[13px] text-[#6e6e73]">
                <tr className="border-b border-[#f2f2f7]">
                  <th className="px-5 py-2.5 font-medium">İmtahan</th>
                  <th className="px-5 py-2.5 font-medium">Kurs</th>
                  <th className="px-5 py-2.5 font-medium">İştirakçı</th>
                  <th className="px-5 py-2.5 font-medium">Orta bal</th>
                  <th className="px-5 py-2.5 font-medium">Son skan</th>
                </tr>
              </thead>
              <tbody>
                {exam_activity.slice(0, 8).map((e) => (
                  <tr key={e.exam_id} className="border-b border-[#f2f2f7] last:border-0">
                    <td className="px-5 py-3 font-medium">
                      {canSell && sellCourseId ? (
                        <button
                          type="button"
                          className="text-left text-[#1d1d1f] hover:text-[#007aff]"
                          onClick={() => setSellExamId(e.exam_id)}
                        >
                          {e.title}
                        </button>
                      ) : (
                        <Link to={`/reports?exam=${e.exam_id}`} className="text-[#1d1d1f]">
                          {e.title}
                        </Link>
                      )}
                    </td>
                    <td className="px-5 py-3 text-[#6e6e73]">{e.course_name ?? "—"}</td>
                    <td className="px-5 py-3 tabular-nums">{e.unique_students}</td>
                    <td className="px-5 py-3 tabular-nums">
                      {e.average_score != null ? e.average_score.toFixed(1) : "—"}
                    </td>
                    <td className="px-5 py-3 text-[#86868b]">{formatDt(e.last_processed_at)}</td>
                    {canSell && sellCourseId ? (
                      <td className="px-5 py-3">
                        <button
                          type="button"
                          className="text-[15px] font-semibold text-[#007aff]"
                          onClick={() => setSellExamId(e.exam_id)}
                        >
                          Sat
                        </button>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ) : null}

      {moreActions.length > 0 ? (
        <nav className="flex flex-wrap gap-x-4 gap-y-2 px-1" aria-label="Digər keçidlər">
          {moreActions.map((a) => (
            <Link key={a.key} to={a.href} className="text-[15px] text-[#007aff]">
              {a.title}
            </Link>
          ))}
        </nav>
      ) : null}
        </>
      ) : null}

      {sellExamId != null && sellCourseId != null ? (
        <KassaSaleDialog courseId={sellCourseId} examId={sellExamId} onClose={() => setSellExamId(null)} />
      ) : null}
    </div>
  );
}
