import type { Exam } from "../../api/exams";

export type SessionExamKind =
  | "buraxilis_9"
  | "buraxilis_10_11"
  | "blok"
  | "monitorinq_4"
  | "monitorinq_6"
  | "serbest_1"
  | "serbest_2"
  | "serbest_3"
  | "serbest_4"
  /** @deprecated köhnə sessiyalar */
  | "serbest_1_8";

export const SESSION_EXAM_KIND_LABEL: Record<SessionExamKind, string> = {
  buraxilis_9: "9-buraxılış",
  buraxilis_10_11: "10-11 buraxılış",
  blok: "BLOK",
  monitorinq_4: "4-monitorinq",
  monitorinq_6: "6-monitorinq",
  serbest_1: "Sərbəst-1",
  serbest_2: "Sərbəst-2",
  serbest_3: "Sərbəst-3",
  serbest_4: "Sərbəst-4",
  serbest_1_8: "Sərbəst imtahan",
};

const KIND_ORDER: SessionExamKind[] = [
  "buraxilis_9",
  "buraxilis_10_11",
  "blok",
  "monitorinq_4",
  "monitorinq_6",
  "serbest_1",
  "serbest_2",
  "serbest_3",
  "serbest_4",
  "serbest_1_8",
];

function scoringMode(ex: Exam): string {
  const gp = ex.grading_policy || {};
  return String(gp.session_scoring_mode || gp.scoring_mode || "").toLowerCase();
}

function isSerbestKind(kind: SessionExamKind): boolean {
  return (
    kind === "serbest_1" ||
    kind === "serbest_2" ||
    kind === "serbest_3" ||
    kind === "serbest_4" ||
    kind === "serbest_1_8"
  );
}

/** Uşaq imtahanı hansı növ qrupuna düşür. */
export function kindForExam(ex: Exam): SessionExamKind {
  const cat = (ex.exam_category || "").toLowerCase();
  const g = ex.grade_level;
  const mode = scoringMode(ex);
  const title = ex.title || "";

  if (cat === "blok") return "blok";
  if (mode === "monitorinq_4" || mode === "monitorinq_iv") return "monitorinq_4";
  if (mode === "monitorinq_6" || mode === "monitorinq_vi") return "monitorinq_6";
  if (title.includes("Sərbəst-1") || title.includes("Sərbəst 1")) return "serbest_1";
  if (title.includes("Sərbəst-2") || title.includes("Sərbəst 2")) return "serbest_2";
  if (title.includes("Sərbəst-3") || title.includes("Sərbəst 3")) return "serbest_3";
  if (title.includes("Sərbəst-4") || title.includes("Sərbəst 4")) return "serbest_4";
  if (title.includes("1-8 sərbəst") || title.includes("Sərbəst imtahan")) return "serbest_1_8";
  if (cat === "buraxilis" || mode === "buraxilis") {
    if (g === 9) return "buraxilis_9";
    if (g === 10 || g === 11) return "buraxilis_10_11";
  }
  if (g === 9 && cat !== "blok") return "buraxilis_9";
  if ((g === 10 || g === 11) && cat !== "blok") return "buraxilis_10_11";
  if (g === 4) return "monitorinq_4";
  if (g === 6) return "monitorinq_6";
  return "serbest_1";
}

/** Struktur növ: açar/format avtomatik yol. Sərbəst: əl ilə redaktə. */
export function kindIsStructured(kind: SessionExamKind): boolean {
  return !isSerbestKind(kind);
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

export function nextSessionExamInOrder(
  children: Exam[],
  currentExamId: number,
): { exam: Exam; currentLabel: string; nextLabel: string } | null {
  const groups = groupChildrenByKind(children);
  const flat: { exam: Exam; kind: SessionExamKind; groupSize: number }[] = [];
  for (const g of groups) {
    for (const item of g.items) {
      flat.push({ exam: item, kind: g.kind, groupSize: g.items.length });
    }
  }
  const idx = flat.findIndex((x) => x.exam.id === currentExamId);
  if (idx < 0 || idx >= flat.length - 1) return null;
  const cur = flat[idx]!;
  const next = flat[idx + 1]!;
  const currentLabel =
    cur.groupSize > 1
      ? `${SESSION_EXAM_KIND_LABEL[cur.kind]} · ${childPillLabel(cur.exam)}`
      : SESSION_EXAM_KIND_LABEL[cur.kind];
  const nextLabel =
    cur.kind === next.kind
      ? childPillLabel(next.exam)
      : next.groupSize > 1
        ? `${SESSION_EXAM_KIND_LABEL[next.kind]} · ${childPillLabel(next.exam)}`
        : SESSION_EXAM_KIND_LABEL[next.kind];
  return { exam: next.exam, currentLabel, nextLabel };
}
