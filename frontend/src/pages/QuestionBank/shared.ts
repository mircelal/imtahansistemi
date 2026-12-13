export type McqState = { choices: { key: string; html: string }[]; correct_key: string };

export const inputClass =
  "mt-1 w-full min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3.5 text-[15px] text-[#1d1d1f] outline-none placeholder:text-[#8e8e93] focus:ring-4 focus:ring-[#007aff]/20";

export const labelClass = "block text-[13px] font-medium text-[#6e6e73]";

export const detailsSummary =
  "flex min-h-11 cursor-pointer list-none items-center justify-between px-4 text-[17px] font-medium text-[#1d1d1f] [&::-webkit-details-marker]:hidden";

export const diffLabels: Record<string, string> = {
  easy: "Asan",
  medium: "Orta",
  hard: "Çətin"
};

export function qtypeLabel(t: string): string {
  if (t === "mcq") return "ÇS";
  if (t === "grid_in") return "Grid";
  if (t === "essay") return "Essay";
  return "D/Y";
}

export function defaultMcq(): McqState {
  return {
    choices: ["A", "B", "C", "D"].map((k) => ({ key: k, html: "<p></p>" })),
    correct_key: "A"
  };
}

export function parseMcqFromApi(raw: unknown): McqState {
  const d = defaultMcq();
  if (!raw || typeof raw !== "object") return d;
  const o = raw as Record<string, unknown>;
  const choicesRaw = o.choices;
  if (!Array.isArray(choicesRaw) || choicesRaw.length < 2) return d;
  const choices: { key: string; html: string }[] = [];
  for (const c of choicesRaw) {
    if (!c || typeof c !== "object") continue;
    const row = c as Record<string, unknown>;
    const key = String(row.key ?? "").trim().toUpperCase().slice(0, 8);
    const html = String(row.html ?? "<p></p>");
    if (key) choices.push({ key, html });
  }
  if (choices.length < 2) return d;
  let correct_key = String(o.correct_key ?? "").trim().toUpperCase().slice(0, 8);
  if (!choices.some((c) => c.key === correct_key)) correct_key = choices[0]!.key;
  return { choices, correct_key };
}

export function parseTfFromApi(raw: unknown): "T" | "F" {
  if (!raw || typeof raw !== "object") return "T";
  const ck = String((raw as Record<string, unknown>).correct_key ?? "T").toUpperCase();
  return ck === "F" ? "F" : "T";
}

export function nextChoiceKey(existing: string[]): string {
  const used = new Set(existing);
  for (let i = 0; i < 26; i++) {
    const cand = String.fromCharCode(65 + i);
    if (!used.has(cand)) return cand;
  }
  return `V${existing.length + 1}`;
}
