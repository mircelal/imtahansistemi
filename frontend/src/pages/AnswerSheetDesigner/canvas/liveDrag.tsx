import React from "react";
import { type Guide } from "../snapGuides";
import { PX_MM, px, dragTransformCss } from "./geometry";

// ─── Canlı sürükləmə vəziyyəti (yalnız abunəçiləri yeniləyir; bütün kanvası yox) ─────────

export type LiveSnap = {
  activeId: string | null;
  /** Sürüklənən elementin (və qrup üzvlərinin) son — yapışma/hədd tətbiq olunmuş — yerdəyişməsi, mm */
  dxMm: number;
  dyMm: number;
  groupIds: string[];
  guides: Guide[];
  label: { text: string; xMm: number; yMm: number; page: 1 | 2 } | null;
};

export const EMPTY_LIVE: LiveSnap = { activeId: null, dxMm: 0, dyMm: 0, groupIds: [], guides: [], label: null };

export type LiveStore = {
  get: () => LiveSnap;
  set: (next: LiveSnap) => void;
  subscribe: (fn: () => void) => () => void;
};

export function createLiveStore(): LiveStore {
  let snap = EMPTY_LIVE;
  const listeners = new Set<() => void>();
  return {
    get: () => snap,
    set: (next) => {
      snap = next;
      listeners.forEach((fn) => fn());
    },
    subscribe: (fn) => {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
  };
}

export const LiveStoreContext = React.createContext<LiveStore>(createLiveStore());

export function useLive(): LiveSnap {
  const store = React.useContext(LiveStoreContext);
  return React.useSyncExternalStore(store.subscribe, store.get, store.get);
}

/** Sürüklənən (və ya qrupla sürüklənən) elementin transformu: canlı yerdəyişmə varsa o, yoxsa dnd-kit-in. */
export function useDragTransform(
  id: string,
  dnd: { x: number; y: number } | null,
  scale: number,
): string | undefined {
  const live = useLive();
  const moving = live.activeId != null && (live.activeId === id || live.groupIds.includes(id));
  if (moving) return `translate3d(${live.dxMm * PX_MM}px, ${live.dyMm * PX_MM}px, 0)`;
  return dragTransformCss(dnd, scale);
}

/** Bələdçi xətləri və X/Y etiketi — səhifənin üstündə (miqyaslı koordinatda). */
export function GuidesLayer({ page, scale }: { page: 1 | 2; scale: number }) {
  const live = useLive();
  if (live.activeId == null) return null;
  const line = 1 / Math.max(scale, 0.1);
  const showLabel = live.label && live.label.page === page;
  return (
    <div className="pointer-events-none absolute inset-0" style={{ zIndex: 90 }} aria-hidden>
      {live.label && live.label.page === page
        ? live.guides.map((g, i) =>
            g.axis === "x" ? (
              <div
                key={i}
                className="absolute bg-[#006b3d]"
                style={{
                  left: g.posMm * PX_MM - line / 2,
                  top: g.fromMm * PX_MM,
                  width: line,
                  height: (g.toMm - g.fromMm) * PX_MM,
                }}
              />
            ) : (
              <div
                key={i}
                className="absolute bg-[#006b3d]"
                style={{
                  top: g.posMm * PX_MM - line / 2,
                  left: g.fromMm * PX_MM,
                  height: line,
                  width: (g.toMm - g.fromMm) * PX_MM,
                }}
              />
            ),
          )
        : null}
      {showLabel ? (
        <div
          className="absolute whitespace-nowrap rounded bg-slate-900/90 px-1.5 py-1 font-mono text-[11px] leading-none text-white shadow"
          style={{
            left: live.label!.xMm * PX_MM,
            top: live.label!.yMm * PX_MM,
            transform: `translateY(calc(-100% - ${6 / Math.max(scale, 0.1)}px)) scale(${1 / Math.max(scale, 0.1)})`,
            transformOrigin: "left bottom",
          }}
        >
          {live.label!.text}
        </div>
      ) : null}
    </div>
  );
}

/** Sağ-alt künc tutacağı: ölçü dəyişdirmə (dnd-kit sürükləməsindən müstəqil). */
export function ResizeHandle({
  scale,
  baseW,
  baseH,
  onResize,
}: {
  scale: number;
  baseW: number;
  baseH: number;
  /** Yeni ölçü (mm) — başlanğıc ölçüyə sürükləmə fərqi əlavə olunub */
  onResize: (wMm: number, hMm: number) => void;
}) {
  const start = React.useRef<{ x: number; y: number; w: number; h: number } | null>(null);
  const raf = React.useRef<number | null>(null);
  const size = 12 / Math.max(scale, 0.1);
  return (
    <div
      role="separator"
      aria-label="Ölçünü dəyiş"
      title="Ölçünü dəyiş"
      className="absolute z-[70] cursor-nwse-resize touch-none rounded-sm border-2 border-white bg-[#006b3d] shadow"
      style={{ right: -size / 2, bottom: -size / 2, width: size, height: size }}
      onPointerDown={(e) => {
        e.stopPropagation();
        e.preventDefault();
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        start.current = { x: e.clientX, y: e.clientY, w: baseW, h: baseH };
      }}
      onPointerMove={(e) => {
        const s = start.current;
        if (!s) return;
        const dx = (e.clientX - s.x) / (PX_MM * Math.max(scale, 0.01));
        const dy = (e.clientY - s.y) / (PX_MM * Math.max(scale, 0.01));
        if (raf.current != null) cancelAnimationFrame(raf.current);
        raf.current = requestAnimationFrame(() => {
          raf.current = null;
          onResize(s.w + dx, s.h + dy);
        });
      }}
      onPointerUp={(e) => {
        start.current = null;
        try {
          (e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId);
        } catch {
          /* artıq buraxılıb */
        }
      }}
      onClick={(e) => e.stopPropagation()}
    />
  );
}
