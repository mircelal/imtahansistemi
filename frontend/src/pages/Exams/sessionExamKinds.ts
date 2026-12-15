import type { Exam } from "../../api/exams";

export type SessionExamKind =
  | "buraxilis_9"
  | "buraxilis_10_11"
  | "blok"
  | "monitorinq_4"
  | "monitorinq_6"
  | "serbest_1_8";

export const SESSION_EXAM_KIND_LABEL: Record<SessionExamKind, string> = {
  buraxilis_9: "9-buraxılış",
  buraxilis_10_11: "10-11 buraxılış",
  blok: "BLOK",
  monitorinq_4: "4-monitorinq",
  monitorinq_6: "6-monitorinq",
  serbest_1_8: "Sərbəst imtahan",
};

const KIND_ORDER: SessionExamKind[] = [
  "buraxilis_9",
  "buraxilis_10_11",
  "blok",
  "monitorinq_4",
  "monitorinq_6",
  "serbest_1_8",
];

function scoringMode(ex: Exam): string {
  const gp = ex.grading_policy || {};
  return String(gp.session_scoring_mode || gp.scoring_mode || "").toLowerCase();
}

/** Uşaq imtahanı hansı növ qrupuna düşür. */
export function kindForExam(ex: Exam): SessionExamKind {
  const cat = (ex.exam_category || "").toLowerCase();
  const g = ex.grade_level;
  const mode = scoringMode(ex);

  if (cat === "blok") return "blok";
  if (mode === "monitorinq_4" || mode === "monitorinq_iv") return "monitorinq_4";
  if (mode === "monitorinq_6" || mode === "monitorinq_vi") return "monitorinq_6";
  if ((ex.title || "").includes("1-8 sərbəst") || (ex.title || "").includes("Sərbəst imtahan")) {
    return "serbest_1_8";
  }
  if (cat === "buraxilis" || mode === "buraxilis") {
    if (g === 9) return "buraxilis_9";
    if (g === 10 || g === 11) return "buraxilis_10_11";
  }
  if (g === 9 && cat !== "blok") return "buraxilis_9";
  if ((g === 10 || g === 11) && cat !== "blok") return "buraxilis_10_11";
  if (g === 4) return "monitorinq_4";
  if (g === 6) return "monitorinq_6";
  return "serbest_1_8";
}

/** Struktur növ: açar/format avtomatik yol. Sərbəst: əl ilə redaktə. */
export function kindIsStructured(kind: SessionExamKind): boolean {
  return kind !== "serbest_1_8";
}

export function groupChildrenByKind(children: Exam[]): { kind: SessionExamKind; items: Exam[] }[] {
  const map = new Map<SessionExamKind, Exam[]>();
  for (const ch of children) {
    const k = kindForExam(ch);
    const list = map.get(k) ?? [];
    list.push(ch);
    map.set(k, list);
  }
  return KIND_ORDER.filter((k) => map.has(k)).map((k) => ({
    kind: k,
    items: (map.get(k) ?? []).slice().sort((a, b) => {
      const ga = a.grade_level ?? 0;
      const gb = b.grade_level ?? 0;
      if (ga !== gb) return ga - gb;
      return (a.language_section || "").localeCompare(b.language_section || "");
    }),
  }));
}

export function childPillLabel(ch: Exam): string {
  const g = ch.grade_level;
  const lang = ch.language_section === "rus" ? "Rus" : "Az";
  return g != null ? `${g}-${lang}` : `#${ch.id}`;
}
