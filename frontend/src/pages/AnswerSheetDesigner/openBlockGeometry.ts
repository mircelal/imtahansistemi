import type { OpenBlock } from "./hooks/useSheetConfig";

/** Backend open_question_layout.py ilə sinxron ölçülər */
const GRID_IN_BUBBLE_D_MM = 4.0;
const GRID_IN_VGAP_MM = 4.15;
const GRID_IN_COL_GAP_MM = 1.8;
const GRID_IN_HANDWRITE_H_MM = 5.5;
const GRID_IN_LABEL_H_MM = 4.5;
const GRID_IN_PAD_MM = 1.5;

const AZ_DIGITS_LETTERS =
  "0123456789ABCÇDEƏFGĞHXIİJKQLMNOPÖRSŞTUÜVYZ";

export function openBlockDragId(block: OpenBlock, index: number): string {
  return `open-block-${index}-p${block.panel ?? 1}-q${block.question_number}`;
}

export function parseOpenBlockDragIndex(id: string): number | null {
  const m = /^open-block-(\d+)-/.exec(id);
  if (!m) return null;
  const n = Number(m[1]);
  return Number.isFinite(n) ? n : null;
}

export function infoBoxDragId(index: number): string {
  return `info-box-${index}`;
}

export function parseInfoBoxDragIndex(id: string): number | null {
  const m = /^info-box-(\d+)$/.exec(id);
  if (!m) return null;
  const n = Number(m[1]);
  return Number.isFinite(n) ? n : null;
}

/** Backend `_draw_info_boxes` ilə sinxron: forma (6 sətir) + qaralama nümunələri qutusu */
export const INFO_BOX_ROWS = ["Ad:", "Soyad:", "İş nömrəsi:", "Məktəb:", "Sinif:", "Tel:"] as const;
export function infoBoxSizeMm(box: { w_mm?: number; row_mm?: number }): {
  w: number;
  hForm: number;
  hLegend: number;
  h: number;
} {
  const w = Number(box.w_mm) > 0 ? Number(box.w_mm) : 80;
  const row = Number(box.row_mm) > 0 ? Number(box.row_mm) : 6;
  const hForm = row * INFO_BOX_ROWS.length + 3.0;
  const hLegend = 15.0;
  return { w, hForm, hLegend, h: hForm + 2.0 + hLegend };
}

/**
 * «Bəndli sual» (choice_group) — backend open_question_layout.py ilə sinxron.
 * DİM nümunəsinin vektor ölçməsi: hüceyrə 4.275 mm, balon Ø 3.7 mm, nömrə xanası 2 hüceyrə eni.
 * Ölçü: (2 + bənd) × (1 + variant) hüceyrə.
 */
export const CHOICE_GROUP_CELL_MM = 4.275;
export const CHOICE_GROUP_BUBBLE_D_MM = 3.7;
export const CHOICE_GROUP_LABEL_CELLS = 2;
export const CHOICE_LETTERS = "ABCDE";

export function choiceGroupCell(block: OpenBlock): number {
  const v = Number(block.cell_mm) || CHOICE_GROUP_CELL_MM;
  return Math.max(3, Math.min(8, v));
}

export function choiceGroupBubbleD(block: OpenBlock): number {
  const cell = choiceGroupCell(block);
  const v = Number(block.bubble_d_mm) || CHOICE_GROUP_BUBBLE_D_MM;
  return Math.max(2, Math.min(cell - 0.3, v));
}
export function openBlockKindLabel(kind: OpenBlock["kind"]): string {
  if (kind === "essay") return "Esse";
  if (kind === "choice_group") return "Bəndli sual";
  return "Grid-in";
}

export function choiceGroupParts(block: OpenBlock): number {
  return Math.max(1, Math.min(12, Number(block.answer_length) || 4));
}

export function choiceGroupChoices(block: OpenBlock): number {
  return Math.max(2, Math.min(CHOICE_LETTERS.length, Number(block.choices) || 2));
}

export function gridInRowCount(block: OpenBlock): number {
  const n = Math.floor(Number(block.rows) || 1);
  if (!Number.isFinite(n)) return 1;
  return Math.max(1, Math.min(8, n));
}

export function gridInStacked(block: OpenBlock): boolean {
  return block.kind === "grid_in" && gridInRowCount(block) > 1;
}

function gridInBubbleBand(nVals: number): number {
  return (Math.max(1, nVals) - 1) * GRID_IN_VGAP_MM + GRID_IN_BUBBLE_D_MM;
}

export function gridInStackLineMm(nVals = 10): number {
  return GRID_IN_HANDWRITE_H_MM + 1.0 + gridInBubbleBand(nVals) + 1.2;
}

export function gridInBubbleValues(alphabet?: string): string[] {
  if (alphabet === "digits_letters_az") return [...AZ_DIGITS_LETTERS];
  if (alphabet === "digits_dot") return [..."0123456789."];
  return [..."0123456789"];
}

export function openBlockSizeMm(block: OpenBlock): { w: number; h: number } {
  if (block.kind === "essay") {
    return {
      w: Math.max(20, Number(block.box_w_mm) || 55),
      h: Math.max(15, Number(block.box_h_mm) || 45),
    };
  }
  if (block.kind === "choice_group") {
    const parts = choiceGroupParts(block);
    const choices = choiceGroupChoices(block);
    const u = choiceGroupCell(block);
    return { w: (CHOICE_GROUP_LABEL_CELLS + parts) * u, h: (1 + choices) * u };
  }
  const values = gridInBubbleValues(block.alphabet);
  const pitch = GRID_IN_BUBBLE_D_MM + GRID_IN_COL_GAP_MM;
  if (gridInStacked(block)) {
    const rows = gridInRowCount(block);
    return {
      w: GRID_IN_PAD_MM * 2 + pitch + 2.0,
      h: GRID_IN_LABEL_H_MM + rows * gridInStackLineMm(values.length) + GRID_IN_PAD_MM,
    };
  }
  const nCols = Math.max(1, Math.min(12, Number(block.answer_length) || 3));
  const hBubbles = gridInBubbleBand(values.length);
  const h = GRID_IN_LABEL_H_MM + GRID_IN_HANDWRITE_H_MM + 1.0 + hBubbles + GRID_IN_PAD_MM;
  return { w: GRID_IN_PAD_MM * 2 + nCols * pitch + 2.0, h };
}

export { GRID_IN_BUBBLE_D_MM, GRID_IN_VGAP_MM, GRID_IN_COL_GAP_MM, GRID_IN_HANDWRITE_H_MM, GRID_IN_LABEL_H_MM, GRID_IN_PAD_MM };
