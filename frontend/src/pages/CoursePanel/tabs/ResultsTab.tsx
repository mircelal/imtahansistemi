import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listCourseStudentResults } from "../../../api/courses";
import EmptyState from "../../../components/ui/EmptyState";
import { formatExamDt } from "../coursePanelUtils";
import CourseRatingPanel from "./CourseRatingPanel";

type Props = { courseId: number };

export default function ResultsTab({ courseId }: Props) {
  const q = useQuery({
    queryKey: ["course-student-results", courseId],
    queryFn: () => listCourseStudentResults(courseId),
  });

  const rows = q.data ?? [];

  return (
    <section className="space-y-4">
      <CourseRatingPanel courseId={courseId} />
      <div>
        <h2 className="text-lg font-semibold text-slate-900">Şagird nəticələri</h2>
        <p className="text-sm text-slate-600">
          Bu kursdan bilet almış şagirdlərin skan nəticələri — imtahanı admin yoxlasa da burada görünür. Cavabları
          skan panelində manual düzəldə bilərsiniz.
        </p>
      </div>

      {q.isLoading ? <p className="text-sm text-slate-600">Yüklənir…</p> : null}
      {q.isError ? <p className="text-sm text-red-600">Nəticələr yüklənmədi.</p> : null}

      {!q.isLoading && rows.length === 0 ? (
        <EmptyState title="Nəticə yoxdur" description="Hələ skan olunmuş şagird nəticəsi yoxdur." />
      ) : null}

      {rows.length > 0 ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs font-medium uppercase tracking-wide text-slate-500">
                <th className="px-4 py-3">Şagird</th>
                <th className="px-4 py-3">İmtahan</th>
                <th className="px-4 py-3">Bal</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Tarix</th>
                <th className="px-4 py-3 text-right">Əməliyyat</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.result_id} className="border-b border-slate-100 last:border-0">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{r.student_name ?? "—"}</div>
                    <div className="text-xs text-slate-500">{r.student_number ?? ""}</div>
                  </td>
                  <td className="px-4 py-3">
                    <div className="text-slate-900">{r.exam_title}</div>
                    {r.exam_is_platform ? (
                      <span className="text-xs text-slate-500">Platform</span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3 tabular-nums">{r.score != null ? r.score.toFixed(2) : "—"}</td>
                  <td className="px-4 py-3 text-slate-600">{r.status}</td>
                  <td className="px-4 py-3 text-slate-600">{formatExamDt(r.created_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      to={`/scan?exam=${r.exam_id}&session=${r.session_id}&result=${r.result_id}`}
                      className="font-medium text-brand hover:underline"
                    >
                      Düzəliş
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
