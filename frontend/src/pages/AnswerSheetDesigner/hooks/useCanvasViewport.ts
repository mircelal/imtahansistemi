import { useCallback, useEffect, useRef, useState } from "react";

export const MIN_ZOOM = 10;
export const MAX_ZOOM = 300;

export function clampZoomValue(z: number): number {
  return Math.round(Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, z)));
}

type Options = {
  zoom: number;
  setZoom: (z: number) => void;
  /** Kartın piksel ölçüsü (100% zoomda): kanvasa sığdırma hesabı üçün. */
  pagePx: { w: number; h: number; extraH?: number };
  enabled: boolean;
};

/**
 * Canva tipli kanvas baxışı: Ctrl+təkər (kursor ətrafında) zoom, Space/orta düymə ilə pan,
 * «səhifəyə / enə sığdır». Scroll konteyneri `containerRef` ilə bağlanır.
 */
export function useCanvasViewport({ zoom, setZoom, pagePx, enabled }: Options) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  const [spaceDown, setSpaceDown] = useState(false);
  const [panning, setPanning] = useState(false);
  const panRef = useRef<{ x: number; y: number; left: number; top: number } | null>(null);

  /** Zoomu dəyişir; `anchor` (konteynerə nisbətən px) altındakı nöqtə yerində qalır. */
  const zoomTo = useCallback(
    (next: number, anchor?: { x: number; y: number }) => {
      const el = containerRef.current;
      const prev = zoomRef.current;
      const z = clampZoomValue(next);
      if (z === prev) return;
      if (el) {
        const ax = anchor?.x ?? el.clientWidth / 2;
        const ay = anchor?.y ?? el.clientHeight / 2;
        const ratio = z / prev;
        const nextLeft = (el.scrollLeft + ax) * ratio - ax;
        const nextTop = (el.scrollTop + ay) * ratio - ay;
        zoomRef.current = z;
        setZoom(z);
        requestAnimationFrame(() => {
          el.scrollLeft = Math.max(0, nextLeft);
          el.scrollTop = Math.max(0, nextTop);
        });
      } else {
        setZoom(z);
      }
    },
    [setZoom],
  );

  const fit = useCallback(
    (mode: "page" | "width", maxZoom = MAX_ZOOM) => {
      const el = containerRef.current;
      if (!el) return;
      const padX = 48;
      const padY = 48;
      const availW = Math.max(120, el.clientWidth - padX);
      const availH = Math.max(120, el.clientHeight - padY - (pagePx.extraH ?? 0));
      const byW = (availW / Math.max(1, pagePx.w)) * 100;
      const byH = (availH / Math.max(1, pagePx.h)) * 100;
      const z = clampZoomValue(Math.min(maxZoom, mode === "width" ? byW : Math.min(byW, byH)));
      zoomRef.current = z;
      setZoom(z);
      requestAnimationFrame(() => {
        el.scrollTo({ left: 0, top: 0 });
      });
    },
    [pagePx.w, pagePx.h, pagePx.extraH, setZoom],
  );

  // Ctrl/Cmd + təkər = zoom (brauzer səhifə zoomunu söndür)
  useEffect(() => {
    const el = containerRef.current;
    if (!el || !enabled) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      const factor = Math.exp(-e.deltaY * 0.0015);
      zoomTo(zoomRef.current * factor, { x: e.clientX - rect.left, y: e.clientY - rect.top });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [enabled, zoomTo]);

  // Space basılı = pan rejimi
  useEffect(() => {
    if (!enabled) return;
    const isTyping = (t: EventTarget | null) => {
      const n = t as HTMLElement | null;
      if (!n) return false;
      const tag = n.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || n.isContentEditable;
    };
    const down = (e: KeyboardEvent) => {
      if (e.code === "Space" && !isTyping(e.target)) {
        e.preventDefault();
        setSpaceDown(true);
      }
    };
    const up = (e: KeyboardEvent) => {
      if (e.code === "Space") setSpaceDown(false);
    };
    const blur = () => setSpaceDown(false);
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", blur);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", blur);
    };
  }, [enabled]);

  const onPointerDownCapture = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (!enabled) return;
      const isPan = e.button === 1 || (e.button === 0 && spaceDown);
      if (!isPan) return;
      const el = containerRef.current;
      if (!el) return;
      e.preventDefault();
      e.stopPropagation(); // dnd-kit sürükləməsi başlamasın
      panRef.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
      setPanning(true);
      el.setPointerCapture(e.pointerId);
    },
    [enabled, spaceDown],
  );

  const onPointerMove = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    const p = panRef.current;
    const el = containerRef.current;
    if (!p || !el) return;
    el.scrollLeft = p.left - (e.clientX - p.x);
    el.scrollTop = p.top - (e.clientY - p.y);
  }, []);

  const endPan = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (!panRef.current) return;
    panRef.current = null;
    setPanning(false);
    try {
      containerRef.current?.releasePointerCapture(e.pointerId);
    } catch {
      /* artıq buraxılıb */
    }
  }, []);

  return {
    containerRef,
    zoomTo,
    fit,
    spaceDown,
    panning,
    containerHandlers: {
      onPointerDownCapture,
      onPointerMove,
      onPointerUp: endPan,
      onPointerCancel: endPan,
    },
  };
}
