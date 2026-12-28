import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { difficultyTone } from "../../api/aiBrainBooks";
import { getSetItems, ORIGIN_LABELS, QTYPE_LABELS, TARGET_LABELS, type SetItem } from "../../api/aiBrainSets";
import type { BrainCard } from "../../api/systemBrain";
import { useAuthStore } from "../../store/authStore";
import BookPageViewer from "./BookPageViewer";

const BLOOM = ["xatırlama", "anlama", "tətbiq", "təhlil", "qiymətləndirmə", "yaratma"];

const plain = (html: string | null | undefined) =>
  (html ?? "").replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/[ \t]+/g, " ").trim();

const itemIdsOf = (card: BrainCard) =>
  (new URLSearchParams((card.to ?? "").split("?")[1] ?? "").get("aiItems") ?? "")
    .split(",")
    .map(Number)
    .filter((n) => n > 0);

function pageRange(it: SetItem) {
  const page = it.source_page ?? it.topic_start_page;
  if (!it.book_id || !page) return null;
  const from = Math.min(page, it.topic_start_page ?? page);
  const to = Math.max(page, it.topic_end_page ?? it.topic_start_page ?? page);
  return to - from > 20 ? { page, from: page, to: page } : { page, from, to };
}

function ItemBlock({ it, onOpenFull }: { it: SetItem; onOpenFull: (to: string) => void }) {
  const isAdmin = useAuthStore((s) => s.user?.role) === "admin";
  const answer = it.options?.correct_key ?? it.answer_1 ?? "—";
  const tone = it.difficulty != null ? difficultyTone(it.difficulty) : null;
  const [viewer, setViewer] = useState(false);
  const pages = pageRange(it);
  return (
    <div className="space-y-1.5 rounded-xl border border-slate-200 bg-white p-3 text-[13px] text-[#1d1d1f]">
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="text-[14px] font-bold">{it.number}.</span>
        <span className="rounded-md bg-[#e8e8ed] px-1.5 py-0.5">{QTYPE_LABELS[it.multi ? "multi" : it.qtype]}</span>
        <span className="rounded-md bg-[#e8e8ed] px-1.5 py-0.5">{ORIGIN_LABELS[it.origin]}</span>
        <span className="text-[#6e6e73]">hədəf: {TARGET_LABELS[it.target]}</span>
        {tone ? <span className={`rounded-md px-1.5 py-0.5 font-semibold ${tone.cls}`}>{Math.round(it.difficulty!)} · {tone.label}</span> : null}
        {it.bloom ? (
          <span className="text-[#6e6e73]">
            Bloom {it.bloom} ({BLOOM[it.bloom - 1] ?? ""}) · {it.steps ?? "?"} addım
          </span>
        ) : null}
        {it.topic_title ? (
          <span className="text-[#6e6e73]">
            · {it.book_title ? `${it.book_title} — ` : ""}
            {it.topic_title}
            {it.source_page ? `, s. ${it.source_page}` : ""}
          </span>
        ) : null}
        {pages ? (
          <button
            type="button"
            onClick={() => setViewer(true)}
            className="rounded-md bg-violet-100 px-1.5 py-0.5 font-semibold text-violet-800 hover:bg-violet-200"
          >
            📖 Səhifəyə bax
          </button>
        ) : null}
      </div>
      {viewer && pages ? (
        <BookPageViewer
          bookId={it.book_id!}
          title={`${it.book_title ?? "Dərslik"} — ${it.topic_title ?? ""}`}
          {...pages}
          onClose={() => setViewer(false)}
        />
      ) : null}
      {it.passage ? <p className="whitespace-pre-wrap rounded-lg bg-amber-50 p-2 text-[12px]">{plain(it.passage)}</p> : null}
      <p className="whitespace-pre-wrap font-medium">{plain(it.stem) || "—"}</p>
      {it.options?.choices?.length ? (
        <ul className="space-y-0.5 pl-3">
          {it.options.choices.map((c) => (
            <li key={c.key} className={c.key === answer ? "font-semibold text-emerald-700" : ""}>
              {c.key}) {plain(c.text)}
            </li>
          ))}
        </ul>
      ) : null}
      <p className="text-[12px]">
        <b>Cavab: {answer}</b>
      </p>
      {it.explanation ? (
        <p className="whitespace-pre-wrap rounded-lg bg-[#f5f5f7] p-2 text-[12.5px]">
          <b>İzah:</b> {plain(it.explanation)}
        </p>
      ) : null}
      {it.flag_reason ? <p className="text-[12px] text-amber-800">Yoxlanmalı: {it.flag_reason}</p> : null}
      {it.set_id && isAdmin ? (
        <button
          type="button"
          onClick={() => onOpenFull(`/exams/yarat?intent=questions&aiSet=${it.set_id}`)}
          className="text-[11.5px] font-semibold text-violet-700 hover:underline"
        >
          Dəsti aç →
        </button>
      ) : null}
    </div>
  );
}

export default function BrainSetCard({ card, onOpenFull }: { card: BrainCard; onOpenFull: (to: string) => void }) {
  const ids = itemIdsOf(card);
  const q = useQuery({
    queryKey: ["brain-items", ids.join(",")],
    queryFn: () => getSetItems(ids),
    enabled: ids.length > 0,
    staleTime: 60_000,
  });
  return (
    <div className="w-full min-w-0 space-y-2 rounded-2xl border border-violet-200 bg-violet-50/50 p-3">
      <p className="text-[13px] font-semibold text-[#1d1d1f]">🧠 {card.title}</p>
      {q.isLoading ? <div className="h-1.5 w-full animate-pulse rounded-full bg-violet-200" /> : null}
      {q.isError ? <p className="text-[12px] text-red-600">Suallar yüklənmədi.</p> : null}
      {q.data?.map((it) => <ItemBlock key={it.id} it={it} onOpenFull={onOpenFull} />)}
    </div>
  );
}
