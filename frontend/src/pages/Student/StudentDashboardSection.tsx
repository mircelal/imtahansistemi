import { Link } from "react-router-dom";
import type { StudentProfile } from "../../api/studentPortal";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import StudentAnalyticsSection from "./components/StudentAnalyticsSection";
import { deltaClass, deltaLabel, formatDt, formatPercent } from "./studentFormat";

type Props = {
  profile: StudentProfile;
  systemName: string;
  userName: string;
};

export default function StudentDashboardSection({ profile, systemName, userName }: Props) {
  const { student, stats, analytics, results, exam_summaries, registrations } = profile;
  const latest = results[0] ?? null;
  const recentResults = results.slice(0, 5);
  const upcomingRegs = registrations.filter((r) => r.status === "confirmed" && !r.has_result);
  const extraCourses = (student.courses?.length ?? 0) > 1 ? student.courses!.join(", ") : null;

  return (
    <div className="page-container pb-10" aria-label={systemName}>
      <PageHeader
        title="Kabinet"
        subtitle={`${userName} · ${student.student_number}`}
      />

      {latest ? (
        <Link
          to={`/profil/imtahan/${latest.exam_id}`}
          className={`${hig.card} block p-6 transition hover:shadow-[0_2px_8px_rgb(0_0_0/0.08)]`}
        >
          <p className="text-[13px] text-[#6e6e73]">Son nəticə</p>
          <h2 className="mt-1 text-[20px] font-semibold tracking-tight text-[#1d1d1f]">{latest.exam_title}</h2>
          <p className="mt-4 text-[48px] font-semibold leading-none tracking-tight tabular-nums text-[#1d1d1f]">
            {formatPercent(latest.percent)}
          </p>
          <p className="mt-3 text-[15px] text-[#6e6e73]">
            {latest.score != null && latest.max_score != null ? `${latest.score} / ${latest.max_score}` : "Bal yoxdur"}
            {latest.processed_at ? ` · ${formatDt(latest.processed_at)}` : ""}
          </p>
          {latest.vs_exam_average != null ? (
            <p className={`mt-1 text-[13px] tabular-nums ${deltaClass(latest.vs_exam_average)}`}>
              Qrupdan fərq: {deltaLabel(latest.vs_exam_average)}
            </p>
          ) : null}
          <p className="mt-5 text-[15px] font-medium text-[#007aff]">Ətraflı</p>
        </Link>
      ) : (
        <section className={`${hig.card} px-6 py-10 text-center`}>
          <p className="text-[17px] font-semibold text-[#1d1d1f]">Hələ nəticə yoxdur</p>
          <p className="mt-1 text-[15px] leading-snug text-[#6e6e73]">
            İmtahan keçdikdən və vərəq skan olunduqdan sonra son nəticəniz burada görünəcək.
          </p>
        </section>
      )}

      {upcomingRegs.length > 0 ? (
        <section>
          <h2 className="mb-2 px-1 text-[13px] font-semibold text-[#6e6e73]">Gözlənilən imtahanlar</h2>
          <ul className={hig.grouped}>
            {upcomingRegs.map((r) => (
              <li
                key={r.order_id}
                className={`${hig.row} flex min-h-11 items-center justify-between gap-3 px-4 py-2.5`}
              >
                <span className="min-w-0 truncate text-[17px] text-[#1d1d1f]">
                  {r.exam_title ?? r.ticket_title}
                </span>
                <span className="shrink-0 text-[15px] text-[#6e6e73]">{r.course_name}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-label="Əsas göstəricilər">
        <div className="grid grid-cols-3 gap-3">
          <StatCard title="Orta faiz" value={formatPercent(stats.average_percent)} />
          <StatCard title="Ən yaxşı" value={formatPercent(stats.best_percent)} />
          <StatCard title="İmtahanlar" value={stats.distinct_exams} subtitle="fərqli" />
        </div>
        <details className="group mt-3">
          <summary className={`${hig.grouped} flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] text-[#1d1d1f] [&::-webkit-details-marker]:hidden`}>
            Ətraflı göstəricilər
            <span className="text-[15px] text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <ul className={`${hig.grouped} mt-2`}>
            <li className={`${hig.row} flex min-h-11 items-center justify-between px-4 py-2.5`}>
              <span className="text-[17px] text-[#1d1d1f]">Median</span>
              <span className="text-[17px] tabular-nums text-[#6e6e73]">{formatPercent(stats.median_percent)}</span>
            </li>
            <li className={`${hig.row} flex min-h-11 items-center justify-between px-4 py-2.5`}>
              <span className="text-[17px] text-[#1d1d1f]">Sabitlik</span>
              <span className="text-[17px] tabular-nums text-[#6e6e73]">
                {stats.std_dev_percent != null ? `±${stats.std_dev_percent}%` : "—"}
              </span>
            </li>
            <li className={`${hig.row} flex min-h-11 items-center justify-between px-4 py-2.5`}>
              <span className="text-[17px] text-[#1d1d1f]">Cəhdlər</span>
              <span className="text-[17px] tabular-nums text-[#6e6e73]">
                {stats.total_attempts}
                <span className="ml-1 text-[13px]">({stats.graded_attempts} hesablanıb)</span>
              </span>
            </li>
            {extraCourses ? (
              <li className={`${hig.row} flex min-h-11 items-center justify-between gap-3 px-4 py-2.5`}>
                <span className="shrink-0 text-[17px] text-[#1d1d1f]">Kurslar</span>
                <span className="text-right text-[15px] text-[#6e6e73]">{extraCourses}</span>
              </li>
            ) : null}
          </ul>
        </details>
      </section>

      {exam_summaries.length > 0 ? (
        <section>
          <div className="mb-2 flex items-baseline justify-between gap-3 px-1">
            <h2 className="text-[13px] font-semibold text-[#6e6e73]">İmtahanlarım</h2>
            <Link to="/profil" className="text-[15px] font-medium text-[#007aff]">
              Tam profil
            </Link>
          </div>
          <ul className={hig.grouped}>
            {exam_summaries.slice(0, 4).map((ex) => (
              <li key={ex.exam_id} className={hig.row}>
                <Link
                  to={`/profil/imtahan/${ex.exam_id}`}
                  className="flex min-h-11 items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[17px] text-[#1d1d1f]">{ex.exam_title}</p>
                    <p className="text-[13px] text-[#6e6e73]">
                      {ex.exam_scope_label}
                      {` · Qrup ${formatPercent(ex.cohort_average_percent)}`}
                      {ex.improvement_delta != null ? ` · ${deltaLabel(ex.improvement_delta)}` : ""}
                      {ex.percentile != null ? ` · P${ex.percentile.toFixed(0)}` : ""}
                    </p>
                  </div>
                  <span className="flex shrink-0 items-center gap-2 text-[17px] tabular-nums text-[#6e6e73]">
                    {formatPercent(ex.best_percent)}
                    <span className="text-[#c7c7cc]">›</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <details className="group">
        <summary className={`${hig.grouped} flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] font-semibold text-[#1d1d1f] [&::-webkit-details-marker]:hidden`}>
          Analitika
          <span className="text-[15px] font-normal text-[#6e6e73]">Ətraflı</span>
        </summary>
        <div className="mt-3">
          <StudentAnalyticsSection analytics={analytics} statsAverage={stats.average_percent} compact />
        </div>
      </details>

      {recentResults.length > 0 ? (
        <details className="group">
          <summary className={`${hig.grouped} flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] font-semibold text-[#1d1d1f] [&::-webkit-details-marker]:hidden`}>
            Son nəticələr
            <span className="text-[15px] font-normal text-[#6e6e73]">Ətraflı</span>
          </summary>
          <div className={`${hig.card} mt-3 p-4`}>
            <div className="mb-2 flex justify-end">
              <Link to="/profil" className="text-[15px] font-medium text-[#007aff]">
                Tam tarixçə
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-left text-[15px]">
                <thead className="text-[13px] font-medium text-[#6e6e73]">
                  <tr>
                    <th className="px-2 py-2 font-medium">Tarix</th>
                    <th className="px-2 py-2 font-medium">İmtahan</th>
                    <th className="px-2 py-2 font-medium">Bal</th>
                    <th className="px-2 py-2 font-medium">Faiz</th>
                    <th className="px-2 py-2 font-medium">Qrupdan fərq</th>
                  </tr>
                </thead>
                <tbody>
                  {recentResults.map((r) => (
                    <tr key={r.scan_result_id} className="border-t border-[rgb(60_60_67/0.12)]">
                      <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{formatDt(r.processed_at)}</td>
                      <td className="max-w-[200px] truncate px-2 py-3 text-[#1d1d1f]">
                        <Link to={`/profil/imtahan/${r.exam_id}`} className="text-[#007aff]">
                          {r.exam_title}
                        </Link>
                      </td>
                      <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#1d1d1f]">
                        {r.score != null && r.max_score != null ? `${r.score} / ${r.max_score}` : "—"}
                      </td>
                      <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#1d1d1f]">
                        {formatPercent(r.percent)}
                      </td>
                      <td className={`whitespace-nowrap px-2 py-3 tabular-nums ${deltaClass(r.vs_exam_average)}`}>
                        {r.vs_exam_average != null ? deltaLabel(r.vs_exam_average) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </details>
      ) : null}
    </div>
  );
}

function StatCard({ title, value, subtitle }: { title: string; value: string | number; subtitle?: string }) {
  return (
    <div className={`${hig.card} px-3 py-4 sm:px-4`}>
      <p className="text-[13px] text-[#6e6e73]">{title}</p>
      <p className="mt-1 text-[22px] font-semibold tracking-tight tabular-nums text-[#1d1d1f] sm:text-[28px]">
        {value}
      </p>
      {subtitle ? <p className="mt-0.5 text-[12px] text-[#6e6e73]">{subtitle}</p> : null}
    </div>
  );
}
