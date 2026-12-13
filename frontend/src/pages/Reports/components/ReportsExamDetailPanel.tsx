import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ReportExamDetail } from "../../../api/reports";
import {
  difficultyLabel,
  formatDt,
  formatPercent,
  formatScore,
  insightToneClass,
  statusBadgeClass,
  statusLabelAz,
} from "../reportsFormat";

const TAB_KEYS = ["overview", "items", "ranking"] as const;
type TabKey = (typeof TAB_KEYS)[number];

const TAB_LABELS: Record<TabKey, string> = {
  overview: "Ümumi",
  items: "Sual analizi",
  ranking: "Reyting",
};

type Props = {
  detail: ReportExamDetail | undefined;
  loading: boolean;
  examId: number;
  onExport: (kind: "pdf" | "excel") => void;
  exporting: boolean;
};

export default function ReportsExamDetailPanel({ detail, loading, examId, onExport, exporting }: Props) {
  const [tab, setTab] = useState<TabKey>("overview");

  const scoreChart = useMemo(
    () =>
      detail?.summary.histogram.map((b, i) => ({
        name: `${b.from.toFixed(0)}–${b.to.toFixed(0)}`,
        count: b.count,
        key: i,
      })) ?? [],
    [detail],
  );

  const percentChart = useMemo(
    () =>
      detail?.summary.percent_histogram.map((b, i) => ({
        name: `${b.from.toFixed(0)}%`,
        count: b.count,
        key: i,
      })) ?? [],
    [detail],
  );

  if (loading) {
    return (
      <div className="rounded-[20px] bg-white p-8 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <div className="animate-pulse space-y-4">
          <div className="h-6 w-48 rounded-lg bg-[#e8e8ed]" />
          <div className="grid gap-3 sm:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="h-20 rounded-[20px] bg-[#e8e8ed]" />
            ))}
          </div>
          <div className="h-56 rounded-[20px] bg-[#e8e8ed]" />
        </div>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="rounded-[20px] bg-white px-6 py-12 text-center shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <p className="text-[15px] text-[#6e6e73]">Yuxarıdan imtahan seçin.</p>
      </div>
    );
  }

  const { exam, summary, insights, status_breakdown, item_analysis, leaderboard } = detail;
  const hasData = summary.scan_rows > 0;

  return (
    <div className="space-y-5">
      <header className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)] sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[13px] font-medium text-[#6e6e73]">{exam.course_name ?? "Ümumi imtahan"}</p>
            <h2 className="mt-1 truncate text-[22px] font-semibold tracking-tight text-[#1d1d1f]">{exam.title}</h2>
            <p className="mt-1 text-[15px] text-[#6e6e73]">
              {exam.question_count} sual
              {exam.scheduled_at ? ` · ${formatDt(exam.scheduled_at)}` : ""}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              to={`/scan?exam=${examId}`}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] px-3 text-[15px] font-medium text-[#007aff] hover:bg-[#007aff]/10"
            >
              Skan
            </Link>
            <button
              type="button"
              disabled={exporting || !hasData}
              onClick={() => onExport("pdf")}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6] disabled:opacity-40"
            >
              PDF
            </button>
            <button
              type="button"
              disabled={exporting || !hasData}
              onClick={() => onExport("excel")}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde] disabled:opacity-40"
            >
              Excel
            </button>
          </div>
        </div>

        {insights.length > 0 && (
          <div className="mt-5 grid gap-2 sm:grid-cols-2">
            {insights.map((ins) => (
              <article key={ins.key} className={`rounded-[12px] p-3 text-[13px] ${insightToneClass(ins.tone)}`}>
                <h3 className="font-semibold text-[#1d1d1f]">{ins.title}</h3>
                <p className="mt-0.5 leading-relaxed text-[#6e6e73]">{ins.message}</p>
              </article>
            ))}
          </div>
        )}
      </header>

      <nav className="rounded-[16px] bg-[#e8e8ed] p-1" aria-label="Hesabat bölmələri">
        <div className="flex gap-0.5">
          {TAB_KEYS.map((k) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`min-h-9 min-w-0 flex-1 whitespace-nowrap rounded-[14px] px-3 text-center text-[13px] font-semibold sm:text-[15px] ${
                tab === k ? "bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.08)]" : "text-[#6e6e73] hover:text-[#1d1d1f]"
              }`}
            >
              {TAB_LABELS[k]}
            </button>
          ))}
        </div>
      </nav>

      {!hasData ? (
        <EmptyExamState examId={examId} />
      ) : tab === "overview" ? (
        <OverviewTab summary={summary} statusBreakdown={status_breakdown} scoreChart={scoreChart} percentChart={percentChart} />
      ) : tab === "items" ? (
        <ItemsTab items={item_analysis.items} />
      ) : (
        <RankingTab rows={leaderboard} />
      )}
    </div>
  );
}

function EmptyExamState({ examId }: { examId: number }) {
  return (
    <div className="rounded-[20px] bg-white px-6 py-12 text-center shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <h3 className="text-[20px] font-semibold text-[#1d1d1f]">Bu imtahan üçün hələ skan nəticəsi yoxdur</h3>
      <p className="mt-2 text-[15px] leading-snug text-[#6e6e73]">
        Cavab kartlarını skan edin — QR kod imtahanı avtomatik tanıyacaq, hesabatlar dərhal dolacaq.
      </p>
      <Link
        to={`/scan?exam=${examId}`}
        className="mt-5 inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
      >
        Skana keç
      </Link>
    </div>
  );
}

function OverviewTab({
  summary,
  statusBreakdown,
  scoreChart,
  percentChart,
}: {
  summary: ReportExamDetail["summary"];
  statusBreakdown: Record<string, number>;
  scoreChart: { name: string; count: number; key: number }[];
  percentChart: { name: string; count: number; key: number }[];
}) {
  const kpis = [
    { label: "Orta faiz", value: formatPercent(summary.average_percent) },
    { label: "Median", value: formatPercent(summary.median_percent) },
    { label: "Keçid faizi", value: formatPercent(summary.pass_rate) },
    { label: "İştirakçı", value: String(summary.unique_students) },
    { label: "Skan sətiri", value: String(summary.scan_rows) },
    { label: "Std (faiz)", value: formatPercent(summary.std_dev_percent) },
    { label: "Q1 / Q3", value: `${formatPercent(summary.q1_percent)} / ${formatPercent(summary.q3_percent)}` },
    { label: "Bal (min–max)", value: `${formatScore(summary.minimum)} – ${formatScore(summary.maximum)}` },
  ];

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {kpis.map((k) => (
          <div key={k.label} className="rounded-[20px] bg-white px-4 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
            <p className="text-[13px] text-[#6e6e73]">{k.label}</p>
            <p className="mt-1 text-xl font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{k.value}</p>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap gap-2">
        {Object.entries(statusBreakdown).map(([st, cnt]) => (
          <span key={st} className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] font-medium ring-1 ${statusBadgeClass(st)}`}>
            {statusLabelAz(st)}: {cnt}
          </span>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Bal paylanması" subtitle="Xam skor intervalı">
          {scoreChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={scoreChart}>
                <CartesianGrid stroke="#f2f2f7" vertical={false} />
                <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: "#86868b" }} interval="preserveStartEnd" />
                <YAxis allowDecimals={false} width={28} axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: "#86868b" }} />
                <Tooltip cursor={{ fill: "#f2f2f7" }} />
                <Bar dataKey="count" fill="#007aff" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-12 text-center text-[15px] text-[#6e6e73]">Məlumat yoxdur</p>
          )}
        </ChartCard>

        <ChartCard title="Faiz paylanması" subtitle="0–100% performans zolaqları">
          {percentChart.length > 0 ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={percentChart}>
                <CartesianGrid stroke="#f2f2f7" vertical={false} />
                <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: "#86868b" }} />
                <YAxis allowDecimals={false} width={28} axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: "#86868b" }} />
                <Tooltip cursor={{ fill: "#f2f2f7" }} />
                <ReferenceLine
                  x={`${summary.pass_threshold_percent.toFixed(0)}%`}
                  stroke="#ff9500"
                  strokeDasharray="4 4"
                  label={{ value: "Keçid", fontSize: 10, position: "insideTopRight", fill: "#6e6e73" }}
                />
                <Bar dataKey="count" fill="#34c759" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p className="py-12 text-center text-[15px] text-[#6e6e73]">Məlumat yoxdur</p>
          )}
        </ChartCard>
      </div>
    </div>
  );
}

function ChartCard({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <h3 className="text-[17px] font-semibold text-[#1d1d1f]">{title}</h3>
      <p className="text-[13px] text-[#6e6e73]">{subtitle}</p>
      <div className="mt-3">{children}</div>
    </div>
  );
}

function ItemsTab({ items }: { items: ReportExamDetail["item_analysis"]["items"] }) {
  if (!items.length) {
    return (
      <p className="rounded-[20px] bg-white px-6 py-10 text-center text-[15px] text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        Cavab açarı tapılmadı.
      </p>
    );
  }

  const chartData = items.slice(0, 30).map((it) => ({
    name: `S${it.question_number}`,
    p: Math.round(it.difficulty_p * 100),
    full: it.question_number,
  }));

  return (
    <div className="space-y-5">
      <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <h3 className="text-[17px] font-semibold text-[#1d1d1f]">Sual çətinliyi (p-value)</h3>
        <p className="text-[13px] text-[#6e6e73]">Düzgün cavab faizi — yüksək = asan sual</p>
        <div className="mt-3 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 4 }}>
              <CartesianGrid stroke="#f2f2f7" vertical={false} />
              <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 9, fill: "#86868b" }} interval={0} angle={-45} textAnchor="end" height={48} />
              <YAxis domain={[0, 100]} unit="%" axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: "#86868b" }} width={36} />
              <Tooltip cursor={{ fill: "#f2f2f7" }} formatter={(v: number) => [`${v}%`, "Düzgün faiz"]} labelFormatter={(_, p) => `Sual ${p?.[0]?.payload?.full}`} />
              <ReferenceLine y={50} stroke="#c7c7cc" strokeDasharray="4 4" />
              <Bar dataKey="p" radius={[4, 4, 0, 0]}>
                {chartData.map((row, i) => (
                  <Cell key={i} fill={row.p >= 75 ? "#34c759" : row.p >= 45 ? "#007aff" : "#ff9500"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        <div className="overflow-x-auto">
          <table className="min-w-full text-[15px]">
            <thead className="text-left text-[13px] font-medium text-[#6e6e73]">
              <tr className="border-y border-[#f2f2f7]">
                <th className="px-5 py-2.5 font-medium">Sual</th>
                <th className="px-5 py-2.5 font-medium">Düzgün</th>
                <th className="px-5 py-2.5 font-medium">Cəhd</th>
                <th className="px-5 py-2.5 font-medium">p-value</th>
                <th className="px-5 py-2.5 font-medium">Səviyyə</th>
                <th className="px-5 py-2.5 font-medium">Açar</th>
              </tr>
            </thead>
            <tbody>
              {items.map((it) => {
                const diff = difficultyLabel(it.difficulty_p);
                return (
                  <tr key={it.question_number} className="border-b border-[#f2f2f7] last:border-0">
                    <td className="px-5 py-3 font-medium tabular-nums text-[#1d1d1f]">{it.question_number}</td>
                    <td className="px-5 py-3 tabular-nums">{it.correct_count}</td>
                    <td className="px-5 py-3 tabular-nums">{it.attempted_count}</td>
                    <td className="px-5 py-3 tabular-nums">{(it.difficulty_p * 100).toFixed(1)}%</td>
                    <td className="px-5 py-3">
                      <span className={`rounded-full px-2 py-0.5 text-[12px] font-medium ${diff.className}`}>{diff.label}</span>
                    </td>
                    <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">{it.correct_answer ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function RankingTab({ rows }: { rows: ReportExamDetail["leaderboard"] }) {
  if (!rows.length) {
    return (
      <p className="rounded-[20px] bg-white px-6 py-10 text-center text-[15px] text-[#6e6e73] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
        Reyting üçün şagird kodu təyin olunmuş skanlar lazımdır.
      </p>
    );
  }

  return (
    <div className="overflow-hidden rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <div className="overflow-x-auto">
        <table className="min-w-full text-[15px]">
          <thead className="text-left text-[13px] font-medium text-[#6e6e73]">
            <tr className="border-y border-[#f2f2f7]">
              <th className="px-5 py-2.5 font-medium">Yer</th>
              <th className="px-5 py-2.5 font-medium">Şagird</th>
              <th className="px-5 py-2.5 font-medium">Kod</th>
              <th className="px-5 py-2.5 font-medium">Bal</th>
              <th className="px-5 py-2.5 font-medium">Faiz</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.student_id} className="border-b border-[#f2f2f7] last:border-0">
                <td className="px-5 py-3">
                  <span
                    className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-[12px] font-semibold ${
                      r.rank === 1
                        ? "bg-[#fff3cd] text-[#9a6700]"
                        : r.rank === 2
                          ? "bg-[#e8e8ed] text-[#1d1d1f]"
                          : r.rank === 3
                            ? "bg-[#ffe8d1] text-[#c93400]"
                            : "bg-[#f2f2f7] text-[#6e6e73]"
                    }`}
                  >
                    {r.rank}
                  </span>
                </td>
                <td className="px-5 py-3 font-medium text-[#1d1d1f]">{r.student_full_name ?? "—"}</td>
                <td className="px-5 py-3 font-mono text-[13px] text-[#6e6e73]">{r.student_number ?? "—"}</td>
                <td className="px-5 py-3 tabular-nums">
                  {formatScore(r.score)} / {formatScore(r.max_score)}
                </td>
                <td className="px-5 py-3 font-semibold tabular-nums text-[#007aff]">{formatPercent(r.percent)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
