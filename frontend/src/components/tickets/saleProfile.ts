export const SALE_EXAM_OPTIONS = [
  { value: "sinif_1_8", label: "1–8 sinif" },
  { value: "monitorinq_4", label: "4 monitorinq" },
  { value: "monitorinq_6", label: "6 monitorinq" },
  { value: "buraxilis", label: "Buraxılış" },
  { value: "blok", label: "Blok" },
] as const;

export type SaleExamType = (typeof SALE_EXAM_OPTIONS)[number]["value"];

export const FOREIGN_LANGUAGE_OPTIONS = [
  { value: "ingilis", label: "İngilis" },
  { value: "alman", label: "Alman" },
  { value: "fransiz", label: "Fransız" },
  { value: "rus", label: "Rus" },
] as const;

export const SECTION_OPTIONS = [
  { value: "az", label: "Azərbaycan" },
  { value: "rus", label: "Rus" },
] as const;

export const BLOCK_OPTIONS = [
  { value: "1|", label: "1-ci blok" },
  { value: "1|informatika", label: "1-ci blok — İnformatika" },
  { value: "2|", label: "2-ci blok" },
  { value: "3|", label: "3-cü blok" },
  { value: "3|cografiya", label: "3-cü blok — Coğrafiya" },
  { value: "4|", label: "4-cü blok" },
] as const;

export function gradesForSaleType(type: string): number[] {
  if (type === "sinif_1_8") return [1, 2, 3, 4, 5, 6, 7, 8];
  if (type === "monitorinq_4") return [4];
  if (type === "monitorinq_6") return [6];
  if (type === "buraxilis") return [9, 10, 11];
  if (type === "blok") return [8, 9, 10, 11];
  return [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
}

export function gradeOptionLabel(n: number) {
  const suffix: Record<number, string> = { 3: "cü", 4: "cü", 6: "cı", 9: "cu", 10: "cu" };
  return `${n}-${suffix[n] ?? "ci"} sinif`;
}

export function splitPersonName(full: string) {
  const parts = full.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return { first: "", last: "" };
  if (parts.length === 1) return { first: parts[0], last: "" };
  return { first: parts[0], last: parts.slice(1).join(" ") };
}

export function formatSaleExamType(
  type: string | null | undefined,
  block?: string | null,
  subblock?: string | null
) {
  const base = SALE_EXAM_OPTIONS.find((o) => o.value === type)?.label;
  if (!base) return null;
  if (type !== "blok" || !block) return base;
  const choice = BLOCK_OPTIONS.find((o) => o.value === `${block}|${subblock ?? ""}`);
  return `${base} · ${choice?.label ?? `${block}-ci blok`}`;
}

export function foreignLanguageLabel(code: string | null | undefined) {
  return FOREIGN_LANGUAGE_OPTIONS.find((o) => o.value === code)?.label ?? null;
}
