import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { difficultyTone, gradeLabel, SECTOR_LABELS } from "../../../api/aiBrainBooks";
import {
  getMediaBlob,
  getSet,
  ORIGIN_LABELS,
  QTYPE_LABELS,
  regenerateSetItem,
  retrySet,
  TARGET_LABELS,
  updateSetItem,
  type AiBrainSet,
  type SetItem,
} from "../../../api/aiBrainSets";
import AiBrainSetOutputs from "./AiBrainSetOutputs";
import { examSecondaryBtn } from "./examUiTokens";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const STATUS: Record<SetItem["status"], { label: string; cls: string }> = {
  pending: { label: "Növbədə", cls: "bg-slate-100 text-slate-600" },
  checking: { label: "Yoxlanır", cls: "bg-slate-100 text-slate-600" },
  draft: { label: "Hazır", cls: "bg-sky-100 text-sky-800" },
  flagged: { label: "Yoxlanmalı", cls: "bg-amber-100 text-amber-900" },
  approved: { label: "Təsdiqləndi", cls: "bg-emerald-100 text-emerald-800" },
  rejected: { label: "Rədd edildi", cls: "bg-rose-100 text-rose-700" },
  error: { label: "Xəta", cls: "bg-rose-100 text-rose-700" },
};
type Filter = "all" | "flagged" | "open";

function MediaImage({ url }: { url: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    let made: string | null = null;
    getMediaBlob(url)
      .then((b) => {
        made = URL.createObjectURL(b);
        if (alive) setSrc(made);
        else URL.revokeObjectURL(made);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
      if (made) URL.revokeObjectURL(made);
    };
  }, [url]);
  return src ? <img src={src} alt="" className="max-h-64 rounded-[8px] ring-1 ring-slate-200" /> : <div className="h-32 w-48 animate-pulse rounded-[8px] bg-[#e8e8ed]" />;
}

function ItemCard({ it, onSaved }: { it: SetItem; onSaved: () => void }) {
  const [explanation, setExplanation] = useState(it.explanation ?? "");
  const [answer, setAnswer] = useState(it.options?.correct_key ?? "");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    setExplanation(it.explanation ?? "");
    setAnswer(it.options?.correct_key ?? "");
  }, [it.explanation, it.options?.correct_key]);
  const save = useMutation({
    mutationFn: (body: Parameters<typeof updateSetItem>[1]) => updateSetItem(it.id, body),
    onSuccess: () => {
      setErr(null);
      onSaved();
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Saxlanmadı"),
  });
  const regen = useMutation({
    mutationFn: () => regenerateSetItem(it.id),
    onSuccess: onSaved,
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Növbəyə qoyulmadı"),
  });

  const busy = it.status === "pending" || it.status === "checking";
  const key = it.options?.correct_key ?? "";
  const choices = it.options?.choices ?? [];
  const pickChoice = (k: string) => {
    const next = it.multi ? [...new Set(key.includes(k) ? key.replace(k, "").split("") : [...key.split(""), k])].sort().join("") : k;
    if (next) save.mutate({ correct_key: next });
  };
  const tone = it.difficulty != null ? difficultyTone(it.difficulty) : null;

  return (
    <li className={`space-y-2 rounded-[10px] bg-white p-3 ring-1 ring-slate-200 ${it.status === "rejected" ? "opacity-60" : ""}`}>
      <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="text-[14px] font-bold text-[#1d1d1f]">{it.number}.</span>
        <span className="rounded-md bg-[#e8e8ed] px-1.5 py-0.5">{QTYPE_LABELS[it.multi ? "multi" : it.qtype]}</span>
        <span className="rounded-md bg-[#e8e8ed] px-1.5 py-0.5">{ORIGIN_LABELS[it.origin]}</span>
        <span className="text-[#6e6e73]">hədəf: {TARGET_LABELS[it.target]}</span>
        {tone ? <span className={`rounded-md px-1.5 py-0.5 font-semibold ${tone.cls}`}>{Math.round(it.difficulty!)} · {tone.label}</span> : null}
        {it.bloom ? <span className="text-[#6e6e73]">Bloom {it.bloom} · {it.steps ?? "?"} addım</span> : null}
        {it.topic_title ? <span className="text-[#6e6e73]">· {it.topic_title}{it.source_page ? `, s. ${it.source_page}` : ""}</span> : null}
        <span className={`ml-auto rounded-full px-2 py-0.5 font-semibold ${STATUS[it.status].cls}`}>{STATUS[it.status].label}</span>
      </div>
      {it.flag_reason && it.status !== "approved" ? <p className="text-[12px] text-amber-800">{it.flag_reason}</p> : null}
      {busy ? <p className="text-[13px] text-[#6e6e73]">{it.want_image ? "Şəkilli sual yazılır…" : "Yazılır…"}</p> : null}
      {it.stem ? <p className="whitespace-pre-wrap text-[14px] text-[#1d1d1f]">{it.stem}</p> : null}
      {it.image_url ? <MediaImage url={it.image_url} /> : null}
      {it.qtype === "choice_group" && choices.length ? (
        <ul className="space-y-1">
          {choices.map((c, i) => (
            <li key={c.key} className="flex items-center gap-2 text-[13px]">
              <span className="flex-1">{c.key}) {c.text}</span>
              {"ABCDE".slice(0, it.options?.letters ?? 2).split("").map((l) => (
                <button
                  key={l}
                  type="button"
                  disabled={busy}
                  className={`h-7 w-7 rounded-full text-[12px] ring-1 ${key[i] === l ? "bg-emerald-50 font-semibold text-emerald-900 ring-emerald-300" : "ring-slate-200 hover:bg-[#f5f5f7]"}`}
                  onClick={() => save.mutate({ correct_key: choices.map((_, j) => (j === i ? l : key[j] ?? "A")).join("") })}
                >
                  {l}
                </button>
              ))}
            </li>
          ))}
        </ul>
      ) : choices.length ? (
        <ul className="grid gap-1 sm:grid-cols-2">
          {choices.map((c) => (
            <li key={c.key}>
              <button
                type="button"
                disabled={busy}
                title="Düzgün cavab kimi seç"
                className={`w-full rounded-[8px] px-2 py-1 text-left text-[13px] ring-1 ${
                  key.includes(c.key) ? "bg-emerald-50 font-semibold text-emerald-900 ring-emerald-300" : "ring-slate-200 hover:bg-[#f5f5f7]"
                }`}
                onClick={() => pickChoice(c.key)}
              >
                {c.key}) {c.text}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {!busy && it.stem && it.qtype !== "mcq" && it.qtype !== "choice_group" ? (
        <label className="flex items-center gap-2 text-[12px] text-[#3a3a3c]">
          {it.qtype === "essay" ? "Nümunə cavab" : "Düzgün cavab"}
          {it.qtype === "essay" ? (
            <span className="text-[13px] text-[#1d1d1f]">{it.options?.model_answer || "—"}</span>
          ) : (
            <input
              className="min-h-8 w-28 rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              onBlur={() => answer !== key && answer.trim() && save.mutate({ correct_key: answer.trim() })}
            />
          )}
        </label>
      ) : null}
      {it.qtype !== "essay" && (it.answer_1 || it.answer_2) ? (
        <p className="text-[11px] text-[#6e6e73]">
          Müəllif həlli: {it.answer_1 ?? "—"} · Müstəqil həll: {it.answer_2 ?? "—"}
        </p>
      ) : null}
      {it.stem ? (
        <details className="text-[13px]" open={it.status === "flagged"}>
          <summary className="cursor-pointer text-[12px] text-[#007aff]">{it.qtype === "essay" ? "Qiymətləndirmə meyarı" : "Addım-addım izah"}</summary>
          <textarea
            className="mt-1 min-h-24 w-full rounded-[8px] bg-[#f5f5f7] p-2 text-[13px]"
            value={explanation}
            onChange={(e) => setExplanation(e.target.value)}
            onBlur={() => explanation !== (it.explanation ?? "") && save.mutate({ explanation })}
          />
        </details>
      ) : null}
      {err ? <p className="text-[12px] text-rose-600">{err}</p> : null}
      {!busy ? (
        <div className="flex flex-wrap gap-2">
          {it.stem && it.status !== "approved" ? (
            <button type="button" className={smallBtn} onClick={() => save.mutate({ status: "approved" })}>Təsdiqlə</button>
          ) : null}
          {it.status === "rejected" || it.status === "approved" ? (
            <button type="button" className={smallBtn} onClick={() => save.mutate({ status: "draft" })}>Geri qaytar</button>
          ) : (
            <button type="button" className={smallBtn} onClick={() => save.mutate({ status: "rejected" })}>Rədd et</button>
          )}
          <button type="button" className={smallBtn} disabled={regen.isPending} onClick={() => regen.mutate()}>Yenidən yarat</button>
        </div>
      ) : null}
    </li>
  );
}

function PassageBlock({ item, onSaved }: { item: SetItem; onSaved: () => void }) {
  const [text, setText] = useState(item.passage ?? "");
  const [edit, setEdit] = useState(false);
  useEffect(() => setText(item.passage ?? ""), [item.passage]);
  const save = useMutation({ mutationFn: () => updateSetItem(item.id, { passage: text }), onSuccess: () => (setEdit(false), onSaved()) });
  return (
    <div className="rounded-[10px] bg-amber-50/60 p-3 ring-1 ring-amber-200">
      <div className="mb-1 flex items-center justify-between">
        <p className="text-[12px] font-semibold text-amber-900">Oxu mətni{item.asset_id ? " · dərslikdən" : " · AI yazıb"}</p>
        <button type="button" className="text-[12px] text-[#007aff]" onClick={() => (edit ? save.mutate() : setEdit(true))}>
          {edit ? "Yadda saxla" : "Düzəlt"}
        </button>
      </div>
      {edit ? (
        <textarea className="min-h-40 w-full rounded-[8px] bg-white p-2 text-[13px]" value={text} onChange={(e) => setText(e.target.value)} />
      ) : (
        <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-[#1d1d1f]">{item.passage}</p>
      )}
    </div>
  );
}

export default function AiBrainSetView({ set, onBack }: { set: AiBrainSet; onBack: () => void }) {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<Filter>("all");
  const detailQ = useQuery({
    queryKey: ["ai-brain-set", set.id, set.status, set.n_done],
    queryFn: () => getSet(set.id),
    refetchInterval: set.status === "queued" || set.status === "processing" || set.n_done < set.n_items ? 4000 : false,
  });
  const refresh = () =>
    Promise.all([qc.invalidateQueries({ queryKey: ["ai-brain-set", set.id] }), qc.invalidateQueries({ queryKey: ["ai-brain-sets"] })]);
  const retryMut = useMutation({ mutationFn: () => retrySet(set.id), onSuccess: refresh });

  const items = detailQ.data?.items ?? [];
  const titles = new Map((set.config?.subjects ?? []).map((s) => [s.code, s.title ?? s.code]));
  const shown = items.filter((it) =>
    filter === "flagged" ? it.status === "flagged" || it.status === "error" : filter === "open" ? !["approved", "rejected"].includes(it.status) : true,
  );
  const approved = items.filter((it) => it.status === "approved").length;
  const errors = items.filter((it) => it.status === "error" || it.status === "pending" || it.status === "checking").length;

  let lastSection = "";
  let lastGroup: number | null = null;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <button type="button" className="text-[13px] text-[#007aff]" onClick={onBack}>← Dəstlər</button>
          <p className="text-[16px] font-semibold text-[#1d1d1f]">{set.title}</p>
          <p className="text-[12px] text-[#6e6e73]">
            {SECTOR_LABELS[set.sector]} · {gradeLabel(set.grade_level)} · {set.status_message} · təsdiqlənən {approved}/{set.n_items} · ${set.cost_usd.toFixed(2)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(["all", "flagged", "open"] as const).map((f) => (
            <button key={f} type="button" className={`${smallBtn} ${filter === f ? "!bg-[#1d1d1f] !text-white" : ""}`} onClick={() => setFilter(f)}>
              {f === "all" ? "Hamısı" : f === "flagged" ? `Yoxlanmalı (${set.n_flagged})` : "Təsdiqlənməmiş"}
            </button>
          ))}
          {errors ? (
            <button type="button" className={smallBtn} disabled={retryMut.isPending} onClick={() => retryMut.mutate()}>
              Yarımçıq sualları yenidən yarat ({errors})
            </button>
          ) : null}
        </div>
      </div>
      {items.length ? <AiBrainSetOutputs set={set} approved={approved} onChanged={refresh} /> : null}
      {detailQ.isLoading ? <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p> : null}
      <ul className="space-y-2">
        {shown.map((it) => {
          const head = it.section !== lastSection ? titles.get(it.section) ?? it.section : null;
          const passage = it.group_no != null && it.group_no !== lastGroup && it.passage ? it : null;
          lastSection = it.section;
          lastGroup = it.group_no;
          return (
            <li key={it.id} className="space-y-2">
              {head ? <p className="pt-2 text-[13px] font-semibold uppercase tracking-wide text-[#6e6e73]">{head}</p> : null}
              {passage ? <PassageBlock item={passage} onSaved={refresh} /> : null}
              <ul>
                <ItemCard it={it} onSaved={refresh} />
              </ul>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
