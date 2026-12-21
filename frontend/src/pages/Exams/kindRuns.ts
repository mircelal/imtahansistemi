export type KindRun = {
  from_q: number;
  to_q: number;
  qtype: "mcq" | "choice_group" | "grid_in" | "essay" | "tf";
  /** Uyğunluq: bənd sayı (susmaya görə 4) */
  parts?: number;
  /** Uyğunluq: hər bənddə variant sayı — 2 = A/B, 4 = A–D */
  choices?: number;
  /** Yazılı: cavab kartı qutusu sətir sayı (1–40) */
  lines?: number;
  /** Rəqəm 0–9: neçə kod sətri (hər sətir bir rəqəm). 1 = hazır kartın tək sütunu */
  rows?: number;
};

export const KIND_OPTIONS: { value: KindRun["qtype"]; label: string }[] = [
  { value: "mcq", label: "Qapalı · A–E" },
  { value: "choice_group", label: "Uyğunluq" },
  { value: "grid_in", label: "Rəqəm · 0–9" },
  { value: "essay", label: "Yazılı" },
];

type Range = {
  code?: string;
  from_q: number;
  to_q: number;
  qtype?: string;
  parts?: number;
  choices?: number;
  lines?: number;
  rows?: number;
};

function asKind(raw: string): KindRun["qtype"] {
  const kind = raw.trim().toLowerCase().replace("-", "_");
  if (kind === "grid_in" || kind === "essay" || kind === "tf" || kind === "choice_group") return kind;
  return "mcq";
}

function clampParts(raw: unknown, fallback = 4): number {
  const n = Math.floor(Number(raw));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(12, n));
}

function clampChoices(raw: unknown, fallback = 2): number {
  const n = Math.floor(Number(raw));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(2, Math.min(5, n));
}

function clampRows(raw: unknown, fallback = 1): number {
  const n = Math.floor(Number(raw));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(8, n));
}

function clampLines(raw: unknown, fallback = 9): number {
  const n = Math.floor(Number(raw));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(40, n));
}

export function essayLines(run: { lines?: number } | undefined): number {
  return clampLines(run?.lines, 9);
}

export function gridInRows(run: { rows?: number } | undefined): number {
  return clampRows(run?.rows, 1);
}

export function choiceGroupParts(run: { parts?: number } | undefined): number {
  return clampParts(run?.parts, 4);
}

export function choiceGroupChoices(run: { choices?: number } | undefined): number {
  return clampChoices(run?.choices, 2);
}

export function collapseKindRuns(sections: Range[]): KindRun[] {
  type Cell = { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number; rows?: number };
  const byQ = new Map<number, Cell>();
  for (const row of sections) {
    const from = Math.floor(Number(row.from_q));
    const to = Math.floor(Number(row.to_q));
    if (!Number.isFinite(from) || !Number.isFinite(to) || to < from || from < 1) continue;
    const kind = asKind(String(row.qtype || "mcq"));
    const cell: Cell = { qtype: kind };
    if (kind === "choice_group") {
      cell.parts = clampParts(row.parts, 4);
      cell.choices = clampChoices(row.choices, 2);
    }
    if (kind === "essay") {
      cell.lines = clampLines(row.lines, 9);
    }
    if (kind === "grid_in") {
      cell.rows = clampRows(row.rows, 1);
    }
    for (let n = from; n <= to; n += 1) byQ.set(n, cell);
  }
  return collapseMap(byQ);
}

function collapseMap(
  byQ: Map<number, { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number; rows?: number }>,
): KindRun[] {
  const runs: KindRun[] = [];
  for (const n of [...byQ.keys()].sort((a, b) => a - b)) {
    const cell = byQ.get(n)!;
    const last = runs[runs.length - 1];
    const sameMeta =
      last &&
      last.qtype === cell.qtype &&
      last.to_q + 1 === n &&
      (cell.qtype !== "choice_group" ||
        (choiceGroupParts(last) === (cell.parts ?? 4) && choiceGroupChoices(last) === (cell.choices ?? 2))) &&
      (cell.qtype !== "essay" || essayLines(last) === (cell.lines ?? 9)) &&
      (cell.qtype !== "grid_in" || gridInRows(last) === (cell.rows ?? 1));
    if (sameMeta && last) {
      last.to_q = n;
      continue;
    }
    const next: KindRun = { from_q: n, to_q: n, qtype: cell.qtype };
    if (cell.qtype === "choice_group") {
      next.parts = cell.parts ?? 4;
      next.choices = cell.choices ?? 2;
    }
    if (cell.qtype === "essay") {
      next.lines = cell.lines ?? 9;
    }
    if (cell.qtype === "grid_in") {
      next.rows = cell.rows ?? 1;
    }
    runs.push(next);
  }
  return runs;
}

export function questionMapBySubject(oldRanges: Range[], newRanges: Range[]): Map<number, number> | null {
  const group = (rows: Range[]) => {
    const grouped = new Map<string, number[]>();
    for (const row of [...rows].sort((a, b) => a.from_q - b.from_q)) {
      const code = String(row.code || "").trim();
      if (!code) continue;
      const list = grouped.get(code) ?? [];
      for (let n = row.from_q; n <= row.to_q; n += 1) list.push(n);
      grouped.set(code, list);
    }
    return grouped;
  };
  const oldGrouped = group(oldRanges);
  const newGrouped = group(newRanges);
  const mapping = new Map<number, number>();
  const codes = new Set([...oldGrouped.keys(), ...newGrouped.keys()]);
  for (const code of codes) {
    const oldNums = oldGrouped.get(code) ?? [];
    const newNums = newGrouped.get(code) ?? [];
    if (oldNums.length !== newNums.length) return null;
    oldNums.forEach((n, i) => mapping.set(n, newNums[i]));
  }
  return mapping;
}

export function remapKindRuns(runs: KindRun[], mapping: Map<number, number>): KindRun[] {
  const byQ = new Map<number, { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number }>();
  for (const run of runs) {
    for (let n = run.from_q; n <= run.to_q; n += 1) {
      const cell: { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number } = {
        qtype: run.qtype,
      };
      if (run.qtype === "choice_group") {
        cell.parts = choiceGroupParts(run);
        cell.choices = choiceGroupChoices(run);
      }
      if (run.qtype === "essay") {
        cell.lines = essayLines(run);
      }
      byQ.set(mapping.get(n) ?? n, cell);
    }
  }
  return collapseMap(byQ);
}

/** Çatışmayan sualları qapalı (mcq) ilə doldurur; artıqları kəsir. */
export function ensureKindRunCoverage(runs: KindRun[], questionCount: number): KindRun[] {
  const qc = Math.max(0, Math.floor(Number(questionCount) || 0));
  if (qc < 1) return [];
  const byQ = new Map<number, { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number }>();
  for (const run of runs) {
    for (let n = run.from_q; n <= run.to_q; n += 1) {
      if (n < 1 || n > qc) continue;
      const cell: { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number } = {
        qtype: run.qtype,
      };
      if (run.qtype === "choice_group") {
        cell.parts = choiceGroupParts(run);
        cell.choices = choiceGroupChoices(run);
      }
      if (run.qtype === "essay") {
        cell.lines = essayLines(run);
      }
      byQ.set(n, cell);
    }
  }
  for (let n = 1; n <= qc; n += 1) {
    if (!byQ.has(n)) byQ.set(n, { qtype: "mcq" });
  }
  return collapseMap(byQ);
}

export function kindRunCoverageError(runs: KindRun[], questionCount: number): string | null {
  if (questionCount < 1 || runs.length === 0) return null;
  const seen = new Set<number>();
  for (const run of runs) {
    if (run.to_q < run.from_q || run.from_q < 1) return "Aralıq yanlışdır";
    for (let n = run.from_q; n <= run.to_q; n += 1) {
      if (seen.has(n)) return `Sual ${n} təkrarlanır`;
      seen.add(n);
    }
  }
  const missing: number[] = [];
  for (let n = 1; n <= questionCount; n += 1) {
    if (!seen.has(n)) missing.push(n);
  }
  const extra = [...seen].filter((n) => n > questionCount);
  if (!missing.length && !extra.length) return null;
  const parts = ["Bütün suallar bir dəfə seçilməlidir"];
  if (missing.length) parts.push(`çatışmayan ${missing.slice(0, 6).join(", ")}`);
  if (extra.length) parts.push(`artıq ${extra.slice(0, 6).join(", ")}`);
  return parts.join(" · ");
}

/** Tək sual üçün yazılı zona sətir sayını dəyiş (cavab açarı / AKO). */
export function setEssayLinesForQuestion(
  runs: KindRun[],
  questionNumber: number,
  lines: number,
  opts?: { forceEssay?: boolean },
): KindRun[] {
  const qn = Math.floor(Number(questionNumber));
  if (!Number.isFinite(qn) || qn < 1) return runs;
  const nextLines = clampLines(lines, 9);
  const byQ = new Map<number, { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number }>();
  for (const run of runs) {
    for (let n = run.from_q; n <= run.to_q; n += 1) {
      const cell: { qtype: KindRun["qtype"]; parts?: number; choices?: number; lines?: number } = {
        qtype: run.qtype,
      };
      if (run.qtype === "choice_group") {
        cell.parts = choiceGroupParts(run);
        cell.choices = choiceGroupChoices(run);
      }
      if (run.qtype === "essay") {
        cell.lines = essayLines(run);
      }
      byQ.set(n, cell);
    }
  }
  const prev = byQ.get(qn);
  if (prev?.qtype === "essay") {
    byQ.set(qn, { ...prev, lines: nextLines });
  } else if (opts?.forceEssay) {
    // Cavab açarında yazılı kimi göstərilən sual — ölçünü tipə yaz.
    byQ.set(qn, { qtype: "essay", lines: nextLines });
  } else {
    return runs;
  }
  return collapseMap(byQ);
}

/** Bir neçə düzgün variantı ola bilən qapalı suallar (qaydada `multi: true`). */
export function multiSelectQuestions(gc: unknown): Set<number> {
  const out = new Set<number>();
  const runs = (gc as { kind_runs?: unknown } | null | undefined)?.kind_runs;
  if (!Array.isArray(runs)) return out;
  for (const run of runs as { from_q?: unknown; to_q?: unknown; qtype?: unknown; multi?: unknown }[]) {
    if (run?.qtype !== "mcq" || !run.multi) continue;
    const from = Math.floor(Number(run.from_q));
    const to = Math.floor(Number(run.to_q));
    for (let n = from; n <= to; n += 1) out.add(n);
  }
  return out;
}

/** Kitabça bölməsindən və ya tip aralığından uyğunluq ölçüsü. */
export function choiceMetaForQuestion(
  n: number,
  runs: KindRun[],
  sections: { from_q: number; to_q: number; qtype?: string; parts?: number; choices?: number }[],
): { parts: number; choices: number } {
  const run = runs.find((row) => n >= row.from_q && n <= row.to_q && row.qtype === "choice_group");
  if (run) return { parts: choiceGroupParts(run), choices: choiceGroupChoices(run) };
  const sec = sections.find((row) => n >= row.from_q && n <= row.to_q && row.qtype === "choice_group");
  if (sec) return { parts: clampParts(sec.parts, 4), choices: clampChoices(sec.choices, 2) };
  return { parts: 4, choices: 2 };
}
