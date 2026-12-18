/**
 * AI Beyni — imtahan növü şablonları.
 * Mənbə: backend exam_score_rules (DİM buraxılış/blok, ARTİ IV/VI).
 * Bloklar: qapalı (mcq), kod (grid_in), esse — choice_group → mcq.
 */
import type { AiBrainExamKind } from "./aiBrainKinds";

export type AiBrainBlockQtype = "mcq" | "grid_in" | "essay";

export type AiBrainTemplateBlock = {
  qtype: AiBrainBlockQtype;
  count: number;
};

export type AiBrainTemplateSubject = {
  /** Boş = istifadəçi özü seçir (blok/sərbəst) */
  name: string | null;
  code: string;
  count: number;
  /** DİM/ARTİ naxışı; yoxdursa tək qtype ilə count */
  blocks?: AiBrainTemplateBlock[];
};

export type AiBrainKindTemplate = {
  examKind: AiBrainExamKind;
  totalQuestions: number;
  optionsPerQuestion: number;
  /** true: fənn adları sabit; false: say slotları, ad mövzudan seçilir */
  fixedSubjects: boolean;
  subjects: AiBrainTemplateSubject[];
};

const B9_DIL: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 27 },
  { qtype: "grid_in", count: 2 },
  { qtype: "essay", count: 1 },
];
const B9_RIYAZ: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 22 },
  { qtype: "essay", count: 3 },
];
const B9_XARICI: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 15 },
  { qtype: "grid_in", count: 6 },
  { qtype: "essay", count: 5 },
];

const B1011_DIL: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 29 },
  { qtype: "essay", count: 1 },
];
const B1011_RIYAZ: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 16 },
  { qtype: "essay", count: 9 },
];
const B1011_XARICI: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 13 },
  { qtype: "grid_in", count: 5 },
  { qtype: "essay", count: 8 },
];

const BLOK_FENN: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 23 },
  { qtype: "grid_in", count: 4 },
  { qtype: "essay", count: 3 },
];

const ARTİ4_DIL: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 28 },
  { qtype: "essay", count: 2 },
];
const ARTİ4_RIYAZ: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 25 },
  { qtype: "grid_in", count: 3 },
  { qtype: "essay", count: 2 },
];

const ARTİ6_DIL: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 23 },
  { qtype: "essay", count: 2 },
];
const ARTİ6_TEBIET: AiBrainTemplateBlock[] = [{ qtype: "mcq", count: 25 }];
const ARTİ6_RIYAZ: AiBrainTemplateBlock[] = [
  { qtype: "mcq", count: 20 },
  { qtype: "grid_in", count: 3 },
  { qtype: "essay", count: 2 },
];

export const AI_BRAIN_TEMPLATES: Record<AiBrainExamKind, AiBrainKindTemplate> = {
  buraxilis_9: {
    examKind: "buraxilis_9",
    totalQuestions: 81,
    optionsPerQuestion: 5,
    fixedSubjects: true,
    subjects: [
      { code: "az_dil", name: "Tədris dili (Azərbaycan)", count: 30, blocks: B9_DIL },
      { code: "riyaz", name: "Riyaziyyat", count: 25, blocks: B9_RIYAZ },
      { code: "xarici", name: "Xarici dil", count: 26, blocks: B9_XARICI },
    ],
  },
  buraxilis_10_11: {
    examKind: "buraxilis_10_11",
    totalQuestions: 81,
    optionsPerQuestion: 5,
    fixedSubjects: true,
    subjects: [
      { code: "az_dil", name: "Tədris dili (Azərbaycan)", count: 30, blocks: B1011_DIL },
      { code: "riyaz", name: "Riyaziyyat", count: 25, blocks: B1011_RIYAZ },
      { code: "xarici", name: "Xarici dil", count: 26, blocks: B1011_XARICI },
    ],
  },
  blok: {
    examKind: "blok",
    totalQuestions: 90,
    optionsPerQuestion: 5,
    fixedSubjects: false,
    subjects: [
      { code: "fenn_1", name: null, count: 30, blocks: BLOK_FENN },
      { code: "fenn_2", name: null, count: 30, blocks: BLOK_FENN },
      { code: "fenn_3", name: null, count: 30, blocks: BLOK_FENN },
    ],
  },
  monitorinq_4: {
    examKind: "monitorinq_4",
    totalQuestions: 60,
    optionsPerQuestion: 4,
    fixedSubjects: true,
    subjects: [
      { code: "tedris_dili", name: "Tədris dili", count: 30, blocks: ARTİ4_DIL },
      { code: "riyaz", name: "Riyaziyyat", count: 30, blocks: ARTİ4_RIYAZ },
    ],
  },
  monitorinq_6: {
    examKind: "monitorinq_6",
    totalQuestions: 75,
    optionsPerQuestion: 4,
    fixedSubjects: true,
    subjects: [
      { code: "tedris_dili", name: "Tədris dili", count: 25, blocks: ARTİ6_DIL },
      { code: "tebiet", name: "Təbiət", count: 25, blocks: ARTİ6_TEBIET },
      { code: "riyaz", name: "Riyaziyyat", count: 25, blocks: ARTİ6_RIYAZ },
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
  selected.forEach((name, i) => {
    const slot = tpl.subjects[i] ?? tpl.subjects[tpl.subjects.length - 1];
    out[name] = slot?.count ?? 10;
  });
  return out;
}

export function blocksLabel(blocks: AiBrainTemplateBlock[]): string {
  const names: Record<AiBrainBlockQtype, string> = {
    mcq: "qapalı",
    grid_in: "kod",
    essay: "esse",
  };
  return blocks.map((b) => `${b.count} ${names[b.qtype]}`).join(" · ");
}

/** Generasiya üçün fənn × tip sətirləri. */
export function expandSubjectsToGenerateSpecs(
  tpl: AiBrainKindTemplate | null,
  selectedNames: string[],
  fallbackQtype: string,
  subjectCounts: Record<string, number>,
): { subject_name: string; count: number; qtype: string }[] {
  const names = selectedNames.length ? selectedNames : ["Ümumi"];
  const out: { subject_name: string; count: number; qtype: string }[] = [];

  for (let i = 0; i < names.length; i++) {
    const name = names[i];
    const slot = tpl
      ? tpl.fixedSubjects
        ? tpl.subjects.find((s) => s.name === name) ?? tpl.subjects[i]
        : tpl.subjects[i] ?? tpl.subjects[tpl.subjects.length - 1]
      : undefined;
    const blocks = slot?.blocks;
    if (blocks?.length) {
      for (const b of blocks) {
        if (b.count > 0) out.push({ subject_name: name, count: b.count, qtype: b.qtype });
      }
      continue;
    }
    out.push({
      subject_name: name,
      count: Math.max(1, subjectCounts[name] ?? slot?.count ?? 5),
      qtype: fallbackQtype,
    });
  }
  return out;
}
