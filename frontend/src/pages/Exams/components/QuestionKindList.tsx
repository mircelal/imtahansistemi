import { ESSAY_BOX_SIZES, essaySizeIdFromLines } from "../essayBoxSizes";
import { KIND_OPTIONS, essayLines, kindRunCoverageError, type KindRun } from "../kindRuns";

type Props = {
  runs: KindRun[];
  questionCount: number;
  onChange: (runs: KindRun[]) => void;
  onSave?: () => void;
  savePending?: boolean;
};

export default function QuestionKindList({
  runs,
  questionCount,
  onChange,
  onSave,
  savePending = false,
}: Props) {
  const error = runs.length ? kindRunCoverageError(runs, questionCount) : null;

  function update(index: number, patch: Partial<KindRun>) {
    onChange(runs.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  if (runs.length === 0) {
    const maxQ = Math.max(1, questionCount || 1);
    return (
      <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">Sual tipi</p>
        <p className="mt-1 text-[12px] text-[#6e6e73]">
          Hələ aralıq yoxdur — standart qapalı və ya öz aralığınızı əlavə edin.
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            className="text-[12px] font-medium text-[#007aff]"
            onClick={() => onChange([{ from_q: 1, to_q: maxQ, qtype: "mcq" }])}
          >
            + Standart (1–{maxQ} qapalı)
          </button>
          <button
            type="button"
            className="text-[12px] font-medium text-[#007aff]"
            onClick={() => onChange([{ from_q: 1, to_q: 1, qtype: "mcq" }])}
          >
            + Aralıq
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-[14px] bg-[#f2f2f7]/80 px-3.5 py-3 ring-1 ring-slate-200/70">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">Sual tipi</p>
          <p className="mt-1 text-[12px] text-[#6e6e73]">
            Qapalı — bir hərf (A–E). Uyğunluq — kartdakı kimi 1 2 3 4 sütun × A/B (və ya A–D);
            hər bənd üçün bir hərf seçilir (məs. ABAA). Rəqəm — 0–9. Yazılı — esse.
          </p>
        </div>
        {onSave ? (
          <button
            type="button"
            className="inline-flex min-h-9 shrink-0 items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
            disabled={savePending || Boolean(error)}
            onClick={onSave}
          >
            {savePending ? "Saxlanır…" : "Tipləri saxla"}
          </button>
        ) : null}
      </div>
      <ul className="mt-2 space-y-1.5">
        {runs.map((row, index) => (
          <li key={`${row.from_q}-${row.to_q}-${index}`} className="flex items-center gap-2 rounded-[10px] bg-white px-2 py-1.5">
            <label className="flex items-center gap-1 text-[12px] text-[#6e6e73]">
              <span className="sr-only">Başlanğıc</span>
              <input
                className="w-12 rounded-md bg-[#f2f2f7] px-1.5 py-1 text-center font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                type="number"
                min={1}
                value={row.from_q}
                aria-label={`${index + 1}. aralığın başlanğıcı`}
                onChange={(e) => update(index, { from_q: Math.max(1, Number(e.target.value) || 1) })}
              />
              <span>–</span>
              <input
                className="w-12 rounded-md bg-[#f2f2f7] px-1.5 py-1 text-center font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                type="number"
                min={1}
                value={row.to_q}
                aria-label={`${index + 1}. aralığın sonu`}
                onChange={(e) => update(index, { to_q: Math.max(1, Number(e.target.value) || 1) })}
              />
            </label>
            <select
              className="min-w-0 flex-1 rounded-md bg-[#f2f2f7] px-2 py-1 text-[13px] font-medium text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
              value={row.qtype === "tf" ? "tf" : row.qtype}
              aria-label={`${row.from_q}–${row.to_q} tipi`}
              onChange={(e) => {
                const qtype = e.target.value as KindRun["qtype"];
                if (qtype === "choice_group") {
                  update(index, {
                    qtype,
                    parts: row.parts ?? 4,
                    choices: row.choices ?? 2,
                    lines: undefined,
                  });
                } else if (qtype === "essay") {
                  update(index, {
                    qtype,
                    parts: undefined,
                    choices: undefined,
                    lines: row.lines ?? 9,
                    rows: undefined,
                  });
                } else if (qtype === "grid_in") {
                  update(index, {
                    qtype,
                    parts: undefined,
                    choices: undefined,
                    lines: undefined,
                    rows: row.rows ?? 1,
                  });
                } else {
                  update(index, { qtype, parts: undefined, choices: undefined, lines: undefined, rows: undefined });
                }
              }}
            >
              {row.qtype === "tf" ? <option value="tf">Doğru/yanlış</option> : null}
              {KIND_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            {row.qtype === "choice_group" ? (
              <span className="flex shrink-0 items-center gap-1 text-[11px] text-[#6e6e73]">
                <input
                  className="w-9 rounded-md bg-[#f2f2f7] px-1 py-1 text-center font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                  type="number"
                  min={1}
                  max={12}
                  value={row.parts ?? 4}
                  aria-label={`${row.from_q}–${row.to_q} bənd sayı`}
                  title="Bənd sayı"
                  onChange={(e) => update(index, { parts: Math.max(1, Math.min(12, Number(e.target.value) || 4)) })}
                />
                ×
                <input
                  className="w-9 rounded-md bg-[#f2f2f7] px-1 py-1 text-center font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                  type="number"
                  min={2}
                  max={5}
                  value={row.choices ?? 2}
                  aria-label={`${row.from_q}–${row.to_q} variant sayı`}
                  title="Variant sayı (2=A/B, 4=A–D)"
                  onChange={(e) =>
                    update(index, { choices: Math.max(2, Math.min(5, Number(e.target.value) || 2)) })
                  }
                />
              </span>
            ) : null}
            {row.qtype === "grid_in" ? (
              <span className="flex shrink-0 items-center gap-1 text-[11px] text-[#6e6e73]">
                <input
                  className="w-9 rounded-md bg-[#f2f2f7] px-1 py-1 text-center font-mono text-[12px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                  type="number"
                  min={1}
                  max={8}
                  value={row.rows ?? 1}
                  aria-label={`${row.from_q}–${row.to_q} rəqəm sətiri`}
                  title="Hər sualda neçə 0–9 sətri"
                  onChange={(e) => update(index, { rows: Math.max(1, Math.min(8, Number(e.target.value) || 1)) })}
                />
                sətir
              </span>
            ) : null}
            {row.qtype === "essay" ? (
              <select
                className="w-[7.5rem] shrink-0 rounded-md bg-[#f2f2f7] px-1.5 py-1 text-[12px] font-medium text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
                value={essaySizeIdFromLines(essayLines(row)) ?? "custom"}
                aria-label={`${row.from_q}–${row.to_q} yazı qutusu ölçüsü`}
                title="Yazı kartı ölçüsü"
                onChange={(e) => {
                  const v = e.target.value;
                  const preset = ESSAY_BOX_SIZES.find((s) => s.id === v);
                  if (preset) update(index, { lines: preset.lines });
                }}
              >
                {ESSAY_BOX_SIZES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label} · {s.lines} sətir
                  </option>
                ))}
                {essaySizeIdFromLines(essayLines(row)) == null ? (
                  <option value="custom">{essayLines(row)} sətir</option>
                ) : null}
              </select>
            ) : null}
            <button
              type="button"
              className="px-1 text-[12px] text-rose-700"
              onClick={() => onChange(runs.filter((_, i) => i !== index))}
            >
              Sil
            </button>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="mt-2 text-[12px] font-medium text-[#007aff]"
        onClick={() =>
          onChange([...runs, { from_q: questionCount || 1, to_q: questionCount || 1, qtype: "essay", lines: 9 }])
        }
      >
        + Aralıq
      </button>
      {error ? <p className="mt-2 text-[12px] text-amber-800">{error}</p> : null}
    </div>
  );
}
