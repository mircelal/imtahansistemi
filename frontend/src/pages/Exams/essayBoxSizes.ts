/** Esse / yazılı zona — cavab kartı qutusu ölçüsü (sətir sayı). */

export type EssayBoxSizeId = "S" | "M" | "L" | "XL";

export type EssayBoxSize = {
  id: EssayBoxSizeId;
  label: string;
  hint: string;
  lines: number;
};

export const ESSAY_BOX_SIZES: EssayBoxSize[] = [
  { id: "S", label: "Kiçik", hint: "qısa cavab", lines: 6 },
  { id: "M", label: "Orta", hint: "standart", lines: 9 },
  { id: "L", label: "Böyük", hint: "geniş cavab", lines: 14 },
  { id: "XL", label: "Çox böyük", hint: "esse", lines: 20 },
];

export const DEFAULT_ESSAY_LINES = 9;

export function clampEssayLines(raw: unknown, fallback = DEFAULT_ESSAY_LINES): number {
  const n = Math.floor(Number(raw));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(40, n));
}

export function essaySizeIdFromLines(lines: number): EssayBoxSizeId | null {
  const hit = ESSAY_BOX_SIZES.find((s) => s.lines === clampEssayLines(lines));
  return hit?.id ?? null;
}

export function essayLinesFromSizeId(id: EssayBoxSizeId): number {
  return ESSAY_BOX_SIZES.find((s) => s.id === id)?.lines ?? DEFAULT_ESSAY_LINES;
}

/** mm hündürlük — backend `8 + lines * 5.5` ilə uyğun. */
export function essayBoxHeightMm(lines: number): number {
  const n = clampEssayLines(lines);
  return Math.max(28, Math.min(130, Math.round((8 + n * 5.5) * 10) / 10));
}
