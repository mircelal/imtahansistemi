import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { fetchStudentExamDetail } from "../../api/studentPortal";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";
import { deltaClass, deltaLabel, formatDt, formatPercent, statusAz } from "./studentFormat";

export default function StudentExamDetailPage() {
  const { examId } = useParams<{ examId: string }>();
  const id = Number(examId);

  const q = useQuery({
    queryKey: ["me-student-exam", id],
    queryFn: () => fetchStudentExamDetail(id),
    enabled: id > 0
  });

  if (q.isLoading) {
    return (
      <div className="page-container space-y-6 pb-10">
        <div className="h-9 w-56 animate-pulse rounded-lg bg-[#e8e8ed]" />
        <div className="h-4 w-40 animate-pulse rounded bg-[#e8e8ed]" />
        <div className="h-36 animate-pulse rounded-[20px] bg-[#e8e8ed]" />
        <div className="h-48 animate-pulse rounded-[12px] bg-[#e8e8ed]" />
      </div>
    );
  }

  if (q.isError || !q.data) {
    return (
      <div className="page-container-narrow">
        <div className={`${hig.card} p-6`}>
          <h1 className="text-[20px] font-semibold text-[#1d1d1f]">İmtahan tapılmadı</h1>
          <p className="mt-2 text-[15px] text-[#6e6e73]">
            Bu imtahan üzrə nəticə yoxdur və ya giriş icazəniz yoxdur.
          </p>
          <Link to="/profil" className="mt-4 inline-block text-[15px] font-medium text-[#007aff]">
            Profilə qayıt
          </Link>
        </div>
      </div>
    );
  }

  const d = q.data;
  const headline = d.best_percent ?? d.latest_percent;

  return (
    <div className="page-container pb-10">
      <PageHeader
        title={d.exam_title}
        subtitle={d.exam_scope_label}
        action={
          <Link to="/profil" className="text-[15px] font-medium text-[#007aff]">
            Profil
          </Link>
        }
      />

      <section className={`${hig.card} p-6`}>
        <p className="text-[13px] text-[#6e6e73]">Ən yaxşı nəticə</p>
        <p className="mt-2 text-[48px] font-semibold leading-none tracking-tight tabular-nums text-[#1d1d1f]">
          {formatPercent(headline)}
        </p>
        {d.latest_percent != null && d.best_percent != null && d.latest_percent !== d.best_percent ? (
          <p className="mt-3 text-[15px] text-[#6e6e73]">Son cəhd: {formatPercent(d.latest_percent)}</p>
        ) : null}
      </section>

      <section>
        <h2 className="mb-2 px-1 text-[13px] font-semibold text-[#6e6e73]">Təfərrüatlar</h2>
        <ul className={hig.grouped}>
          <DetailRow label="Cəhdlər" value={String(d.attempt_count)} />
          <DetailRow label="Ən yaxşı" value={formatPercent(d.best_percent)} />
          <DetailRow label="Son" value={formatPercent(d.latest_percent)} />
          <DetailRow
            label="İnkişaf"
            value={deltaLabel(d.improvement_delta)}
            valueClass={deltaClass(d.improvement_delta)}
          />
          <DetailRow label="Qrup ortası" value={formatPercent(d.cohort_average_percent)} />
          <DetailRow label="Qrup medianı" value={formatPercent(d.cohort_median_percent)} />
          <DetailRow
            label="Yeriniz"
            value={d.rank && d.total_participants ? `${d.rank} / ${d.total_participants}` : "—"}
          />
          <DetailRow
            label="Percentil"
            value={d.percentile != null ? d.percentile.toFixed(0) : "—"}
          />
        </ul>
      </section>

      <section className={`${hig.card} p-5`}>
        <h2 className="text-[20px] font-semibold tracking-tight text-[#1d1d1f]">Bütün cəhdlər</h2>
        <p className="mt-0.5 text-[13px] text-[#6e6e73]">Hər skan üzrə bal, faiz və fənn bölgüsü</p>
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-[15px]">
            <thead className="text-[13px] font-medium text-[#6e6e73]">
              <tr>
                <th className="px-2 py-2 font-medium">Tarix</th>
                <th className="px-2 py-2 font-medium">Bal</th>
                <th className="px-2 py-2 font-medium">Faiz</th>
                <th className="px-2 py-2 font-medium">Status</th>
                <th className="px-2 py-2 font-medium">Fənnlər</th>
                <th className="px-2 py-2 font-medium">İzah</th>
              </tr>
            </thead>
            <tbody>
              {d.attempts.map((a) => (
                <tr key={a.scan_result_id} className="border-t border-[rgb(60_60_67/0.12)]">
                  <td className="whitespace-nowrap px-2 py-3 text-[#6e6e73]">{formatDt(a.processed_at)}</td>
                  <td className="whitespace-nowrap px-2 py-3 tabular-nums text-[#1d1d1f]">
                    {a.score != null && a.max_score != null ? `${a.score} / ${a.max_score}` : "—"}
                  </td>
                  <td className="whitespace-nowrap px-2 py-3 tabular-nums font-medium text-[#1d1d1f]">
                    {formatPercent(a.percent)}
                  </td>
                  <td className="px-2 py-3">
                    <span className="rounded-full bg-[#e8e8ed] px-2.5 py-1 text-[12px] font-medium text-[#1d1d1f]">
                      {statusAz(a.status)}
                    </span>
                  </td>
                  <td className="px-2 py-3 text-[13px] text-[#6e6e73]">
                    {a.subjects.length
                      ? a.subjects.map((s) => `${s.subject_name}: ${formatPercent(s.percent)}`).join(" · ")
                      : "—"}
                  </td>
                  <td className="px-2 py-3">
                    {a.status !== "pending_grading" && a.status !== "error" ? (
                      <Link
                        to={`/profil/imtahan/${d.exam_id}/cehd/${a.scan_result_id}`}
                        className="text-[13px] font-medium text-[#007aff]"
                      >
                        Cavablara bax
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function DetailRow({
  label,
  value,
  valueClass
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <li className={`${hig.row} flex min-h-11 items-center justify-between gap-3 px-4 py-2.5`}>
      <span className="text-[17px] text-[#1d1d1f]">{label}</span>
      <span className={`text-[17px] tabular-nums ${valueClass ?? "text-[#6e6e73]"}`}>{value}</span>
    </li>
  );
}
