import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { getBookPageImage } from "../../api/aiBrainSets";

type Props = { bookId: number; title: string; page: number; from: number; to: number; onClose: () => void };

export default function BookPageViewer({ bookId, title, page, from, to, onClose }: Props) {
  const [cur, setCur] = useState(page);
  const q = useQuery({
    queryKey: ["brain-book-page", bookId, cur],
    queryFn: () => getBookPageImage(bookId, cur),
    staleTime: 60_000,
  });
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    if (!q.data) return setSrc(null);
    const url = URL.createObjectURL(q.data);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [q.data]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowLeft") setCur((p) => Math.max(from, p - 1));
      else if (e.key === "ArrowRight") setCur((p) => Math.min(to, p + 1));
      else if ((e.ctrlKey || e.metaKey) && ["s", "p"].includes(e.key.toLowerCase())) e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [from, to, onClose]);

  const btn = "rounded-lg bg-white/15 px-3 py-1.5 text-[13px] font-semibold text-white hover:bg-white/25 disabled:opacity-40";
  return createPortal(
    <div
      className="fixed inset-0 z-[1000] flex flex-col bg-black/85 select-none"
      onContextMenu={(e) => e.preventDefault()}
      onClick={onClose}
    >
      <div className="flex items-center gap-2 px-4 py-2 text-white" onClick={(e) => e.stopPropagation()}>
        <p className="min-w-0 flex-1 truncate text-[13px] font-semibold">{title}</p>
        <button type="button" className={btn} disabled={cur <= from} onClick={() => setCur(cur - 1)}>
          ‹
        </button>
        <span className="text-[13px] tabular-nums">
          s. {cur} {from !== to ? `(${from}–${to})` : ""}
        </span>
        <button type="button" className={btn} disabled={cur >= to} onClick={() => setCur(cur + 1)}>
          ›
        </button>
        <button type="button" className={btn} onClick={onClose}>
          ✕
        </button>
      </div>
      <div className="flex min-h-0 flex-1 items-start justify-center overflow-auto p-3" onClick={(e) => e.stopPropagation()}>
        {q.isError ? <p className="text-[13px] text-red-300">Səhifə açılmadı.</p> : null}
        {src ? (
          <img
            src={src}
            alt={`s. ${cur}`}
            draggable={false}
            onDragStart={(e) => e.preventDefault()}
            className="max-w-full rounded bg-white shadow-xl md:max-w-[860px]"
          />
        ) : (
          <div className="mt-20 h-1.5 w-48 animate-pulse rounded-full bg-white/30" />
        )}
      </div>
    </div>,
    document.body,
  );
}
