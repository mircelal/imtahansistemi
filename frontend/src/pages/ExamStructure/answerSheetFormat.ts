import type { Exam } from "../../api/exams";
import {
  buildAnswerSheetRequestPayload,
  defaultAnswerCardIdentity,
  identityForExamCourse,
  type AnswerCardIdentitySelection,
} from "../Exams/buildAnswerCardIdentity";
import { buildMcqSectionsFromGrading } from "../AnswerSheetDesigner/mcqLayout";

/** false: cavab kağızı imtahana bağlanmır. Kod silinməyib, yalnız söndürülüb. */
export const BIND_ANSWER_SHEET_TO_EXAM = false;

export type SheetPaper = "A4" | "A4L" | "A3" | "A3L";

export const SHEET_PAPERS: { id: SheetPaper; label: string }[] = [
  { id: "A4", label: "A4 şaquli" },
  { id: "A4L", label: "A4 üfüqi" },
  { id: "A3", label: "A3 şaquli" },
  { id: "A3L", label: "A3 üfüqi" },
];

export function paperFromConfig(raw: unknown): SheetPaper {
  if (raw === "A4" || raw === "A4L" || raw === "A3" || raw === "A3L") return raw;
  return "A4";
}

export function paperLabel(raw: unknown): string {
  const id = paperFromConfig(raw);
  return SHEET_PAPERS.find((item) => item.id === id)?.label ?? "A4 şaquli";
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return v != null && typeof v === "object" && !Array.isArray(v);
}

export function structureFingerprint(gc: Record<string, unknown>): string {
  return JSON.stringify({
    subjects: gc.subjects ?? [],
    question_blocks: gc.question_blocks ?? [],
    kind_runs: gc.kind_runs ?? [],
    answer_card_identity: gc.answer_card_identity ?? null,
    answer_card_title: gc.answer_card_title ?? "",
    answer_card_subtitle: gc.answer_card_subtitle ?? "",
    answer_sheet_format: paperFromConfig(gc.answer_sheet_format),
  });
}

export function freshTemplateFromExam(exam: Exam): Record<string, unknown> {
  const gc = isRecord(exam.grading_config) ? exam.grading_config : {};
  const paper = paperFromConfig(gc.answer_sheet_format);
  const identity = identityForExamCourse(
    {
      ...defaultAnswerCardIdentity(),
      ...(isRecord(gc.answer_card_identity) ? (gc.answer_card_identity as Partial<AnswerCardIdentitySelection>) : {}),
    },
    exam.course_id,
  );
  const built = buildAnswerSheetRequestPayload({
    identity,
    paperSize: paper,
    courseId: exam.course_id,
    questionCount: exam.question_count,
    optionsPerQuestion: exam.options_per_question,
    columnsCount: exam.columns_count,
    answerCardTitle: String(gc.answer_card_title ?? ""),
    answerCardSubtitle: String(gc.answer_card_subtitle ?? ""),
  });
  const cols = Math.min(4, Math.max(1, Math.floor(exam.columns_count) || 2)) as 1 | 2 | 3 | 4;
  const sections = buildMcqSectionsFromGrading(gc, cols);
  return {
    ...built.template_config,
    ...(sections?.length ? { mcq_sections: sections } : {}),
    ...(BIND_ANSWER_SHEET_TO_EXAM ? { structure_exam_id: exam.id } : {}),
    structure_fingerprint: structureFingerprint(gc),
    answer_sheet_format: paper,
  };
}

const POSITION_KEYS = ["x_mm", "y_mm", "left_mm", "top_mm", "blockId"] as const;

export function mergeStructureIntoTemplate(
  existing: Record<string, unknown>,
  fresh: Record<string, unknown>,
): Record<string, unknown> {
  const next: Record<string, unknown> = { ...existing };
  for (const key of [
    "title",
    "header_subtitle",
    "paper_size",
    "question_count",
    "options_per_question",
    "columns_count",
    "mcq_sections",
    "structure_fingerprint",
    "structure_exam_id",
    "answer_sheet_format",
  ]) {
    if (key in fresh) next[key] = fresh[key];
  }
  const oldFields = Array.isArray(existing.identity_fields) ? existing.identity_fields.filter(isRecord) : [];
  const newFields = Array.isArray(fresh.identity_fields) ? fresh.identity_fields.filter(isRecord) : [];
  const oldById = new Map(oldFields.map((field) => [String(field.id ?? ""), field]));
  next.identity_fields = newFields.map((field) => {
    const prev = oldById.get(String(field.id ?? ""));
    if (!prev) return field;
    const kept: Record<string, unknown> = { ...field };
    for (const key of POSITION_KEYS) {
      if (prev[key] != null) kept[key] = prev[key];
    }
    return kept;
  });
  return next;
}
