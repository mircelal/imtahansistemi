import { useMemo, useState } from "react";
import type { ReportOverviewExam } from "../../../api/reports";

type Props = {
  exams: ReportOverviewExam[];
  selectedId: number | null;
  onSelect: (examId: number) => void;
};

export default function ReportsExamPicker({ exams, selectedId, onSelect }: Props) {
  const [query, setQuery] = useState("");
  const showSearch = exams.length > 12;

  const sorted = useMemo(() => {
    return [...exams].sort((a, b) => {
      if (a.has_results !== b.has_results) return a.has_results ? -1 : 1;
      const ta = a.last_processed_at ? new Date(a.last_processed_at).getTime() : 0;
      const tb = b.last_processed_at ? new Date(b.last_processed_at).getTime() : 0;
      return tb - ta;
    });
  }, [exams]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return sorted;
    return sorted.filter(
      (e) =>
        e.title.toLowerCase().includes(q) ||
        (e.course_name?.toLowerCase().includes(q) ?? false) ||
        String(e.exam_id).includes(q)
    );
  }, [sorted, query]);

  const withResults = filtered.filter((e) => e.has_results);
  const withoutResults = filtered.filter((e) => !e.has_results);

  const optionLabel = (e: ReportOverviewExam) => {
    const course = e.course_name ? `${e.course_name} — ` : "";
    return `${course}${e.title}`;
  };

  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:gap-3" aria-label="İmtahan seçimi">
      {showSearch ? (
        <label className="min-w-0 flex-1 sm:max-w-[14rem]">
          <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">Axtar</span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ad və ya kurs…"
            className="min-h-11 w-full rounded-[12px] border-0 bg-white px-3 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)] outline-none placeholder:text-[#86868b] focus:ring-2 focus:ring-[#007aff]/30"
          />
        </label>
      ) : null}
      <label className="min-w-0 flex-1">
        <span className="mb-1 block text-[13px] font-medium text-[#6e6e73]">İmtahan</span>
        <select
          className="min-h-11 w-full rounded-[12px] border-0 bg-white px-3 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)] outline-none focus:ring-2 focus:ring-[#007aff]/30"
          value={selectedId ?? ""}
          onChange={(e) => {
            const id = Number(e.target.value);
            if (Number.isFinite(id) && id > 0) onSelect(id);
          }}
        >
          <option value="" disabled>
            Seçin…
          </option>
          {withResults.length > 0 ? (
            <optgroup label="Nəticəli">
              {withResults.map((e) => (
                <option key={e.exam_id} value={e.exam_id}>
                  {optionLabel(e)}
                </option>
              ))}
            </optgroup>
          ) : null}
          {withoutResults.length > 0 ? (
            <optgroup label="Skan gözləyən">
              {withoutResults.map((e) => (
                <option key={e.exam_id} value={e.exam_id}>
                  {optionLabel(e)}
                </option>
              ))}
            </optgroup>
          ) : null}
          {filtered.length === 0 ? <option disabled>Tapılmadı</option> : null}
        </select>
      </label>
    </div>
  );
}
