/**
 * AI Beyni — imtahan növü şablonları.
 * Mənbə: backend exam_score_rules (DİM buraxılış/blok, ARTİ IV/VI).
 */
import type { AiBrainExamKind } from "./aiBrainKinds";

export type AiBrainTemplateSubject = {
  /** Boş = istifadəçi özü seçir (blok/sərbəst) */
  name: string | null;
  code: string;
  count: number;
};

export type AiBrainKindTemplate = {
  examKind: AiBrainExamKind;
  totalQuestions: number;
  optionsPerQuestion: number;
  /** true: fənn adları sabit; false: say slotları, ad mövzudan seçilir */
  fixedSubjects: boolean;
  subjects: AiBrainTemplateSubject[];
};

export const AI_BRAIN_TEMPLATES: Record<AiBrainExamKind, AiBrainKindTemplate> = {
  buraxilis_9: {
    examKind: "buraxilis_9",
    totalQuestions: 81,
    optionsPerQuestion: 5,
    fixedSubjects: true,
    subjects: [
      { code: "az_dil", name: "Tədris dili (Azərbaycan)", count: 30 },
      { code: "riyaz", name: "Riyaziyyat", count: 25 },
      { code: "xarici", name: "Xarici dil", count: 26 },
    ],
  },
  buraxilis_10_11: {
    examKind: "buraxilis_10_11",
    totalQuestions: 81,
    optionsPerQuestion: 5,
    fixedSubjects: true,
    subjects: [
      { code: "az_dil", name: "Tədris dili (Azərbaycan)", count: 30 },
      { code: "riyaz", name: "Riyaziyyat", count: 25 },
      { code: "xarici", name: "Xarici dil", count: 26 },
    ],
  },
  blok: {
    examKind: "blok",
    totalQuestions: 90,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [
      { code: "fenn_1", name: null, count: 30 },
      { code: "fenn_2", name: null, count: 30 },
      { code: "fenn_3", name: null, count: 30 },
    ],
  },
  monitorinq_4: {
    examKind: "monitorinq_4",
    totalQuestions: 60,
    optionsPerQuestion: 4,
    fixedSubjects: true,
    subjects: [
      { code: "tedris_dili", name: "Tədris dili", count: 30 },
      { code: "riyaz", name: "Riyaziyyat", count: 30 },
    ],
  },
  monitorinq_6: {
    examKind: "monitorinq_6",
    totalQuestions: 75,
    optionsPerQuestion: 4,
    fixedSubjects: true,
    subjects: [
      { code: "tedris_dili", name: "Tədris dili", count: 25 },
      { code: "tebiet", name: "Təbiət", count: 25 },
      { code: "riyaz", name: "Riyaziyyat", count: 25 },
    ],
  },
  serbest_1: {
    examKind: "serbest_1",
    totalQuestions: 20,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [{ code: "serbest", name: null, count: 20 }],
  },
  serbest_2: {
    examKind: "serbest_2",
    totalQuestions: 20,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [{ code: "serbest", name: null, count: 20 }],
  },
  serbest_3: {
    examKind: "serbest_3",
    totalQuestions: 20,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [{ code: "serbest", name: null, count: 20 }],
  },
  serbest_4: {
    examKind: "serbest_4",
    totalQuestions: 20,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [{ code: "serbest", name: null, count: 20 }],
  },
};

export function getAiBrainTemplate(kind: AiBrainExamKind): AiBrainKindTemplate {
  return AI_BRAIN_TEMPLATES[kind];
}

/** Seçilmiş fənn adlarına şablon saylarını payla (sıra ilə). */
export function countsForSelectedSubjects(
  tpl: AiBrainKindTemplate,
  selected: string[],
): Record<string, number> {
  const out: Record<string, number> = {};
  if (tpl.fixedSubjects) {
    for (const s of tpl.subjects) {
      if (s.name) out[s.name] = s.count;
    }
    return out;
  }
  const names = selected.length ? selected : [];
  names.forEach((name, i) => {
    const slot = tpl.subjects[i] ?? tpl.subjects[tpl.subjects.length - 1];
    out[name] = slot?.count ?? 10;
  });
  return out;
}
