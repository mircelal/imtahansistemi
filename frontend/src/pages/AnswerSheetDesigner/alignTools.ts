import type { SheetConfig } from "./hooks/useSheetConfig";
import {
  estimateBlockHeightMm,
  estimateBlockWidthMm,
  type LayoutField,
  type McqMatchInfo,
} from "./layoutBlockModel";

export type AlignAction = "left" | "hcenter" | "right" | "top" | "vmiddle" | "bottom" | "hdist" | "vdist";

export type AlignBounds = {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
};

const r1 = (n: number) => Math.round(n * 10) / 10;

/** Seçilmiş sahələri hizalayır / bərabər paylayır. Səhifə sərhədlərindən kənara çıxarmır. */
export function alignFields(
  fields: LayoutField[],
  ids: string[],
  action: AlignAction,
  cfg: SheetConfig,
  bounds: AlignBounds,
  mcqMatch?: McqMatchInfo,
): LayoutField[] {
  const set = new Set(ids);
  const sel = fields.filter((f) => set.has(f.blockId));
  if (sel.length < 2) return fields;

  const box = (f: LayoutField) => ({
    x: f.x_mm,
    y: f.y_mm,
    w: estimateBlockWidthMm(f, cfg, mcqMatch),
    h: estimateBlockHeightMm(f, cfg, mcqMatch),
  });
  const boxes = new Map(sel.map((f) => [f.blockId, box(f)]));
  const next = new Map<string, { x: number; y: number }>();
  const all = [...boxes.values()];
  const left = Math.min(...all.map((b) => b.x));
  const right = Math.max(...all.map((b) => b.x + b.w));
  const top = Math.min(...all.map((b) => b.y));
  const bottom = Math.max(...all.map((b) => b.y + b.h));

  for (const f of sel) {
    const b = boxes.get(f.blockId)!;
    let x = b.x;
    let y = b.y;
    if (action === "left") x = left;
    else if (action === "right") x = right - b.w;
    else if (action === "hcenter") x = (left + right) / 2 - b.w / 2;
    else if (action === "top") y = top;
    else if (action === "bottom") y = bottom - b.h;
    else if (action === "vmiddle") y = (top + bottom) / 2 - b.h / 2;
    next.set(f.blockId, { x, y });
  }

  if (action === "hdist" && sel.length >= 3) {
    const ordered = [...sel].sort((a, b) => a.x_mm - b.x_mm);
    const total = ordered.reduce((s, f) => s + boxes.get(f.blockId)!.w, 0);
    const gap = (right - left - total) / (ordered.length - 1);
    let cursor = left;
    for (const f of ordered) {
      const b = boxes.get(f.blockId)!;
      next.set(f.blockId, { x: cursor, y: b.y });
      cursor += b.w + gap;
    }
  }
  if (action === "vdist" && sel.length >= 3) {
    const ordered = [...sel].sort((a, b) => a.y_mm - b.y_mm);
    const total = ordered.reduce((s, f) => s + boxes.get(f.blockId)!.h, 0);
    const gap = (bottom - top - total) / (ordered.length - 1);
    let cursor = top;
    for (const f of ordered) {
      const b = boxes.get(f.blockId)!;
      next.set(f.blockId, { x: b.x, y: cursor });
      cursor += b.h + gap;
    }
  }

  return fields.map((f) => {
    const p = next.get(f.blockId);
    if (!p) return f;
    const b = boxes.get(f.blockId)!;
    const x = r1(Math.max(bounds.minX, Math.min(bounds.maxX - b.w, p.x)));
    const y = r1(Math.max(bounds.minY, Math.min(bounds.maxY - b.h, p.y)));
    return x === f.x_mm && y === f.y_mm ? f : { ...f, x_mm: x, y_mm: y };
  });
}
