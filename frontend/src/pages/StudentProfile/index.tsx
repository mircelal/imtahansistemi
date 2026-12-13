import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchStudentProfile } from "../../api/studentPortal";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import StudentAnalyticsSection from "../Student/components/StudentAnalyticsSection";
import {
  deltaClass,
  deltaLabel,
  formatDate,
  formatDt,
  formatPercent,
  performanceBandLabel,
  registrationStatusClass,
  statusAz
} from "../Student/studentFormat";

export default function StudentProfilePage() {
  const q = useQuery({ queryKey: ["me-student-profile"], queryFn: fetchStudentProfile });

  if (q.isLoading) {
    return (
      <div className="page-container space-y-6 pb-10">
        <div className="h-9 w-48 animate-pulse rounded-lg bg-[#e8e8ed]" />
        <div className="h-4 w-64 animate-pulse rounded bg-[#e8e8ed]" />
        <div className="h-36 animate-pulse rounded-[12px] bg-[#e8e8ed]" />
        <div className="grid grid-cols-3 gap-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-[20px] bg-[#e8e8ed]" />
          ))}
        </div>
      </div>
    );
  }

  if (q.isError) {
    return (
      <div className="page-container-narrow">
        <div className={`${hig.card} p-6`}>
          <h1 className="text-[20px] font-semibold text-[#1d1d1f]">Profil yüklənmədi</h1>
          <p className="mt-2 text-[15px] text-[#6e6e73]">
            Hesabınız şagird əlavə edilmiş istifadəçi olmalıdır. Administrator şagird qeydiyyatınızı hesaba bağlayıb-bağlamadığını
            yoxlayın.
          </p>
          <Link to="/" className="mt-4 inline-block text-[15px] font-medium text-[#007aff]">
            Kabinetə qayıt
          </Link>
        </div>
      </div>
    );
  }

  const { account, student, stats, exam_summaries, registrations, results, analytics } = q.data!;

  return (
    <div className="page-container pb-10">
      <PageHeader
        title={student.full_name}
        subtitle={
          analytics.performance_band
            ? `Səviyyə: ${performanceBandLabel(analytics.performance_band)}`
            : undefined
        }
        action={
          <Link to="/" className="text-[15px] font-medium text-[#007aff]">
            Kabinet
          </Link>
        }
      />

      <section aria-label="Şəxsi məlumatlar">
        <h2 className="mb-2 px-1 text-[13px] font-semibold text-[#6e6e73]">Şəxsi məlumat</h2>
        <ul className={hig.grouped}>
          <InfoRow label="Kod" value={student.student_number} mono />
          <InfoRow
            label="Kurs"
            value={
              (student.courses?.length ?? 0) > 1
                ? `${student.course_name} (${student.courses!.join(", ")})`
                : student.course_name
            }
          />
          <InfoRow label="E-poçt" value={account.email} />
        </ul>
        <details className="group mt-2">
          <summary className={`${hig.grouped} flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] text-[#1d1d1f] [&::-webkit-details-marker]:hidden`}>
            Ətraflı
            <span className="text-[15px] text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <ul className={`${hig.grouped} mt-2`}>
            <InfoRow label="Tam ad" value={account.full_name} />
            <InfoRow label="Ad, soyad" value={student.full_name} />
            <InfoRow label="FIN" value={account.fin_code || "—"} mono />
            <InfoRow label="Qeydiyyat tarixi" value={formatDate(account.member_since)} />
            {(student.courses?.length ?? 0) > 0 ? (
              <InfoRow label="Əlaqəli kurslar" value={student.courses!.join(", ")} />
            ) : null}
          </ul>
        </details>
      </section>

      <section aria-label="Statistika">
        <div className="grid grid-cols-3 gap-3">
          <Stat title="Orta faiz" value={formatPercent(stats.average_percent)} />
          <Stat title="Ən yaxşı" value={formatPercent(stats.best_percent)} />
          <Stat title="İmtahanlar" value={String(stats.distinct_exams)} sub="Fərqli imtahan" />
        </div>
        <details className="group mt-3">
          <summary className={`${hig.grouped} flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] text-[#1d1d1f] [&::-webkit-details-marker]:hidden`}>
            Ətraflı göstəricilər
            <span className="text-[15px] text-[#c7c7cc] transition group-open:rotate-90">›</span>
          </summary>
          <ul className={`${hig.grouped} mt-2`}>
            <InfoRow label="Median" value={formatPercent(stats.median_percent)} />
            <InfoRow label="Ən aşağı" value={formatPercent(stats.lowest_percent)} />
            <InfoRow label="Ümumi cəhd" value={`${stats.total_attempts} (${stats.graded_attempts} hesablanıb)`} />
            <InfoRow label="Son hesablanma" value={formatDt(stats.last_graded_at)} />
          </ul>
        </details>
      </section>

      <StudentAnalyticsSection analytics={analytics} statsAverage={stats.average_percent} />

      {registrations.length > 0 ? (
        <section className={`${hig.card} p-5`}>
          <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">İmtahan qeydiyyatları</h2>
          <p className="mt-0.5 text-[13px] text-[#6e6e73]">Bilet sifarişləri və nəticə statusu</p>
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr>
                  <th className="px-2 py-2 font-medium">Tarix</th>
                  <th className="px-2 py-2 font-medium">Bilet / imtahan</th>
                  <th className="px-2 py-2 font-medium">Kurs</th>
                  <th className="px-2 py-2 font-medium">Nəticə</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {registrations.map((r) => (
                  <tr key={r.order_id} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{formatDt(r.ordered_at)}</td>
                    <td className="px-2 py-3 font-medium text-[#1d1d1f]">{r.exam_title ?? r.ticket_title}</td>
                    <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{r.course_name}</td>
                    <td className="px-2 py-3">
                      {r.has_result ? (
                        r.exam_id ? (
                          <Link to={`/profil/imtahan/${r.exam_id}`} className="text-[#007aff]">
                            Bax
                          </Link>
                        ) : (
                          <span className="text-[#1d1d1f]">Var</span>
                        )
                      ) : (
                        <span className="text-[#6e6e73]">Gözlənilir</span>
                      )}
                    </td>
                    <td className="px-2 py-3">
                      <span className={`rounded-full px-2.5 py-1 text-[12px] font-medium ring-1 ${registrationStatusClass(r.status)}`}>
                        {statusAz(r.status)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      <section>
        <h2 className="mb-2 px-1 text-[13px] font-semibold text-[#6e6e73]">İmtahanlarım</h2>
        {exam_summaries.length === 0 ? (
          <div className={`${hig.grouped} px-4 py-8 text-center text-[15px] text-[#6e6e73]`}>
            Hələ imtahan nəticəsi yoxdur.
          </div>
        ) : (
          <ul className={hig.grouped}>
            {exam_summaries.map((ex) => (
              <li key={ex.exam_id} className={hig.row}>
                <Link
                  to={`/profil/imtahan/${ex.exam_id}`}
                  className="flex min-h-11 items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-[17px] text-[#1d1d1f]">{ex.exam_title}</p>
                    <p className="text-[13px] text-[#6e6e73]">
                      {ex.exam_scope_label} · {ex.attempt_count} cəhd · Qrup{" "}
                      {formatPercent(ex.cohort_average_percent)}
                      {ex.improvement_delta != null ? ` · ${deltaLabel(ex.improvement_delta)}` : ""}
                      {ex.rank && ex.total_participants
                        ? ` · ${ex.rank}/${ex.total_participants}`
                        : ""}
                      {ex.percentile != null ? ` · P${ex.percentile.toFixed(0)}` : ""}
                    </p>
                  </div>
                  <span className="flex shrink-0 flex-col items-end text-[17px] tabular-nums text-[#6e6e73]">
                    <span>{formatPercent(ex.best_percent)}</span>
                    <span className="text-[12px]">son {formatPercent(ex.latest_percent)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className={`${hig.card} p-5`}>
        <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">Tam tarixçə</h2>
            <p className="text-[13px] text-[#6e6e73]">Bütün skan nəticələri — ən yenidən köhnəyə</p>
          </div>
          <p className="text-[13px] text-[#6e6e73]">
            Qiymətləndirilmiş: <strong className="font-semibold text-[#1d1d1f]">{stats.graded_attempts}</strong>
          </p>
        </div>
        {results.length === 0 ? (
          <p className="py-10 text-center text-[15px] text-[#6e6e73]">Hələ skan nəticəsi yoxdur.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full text-left text-[15px]">
              <thead className="text-[13px] font-medium text-[#6e6e73]">
                <tr>
                  <th className="px-2 py-2 font-medium">Tarix</th>
                  <th className="px-2 py-2 font-medium">İmtahan</th>
                  <th className="px-2 py-2 font-medium">Kapsam</th>
                  <th className="px-2 py-2 font-medium">Bal</th>
                  <th className="px-2 py-2 font-medium">Faiz</th>
                  <th className="px-2 py-2 font-medium">Qrupdan fərq</th>
                  <th className="px-2 py-2 font-medium">Yer</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r) => (
                  <tr key={r.scan_result_id} className="border-t border-[rgb(60_60_67/0.12)]">
                    <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{formatDt(r.processed_at)}</td>
                    <td className="max-w-[200px] px-2 py-3 font-medium text-[#1d1d1f]">
                      <Link to={`/profil/imtahan/${r.exam_id}`} className="text-[#007aff]" title={r.exam_title}>
                        {r.exam_title}
                      </Link>
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{r.exam_scope_label}</td>
                    <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#1d1d1f]">
                      {r.score != null && r.max_score != null ? `${r.score} / ${r.max_score}` : "—"}
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#1d1d1f]">{formatPercent(r.percent)}</td>
                    <td className={`whitespace-nowrap px-2 py-3 tabular-nums ${deltaClass(r.vs_exam_average)}`}>
                      {r.vs_exam_average != null ? deltaLabel(r.vs_exam_average) : "—"}
                    </td>
                    <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#6e6e73]">{r.rank_in_exam ?? "—"}</td>
                    <td className="px-2 py-3">
                      <span className="rounded-full bg-[#e8e8ed] px-2.5 py-1 text-[12px] font-medium text-[#1d1d1f]">
                        {statusAz(r.status)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function InfoRow({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <li className={`${hig.row} flex min-h-11 items-center justify-between gap-4 px-4 py-2.5`}>
      <span className="shrink-0 text-[17px] text-[#1d1d1f]">{label}</span>
      <span className={`text-right text-[15px] text-[#6e6e73] ${mono ? "font-mono" : ""}`}>{value}</span>
    </li>
  );
}

function Stat({ title, value, sub }: { title: string; value: string; sub?: string }) {
  return (
    <div className={`${hig.card} px-3 py-4 sm:px-4`}>
      <p className="text-[13px] text-[#6e6e73]">{title}</p>
      <p className="mt-1 text-[22px] font-semibold tracking-tight tabular-nums text-[#1d1d1f] sm:text-[28px]">
        {value}
      </p>
      {sub ? <p className="mt-0.5 text-[12px] text-[#6e6e73]">{sub}</p> : null}
    </div>
  );
}
