import type { ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import type { StudentAnalytics, StudentExamSummary } from "../../../api/studentPortal";
import { hig } from "../../../design/tokens";
import { formatDt, formatPercent, performanceBandLabel } from "../studentFormat";

const SUBJECT_COLORS = ["#007aff", "#5ac8fa", "#8e8e93", "#64d2ff", "#aeaeb2", "#32ade6"];

type Props = {
  analytics: StudentAnalytics;
  statsAverage: number | null;
  compact?: boolean;
};

export function StudentInsightsPanel({ insights }: { insights: StudentAnalytics["insights"] }) {
  if (!insights.length) return null;
  return (
    <div className={hig.grouped}>
      {insights.map((ins) => (
        <article key={ins.key} className={`${hig.row} px-4 py-3`}>
          <h3 className="text-[15px] font-semibold text-[#1d1d1f]">{ins.title}</h3>
          <p className="mt-0.5 text-[13px] leading-snug text-[#6e6e73]">{ins.message}</p>
        </article>
      ))}
    </div>
  );
}

export function StudentProgressChart({
  trend,
  compact
}: {
  trend: StudentAnalytics["progress_trend"];
  compact?: boolean;
}) {
  if (trend.length < 2) {
    return (
      <p className="py-6 text-center text-[13px] text-[#6e6e73]">
        İnkişaf qrafiki üçün ən azı 2 nəticə lazımdır.
      </p>
    );
  }
  const data = trend.map((p, i) => ({
    idx: i + 1,
    label: p.exam_title.length > 18 ? `${p.exam_title.slice(0, 16)}…` : p.exam_title,
    fullTitle: p.exam_title,
    percent: p.percent,
    date: formatDt(p.processed_at)
  }));

  return (
    <ResponsiveContainer width="100%" height={chartHeight(280, compact)}>
      <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e8e8ed" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#6e6e73" }} interval="preserveStartEnd" />
        <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#6e6e73" }} unit="%" width={36} />
        <Tooltip
          formatter={(v: number) => [`${v.toFixed(1)}%`, "Faiz"]}
          labelFormatter={(_, payload) => {
            const row = payload?.[0]?.payload;
            return row ? `${row.fullTitle} · ${row.date}` : "";
          }}
        />
        <ReferenceLine
          y={50}
          stroke="#c7c7cc"
          strokeDasharray="4 4"
          label={{ value: "50%", position: "insideTopRight", fontSize: 10, fill: "#6e6e73" }}
        />
        <Line type="monotone" dataKey="percent" stroke="#007aff" strokeWidth={2} dot={{ r: 3, fill: "#007aff" }} activeDot={{ r: 5 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function StudentSubjectChart({
  subjects,
  compact
}: {
  subjects: StudentAnalytics["subject_breakdown"];
  compact?: boolean;
}) {
  if (!subjects.length) {
    return <p className="py-6 text-center text-[13px] text-[#6e6e73]">Fənn üzrə məlumat hələ yoxdur.</p>;
  }
  const data = subjects.map((s) => ({
    name: s.subject_name.length > 14 ? `${s.subject_name.slice(0, 12)}…` : s.subject_name,
    fullName: s.subject_name,
    percent: s.percent ?? 0,
    attempts: s.attempts
  }));

  return (
    <ResponsiveContainer width="100%" height={chartHeight(260, compact)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e8e8ed" horizontal={false} />
        <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: "#6e6e73" }} />
        <YAxis type="category" dataKey="name" width={88} tick={{ fontSize: 11, fill: "#6e6e73" }} />
        <Tooltip
          formatter={(v: number) => [`${v.toFixed(1)}%`, "Orta faiz"]}
          labelFormatter={(_, payload) => payload?.[0]?.payload?.fullName ?? ""}
        />
        <Bar dataKey="percent" radius={[0, 4, 4, 0]}>
          {data.map((_, i) => (
            <Cell key={i} fill={SUBJECT_COLORS[i % SUBJECT_COLORS.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function StudentCohortChart({
  comparisons,
  compact
}: {
  comparisons: StudentAnalytics["cohort_comparisons"];
  compact?: boolean;
}) {
  const withData = comparisons.filter((c) => c.student_best_percent != null);
  if (!withData.length) {
    return (
      <p className="py-6 text-center text-[13px] text-[#6e6e73]">
        Qrup müqayisəsi üçün kifayət qədər iştirakçı yoxdur.
      </p>
    );
  }
  const data = withData.slice(0, 8).map((c) => ({
    name: c.exam_title.length > 14 ? `${c.exam_title.slice(0, 12)}…` : c.exam_title,
    fullTitle: c.exam_title,
    sizin: c.student_best_percent ?? 0,
    orta: c.cohort_average_percent ?? 0
  }));

  return (
    <ResponsiveContainer width="100%" height={chartHeight(280, compact)}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e8e8ed" />
        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#6e6e73" }} interval={0} angle={-20} textAnchor="end" height={56} />
        <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 11, fill: "#6e6e73" }} width={36} />
        <Tooltip labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTitle ?? ""} />
        <Legend wrapperStyle={{ fontSize: 12, color: "#6e6e73" }} />
        <Bar dataKey="sizin" name="Sizin ən yaxşı" fill="#007aff" radius={[4, 4, 0, 0]} />
        <Bar dataKey="orta" name="Qrup ortası" fill="#c7c7cc" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function StudentPerformanceBand({ band, average }: { band: string | null; average: number | null }) {
  if (!band) return null;
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span className="rounded-full bg-[#e8e8ed] px-3 py-1 text-[13px] font-medium text-[#1d1d1f]">
        {performanceBandLabel(band)}
      </span>
      {average != null ? (
        <span className="text-[13px] text-[#6e6e73]">
          Ümumi orta: <strong className="font-semibold text-[#1d1d1f]">{formatPercent(average)}</strong>
        </span>
      ) : null}
    </div>
  );
}

export function StudentExamSummaryCard({ exam }: { exam: StudentExamSummary }) {
  return (
    <article className={`${hig.grouped} px-4 py-3`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[17px] font-semibold text-[#1d1d1f]">{exam.exam_title}</p>
          <p className="text-[13px] text-[#6e6e73]">{exam.exam_scope_label}</p>
        </div>
        {exam.percentile != null ? (
          <span className="rounded-full bg-[#e8e8ed] px-2.5 py-1 text-[12px] font-medium text-[#1d1d1f]">
            Top {Math.max(1, Math.round(100 - exam.percentile))}%
          </span>
        ) : null}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-[15px] sm:grid-cols-4">
        <Metric label="Ən yaxşı" value={formatPercent(exam.best_percent)} />
        <Metric label="Son" value={formatPercent(exam.latest_percent)} />
        <Metric label="Qrup ortası" value={formatPercent(exam.cohort_average_percent)} />
        <Metric label="Yer" value={exam.rank && exam.total_participants ? `${exam.rank}/${exam.total_participants}` : "—"} />
      </div>
    </article>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[12px] text-[#6e6e73]">{label}</p>
      <p className="font-semibold tabular-nums text-[#1d1d1f]">{value}</p>
    </div>
  );
}

export default function StudentAnalyticsSection({ analytics, statsAverage, compact }: Props) {
  return (
    <div className="space-y-4">
      {compact ? (
        <StudentPerformanceBand band={analytics.performance_band} average={statsAverage} />
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">İnkişaf və analitika</h2>
            <p className="text-[13px] text-[#6e6e73]">Zaman, fənn və qrup üzrə performans</p>
          </div>
          <StudentPerformanceBand band={analytics.performance_band} average={statsAverage} />
        </div>
      )}

      <StudentInsightsPanel insights={analytics.insights} />

      {analytics.answer_tally ? (
        <div className={`${hig.card} grid grid-cols-2 gap-3 p-4 sm:grid-cols-4`}>
          <Tally label="Düzgün" value={analytics.answer_tally.correct} />
          <Tally label="Səhv" value={analytics.answer_tally.wrong} />
          <Tally label="Boş" value={analytics.answer_tally.blank} />
          <Tally label="Gözləyən" value={analytics.answer_tally.pending} />
        </div>
      ) : null}

      <div className={`grid gap-3 ${compact ? "" : "lg:grid-cols-2"}`}>
        <ChartCard title="Bal inkişafı" subtitle="Zaman üzrə faiz dəyişimi">
          <StudentProgressChart trend={analytics.progress_trend} compact={compact} />
        </ChartCard>
        <ChartCard title="Fənn üzrə güc" subtitle="Bütün cəhdlər üzrə orta göstərici">
          <StudentSubjectChart subjects={analytics.subject_breakdown} compact={compact} />
        </ChartCard>
      </div>

      {!compact ? (
        <ChartCard title="Qrup ilə müqayisə" subtitle="Sizin ən yaxşı nəticə vs iştirakçıların ortası">
          <StudentCohortChart comparisons={analytics.cohort_comparisons} />
        </ChartCard>
      ) : null}
    </div>
  );
}

function ChartCard({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <section className={`${hig.card} p-4`}>
      <div className="mb-3">
        <h3 className="text-[15px] font-semibold text-[#1d1d1f]">{title}</h3>
        <p className="text-[12px] text-[#6e6e73]">{subtitle}</p>
      </div>
      {children}
    </section>
  );
}

function Tally({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="text-[12px] text-[#6e6e73]">{label}</p>
      <p className="text-[22px] font-semibold tabular-nums text-[#1d1d1f]">{value}</p>
    </div>
  );
}

function chartHeight(h: number, compact?: boolean) {
  return compact ? Math.round(h * 0.62) : Math.round(h * 0.86);
}
