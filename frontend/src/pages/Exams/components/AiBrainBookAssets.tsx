import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  ASSET_CATEGORY_LABELS,
  getAssetImage,
  listBookAssets,
  reextractAssets,
  updateAsset,
  type AiBrainBook,
  type BookAsset,
} from "../../../api/aiBrainBooks";
import { examSecondaryBtn } from "./examUiTokens";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;

function AssetImage({ id, alt }: { id: number; alt: string }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    let made: string | null = null;
    getAssetImage(id)
      .then((blob) => {
        made = URL.createObjectURL(blob);
        if (alive) setUrl(made);
        else URL.revokeObjectURL(made);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [id]);
  return url ? (
    <img src={url} alt={alt} className="h-36 w-full rounded-[8px] bg-white object-contain" />
  ) : (
    <div className="h-36 w-full animate-pulse rounded-[8px] bg-[#e8e8ed]" />
  );
}

export default function AiBrainBookAssets({ book }: { book: AiBrainBook }) {
  const qc = useQueryClient();
  const [tab, setTab] = useState<"image" | "passage">("image");
  const [showHidden, setShowHidden] = useState(false);
  const [openText, setOpenText] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const assetsQ = useQuery({
    queryKey: ["ai-brain-book-assets", book.id, book.assets_status, book.assets_message],
    queryFn: () => listBookAssets(book.id),
  });
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["ai-brain-book-assets", book.id] }),
      qc.invalidateQueries({ queryKey: ["ai-brain-books"] }),
    ]);
  const hideMut = useMutation({
    mutationFn: (a: BookAsset) => updateAsset(a.id, { hidden: !a.hidden }),
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Dəyişmədi"),
  });
  const extractMut = useMutation({
    mutationFn: () => reextractAssets(book.id),
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Növbəyə qoyulmadı"),
  });

  const all = assetsQ.data ?? [];
  const ofKind = all.filter((a) => a.kind === tab);
  const hiddenCount = ofKind.filter((a) => a.hidden).length;
  const shown = showHidden ? ofKind : ofKind.filter((a) => !a.hidden);
  const busy = book.assets_status === "processing" || book.assets_status === "pending";
  const count = (k: BookAsset["kind"]) => all.filter((a) => a.kind === k && !a.hidden).length;

  return (
    <div className="mt-3 space-y-3 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1 rounded-[10px] bg-[#e8e8ed] p-0.5 text-[13px]">
          {(["image", "passage"] as const).map((k) => (
            <button
              key={k}
              type="button"
              className={`rounded-[8px] px-3 py-1 ${tab === k ? "bg-white font-semibold shadow-sm" : "text-[#3a3a3c]"}`}
              onClick={() => setTab(k)}
            >
              {k === "image" ? `Şəkillər və sxemlər (${count("image")})` : `Oxu mətnləri (${count("passage")})`}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          {hiddenCount ? (
            <label className="flex items-center gap-1.5 text-[12px] text-[#6e6e73]">
              <input type="checkbox" checked={showHidden} onChange={(e) => setShowHidden(e.target.checked)} />
              Gizlədilənlər ({hiddenCount})
            </label>
          ) : null}
          <button
            type="button"
            className={smallBtn}
            disabled={book.topics_status !== "ready" || busy || extractMut.isPending}
            onClick={() => {
              if (!all.length || window.confirm("Materiallar yenidən çıxarılsın? Etdiyiniz dəyişikliklər silinəcək.")) extractMut.mutate();
            }}
          >
            {busy ? "Çıxarılır…" : "Yenidən çıxar"}
          </button>
        </div>
      </div>
      {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
      {assetsQ.isLoading ? <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p> : null}
      {!assetsQ.isLoading && !shown.length ? (
        <p className="text-[13px] text-[#6e6e73]">
          {busy ? book.assets_message || "Növbədə" : tab === "image" ? "Şəkil tapılmadı" : "Oxu mətni tapılmadı"}
        </p>
      ) : null}

      {tab === "image" && shown.length ? (
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {shown.map((a) => (
            <li key={a.id} className={`space-y-1 rounded-[10px] bg-white p-2 ring-1 ring-slate-200 ${a.hidden ? "opacity-50" : ""}`}>
              <AssetImage id={a.id} alt={a.description || a.caption || `s. ${a.page_no}`} />
              <div className="flex items-center justify-between gap-1 text-[11px] text-[#6e6e73]">
                <span>
                  {a.category ? <span className="font-semibold text-[#1d1d1f]">{ASSET_CATEGORY_LABELS[a.category] ?? a.category}</span> : null}
                  {a.category ? " · " : ""}s. {a.page_no}
                </span>
                <button type="button" className="text-[#007aff] hover:underline" onClick={() => hideMut.mutate(a)}>
                  {a.hidden ? "Göstər" : "Gizlət"}
                </button>
              </div>
              {a.topic_title ? <p className="truncate text-[11px] text-[#3a3a3c]" title={a.topic_title}>{a.topic_title}</p> : null}
              {a.description || a.caption ? (
                <p className="line-clamp-3 text-[12px] text-[#1d1d1f]" title={a.description || a.caption || ""}>
                  {a.description || a.caption}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {tab === "passage" && shown.length ? (
        <ul className="space-y-2">
          {shown.map((a) => (
            <li key={a.id} className={`rounded-[10px] bg-white p-3 ring-1 ring-slate-200 ${a.hidden ? "opacity-50" : ""}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button type="button" className="text-left" onClick={() => setOpenText(openText === a.id ? null : a.id)}>
                  <span className="text-[14px] font-semibold text-[#1d1d1f]">{a.title || "Adsız mətn"}</span>
                  <span className="ml-2 text-[12px] text-[#6e6e73]">
                    {a.category} · {a.word_count} söz · s. {a.page_no}
                    {a.topic_title ? ` · ${a.topic_title}` : ""}
                  </span>
                </button>
                <button type="button" className="text-[12px] text-[#007aff] hover:underline" onClick={() => hideMut.mutate(a)}>
                  {a.hidden ? "Göstər" : "Gizlət"}
                </button>
              </div>
              {openText === a.id ? (
                <p className="mt-2 whitespace-pre-wrap text-[13px] leading-relaxed text-[#1d1d1f]">{a.text}</p>
              ) : (
                <p className="mt-1 line-clamp-2 text-[12px] text-[#3a3a3c]">{a.text}</p>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
