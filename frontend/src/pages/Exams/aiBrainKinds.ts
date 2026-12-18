/**
 * AI Beyni imtahan növləri — sessiya formasındakı EXAM_KINDS ilə eyni kodlar.
 * Monitorinq: yalnız ARTİ (adi format yoxdur).
 */
import type { SessionExamKind } from "./sessionExamKinds";
import { SESSION_EXAM_KIND_LABEL } from "./sessionExamKinds";

export type AiBrainExamKind = Exclude<SessionExamKind, "serbest_1_8">;

export type AiBrainKindDef = {
  id: AiBrainExamKind;
  label: string;
  badge: string;
  summary: string;
  allGrades: number[];
};

export const AI_BRAIN_KINDS: AiBrainKindDef[] = [
  {
    id: "buraxilis_9",
    label: SESSION_EXAM_KIND_LABEL.buraxilis_9,
    badge: "DİM",
    summary: "81 tapşırıq · Az 30 + Riyaz 25 + Xarici 26 · 5 variant",
    allGrades: [9],
  },
  {
    id: "buraxilis_10_11",
    label: SESSION_EXAM_KIND_LABEL.buraxilis_10_11,
    badge: "DİM",
    summary: "81 tapşırıq · Tədris dili + Riyaziyyat + Xarici dil · 5 variant",
    allGrades: [10, 11],
  },
  {
    id: "blok",
    label: SESSION_EXAM_KIND_LABEL.blok,
    badge: "DİM",
    summary: "90 tapşırıq · 3 fənn × 30 · 5 variant",
    allGrades: [8, 9, 10, 11],
  },
  {
    id: "monitorinq_4",
    label: "ARTİ IV",
    badge: "ARTİ",
    summary: "4-cü sinif · ARTİ IV · 60 sual",
    allGrades: [4],
  },
  {
    id: "monitorinq_6",
    label: "ARTİ VI",
    badge: "ARTİ",
    summary: "6-cı sinif · ARTİ VI · 75 sual",
    allGrades: [6],
  },
  {
    id: "serbest_1",
    label: SESSION_EXAM_KIND_LABEL.serbest_1,
    badge: "Sərbəst",
    summary: "1–11-ci siniflər · Olimpiada / Bilgi Yarışı",
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  },
  {
    id: "serbest_2",
    label: SESSION_EXAM_KIND_LABEL.serbest_2,
    badge: "Sərbəst",
    summary: "1–11-ci siniflər · Olimpiada / Bilgi Yarışı",
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  },
  {
    id: "serbest_3",
    label: SESSION_EXAM_KIND_LABEL.serbest_3,
    badge: "Sərbəst",
    summary: "1–11-ci siniflər · Olimpiada / Bilgi Yarışı",
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  },
  {
    id: "serbest_4",
    label: SESSION_EXAM_KIND_LABEL.serbest_4,
    badge: "Sərbəst",
    summary: "1–11-ci siniflər · Olimpiada / Bilgi Yarışı",
    allGrades: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
  },
];
