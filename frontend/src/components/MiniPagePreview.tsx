import { useEffect, useRef, useState } from "react";

type MiniPagePreviewProps = {
  to: string;
  title: string;
  subtitle?: string;
  height?: number;
  onOpenFull: (to: string) => void;
};

function buildEmbedUrl(to: string): string {
  if (!to) return "/?embed=1";
  const sep = to.includes("?") ? "&" : "?";
  return `${to}${sep}embed=1`;
}

const VIRTUAL_WIDTH = 1200;

export default function MiniPagePreview({
  to,
  title,
  subtitle,
  height = 250,
  onOpenFull,
}: MiniPagePreviewProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const [scale, setScale] = useState(0.5);
  const [loaded, setLoaded] = useState(false);

  const embedUrl = buildEmbedUrl(to);

  useEffect(() => {
    setLoaded(false);
  }, [embedUrl]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth || 600;
      setScale(Math.max(0.22, Math.min(1, w / VIRTUAL_WIDTH)));
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const virtualHeight = Math.round(height / scale);

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-sm transition hover:border-[#007aff]/60 hover:shadow-md">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 bg-[#f8f9fb] px-3 py-1.5">
        <div className="flex min-w-0 items-center gap-2">
          <span className="flex shrink-0 items-center gap-1" aria-hidden>
            <span className="h-2 w-2 rounded-full bg-rose-400/80" />
            <span className="h-2 w-2 rounded-full bg-amber-400/80" />
            <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
          </span>
          <span className="truncate text-[12px] font-semibold text-[#1d1d1f]">{title}</span>
          {subtitle ? (
            <span className="hidden truncate text-[11px] text-[#6e6e73] sm:inline">· {subtitle}</span>
          ) : null}
        </div>
        <button
          type="button"
          onClick={() => onOpenFull(to)}
          className="shrink-0 rounded-lg bg-[#007aff] px-2.5 py-1 text-[11px] font-semibold text-white transition hover:bg-[#0066d6]"
        >
          Tam səhifə →
        </button>
      </div>

      <div
        ref={wrapRef}
        style={{ height }}
        className="group relative w-full overflow-hidden bg-[#f5f5f7]"
      >
        {!loaded ? (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-[#f5f5f7]/90 text-[12px] font-medium text-[#6e6e73]">
            Səhifə kiçik pəncərədə açılır…
          </div>
        ) : null}

        <iframe
          key={embedUrl}
          src={embedUrl}
          title={title}
          onLoad={() => setLoaded(true)}
          tabIndex={-1}
          style={{
            width: VIRTUAL_WIDTH,
            height: virtualHeight,
            transform: `scale(${scale})`,
            transformOrigin: "top left",
          }}
          className="pointer-events-none block border-0 bg-white"
        />

        <button
          type="button"
          onClick={() => onOpenFull(to)}
          aria-label={`«${title}» tam səhifəsinə keç`}
          className="absolute inset-0 z-20 flex cursor-pointer items-end justify-end bg-transparent p-3 transition group-hover:bg-black/[0.06]"
        >
          <span className="rounded-full bg-[#1d1d1f]/85 px-3 py-1.5 text-[12px] font-semibold text-white opacity-85 shadow-md backdrop-blur-xs transition group-hover:scale-105 group-hover:opacity-100">
            ↗ Kliklə — tam səhifəyə keç
          </span>
        </button>
      </div>
    </div>
  );
}
