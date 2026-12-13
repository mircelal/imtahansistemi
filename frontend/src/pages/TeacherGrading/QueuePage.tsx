import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchGradingQueue } from "../../api/essayGrading";
import PageHeader from "../../components/ui/PageHeader";
import { formatDateTime } from "../../utils/dateFormat";

function statusLabel(s: string) {
  switch (s) {
    case "awaiting_assignment":
      return "Təyin gözləyir";
    case "in_review":
      return "Yoxlanır";
    case "submitted":
      return "Göndərilib";
    default:
      return s;
  }
}

export default function TeacherGradingQueuePage({ done = false }: { done?: boolean }) {
  const q = useQuery({
    queryKey: ["grading-queue", done ? "done" : "active"],
    queryFn: () => fetchGradingQueue(done ? "done" : "active"),
    refetchInterval: 15000
  });

  const rows = q.data ?? [];

  return (
    <div className="page-container space-y-6">
      <PageHeader
        title={done ? "Yekunlaşmış yoxlamalar" : "Açıq sual yoxlaması"}
        subtitle={
          done
            ? "Nəticələri göndərilmiş imtahanlar. Düzəliş üçün administrator yoxlamanı aça bilər."
            : "Sizə təyin olunmuş imtahanların açıq suallarını yoxlayın, bal və rəy yazın, sonra nəticələri göndərin."
        }
        action={
          <div className="flex gap-2">
            <Link
              to="/yoxlama"
              className={`rounded-lg px-3 py-2 text-sm font-medium ${
                done ? "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50" : "bg-slate-900 text-white"
              }`}
            >
              Aktiv
            </Link>
            <Link
              to="/yoxlama/yekun"
              className={`rounded-lg px-3 py-2 text-sm font-medium ${
                done ? "bg-slate-900 text-white" : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
              }`}
            >
              Yekunlaşmış
            </Link>
          </div>
        }
      />

      {q.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-36 animate-pulse rounded-2xl bg-slate-100" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white px-5 py-10 text-center text-sm text-slate-600">
          {done ? "Yekunlaşmış imtahan yoxdur." : "Aktiv yoxlama növbəsi boşdur."}
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {rows.map((exam) => {
            const total = exam.counts.total;
            const graded = exam.counts.graded;
            const pct = total > 0 ? Math.round((100 * graded) / total) : 0;
            return (
              <Link
                key={exam.exam_id}
                to={`/yoxlama/${exam.exam_id}`}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-teal-300 hover:shadow-md"
              >
                <div className="flex items-start justify-between gap-2">
                  <h2 className="text-base font-semibold tracking-tight text-slate-900">{exam.title}</h2>
                  <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                    {statusLabel(exam.essay_grading_status)}
                  </span>
                </div>
                <p className="mt-2 text-sm text-slate-600">
                  {graded} / {total} cavab yoxlanılıb
                  {exam.counts.pending > 0 ? ` · ${exam.counts.pending} gözləyir` : ""}
                </p>
                <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-teal-600" style={{ width: `${pct}%` }} />
                </div>
                {exam.assigned_at ? (
                  <p className="mt-2 text-[11px] text-slate-500">Təyin: {formatDateTime(exam.assigned_at)}</p>
                ) : null}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
