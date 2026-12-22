import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  BLOOM_LABELS,
  difficultyTone,
  extractBookTopics,
  listBookTopics,
  reanalyzeBook,
  saveBookTopics,
  type AiBrainBook,
  type BookTopicInput,
  type TopicMetrics,
} from "../../../api/aiBrainBooks";
import { examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const cell = "min-h-8 rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200";

function metricsTitle(m: TopicMetrics | null) {
  if (!m) return "";
  return [
    `Bloom orta: ${m.bloom_avg ?? "—"} (${m.tasks} tapşırıq)`,
    m.bloom.some(Boolean) ? m.bloom.map((n, i) => `${BLOOM_LABELS[i]}: ${n}`).join(", ") : null,
    `Həll addımı orta: ${m.steps_avg ?? "—"}`,
    `Cümlə uzunluğu: ${m.sentence_len} söz · uzun sözlər ${Math.round(m.long_ratio * 100)}%`,
    `Yeni anlayışlar (${m.concepts}): ${m.concept_list.slice(0, 12).join(", ")}`,
  ]
    .filter(Boolean)
    .join("\n");
}

function pagesLabel(start: number | null, end: number | null) {
  if (!start) return "səhifə yoxdur";
  return end && end !== start ? `s. ${start}–${end}` : `s. ${start}`;
}

export default function AiBrainBookTopics({ book }: { book: AiBrainBook }) {
  const qc = useQueryClient();
  const [draft, setDraft] = useState<BookTopicInput[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const topicsQ = useQuery({
    queryKey: ["ai-brain-book-topics", book.id, book.topics_status, book.analysis_status, book.analysis_message],
    queryFn: () => listBookTopics(book.id),
  });
  const refresh = () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["ai-brain-book-topics", book.id] }),
      qc.invalidateQueries({ queryKey: ["ai-brain-books"] }),
    ]);

  const saveMut = useMutation({
    mutationFn: (items: BookTopicInput[]) => saveBookTopics(book.id, items),
    onSuccess: async () => {
      setErr(null);
      setDraft(null);
      await refresh();
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yadda saxlanmadı"),
  });
  const extractMut = useMutation({
    mutationFn: () => extractBookTopics(book.id),
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Növbəyə qoyulmadı"),
  });

  const analyzeMut = useMutation({
    mutationFn: () => reanalyzeBook(book.id),
    onSuccess: refresh,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Növbəyə qoyulmadı"),
  });

  const topics = topicsQ.data ?? [];
  const analyzing = book.analysis_status === "processing" || book.analysis_status === "pending";
  const busy = book.topics_status === "processing" || book.topics_status === "pending";
  const readDone = book.status === "ready" || book.status === "partial";
  const patch = (i: number, p: Partial<BookTopicInput>) => setDraft((d) => d!.map((t, j) => (j === i ? { ...t, ...p } : t)));
  const num = (v: string) => (v ? Math.max(1, Number(v)) : null);

  const header = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <p className="text-[13px] font-semibold text-[#1d1d1f]">
        Mövzular{book.topics_message ? <span className="font-normal text-[#6e6e73]"> · {book.topics_message}</span> : null}
      </p>
      {draft ? (
        <div className="flex gap-2">
          <button type="button" className={smallBtn} onClick={() => setDraft(null)}>Ləğv et</button>
          <button
            type="button"
            className={`${examPrimaryBtn} !min-h-8 !px-3 !text-[13px]`}
            disabled={saveMut.isPending}
            onClick={() => saveMut.mutate(draft.filter((t) => t.title.trim()))}
          >
            {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
          </button>
        </div>
      ) : (
        <div className="flex gap-2">
          <button
            type="button"
            className={smallBtn}
            onClick={() => setDraft(topics.map(({ section, title, start_page, end_page }) => ({ section, title, start_page, end_page })))}
          >
            Düzəlt
          </button>
          <button
            type="button"
            className={smallBtn}
            disabled={!readDone || busy || extractMut.isPending}
            onClick={() => {
              if (!topics.length || window.confirm("Mövzular yenidən çıxarılsın? Əl ilə etdiyiniz dəyişikliklər silinəcək.")) extractMut.mutate();
            }}
          >
            {busy ? "Çıxarılır…" : "Yenidən çıxar"}
          </button>
          <button
            type="button"
            className={smallBtn}
            disabled={book.topics_status !== "ready" || analyzing || analyzeMut.isPending}
            onClick={() => {
              if (window.confirm("Bütün mövzuların çətinliyi yenidən analiz edilsin? Bu, AI xərci tələb edir.")) analyzeMut.mutate();
            }}
          >
            {analyzing && book.topics_status === "ready" ? "Analiz gedir…" : "Yenidən analiz et"}
          </button>
        </div>
      )}
    </div>
  );

  if (draft) {
    return (
      <div className="mt-3 space-y-2 rounded-[12px] bg-[#f5f5f7] p-3">
        {header}
        {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
        <div className="space-y-1.5">
          {draft.map((t, i) => (
            <div key={i} className="grid grid-cols-[1fr_2fr_64px_64px_auto] items-center gap-1.5">
              <input className={cell} value={t.section ?? ""} onChange={(e) => patch(i, { section: e.target.value || null })} placeholder="Bölmə" />
              <input className={cell} value={t.title} onChange={(e) => patch(i, { title: e.target.value })} placeholder="Mövzu" />
              <input className={cell} type="number" min={1} value={t.start_page ?? ""} onChange={(e) => patch(i, { start_page: num(e.target.value) })} placeholder="Başl." title="Başlanğıc PDF səhifəsi" />
              <input className={cell} type="number" min={1} value={t.end_page ?? ""} onChange={(e) => patch(i, { end_page: num(e.target.value) })} placeholder="Son" title="Son PDF səhifəsi" />
              <button type="button" className="min-h-8 rounded-[8px] px-2 text-[13px] text-rose-600 hover:bg-rose-50" onClick={() => setDraft((d) => d!.filter((_, j) => j !== i))} aria-label="Sil">
                ✕
              </button>
            </div>
          ))}
        </div>
        <button
          type="button"
          className={smallBtn}
          onClick={() => setDraft((d) => [...d!, { section: d![d!.length - 1]?.section ?? null, title: "", start_page: null, end_page: null }])}
        >
          + Mövzu əlavə et
        </button>
      </div>
    );
  }

  const groups: { section: string | null; items: typeof topics }[] = [];
  for (const t of topics) {
    const last = groups[groups.length - 1];
    if (last && last.section === t.section) last.items.push(t);
    else groups.push({ section: t.section, items: [t] });
  }

  return (
    <div className="mt-3 space-y-2 rounded-[12px] bg-[#f5f5f7] p-3">
      {header}
      {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
      {!readDone ? <p className="text-[12px] text-[#6e6e73]">Kitab oxunub qurtarandan sonra mövzular avtomatik çıxarılacaq.</p> : null}
      {readDone && !busy && !topics.length ? <p className="text-[12px] text-[#6e6e73]">Mövzu yoxdur — «Düzəlt» ilə əl ilə əlavə edin.</p> : null}
      {groups.map((g, gi) => (
        <div key={gi}>
          {g.section ? <p className="mt-1 text-[12px] font-semibold uppercase tracking-wide text-[#6e6e73]">{g.section}</p> : null}
          <ul className="mt-0.5 space-y-0.5">
            {g.items.map((t) => (
              <li key={t.id} className="flex items-baseline justify-between gap-3 rounded-md bg-white px-2 py-1 text-[13px]">
                <span className="text-[#1d1d1f]">{t.title}</span>
                <span className="flex shrink-0 items-baseline gap-2 text-[12px] text-[#6e6e73]">
                  {t.difficulty != null ? (
                    <span title={metricsTitle(t.metrics)} className={`cursor-help rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${difficultyTone(t.difficulty).cls}`}>
                      {Math.round(t.difficulty)} · {difficultyTone(t.difficulty).label}
                    </span>
                  ) : null}
                  {pagesLabel(t.start_page, t.end_page)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
