import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listCourseSheetAssignments } from "../../../api/courses";
import EmptyState from "../../../components/ui/EmptyState";

type Props = {
  courseId: number;
  canDesignSheets?: boolean;
};

export default function SheetsTab({ courseId, canDesignSheets = true }: Props) {
  const q = useQuery({
    queryKey: ["course-sheet-assignments", courseId],
    queryFn: () => listCourseSheetAssignments(courseId),
  });

  const rows = q.data ?? [];

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Cavab kartları</h2>
          <p className="text-sm text-slate-600">
            Administratorun təyin etdiyi hazır kartlar. Dizayn icazəsi bağlıdırsa yalnız yükləyə
            bilərsiniz.
          </p>
        </div>
        {canDesignSheets ? (
          <Link
            to={`/designer?course=${courseId}`}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-dark"
          >
            Dizaynerə keç
          </Link>
        ) : (
          <p className="text-sm text-slate-500">Dizayn icazəsi bağlıdır.</p>
        )}
      </div>

      {q.isLoading ? <p className="text-sm text-slate-600">Yüklənir…</p> : null}
      {q.isError ? <p className="text-sm text-red-600">Kartlar yüklənmədi.</p> : null}

      {!q.isLoading && rows.length === 0 ? (
        <EmptyState
          title="Təyin olunmuş kart yoxdur"
          description="Administrator kursa hazır preset və ya stok kart təyin edəndə burada görünəcək."
        />
      ) : null}

      {rows.length > 0 ? (
        <ul className="grid gap-3 md:grid-cols-2">
          {rows.map((r) => (
            <li key={r.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="font-semibold text-slate-900">
                {r.stock_name || r.preset_name || `Təyinat #${r.id}`}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {r.stock_id != null ? `Stok #${r.stock_id}` : null}
                {r.preset_id != null ? `Preset #${r.preset_id}` : null}
                {r.exam_title ? ` · ${r.exam_title}` : null}
              </p>
              {r.note ? <p className="mt-2 text-sm text-slate-600">{r.note}</p> : null}
              <div className="mt-3 flex flex-wrap gap-2">
                {r.preset_id != null ? (
                  <Link
                    to={`/designer?preset=${r.preset_id}&view=1`}
                    className="text-sm font-medium text-brand hover:underline"
                  >
                    Bax
                  </Link>
                ) : null}
                {r.stock_id != null ? (
                  <Link
                    to={`/designer?stock=${r.stock_id}&view=1`}
                    className="text-sm font-medium text-brand hover:underline"
                  >
                    Stoka bax
                  </Link>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
