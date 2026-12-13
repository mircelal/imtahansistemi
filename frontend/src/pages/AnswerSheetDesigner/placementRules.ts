/**
 * Yerləşdirmə qaydalarının TƏK mənbəyi (frontend).
 *
 * Backend ilə uyğunluq (parity):
 *  - `firstPageMcqMinTopMm`  ↔ `dim_sheet_layout.first_page_mcq_min_top_mm`
 *  - bölmə `top_mm` sıxışdırması ↔ `layout_normalize._clamp_mcq_section_tops`
 *    (yalnız 1-ci səhifə; A3 qatlanan, A4 duplex və 2-ci səhifə müstəsnadır)
 *  - `placementBounds` ↔ `contentLeftMm` / `contentRightMaxMm` / `identityZoneTopMm` / footer ehtiyatı
 *
 * Dizayner komponentləri (kanvas, sürüşdürmə, hizalama, yapışdırma, Layers) yerləşmə hədlərini
 * buradan götürür ki, eyni qayda bir neçə yerdə fərqli yazılmasın.
 */
import type { SheetConfig } from "./hooks/useSheetConfig";
import {
  estimateBlockHeightMm,
  estimateBlockWidthMm,
  minMcqGridTopAnchorMm,
  type LayoutField,
  type McqMatchInfo,
} from "./layoutBlockModel";
import { contentRightMaxMm, identityZoneTopMm, paperDimensionsMm } from "./mcqLayout";
import { IDENTITY_LEFT_MIN_MM } from "../../constants/sheetLayoutSpec";

/** Səhifənin aşağısında QR/fiducial üçün qorunan zolaq (mm) */
export const FOOTER_RESERVE_MM = 22;

/**
 * Açıq blok, məlumat qutusu və fənn bölməsi üçün ən sol mövqe (mm). Şəxsiyyət sahələri üçün də
 * eyni dəyər (`IDENTITY_LEFT_MIN_MM`, backend `identity_left_min_mm`) — universal kartlar
 * x=14-dən başlayır (backend `universal_stock_catalog`).
 */
export const FREE_BLOCK_MIN_X_MM = 14;

export type PlacementBounds = { minX: number; maxX: number; minY: number; maxY: number };

export const roundMm = (n: number) => Math.round(n * 10) / 10;

export function clampValue(n: number, lo: number, hi: number): number {
  // lo > hi olanda minimumda qalır (əvvəl səhifənin ən altına atırdı)
  return Math.max(lo, Math.min(hi, n));
}

/** Şəxsiyyət sahələrinin yerləşə biləcəyi düzbucaqlı (mm). */
export function placementBounds(paperSize: SheetConfig["paper_size"]): PlacementBounds {
  const { w, h } = paperDimensionsMm(paperSize);
  const minX = IDENTITY_LEFT_MIN_MM;
  return {
    minX,
    maxX: Math.max(minX + 10, contentRightMaxMm(w)),
    minY: identityZoneTopMm() + 2,
    maxY: h - FOOTER_RESERVE_MM,
  };
}

/** Sahənin sol-üst nöqtəsini hədlər daxilində saxlayır (ölçü: cari konfiqə görə). */
export function clampFieldToBounds(
  f: LayoutField,
  x: number,
  y: number,
  cfg: SheetConfig,
  b: PlacementBounds,
  mcqMatch?: McqMatchInfo,
): { x_mm: number; y_mm: number } {
  const w = estimateBlockWidthMm(f, cfg, mcqMatch);
  const h = estimateBlockHeightMm(f, cfg, mcqMatch);
  return {
    x_mm: roundMm(clampValue(x, b.minX, Math.max(b.minX, b.maxX - w))),
    y_mm: roundMm(clampValue(y, b.minY, Math.max(b.minY, b.maxY - h))),
  };
}

/** Kartın cavab bölməsi 1-ci səhifədə şəxsiyyət bloklarından yuxarı düşə bilərmi? (müstəsna rejimlər) */
export function mcqTopIsExempt(twoPageLayout: boolean, a3Fold: boolean, a4Duplex: boolean): boolean {
  return Boolean(a3Fold || a4Duplex || twoPageLayout);
}

/**
 * Cavab bölməsinin / şəbəkəsinin 1-ci səhifədə minimum `top_mm`-i (şəxsiyyət blokunun altı + ayırıcı).
 * Müstəsna rejimlərdə (A3 qatlanan, A4 duplex, 2 səhifə) `undefined` — məhdudiyyət yoxdur.
 */
export function firstPageMcqMinTopMm(
  fields: LayoutField[],
  cfg: SheetConfig,
  exempt: boolean,
  mcqMatch?: McqMatchInfo,
): number | undefined {
  if (exempt) return undefined;
  return minMcqGridTopAnchorMm(fields, cfg, mcqMatch);
}
