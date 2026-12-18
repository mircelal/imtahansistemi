import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  downloadAiBrainBookletDocx,
  downloadAiBrainBookletPdf,
  generateFromAiBrain,
  type BrainGeneratedItem,
} from "../../../api/aiBrain";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { commitAiQuestions } from "../../../api/questionBank";
import { SafeHtml } from "../../../components/SafeHtml";
import type { AiBrainExamKind } from "../aiBrainKinds";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

type McqChoice = { key: string; html: string };

function getChoices(options: BrainGeneratedItem["options"]): McqChoice[] {
  if (!options || typeof options !== "object") return [];
  const raw = (options as { choices?: unknown }).choices;
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((c): c is { key?: string; html?: string } => !!c && typeof c === "object")
    .map((c) => ({ key: String(c.key ?? ""), html: String(c.html ?? "") }));
}

function getCorrectKey(options: BrainGeneratedItem["options"]): string {
  if (!options || typeof options !== "object") return "";
  return String((options as { correct_key?: string }).correct_key ?? "");
}

function stripHtml(html: string): string {
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

function toHtml(plain: string): string {
  const t = plain.trim();
  if (!t) return "<p></p>";
  if (t.includes("<") && t.includes(">")) return t;
  return `<p>${t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")}</p>`;
}

type Props = {
  examKind: AiBrainExamKind;
  grades: number[];
  drafts: BrainGeneratedItem[];
  onChange: (next: BrainGeneratedItem[]) => void;
  optionsPerQuestion: number;
  defaultQtype: string;
};

export default function AiBrainReviewPanel({
  examKind,
  grades,
  drafts,
  onChange,
  optionsPerQuestion,
  defaultQtype,
}: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const [selected, setSelected] = useState<Record<number, boolean>>(() =>
    Object.fromEntries(drafts.map((_, i) => [i, true])),
  );
  const [err, setErr] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);
  const [regenIdx, setRegenIdx] = useState<number | null>(null);

  function pickedQuestions() {
    const picked = drafts.filter((_, i) => selected[i]);
    if (!picked.length) throw new Error("Ən azı bir sual seçin");
    return picked;
  }

  const bookletBody = (picked: BrainGeneratedItem[]) => ({
    exam_kind: examKind,
    title: `AI Beyni · ${examKind}`,
    options_per_question: optionsPerQuestion,
    questions: picked,
  });

  const docxMut = useMutation({
    mutationFn: () => downloadAiBrainBookletDocx(bookletBody(pickedQuestions())),
    onSuccess: () => {
      setOkMsg("Word kitabça yükləndi");
      setErr(null);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Word yüklənmədi"),
  });

  const pdfMut = useMutation({
    mutationFn: () => downloadAiBrainBookletPdf(bookletBody(pickedQuestions())),
    onSuccess: () => {
      setOkMsg("PDF kitabça yükləndi");
      setErr(null);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "PDF yüklənmədi"),
  });

  const commitMut = useMutation({
    mutationFn: () => {
      const picked = drafts.filter((_, i) => selected[i]);
      if (!picked.length) throw new Error("Ən azı bir sual seçin");
      return commitAiQuestions({
        questions: picked.map((q) => ({
          qtype: q.qtype as "mcq" | "tf" | "grid_in" | "essay",
          difficulty: q.difficulty,
          stem: q.stem,
          options: q.options,
          points: q.points,
          explanation_text: q.explanation_text,
          metadata: q.metadata ?? undefined,
        })),
      });
    },
    onSuccess: (r) => {
      setOkMsg(`Banka yazıldı: ${r.bank_created} sual`);
      setErr(null);
    },
    onError: (e: unknown) => setErr(getApiErrorMessage(e) || "Yazılmadı"),
  });

  const regenMut = useMutation({
    mutationFn: async (idx: number) => {
      const q = drafts[idx];
      if (!q) throw new Error("Sual yoxdur");
      setRegenIdx(idx);
      return generateFromAiBrain({
        exam_kind: examKind,
        grades,
        qtype: q.qtype || defaultQtype,
        options_per_question: optionsPerQuestion,
        subjects: [
          {
            subject_name: q.subject_name || "Ümumi",
            topic_titles: q.topic_title ? [q.topic_title] : [],
            count: 1,
            difficulty: q.difficulty || "medium",
            grade_level: q.grade_level ?? grades[0] ?? null,
          },
        ],
      });
    },
    onSuccess: (r, idx) => {
      setRegenIdx(null);
      const neu = r.questions[0];
      if (!neu) {
        setErr("Yenidən yaradılmadı");
        return;
      }
      const next = drafts.slice();
      next[idx] = {
        ...neu,
        subject_name: neu.subject_name || drafts[idx]?.subject_name,
        topic_title: neu.topic_title || drafts[idx]?.topic_title,
        grade_level: neu.grade_level ?? drafts[idx]?.grade_level,
      };
      onChange(next);
      setOkMsg(`Sual #${idx + 1} yeniləndi`);
      setErr(null);
    },
    onError: (e: unknown) => {
      setRegenIdx(null);
      setErr(getApiErrorMessage(e) || "Yenidən yaradılmadı");
    },
  });

  function patch(idx: number, partial: Partial<BrainGeneratedItem>) {
    const next = drafts.slice();
    next[idx] = { ...next[idx]!, ...partial };
    onChange(next);
  }

  function patchChoice(idx: number, key: string, plain: string) {
    const q = drafts[idx];
    if (!q) return;
    const opts = { ...(q.options && typeof q.options === "object" ? q.options : {}) } as {
      choices?: McqChoice[];
      correct_key?: string;
    };
    const choices = getChoices(q.options).map((c) =>
      c.key === key ? { ...c, html: toHtml(plain) } : c,
    );
    patch(idx, { options: { ...opts, choices } });
  }

  function setCorrect(idx: number, key: string) {
    const q = drafts[idx];
    if (!q) return;
    const opts = { ...(q.options && typeof q.options === "object" ? q.options : {}) };
    patch(idx, { options: { ...opts, correct_key: key } });
  }

  function removeAt(idx: number) {
    onChange(drafts.filter((_, i) => i !== idx));
    setSelected((prev) => {
      const n: Record<number, boolean> = {};
      drafts.forEach((_, i) => {
        if (i < idx) n[i] = prev[i] ?? true;
        if (i > idx) n[i - 1] = prev[i] ?? true;
      });
      return n;
    });
    if (editing === idx) setEditing(null);
  }

  function move(idx: number, dir: -1 | 1) {
    const j = idx + dir;
    if (j < 0 || j >= drafts.length) return;
    const next = drafts.slice();
    const [row] = next.splice(idx, 1);
    next.splice(j, 0, row!);
    onChange(next);
    setSelected((prev) => {
      const a = prev[idx];
      const b = prev[j];
      return { ...prev, [idx]: b ?? true, [j]: a ?? true };
    });
    if (editing === idx) setEditing(j);
    else if (editing === j) setEditing(idx);
  }

  function addBlank() {
    const keys = Array.from({ length: optionsPerQuestion }, (_, i) => String.fromCharCode(65 + i));
    const blank: BrainGeneratedItem = {
      qtype: defaultQtype || "mcq",
      difficulty: "medium",
      stem: "<p>Yeni sual</p>",
      options: {
        choices: keys.map((k) => ({ key: k, html: `<p>Variant ${k}</p>` })),
        correct_key: keys[0],
      },
      points: 1,
      explanation_text: null,
      subject_name: drafts[0]?.subject_name || "Ümumi",
      topic_title: null,
      grade_level: grades[0] ?? null,
      metadata: { from_ai_brain: true, manual: true },
    };
    onChange([...drafts, blank]);
    setSelected((s) => ({ ...s, [drafts.length]: true }));
    setEditing(drafts.length);
  }

  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-[15px] font-semibold text-[#1d1d1f]">Yoxlama paneli</h3>
        <p className="mt-0.5 text-[12px] text-[#6e6e73]">
          Sualları redaktə edin, silin, sıranı dəyişin və ya yenidən yaradın. Təsdiqdən sonra banka yazın.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={examPrimaryBtn}
          disabled={commitMut.isPending || drafts.length === 0}
          onClick={() => commitMut.mutate()}
        >
          {commitMut.isPending ? "Yazılır…" : "Seçilənləri banka yaz"}
        </button>
        <button
          type="button"
          className={examSecondaryBtn}
          disabled={docxMut.isPending || pdfMut.isPending || drafts.length === 0}
          onClick={() => docxMut.mutate()}
        >
          {docxMut.isPending ? "Word hazırlanır…" : "Word kitabça"}
        </button>
        <button
          type="button"
          className={examSecondaryBtn}
          disabled={docxMut.isPending || pdfMut.isPending || drafts.length === 0}
          onClick={() => pdfMut.mutate()}
        >
          {pdfMut.isPending ? "PDF hazırlanır…" : "PDF kitabça"}
        </button>
        <button
          type="button"
          className={examSecondaryBtn}
          onClick={() => setSelected(Object.fromEntries(drafts.map((_, i) => [i, true])))}
        >
          Hamısını seç
        </button>
        <button type="button" className={examSecondaryBtn} onClick={addBlank}>
          + Boş sual
        </button>
      </div>

      {okMsg ? <p className="text-[13px] text-emerald-700">{okMsg}</p> : null}
      {err ? <p className="text-[13px] text-red-600">{err}</p> : null}

      <ul className="space-y-3">
        {drafts.map((q, i) => {
          const choices = getChoices(q.options);
          const correct = getCorrectKey(q.options);
          const isEdit = editing === i;
          return (
            <li key={i} className="rounded-[12px] bg-[#f2f2f7]/80 px-3 py-3 ring-1 ring-slate-200/60">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <label className="flex min-w-0 flex-1 items-start gap-2">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={Boolean(selected[i])}
                    onChange={() => setSelected((s) => ({ ...s, [i]: !s[i] }))}
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6e6e73]">
                      #{i + 1} · {q.subject_name || "—"}
                      {q.topic_title ? ` · ${q.topic_title}` : ""}
                      {q.grade_level != null ? ` · ${q.grade_level}-ci` : ""} · {q.qtype}
                    </p>
                    {isEdit ? (
                      <div className="mt-2 space-y-2">
                        <label className={examLabel}>
                          Sual mətni
                          <textarea
                            className={`${examInput} min-h-[80px]`}
                            value={stripHtml(q.stem)}
                            onChange={(e) => patch(i, { stem: toHtml(e.target.value) })}
                          />
                        </label>
                        <label className={examLabel}>
                          Çətinlik
                          <select
                            className={examInput}
                            value={q.difficulty}
                            onChange={(e) => patch(i, { difficulty: e.target.value })}
                          >
                            <option value="easy">Asan</option>
                            <option value="medium">Orta</option>
                            <option value="hard">Çətin</option>
                          </select>
                        </label>
                        {choices.length > 0 ? (
                          <div className="space-y-1.5">
                            <p className="text-[12px] font-medium text-[#6e6e73]">Variantlar</p>
                            {choices.map((c) => (
                              <div key={c.key} className="flex items-center gap-2">
                                <button
                                  type="button"
                                  className={`h-8 w-8 shrink-0 rounded-full text-[12px] font-bold ${
                                    correct === c.key
                                      ? "bg-emerald-500 text-white"
                                      : "bg-white text-[#6e6e73] ring-1 ring-slate-200"
                                  }`}
                                  onClick={() => setCorrect(i, c.key)}
                                  title="Düzgün cavab"
                                >
                                  {c.key}
                                </button>
                                <input
                                  className={examInput}
                                  value={stripHtml(c.html)}
                                  onChange={(e) => patchChoice(i, c.key, e.target.value)}
                                />
                              </div>
                            ))}
                            <p className="text-[11px] text-[#8e8e93]">Yaşıl dairə = düzgün cavab</p>
                          </div>
                        ) : null}
                      </div>
                    ) : (
                      <div className="mt-1 space-y-1.5">
                        <div className="text-[13px] text-[#1d1d1f]">
                          <SafeHtml html={q.stem} />
                        </div>
                        {choices.length > 0 ? (
                          <ul className="space-y-0.5 text-[12px] text-[#6e6e73]">
                            {choices.map((c) => (
                              <li key={c.key}>
                                <span
                                  className={
                                    correct === c.key ? "font-semibold text-emerald-700" : undefined
                                  }
                                >
                                  {c.key}) {stripHtml(c.html)}
                                  {correct === c.key ? " ✓" : ""}
                                </span>
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </div>
                    )}
                  </div>
                </label>
                <div className="flex shrink-0 flex-wrap gap-1">
                  <button
                    type="button"
                    className={examSecondaryBtn}
                    onClick={() => setEditing(isEdit ? null : i)}
                  >
                    {isEdit ? "Bağla" : "Redaktə"}
                  </button>
                  <button
                    type="button"
                    className={examSecondaryBtn}
                    disabled={regenMut.isPending && regenIdx === i}
                    onClick={() => regenMut.mutate(i)}
                  >
                    {regenMut.isPending && regenIdx === i ? "…" : "Yenidən"}
                  </button>
                  <button type="button" className={examSecondaryBtn} onClick={() => move(i, -1)}>
                    ↑
                  </button>
                  <button type="button" className={examSecondaryBtn} onClick={() => move(i, 1)}>
                    ↓
                  </button>
                  <button type="button" className={examSecondaryBtn} onClick={() => removeAt(i)}>
                    Sil
                  </button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
