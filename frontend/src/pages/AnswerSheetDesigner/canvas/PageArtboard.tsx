import React from "react";
import { type Rect } from "../snapGuides";
import type { SheetConfig } from "../hooks/useSheetConfig";
import { PX_MM } from "./geometry";
import { SheetTimingStrip, SheetHeaderMag, SheetFiducials, SheetFooterChrome, SheetQrPlaceholder } from "./SheetChrome";

export function PageArtboard({
  pageNo,
  pageLabel,
  pwMm,
  phMm,
  sheetConfig,
  sheetUuidPreview,
  onBackgroundClick,
  scale = 1,
  onMarqueeEnd,
  children,
}: {
  /** Səhifə nömrəsi — səhifələr arası sürükləmədə hədəfi tapmaq üçün. */
  pageNo?: 1 | 2;
  pageLabel: string;
  pwMm: number;
  phMm: number;
  sheetConfig: SheetConfig;
  sheetUuidPreview?: string | null;
  onBackgroundClick?: () => void;
  scale?: number;
  /** Boş yerdən çərçivə çəkib seçmə (mm koordinatında); additive = Shift */
  onMarqueeEnd?: (rect: Rect, additive: boolean) => void;
  children: React.ReactNode;
}) {
  const Wpx = pwMm * PX_MM;
  const Hpx = phMm * PX_MM;
  const uuid = sheetUuidPreview || "PREVIEW00000000";
  const rootRef = React.useRef<HTMLDivElement | null>(null);
  const suppressClick = React.useRef(false);
  const [marquee, setMarquee] = React.useState<Rect | null>(null);

  const toMm = (clientX: number, clientY: number) => {
    const r = rootRef.current!.getBoundingClientRect();
    const k = PX_MM * Math.max(scale, 0.01);
    return { x: (clientX - r.left) / k, y: (clientY - r.top) / k };
  };

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!onMarqueeEnd || e.button !== 0) return;
    if ((e.target as HTMLElement).closest("[data-canvas-item]")) return;
    const startPx = { x: e.clientX, y: e.clientY };
    const a = toMm(e.clientX, e.clientY);
    const additive = e.shiftKey;
    let moved = false;
    const move = (ev: PointerEvent) => {
      if (!moved && Math.hypot(ev.clientX - startPx.x, ev.clientY - startPx.y) < 4) return;
      moved = true;
      const b = toMm(ev.clientX, ev.clientY);
      setMarquee({
        x: Math.min(a.x, b.x),
        y: Math.min(a.y, b.y),
        w: Math.abs(a.x - b.x),
        h: Math.abs(a.y - b.y),
      });
    };
    const up = (ev: PointerEvent) => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      setMarquee(null);
      if (!moved) return;
      suppressClick.current = true;
      window.setTimeout(() => {
        suppressClick.current = false;
      }, 0);
      const b = toMm(ev.clientX, ev.clientY);
      onMarqueeEnd({
        x: Math.min(a.x, b.x),
        y: Math.min(a.y, b.y),
        w: Math.abs(a.x - b.x),
        h: Math.abs(a.y - b.y),
      }, additive);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  return (
    <div className="space-y-2">
      <p className="text-center text-[10px] font-semibold uppercase tracking-widest text-slate-400">{pageLabel}</p>
      <div
        ref={rootRef}
        data-page-artboard={pageNo}
        className="relative cursor-default overflow-hidden rounded-2xl bg-white"
        style={{
          width: Wpx,
          height: Hpx,
          boxShadow: "0 4px 6px -1px rgba(0,0,0,0.07), 0 2px 4px -2px rgba(0,0,0,0.05), 0 0 0 1px rgba(0,0,0,0.08)",
        }}
        onPointerDown={onPointerDown}
        onClick={() => {
          if (suppressClick.current) return;
          onBackgroundClick?.();
        }}
      >
        <SheetTimingStrip phMm={phMm} />
        <SheetHeaderMag pwMm={pwMm} cfg={sheetConfig} />
        <div className="relative" style={{ zIndex: 4, width: Wpx, height: Hpx }}>
          {children}
        </div>
        <SheetFooterChrome pwMm={pwMm} sheetUuid={uuid} />
        <SheetQrPlaceholder />
        <SheetFiducials phMm={phMm} />
        {marquee ? (
          <div
            aria-hidden
            className="pointer-events-none absolute border border-[#006b3d] bg-[#006b3d]/10"
            style={{
              left: marquee.x * PX_MM,
              top: marquee.y * PX_MM,
              width: marquee.w * PX_MM,
              height: marquee.h * PX_MM,
              zIndex: 95,
            }}
          />
        ) : null}
      </div>
    </div>
  );
}
