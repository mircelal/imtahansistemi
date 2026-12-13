import { useEffect, useMemo, useState } from "react";
import {
  type AiGeneratedDraft,
  type AiSourceType,
  type BankSubject,
  type DimModel,
  commitAiQuestions,
  fetchDimModels,
  generateAiQuestions,
} from "../api/questionBank";
import { SafeHtml } from "./SafeHtml";
import Button from "./ui/Button";
import { plainTextFromHtml } from "../utils/html";

type Props = {
  subjects: BankSubject[];
  examId?: number | null;
  startOrderIndex?: number | null;
  defaultSubjectId?: number | null;
  onClose?: () => void;
  onCommitted?: (result: { bankCreated: number; examImported: number }) => void;
  /** Modal örtüyü; false olanda yalnız panel məzmunu */
  asModal?: boolean;
};

const sourceTabs: { id: AiSourceType; label: string; hint: string }[] = [
  { id: "prompt", label: "Prompt", hint: "Qısa tapşırıq yazın" },
  { id: "text", label: "Mətn", hint: "Dərs mətnini yapışdırın" },
  { id: "pdf", label: "PDF", hint: "Fayldan oxusun" },
  { id: "image", label: "Foto", hint: "Kitab / lövhə şəkli" },
];

function choicePreview(options: unknown): { key: string; text: string }[] {
  if (!options || typeof options !== "object") return [];
  const choices = (options as { choices?: unknown }).choices;
  if (!Array.isArray(choices)) return [];
  return choices
    .filter((c): c is { key?: string; html?: string } => !!c && typeof c === "object")
    .map((c) => ({
      key: String(c.key ?? ""),
      text: plainTextFromHtml(String(c.html ?? "")),
    }));
}

function correctKeyOf(options: unknown): string {
  if (!options || typeof options !== "object") return "";
  return String((options as { correct_key?: string }).correct_key ?? "");
}

function axiosErr(e: unknown): string {
  const any = e as { response?: { data?: { detail?: unknown } }; message?: string };
  const d = any?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => (typeof x === "object" && x && "msg" in x ? String((x as { msg: string }).msg) : String(x))).join("; ");
  return any?.message || "Xəta baş verdi";
}

export default function AiQuestionGenerator({
  subjects,
  examId = null,
  startOrderIndex = null,
  defaultSubjectId = null,
  onClose,
  onCommitted,
  asModal = true,
}: Props) {
  const activeSubjects = useMemo(() => subjects.filter((s) => s.is_active), [subjects]);

  const [sourceType, setSourceType] = useState<AiSourceType>("prompt");
  const [prompt, setPrompt] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [count, setCount] = useState(5);
  const [qtype, setQtype] = useState<"mcq" | "tf" | "grid_in" | "essay">("mcq");
  const [difficulty, setDifficulty] = useState("medium");
  const [subjectId, setSubjectId] = useState<number | "">(
    defaultSubjectId != null ? defaultSubjectId : ""
  );

  const [dimModels, setDimModels] = useState<DimModel[]>([]);
  const [dimModelId, setDimModelId] = useState("");
  const [dimSubjectId, setDimSubjectId] = useState("");
  const [dimBlockId, setDimBlockId] = useState("");

  const [generating, setGenerating] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [drafts, setDrafts] = useState<AiGeneratedDraft[]>([]);
  const [selected, setSelected] = useState<Record<number, boolean>>({});
  const [editStem, setEditStem] = useState<Record<number, string>>({});
  const [editExpl, setEditExpl] = useState<Record<number, string>>({});
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchDimModels()
      .then((models) => {
        if (!cancelled) setDimModels(models);
      })
      .catch(() => {
        if (!cancelled) setDimModels([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const selectedDimModel = useMemo(
    () => dimModels.find((m) => m.id === dimModelId) ?? null,
    [dimModels, dimModelId]
  );
  const selectedDimSubject = useMemo(
    () => selectedDimModel?.subjects.find((s) => s.id === dimSubjectId) ?? null,
    [selectedDimModel, dimSubjectId]
  );
  const selectedDimBlock = useMemo(
    () => selectedDimSubject?.blocks.find((b) => b.id === dimBlockId) ?? null,
    [selectedDimSubject, dimBlockId]
  );

  const selectedCount = drafts.filter((_, i) => selected[i]).length;

  const canGenerate =
    !generating &&
    ((sourceType === "prompt" && prompt.trim().length > 0) ||
      (sourceType === "text" && text.trim().length > 0) ||
      (sourceType === "pdf" && !!file) ||
      (sourceType === "image" && !!file));

  async function handleGenerate() {
    setError(null);
    setSuccessMsg(null);
    setWarnings([]);
    setGenerating(true);
    try {
      const res = await generateAiQuestions({
        source_type: sourceType,
        prompt: sourceType === "prompt" || sourceType === "image" ? prompt : undefined,
        text: sourceType === "text" ? text : undefined,
        count,
        qtype: selectedDimBlock?.qtype ?? qtype,
        difficulty,
        subject_id: subjectId === "" ? null : subjectId,
        dim_model: dimModelId || null,
        dim_subject: dimSubjectId || null,
        dim_block: dimBlockId || null,
        file: sourceType === "pdf" || sourceType === "image" ? file : null,
      });
      setDrafts(res.questions);
      setWarnings(res.warnings ?? []);
      const sel: Record<number, boolean> = {};
      res.questions.forEach((_, i) => {
        sel[i] = true;
      });
      setSelected(sel);
      setEditStem({});
      setEditExpl({});
      if (res.questions.length === 0) {
        setError(res.warnings?.[0] || "Sual yaradıla bilmədi");
      }
    } catch (e) {
      setDrafts([]);
      setError(axiosErr(e));
    } finally {
      setGenerating(false);
    }
  }

  async function handleCommit() {
    const toSave = drafts
      .map((q, i) => {
        if (!selected[i]) return null;
        return {
          ...q,
          stem: editStem[i] ?? q.stem,
          explanation_text: (editExpl[i] ?? q.explanation_text ?? "").trim() || null,
        };
      })
      .filter((x): x is AiGeneratedDraft => x != null);

    if (toSave.length === 0) {
      setError("Ən azı bir sual seçin");
      return;
    }
    setError(null);
    setSuccessMsg(null);
    setCommitting(true);
    try {
      const res = await commitAiQuestions({
        questions: toSave,
        subject_id: subjectId === "" ? null : subjectId,
        exam_id: examId ?? null,
        start_order_index: startOrderIndex ?? null,
      });
      const msgParts = [`Bankaya ${res.bank_created} sual yazıldı`];
      if (examId) msgParts.push(`imtahana ${res.exam_imported} əlavə olundu`);
      if (res.errors.length) msgParts.push(res.errors.slice(0, 2).join("; "));
      setSuccessMsg(msgParts.join(" · "));
      onCommitted?.({ bankCreated: res.bank_created, examImported: res.exam_imported });
      if (res.bank_created > 0) {
        setDrafts([]);
        setSelected({});
      }
    } catch (e) {
      setError(axiosErr(e));
    } finally {
      setCommitting(false);
    }
  }

  const body = (
    <div className="flex max-h-[min(90vh,820px)] flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-4 py-3 sm:px-5">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">AI ilə sual hazırla</h2>
          <p className="mt-0.5 text-sm text-slate-500">
            DİM modeli + prompt/mətn/PDF/foto → baxış → banka{examId ? " və imtahana" : ""} yaz
          </p>
        </div>
        {onClose ? (
          <button
            type="button"
            className="rounded-lg px-2 py-1 text-sm font-medium text-slate-500 hover:bg-slate-100"
            onClick={onClose}
            aria-label="Bağla"
          >
            Bağla
          </button>
        ) : null}
      </div>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5">
        <nav className="flex gap-1 overflow-x-auto rounded-xl bg-slate-100 p-1" aria-label="Mənbə">
          {sourceTabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setSourceType(t.id);
                setFile(null);
              }}
              className={`min-w-[4.5rem] flex-1 rounded-lg px-2.5 py-2 text-left transition ${
                sourceType === t.id ? "bg-white shadow-sm" : "hover:bg-white/70"
              }`}
            >
              <span className="block text-[13px] font-semibold text-slate-900">{t.label}</span>
              <span className="block text-[11px] text-slate-500">{t.hint}</span>
            </button>
          ))}
        </nav>

        {sourceType === "prompt" ? (
          <label className="block text-sm font-medium text-slate-700">
            Tapşırıq
            <textarea
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3.5 py-2.5 text-[15px] text-slate-900 outline-none focus:ring-4 focus:ring-sky-500/20"
              rows={3}
              placeholder="Məs: 9-cu sinif Cəbr — kvadrat tənliklər üzrə 5 sual"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              maxLength={4000}
            />
          </label>
        ) : null}

        {sourceType === "text" ? (
          <label className="block text-sm font-medium text-slate-700">
            Mətn
            <textarea
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3.5 py-2.5 text-[15px] text-slate-900 outline-none focus:ring-4 focus:ring-sky-500/20"
              rows={8}
              placeholder="Dərs / məqalə mətnini bura yapışdırın…"
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={40000}
            />
          </label>
        ) : null}

        {sourceType === "pdf" || sourceType === "image" ? (
          <div className="rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/80 px-4 py-6 text-center">
            <p className="text-sm font-medium text-slate-800">
              {sourceType === "pdf" ? "PDF yüklə (max 10 MB)" : "Şəkil yüklə (max 8 MB)"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {file ? file.name : sourceType === "pdf" ? ".pdf" : "jpg, png, webp"}
            </p>
            <label className="mt-3 inline-block cursor-pointer">
              <span className="inline-flex min-h-10 items-center rounded-xl bg-slate-200 px-4 text-sm font-semibold text-slate-900">
                Fayl seç
              </span>
              <input
                type="file"
                className="sr-only"
                accept={sourceType === "pdf" ? "application/pdf,.pdf" : "image/jpeg,image/png,image/webp,image/gif"}
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  e.target.value = "";
                }}
              />
            </label>
            {sourceType === "image" ? (
              <label className="mt-4 block text-left text-sm font-medium text-slate-700">
                Əlavə təlimat (istəyə bağlı)
                <input
                  className="mt-1 w-full rounded-xl border-0 bg-white px-3.5 py-2.5 text-[15px] outline-none ring-1 ring-slate-200 focus:ring-4 focus:ring-sky-500/20"
                  placeholder="Məs: yalnız təriflər üzrə"
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                />
              </label>
            ) : null}
          </div>
        ) : null}

        <div className="rounded-xl bg-slate-50 px-3.5 py-3 ring-1 ring-slate-200/80">
          <p className="text-sm font-semibold text-slate-900">DİM modeli</p>
          <p className="mt-0.5 text-xs text-slate-500">
            Seçilsə AI DİM qaydalarına (variant sayı, tip, üslub) uyğun yazır
          </p>
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            <label className="text-sm font-medium text-slate-700">
              Model
              <select
                className="mt-1 w-full rounded-xl border-0 bg-white px-3 py-2.5 text-[15px] outline-none ring-1 ring-slate-200 focus:ring-4 focus:ring-sky-500/20"
                value={dimModelId}
                onChange={(e) => {
                  setDimModelId(e.target.value);
                  setDimSubjectId("");
                  setDimBlockId("");
                }}
              >
                <option value="">Sərbəst (DİM yox)</option>
                {dimModels.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.short_title} — {m.total_items} tapşırıq
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm font-medium text-slate-700">
              DİM fənni
              <select
                className="mt-1 w-full rounded-xl border-0 bg-white px-3 py-2.5 text-[15px] outline-none ring-1 ring-slate-200 focus:ring-4 focus:ring-sky-500/20 disabled:opacity-50"
                value={dimSubjectId}
                disabled={!selectedDimModel}
                onChange={(e) => {
                  setDimSubjectId(e.target.value);
                  setDimBlockId("");
                }}
              >
                <option value="">Seçin</option>
                {(selectedDimModel?.subjects ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.title} ({s.item_count})
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm font-medium text-slate-700">
              Tip / blok
              <select
                className="mt-1 w-full rounded-xl border-0 bg-white px-3 py-2.5 text-[15px] outline-none ring-1 ring-slate-200 focus:ring-4 focus:ring-sky-500/20 disabled:opacity-50"
                value={dimBlockId}
                disabled={!selectedDimSubject}
                onChange={(e) => {
                  const bid = e.target.value;
                  setDimBlockId(bid);
                  const blk = selectedDimSubject?.blocks.find((b) => b.id === bid);
                  if (blk?.qtype) setQtype(blk.qtype);
                }}
              >
                <option value="">Seçin</option>
                {(selectedDimSubject?.blocks ?? []).map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.title} (~{b.count}, {b.qtype})
                  </option>
                ))}
              </select>
            </label>
          </div>
          {selectedDimModel ? (
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
              {selectedDimModel.source_note}
              {selectedDimModel.closed_options
                ? ` · Qapalı: A–${String.fromCharCode(64 + selectedDimModel.closed_options)}`
                : null}
              {selectedDimBlock ? ` · Blok: ${selectedDimBlock.title}` : null}
            </p>
          ) : null}
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          <label className="text-sm font-medium text-slate-700">
            Say
            <input
              type="number"
              min={1}
              max={20}
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3 py-2.5 text-[15px] outline-none focus:ring-4 focus:ring-sky-500/20"
              value={count}
              onChange={(e) => setCount(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
            />
          </label>
          <label className="text-sm font-medium text-slate-700">
            Tip
            <select
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3 py-2.5 text-[15px] outline-none focus:ring-4 focus:ring-sky-500/20 disabled:opacity-60"
              value={selectedDimBlock?.qtype ?? qtype}
              disabled={!!selectedDimBlock}
              onChange={(e) => setQtype(e.target.value as typeof qtype)}
            >
              <option value="mcq">Çoxtan seçimli</option>
              <option value="tf">Doğru / Yanlış</option>
              <option value="grid_in">Açıq (grid)</option>
              <option value="essay">Essay</option>
            </select>
          </label>
          <label className="text-sm font-medium text-slate-700">
            Çətinlik
            <select
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3 py-2.5 text-[15px] outline-none focus:ring-4 focus:ring-sky-500/20"
              value={difficulty}
              onChange={(e) => setDifficulty(e.target.value)}
            >
              <option value="easy">Asan</option>
              <option value="medium">Orta</option>
              <option value="hard">Çətin</option>
            </select>
          </label>
          <label className="text-sm font-medium text-slate-700">
            Bank fənni
            <select
              className="mt-1 w-full rounded-xl border-0 bg-slate-100 px-3 py-2.5 text-[15px] outline-none focus:ring-4 focus:ring-sky-500/20"
              value={subjectId === "" ? "" : String(subjectId)}
              onChange={(e) => setSubjectId(e.target.value === "" ? "" : Number(e.target.value))}
            >
              <option value="">Seçilməyib</option>
              {activeSubjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" onClick={handleGenerate} disabled={!canGenerate}>
            {generating ? "Hazırlanır…" : "Hazırla"}
          </Button>
          {generating ? (
            <span className="text-sm text-slate-500">AI işləyir — bir neçə saniyə gözləyin</span>
          ) : null}
        </div>

        {error ? (
          <div className="rounded-xl bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950 ring-1 ring-amber-200/80">
            {error}
          </div>
        ) : null}
        {successMsg ? (
          <div className="rounded-xl bg-emerald-50 px-3.5 py-2.5 text-sm text-emerald-900 ring-1 ring-emerald-200/80">
            {successMsg}
          </div>
        ) : null}
        {warnings.length > 0 && drafts.length > 0 ? (
          <p className="text-xs text-slate-500">{warnings.slice(0, 3).join(" · ")}</p>
        ) : null}

        {drafts.length > 0 ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-900">
                Baxış — {selectedCount}/{drafts.length} seçilib
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  className="text-xs font-medium text-sky-700"
                  onClick={() => {
                    const s: Record<number, boolean> = {};
                    drafts.forEach((_, i) => {
                      s[i] = true;
                    });
                    setSelected(s);
                  }}
                >
                  Hamısını seç
                </button>
                <button
                  type="button"
                  className="text-xs font-medium text-slate-500"
                  onClick={() => setSelected({})}
                >
                  Seçimi sıfırla
                </button>
              </div>
            </div>

            {drafts.map((q, i) => {
              const choices = choicePreview(q.options);
              const ck = correctKeyOf(q.options);
              return (
                <article
                  key={i}
                  className={`rounded-xl border bg-white p-3.5 shadow-sm ${
                    selected[i] ? "border-sky-300" : "border-slate-200 opacity-70"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4"
                      checked={!!selected[i]}
                      onChange={(e) => setSelected((prev) => ({ ...prev, [i]: e.target.checked }))}
                      aria-label={`Sual ${i + 1} seç`}
                    />
                    <div className="min-w-0 flex-1 space-y-2">
                      <p className="text-xs font-medium text-slate-500">
                        #{i + 1} · {q.qtype} · {q.difficulty} · {q.points} xal
                        {ck ? ` · doğru: ${ck}` : ""}
                      </p>
                      <label className="block text-xs font-medium text-slate-600">
                        Sual (HTML)
                        <textarea
                          className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm text-slate-900"
                          rows={3}
                          value={editStem[i] ?? q.stem}
                          onChange={(e) => setEditStem((p) => ({ ...p, [i]: e.target.value }))}
                        />
                      </label>
                      <div className="rounded-lg bg-slate-50 px-2.5 py-2 text-sm">
                        <SafeHtml html={editStem[i] ?? q.stem} />
                      </div>
                      {choices.length > 0 ? (
                        <ul className="space-y-1 text-sm text-slate-700">
                          {choices.map((c) => (
                            <li key={c.key} className={c.key === ck ? "font-semibold text-emerald-800" : ""}>
                              {c.key}) {c.text}
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      <label className="block text-xs font-medium text-slate-600">
                        İzahat
                        <textarea
                          className="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-2 text-sm"
                          rows={2}
                          value={editExpl[i] ?? q.explanation_text ?? ""}
                          onChange={(e) => setEditExpl((p) => ({ ...p, [i]: e.target.value }))}
                        />
                      </label>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        ) : null}
      </div>

      {drafts.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-4 py-3 sm:px-5">
          <p className="text-sm text-slate-500">
            {examId
              ? "Seçilənlər bankaya və bu imtahana yazılacaq"
              : "Seçilənlər yalnız sual bazasına yazılacaq"}
          </p>
          <Button type="button" onClick={handleCommit} disabled={committing || selectedCount === 0}>
            {committing ? "Yazılır…" : `Seçilənləri yaz (${selectedCount})`}
          </Button>
        </div>
      ) : null}
    </div>
  );

  if (!asModal) {
    return <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">{body}</div>;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/45 p-0 sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
    >
      <div className="w-full max-w-3xl overflow-hidden rounded-t-2xl bg-white shadow-xl sm:rounded-2xl">
        {body}
      </div>
    </div>
  );
}
