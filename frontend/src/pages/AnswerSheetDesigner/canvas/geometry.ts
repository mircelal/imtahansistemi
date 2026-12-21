

export const PX_MM = 2.65;
/** PDF `L_BASE["header_h"]` ilə sinxron (~30% alçaq) */
export const SHEET_HEADER_MM = 9.8;
/** PDF `footer_h` — magentalı xətt + mətn sətiri */
export const SHEET_FOOTER_LINE_MM = 9;
/** Aşağıda QR + fiducial üçün sürükləmə ehtiyatı (mm) */
export const FOOTER_RESERVE_MM = 22;
export const PAGE_MARGIN_MM = 12;
export const TIMING_TRACK_MM = 7.0;
/** PDF fiducial — kənar inset (mm) */
export const FIDUCIAL_INSET_MM = 0.7;
export const FIDUCIAL_RO_MM = 3.0;


/** PDF `AZ_LATIN` ilə eyni sıra */
export const AZ_LATIN = "ABCÇDEƏFGĞHXIİJKQLMNOPÖRSŞTUÜVYZ";

/** Kartın yaşıl rəngi — pdf_generator.C_MAG* ilə eyni */
export const C_MAG = "#006b3d";
export const C_MAG_LT = "#e0f5e6";
export const C_MAG_ST = "#005e36";

export function px(mm: number) {
  return mm * PX_MM;
}

/** Kanvas `scale()` tətbiq olunanda dnd-kit delta-sını mm-ə çevirir */
export function dragDeltaToMm(deltaPx: number, scale: number): number {
  return deltaPx / PX_MM / Math.max(0.01, scale);
}

export function dragTransformCss(transform: { x: number; y: number } | null, scale: number): string | undefined {
  if (!transform) return undefined;
  return `translate3d(${transform.x / scale}px, ${transform.y / scale}px, 0)`;
}

export function clamp(n: number, lo: number, hi: number) {
  // lo > hi olanda (məs. şəxsiyyət zonası çox aşağıdadır) əvvəlki `min(hi, max(lo, n))` nəticəni
  // səhifənin ƏN ALTINA atırdı; indi minimumda qalır.
  return Math.max(lo, Math.min(hi, n));
}
