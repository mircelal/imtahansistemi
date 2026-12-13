/** grading_config.booklet_sections — kart/qayda ilə eyni sual ardıcıllığı. */

export type BookletSection = {
  subject_code: string;
  title: string;
  from_q: number;
  to_q: number;
  qtype: string;
  parts?: number;
  choices?: number;
};

export function bookletSectionsFromConfig(gradingConfig: unknown): BookletSection[] {
  if (!gradingConfig || typeof gradingConfig !== "object") return [];
  const raw = (gradingConfig as { booklet_sections?: unknown }).booklet_sections;
  if (!Array.isArray(raw)) return [];
  const out: BookletSection[] = [];
  for (const row of raw) {
    if (!row || typeof row !== "object") continue;
    const rec = row as Record<string, unknown>;
    const fromQ = Number(rec.from_q);
    const toQ = Number(rec.to_q);
    if (!Number.isFinite(fromQ) || !Number.isFinite(toQ) || toQ < fromQ) continue;
    const sec: BookletSection = {
      subject_code: String(rec.subject_code || ""),
      title: String(rec.title || ""),
      from_q: fromQ,
      to_q: toQ,
      qtype: String(rec.qtype || "mcq"),
    };
    if (sec.qtype === "choice_group") {
      const parts = Math.floor(Number(rec.parts));
      const choices = Math.floor(Number(rec.choices));
      if (Number.isFinite(parts) && parts >= 1) sec.parts = parts;
      if (Number.isFinite(choices) && choices >= 2) sec.choices = choices;
    }
    out.push(sec);
  }
  out.sort((a, b) => a.from_q - b.from_q);
  return out;
}

export function qtypeForQuestion(n: number, sections: BookletSection[], questionQtype?: string): string {
  const hit = sections.find((s) => n >= s.from_q && n <= s.to_q);
  // Kitabça bölməsi əsasdır: uyğunluq sualı DB-də grid_in kimi saxlana bilər.
  if (hit?.qtype === "choice_group" || hit?.qtype === "essay" || hit?.qtype === "grid_in") {
    return hit.qtype;
  }
  if (questionQtype === "essay" || questionQtype === "grid_in" || questionQtype === "tf") {
    return questionQtype;
  }
  return hit?.qtype || questionQtype || "mcq";
}

export function kindLabel(qtype: string): string {
  if (qtype === "essay") return "yazılı";
  if (qtype === "grid_in") return "rəqəm";
  if (qtype === "choice_group") return "uyğunluq";
  if (qtype === "tf") return "doğru/yanlış";
  return "qapalı";
}
