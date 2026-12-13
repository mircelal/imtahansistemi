/** Sürükləmə zamanı yapışma (snap) və bələdçi xətləri — bütün ölçülər mm. */

export type Rect = { x: number; y: number; w: number; h: number };

export type Guide = {
  axis: "x" | "y";
  /** x üçün: şaquli xəttin x mövqeyi; y üçün: üfüqi xəttin y mövqeyi */
  posMm: number;
  fromMm: number;
  toMm: number;
};

export type SnapResult = { dx: number; dy: number; guides: Guide[] };

export type SnapPageInfo = {
  pageW: number;
  pageH: number;
  /** Səhifə kənar boşluqları (mm) */
  marginLeft: number;
  marginRight: number;
};

function edgesX(r: Rect): number[] {
  return [r.x, r.x + r.w / 2, r.x + r.w];
}
function edgesY(r: Rect): number[] {
  return [r.y, r.y + r.h / 2, r.y + r.h];
}

/**
 * `moving` düzbucaqlısını digər elementlərin kənar/mərkəz xətlərinə, səhifə mərkəzinə və
 * kənarlarına yapışdırır. Şəbəkə (`gridMm` > 0) yalnız başqa yapışma olmayanda tətbiq olunur.
 */
export function computeSnap(
  moving: Rect,
  others: Rect[],
  page: SnapPageInfo,
  thresholdMm: number,
  gridMm: number,
): SnapResult {
  const xTargets: number[] = [page.pageW / 2, page.marginLeft, page.marginRight];
  const yTargets: number[] = [page.pageH / 2];
  for (const o of others) {
    xTargets.push(...edgesX(o));
    yTargets.push(...edgesY(o));
  }

  let bestDx: number | null = null;
  let bestX = 0;
  for (const me of edgesX(moving)) {
    for (const t of xTargets) {
      const d = t - me;
      if (Math.abs(d) <= thresholdMm && (bestDx === null || Math.abs(d) < Math.abs(bestDx))) {
        bestDx = d;
        bestX = t;
      }
    }
  }
  let bestDy: number | null = null;
  let bestY = 0;
  for (const me of edgesY(moving)) {
    for (const t of yTargets) {
      const d = t - me;
      if (Math.abs(d) <= thresholdMm && (bestDy === null || Math.abs(d) < Math.abs(bestDy))) {
        bestDy = d;
        bestY = t;
      }
    }
  }

  let dx = bestDx ?? 0;
  let dy = bestDy ?? 0;
  if (gridMm > 0) {
    if (bestDx === null) dx = Math.round(moving.x / gridMm) * gridMm - moving.x;
    if (bestDy === null) dy = Math.round(moving.y / gridMm) * gridMm - moving.y;
  }

  const snapped: Rect = { x: moving.x + dx, y: moving.y + dy, w: moving.w, h: moving.h };
  const guides: Guide[] = [];
  if (bestDx !== null) {
    const involved = others.filter((o) => edgesX(o).some((e) => Math.abs(e - bestX) < 0.05));
    const tops = [snapped.y, ...involved.map((o) => o.y)];
    const bottoms = [snapped.y + snapped.h, ...involved.map((o) => o.y + o.h)];
    guides.push({ axis: "x", posMm: bestX, fromMm: Math.min(...tops), toMm: Math.max(...bottoms) });
  }
  if (bestDy !== null) {
    const involved = others.filter((o) => edgesY(o).some((e) => Math.abs(e - bestY) < 0.05));
    const lefts = [snapped.x, ...involved.map((o) => o.x)];
    const rights = [snapped.x + snapped.w, ...involved.map((o) => o.x + o.w)];
    guides.push({ axis: "y", posMm: bestY, fromMm: Math.min(...lefts), toMm: Math.max(...rights) });
  }
  return { dx, dy, guides };
}
