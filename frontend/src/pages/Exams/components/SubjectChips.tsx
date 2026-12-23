import type { BookSector } from "../../../api/aiBrainBooks";
import { ALL_SUBJECTS, subjectName } from "../../../api/aiBrainSets";
import { examLabel } from "./examUiTokens";

export default function SubjectChips({
  value,
  sector,
  hint,
  onChange,
}: {
  value: string[];
  sector: BookSector;
  hint?: string;
  onChange: (v: string[]) => void;
}) {
  const toggle = (s: string) => onChange(value.includes(s) ? (value.length > 1 ? value.filter((x) => x !== s) : value) : [...value, s]);
  return (
    <div className="space-y-1.5">
      <p className={examLabel}>Fənlər{hint ? ` · ${hint}` : ""}</p>
      <div className="flex flex-wrap gap-1.5">
        {ALL_SUBJECTS.map((s) => {
          const on = value.includes(s);
          return (
            <button
              key={s}
              type="button"
              onClick={() => toggle(s)}
              className={`rounded-full px-3 py-1 text-[13px] ring-1 ${
                on ? "bg-[#007aff] font-semibold text-white ring-[#007aff]" : "bg-white text-[#3a3a3c] ring-slate-200 hover:bg-slate-50"
              }`}
            >
              {subjectName(s, sector)}
            </button>
          );
        })}
      </div>
    </div>
  );
}
