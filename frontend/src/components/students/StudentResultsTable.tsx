import type { StudentResultRow } from "../../api/studentPortal";
import { formatDateTime } from "../../utils/dateFormat";

function formatDt(iso: string | null | undefined) {
  return formatDateTime(iso);
}

function statusAz(status: string) {
  const map: Record<string, string> = {
    ok: "Hesablanıb",
    manual_review: "Manual yoxlama",
    error: "Xəta"
  };
  return map[status.toLowerCase()] ?? status;
}

type Props = {
  results: StudentResultRow[];
  compact?: boolean;
};

export default function StudentResultsTable({ results, compact }: Props) {
  if (results.length === 0) {
    return <p className="py-6 text-center text-sm text-slate-500">Nəticə yoxdur.</p>;
  }

  return (
    <div className="overflow-x-auto rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <table className="min-w-full text-left text-[15px]">
        <thead className="text-[13px] font-medium text-[#6e6e73]">
          <tr className="border-y border-[#f2f2f7]">
            <th className="px-4 py-2.5 font-medium">Tarix</th>
            <th className="px-4 py-2.5 font-medium">İmtahan</th>
            {!compact ? <th className="px-4 py-2.5 font-medium">Kapsam</th> : null}
            <th className="px-4 py-2.5 font-medium">Bal</th>
            <th className="px-4 py-2.5 font-medium">Faiz</th>
            {!compact ? <th className="px-4 py-2.5 font-medium">Status</th> : null}
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.scan_result_id} className="border-b border-[#f2f2f7] last:border-0 hover:bg-[#f2f2f7]/70">
              <td className="whitespace-nowrap px-4 py-3 text-[#6e6e73]">{formatDt(r.processed_at)}</td>
              <td className="max-w-[200px] truncate px-4 py-3 font-medium text-[#1d1d1f]">{r.exam_title}</td>
              {!compact ? <td className="px-4 py-3 text-[#6e6e73]">{r.exam_scope_label}</td> : null}
              <td className="whitespace-nowrap px-4 py-3 tabular-nums">
                {r.score != null && r.max_score != null ? `${r.score} / ${r.max_score}` : "—"}
              </td>
              <td className="whitespace-nowrap px-4 py-3 tabular-nums font-medium text-[#1d1d1f]">
                {r.percent != null ? `${r.percent}%` : "—"}
              </td>
              {!compact ? (
                <td className="px-4 py-3">
                  <span className="rounded-full bg-[#e8e8ed] px-2 py-0.5 text-[12px] font-medium text-[#6e6e73]">
                    {statusAz(r.status)}
                  </span>
                </td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
