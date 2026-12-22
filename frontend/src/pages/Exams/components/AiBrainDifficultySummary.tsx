import { useQuery } from "@tanstack/react-query";
import {
  BLOOM_LABELS,
  SECTOR_LABELS,
  difficultyTone,
  getDifficultySummary,
  subjectLabel,
  type DifficultyRow,
} from "../../../api/aiBrainBooks";

function cellTitle(r: DifficultyRow) {
  const bloom = r.bloom.map((n, i) => `${BLOOM_LABELS[i]}: ${n}`).join(", ");
  return [
    `${r.books} kitab, ${r.topics} mövzu`,
    r.bloom_avg != null ? `Bloom orta: ${r.bloom_avg}` : null,
    r.steps_avg != null ? `Həll addımı orta: ${r.steps_avg}` : null,
    r.sentence_len != null ? `Cümlə uzunluğu: ${r.sentence_len} söz` : null,
    r.concept_density != null ? `Anlayış sıxlığı: ${r.concept_density} / 1000 söz` : null,
    `Tapşırıqlar — ${bloom}`,
  ]
    .filter(Boolean)
    .join("\n");
}

export default function AiBrainDifficultySummary({ refreshKey }: { refreshKey: string }) {
  const q = useQuery({ queryKey: ["ai-brain-difficulty", refreshKey], queryFn: getDifficultySummary });
  const rows = q.data ?? [];
  if (!rows.length) return null;

  const grades = [...new Set(rows.map((r) => r.grade_level ?? 0))].sort((a, b) => a - b);
  const lines = [...new Set(rows.map((r) => `${r.sector}:${r.subject}`))];

  return (
    <div className="space-y-2 rounded-[14px] bg-white p-4 shadow-sm ring-1 ring-slate-200/70">
      <div>
        <p className="text-[15px] font-semibold text-[#1d1d1f]">Dərsliklərin çətinliyi</p>
        <p className="mt-0.5 text-[12px] text-[#6e6e73]">
          0–100 bal: mətnin ağırlığı (cümlə və söz uzunluğu), yeni anlayışların sıxlığı, tapşırıqların Bloom səviyyəsi və həll
          addımlarının sayı. Xananın üzərinə gəlib təfərrüata baxın.
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="text-left text-[12px] text-[#6e6e73]">
              <th className="py-1 pr-3 font-medium">Fənn</th>
              {grades.map((g) => (
                <th key={g} className="px-1 py-1 text-center font-medium">{g || "?"}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {lines.map((key) => {
              const [sector, subject] = key.split(":") as [DifficultyRow["sector"], DifficultyRow["subject"]];
              return (
                <tr key={key} className="border-t border-slate-100">
                  <td className="py-1.5 pr-3 text-[#1d1d1f]">
                    {subjectLabel(subject, sector)} <span className="text-[11px] text-[#6e6e73]">{SECTOR_LABELS[sector]}</span>
                  </td>
                  {grades.map((g) => {
                    const r = rows.find((x) => x.sector === sector && x.subject === subject && (x.grade_level ?? 0) === g);
                    if (!r) return <td key={g} className="px-1 py-1.5 text-center text-[#c7c7cc]">—</td>;
                    const tone = difficultyTone(r.difficulty);
                    return (
                      <td key={g} className="px-1 py-1.5 text-center">
                        <span title={cellTitle(r)} className={`inline-block min-w-9 cursor-help rounded-md px-1.5 py-0.5 font-semibold ${tone.cls}`}>
                          {Math.round(r.difficulty)}
                        </span>
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
