import React from "react";
import type { SheetConfig } from "../hooks/useSheetConfig";
import { contentLeftMm, fiducialCornerCenterFromEdgeMm, fiducialOuterBottomFromPageTopMm, headerMagentaHorizontalInsetMm, headerMagentaTopFromPageTopMm } from "../mcqLayout";
import { PX_MM, SHEET_HEADER_MM, SHEET_FOOTER_LINE_MM, PAGE_MARGIN_MM, TIMING_TRACK_MM, FIDUCIAL_INSET_MM, FIDUCIAL_RO_MM, C_MAG, px } from "./geometry";

export function FoldGuideOverlay({ pwMm, phMm }: { pwMm: number; phMm: number }) {
  const mid = (pwMm / 2) * PX_MM;
  return (
    <div className="pointer-events-none absolute inset-0" style={{ zIndex: 20 }}>
      <div
        className="absolute top-0 bottom-0 border-l-2 border-dashed border-[#c0176a99]"
        style={{ left: mid }}
      />
      <span
        className="absolute rounded bg-[#c0176a] px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-white"
        style={{ left: mid, top: 8 * PX_MM, transform: "translateX(-50%)" }}
      >
        qatlama
      </span>
    </div>
  );
}

export function FiducialMark() {
  const sz = (FIDUCIAL_RO_MM * 2 + 0.6) * PX_MM;
  return (
    <svg width={sz} height={sz} viewBox="0 0 20 20" style={{ display: "block" }}>
      <circle cx="10" cy="10" r="6" fill="none" stroke="#000" strokeWidth="0.55" />
      <circle cx="10" cy="10" r="3.3" fill="none" stroke="#000" strokeWidth="0.5" />
      <circle cx="10" cy="10" r="1.1" fill="#000" />
    </svg>
  );
}

export function SheetTimingStrip({ phMm }: { phMm: number }) {
  const w = TIMING_TRACK_MM * PX_MM * 0.92;
  const barH = 2.0 * PX_MM;
  const gap = 2.2 * PX_MM;
  const Hpx = phMm * PX_MM;
  const marginPx = PAGE_MARGIN_MM * PX_MM;
  const bars: number[] = [];
  let y = fiducialOuterBottomFromPageTopMm() * PX_MM;
  while (y < Hpx - marginPx) {
    bars.push(y);
    y += barH + gap;
  }
  return (
    <div
      className="pointer-events-none absolute left-0 top-0"
      style={{ zIndex: 2, width: w + 0.3 * PX_MM, height: Hpx }}
    >
      {bars.map((top, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: 0.3 * PX_MM,
            top,
            width: w,
            height: barH,
            background: "#000",
          }}
        />
      ))}
    </div>
  );
}

export function SheetHeaderMag({ pwMm, cfg }: { pwMm: number; cfg: SheetConfig }) {
  const h = SHEET_HEADER_MM * PX_MM;
  const topPx = headerMagentaTopFromPageTopMm() * PX_MM;
  const sidePx = headerMagentaHorizontalInsetMm() * PX_MM;
  // A3L (420 mm): lent tam en. Yazı sağ panelin ortasında — qatlananda üstdə qalan tərəf.
  const a3Fold = pwMm >= 400;
  const foldMm = 210;
  const textCenterPx = a3Fold ? ((foldMm + pwMm) / 2) * PX_MM : null;
  const sub = (cfg.header_subtitle || "").trim();
  const titleFs = Math.max(8, Math.min(13, h * 0.22));
  const subFs = Math.max(5.5, h * 0.11);
  return (
    <div
      className="pointer-events-none absolute"
      style={{
        zIndex: 6,
        left: sidePx,
        right: sidePx,
        top: topPx,
        height: h,
        background: C_MAG,
        borderRadius: 2,
        color: "#fff",
      }}
    >
      <div
        style={{
          position: textCenterPx != null ? "absolute" : "relative",
          left: textCenterPx != null ? textCenterPx - sidePx : undefined,
          top: 0,
          height: "100%",
          width: textCenterPx != null ? "42%" : "100%",
          transform: textCenterPx != null ? "translateX(-50%)" : undefined,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: sub ? Math.max(1, h * 0.04) : 0,
          textAlign: "center",
        }}
      >
      <span
        style={{
          fontSize: titleFs,
          fontWeight: 800,
          letterSpacing: 0.35,
          lineHeight: 1.05,
          display: "block",
        }}
      >
        {(cfg.title || "CAVAB KARTI").slice(0, 72)}
      </span>
      {sub ? (
        <span
          style={{
            fontSize: subFs,
            fontWeight: 500,
            opacity: 0.96,
            lineHeight: 1.12,
            whiteSpace: "pre-wrap",
            maxWidth: "100%",
          }}
        >
          {sub.slice(0, 200)}
        </span>
      ) : null}
      </div>
    </div>
  );
}

export function SheetFiducials({ phMm }: { phMm: number }) {
  const sz = (FIDUCIAL_RO_MM * 2 + 0.6) * PX_MM;
  const cx = fiducialCornerCenterFromEdgeMm() * PX_MM;
  const topCenterPx = fiducialCornerCenterFromEdgeMm() * PX_MM;
  const botCenterPx = (phMm - FIDUCIAL_INSET_MM - FIDUCIAL_RO_MM) * PX_MM;
  const box: React.CSSProperties = { position: "absolute", zIndex: 16, pointerEvents: "none", width: sz, height: sz };
  return (
    <>
      <div style={{ ...box, left: cx - sz / 2, top: topCenterPx - sz / 2 }}>
        <FiducialMark />
      </div>
      <div style={{ ...box, right: cx - sz / 2, top: topCenterPx - sz / 2 }}>
        <FiducialMark />
      </div>
      <div style={{ ...box, left: cx - sz / 2, top: botCenterPx - sz / 2 }}>
        <FiducialMark />
      </div>
      <div style={{ ...box, right: cx - sz / 2, top: botCenterPx - sz / 2 }}>
        <FiducialMark />
      </div>
    </>
  );
}

export function SheetFooterChrome({ pwMm, sheetUuid }: { pwMm: number; sheetUuid: string }) {
  const lm = contentLeftMm() * PX_MM;
  const rm = PAGE_MARGIN_MM * PX_MM;
  const span = pwMm * PX_MM - lm - rm;
  const fh = SHEET_FOOTER_LINE_MM * PX_MM;
  const uid = (sheetUuid || "PREVIEW00").slice(0, 8).toUpperCase();
  const dot = Math.max(5, fh * 0.42);
  return (
    <div
      className="pointer-events-none absolute flex flex-col"
      style={{ zIndex: 10, left: lm, right: rm, bottom: 0, height: fh }}
    >
      <div style={{ height: 1.25, background: C_MAG, width: "100%", flexShrink: 0 }} />
      <div className="flex min-h-0 flex-1 items-center gap-0.5" style={{ color: "#111", marginTop: 2 }}>
        <div className="flex shrink-0 items-center gap-0.5" style={{ width: span * 0.23, fontSize: Math.max(5.2, fh * 0.28) }}>
          <span className="inline-block shrink-0 rounded-full bg-black" style={{ width: dot, height: dot }} />
          <span className="min-w-0 leading-tight">Düzgün qaralama</span>
        </div>
        <div className="flex shrink-0 items-center gap-0.5" style={{ width: span * 0.24, fontSize: Math.max(5.2, fh * 0.28) }}>
          <span
            className="inline-flex shrink-0 items-center justify-center rounded-full border border-black bg-white"
            style={{ width: dot, height: dot, fontSize: dot * 0.55, fontWeight: 700, lineHeight: 1 }}
          >
            ✕
          </span>
          <span className="min-w-0 leading-tight">Səhv qaralama</span>
        </div>
        <div className="min-w-0 flex-1" />
        <div className="shrink-0 text-right leading-tight text-slate-500" style={{ width: span * 0.2, fontSize: Math.max(4.8, fh * 0.26) }}>
          Kart: {uid}…
        </div>
      </div>
    </div>
  );
}

export function SheetQrPlaceholder() {
  const sz = 13 * PX_MM;
  const fi = FIDUCIAL_INSET_MM * PX_MM;
  const fro = FIDUCIAL_RO_MM * PX_MM;
  const gap = 2.2 * PX_MM;
  const rightPx = fi + fro + gap;
  const bottom = SHEET_FOOTER_LINE_MM * PX_MM + 1 * PX_MM;
  return (
    <div
      className="pointer-events-none absolute flex flex-col items-center border border-dashed border-slate-400 bg-white"
      style={{
        zIndex: 11,
        width: sz,
        height: sz,
        right: Math.max(PAGE_MARGIN_MM * PX_MM, rightPx),
        bottom,
        fontSize: 5,
        color: "#64748b",
      }}
    >
      <span className="mt-0.5 opacity-70">QR</span>
    </div>
  );
}
