import { useState, type ReactNode } from "react";

export type ProblemLevel = "err" | "warn" | "info" | "action";

export type ProblemAction = { label: string; onClick: () => void; primary?: boolean };

export type Problem = {
  id: string;
  level: ProblemLevel;
  text: ReactNode;
  actions?: ProblemAction[];
};

const ORDER: Record<ProblemLevel, number> = { err: 0, action: 1, warn: 2, info: 3 };

const TONE: Record<ProblemLevel, { bar: string; dot: string; btn: string; label: string }> = {
  err: { bar: "bg-red-50 text-red-900 border-red-200", dot: "bg-red-500", btn: "border-red-300 hover:bg-red-100", label: "Xəta" },
  action: { bar: "bg-violet-50 text-violet-900 border-violet-200", dot: "bg-violet-500", btn: "border-violet-300 hover:bg-violet-100", label: "Qaralama" },
  warn: { bar: "bg-amber-50 text-amber-900 border-amber-200", dot: "bg-amber-500", btn: "border-amber-300 hover:bg-amber-100", label: "Xəbərdarlıq" },
  info: { bar: "bg-sky-50 text-sky-900 border-sky-200", dot: "bg-sky-500", btn: "border-sky-300 hover:bg-sky-100", label: "Məlumat" },
};

function Actions({ p }: { p: Problem }) {
  if (!p.actions?.length) return null;
  const tone = TONE[p.level];
  return (
    <span className="flex shrink-0 items-center gap-1.5">
      {p.actions.map((a) => (
        <button
          key={a.label}
          type="button"
          onClick={a.onClick}
          className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold transition ${
            a.primary ? "border-transparent bg-slate-900 text-white hover:bg-slate-700" : `bg-white ${tone.btn}`
          }`}
        >
          {a.label}
        </button>
      ))}
    </span>
  );
}

/**
 * Bütün xəbərdarlıqlar kanvasın üstündə TƏK nazik zolaqda: ən vacibi görünür, qalanları açılır.
 * Kanvas aşağı itilmir, scroll-un içində banner yığılmır.
 */
export default function ProblemsStrip({ problems }: { problems: Problem[] }) {
  const [open, setOpen] = useState(false);
  if (problems.length === 0) return null;
  const sorted = [...problems].sort((a, b) => ORDER[a.level] - ORDER[b.level]);
  const top = sorted[0];
  const rest = sorted.slice(1);
  const tone = TONE[top.level];
  return (
    <div className="shrink-0 border-b border-slate-200/80 bg-white/60 text-[12px]" role="region" aria-label="Problemlər">
      <div className={`flex items-center gap-2 border-l-4 px-3 py-1.5 ${tone.bar}`} style={{ borderLeftColor: "currentColor" }}>
        <span className={`h-2 w-2 shrink-0 rounded-full ${tone.dot}`} aria-hidden />
        <span className="min-w-0 flex-1 truncate" title={typeof top.text === "string" ? top.text : undefined}>
          {top.text}
        </span>
        <Actions p={top} />
        {rest.length > 0 ? (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="shrink-0 rounded-full border border-slate-300 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
          >
            {open ? "Gizlət" : `Problemlər +${rest.length}`}
          </button>
        ) : null}
      </div>
      {open
        ? rest.map((p) => (
            <div key={p.id} className={`flex items-start gap-2 border-t border-white/60 px-3 py-1.5 ${TONE[p.level].bar}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${TONE[p.level].dot}`} aria-hidden />
              <span className="min-w-0 flex-1 whitespace-pre-wrap">{p.text}</span>
              <Actions p={p} />
            </div>
          ))
        : null}
    </div>
  );
}
