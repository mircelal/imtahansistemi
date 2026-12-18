import { useRef, useState } from "react";
import { getApiErrorMessage } from "../../../api/answerSheets";
import {
  analyzeBooklet,
  composeExamFromMaterials,
  type BookletAnalysis,
  type ComposeExamDraft,
} from "../../../api/exams";
import { KIND_OPTIONS } from "../kindRuns";

export type ExamCreateContentPack =
  | { source: "pdf"; file: File; draft: BookletAnalysis }
  | { source: "ai"; draft: ComposeExamDraft };

type Props = {
  profileSubjects: { code: string; title: string }[];
  disabled?: boolean;
  /** Onlayn imtahanda hazır PDF tabı gizlədilir — yalnız AI. */
  allowPdfAnalyze?: boolean;
  onPicked: (file: File | null) => void;
  onBusyChange?: (busy: boolean) => void;
  onPackChange: (pack: ExamCreateContentPack | null) => void;
};

const MAX_BYTES = 40 * 1024 * 1024;
const MAX_MATERIAL_BYTES = 10 * 1024 * 1024;

function kindLabel(qtype: string) {
  return KIND_OPTIONS.find((row) => row.value === qtype)?.label ?? qtype;
}

function DraftSummary({
  draft,
}: {
  draft: BookletAnalysis | ComposeExamDraft;
}) {
  const previewAnswers = (draft.answers ?? []).slice(0, 8);
  const questionPreview =
    "questions" in draft && Array.isArray(draft.questions)
      ? draft.questions.slice(0, 3)
      : [];
  return (
    <div className="space-y-2 rounded-[10px] bg-white px-3 py-2.5 text-[13px] text-[#1d1d1f]">
      <p>
        {draft.question_count} sual · {draft.options_per_question} bənd · variant{" "}
        {draft.variants.join(", ") || "A"}
      </p>
      <ul className="space-y-0.5 text-[12px] text-[#6e6e73]">
        {draft.subjects.map((row) => (
          <li key={`${row.code}-${row.from_q}`}>
            {row.title}: {row.from_q}–{row.to_q}
          </li>
        ))}
        {draft.kind_runs.map((row) => (
          <li key={`${row.qtype}-${row.from_q}`}>
            {kindLabel(row.qtype)}: {row.from_q}–{row.to_q}
          </li>
        ))}
      </ul>
      {questionPreview.length ? (
        <ul className="space-y-1 border-t border-slate-100 pt-2 text-[12px] text-[#6e6e73]">
          {questionPreview.map((q) => (
            <li key={q.order_index} className="line-clamp-2">
              {q.order_index}. {q.stem.replace(/<[^>]+>/g, " ").trim()}
            </li>
          ))}
          {draft.question_count > questionPreview.length ? (
            <li>… və digər suallar</li>
          ) : null}
        </ul>
      ) : null}
      {draft.answers_complete ? (
        <p className="text-[12px] text-[#6e6e73]">
          Cavab açarı hazır
          {previewAnswers.length
            ? ` — ${previewAnswers
                .map((row) => `${row.variant}${row.question_number}:${row.correct_answer || "—"}`)
                .join(", ")}`
            : ""}
          {draft.answers.length > previewAnswers.length ? "…" : ""}
        </p>
      ) : (
        <p className="text-[12px] text-[#9a6700]">
          Quruluş yazılacaq. Cavab açarı tam çıxmadı — imtahanda açar addımında doldurulacaq.
        </p>
      )}
      {draft.warnings.slice(0, 4).map((note) => (
        <p key={note} className="text-[12px] text-[#9a6700]">
          {note}
        </p>
      ))}
    </div>
  );
}

export default function ExamCreateBookletPanel({
  profileSubjects,
  disabled = false,
  allowPdfAnalyze = true,
  onPicked,
  onBusyChange,
  onPackChange,
}: Props) {
  const pdfInputRef = useRef<HTMLInputElement>(null);
  const materialInputRef = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<"pdf" | "ai">(allowPdfAnalyze ? "pdf" : "ai");
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<BookletAnalysis | ComposeExamDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [prompt, setPrompt] = useState("");
  const [materialText, setMaterialText] = useState("");
  const [materialFile, setMaterialFile] = useState<File | null>(null);
  const [aiCount, setAiCount] = useState(10);
  const [aiQtype, setAiQtype] = useState<"mcq" | "tf" | "grid_in" | "essay">("mcq");
  const [aiDifficulty, setAiDifficulty] = useState<"easy" | "medium" | "hard">("medium");

  function clearAll() {
    setError(null);
    setDraft(null);
    setFile(null);
    onPicked(null);
    onPackChange(null);
  }

  function switchMode(next: "pdf" | "ai") {
    if (next === mode) return;
    setMode(next);
    clearAll();
    setMaterialFile(null);
    setMaterialText("");
  }

  function pickPdf(next: File | null) {
    setError(null);
    setDraft(null);
    onPackChange(null);
    if (!next) {
      setFile(null);
      onPicked(null);
      return;
    }
    const pdf = next.type === "application/pdf" || next.name.toLowerCase().endsWith(".pdf");
    if (!pdf) {
      setFile(null);
      onPicked(null);
      setError("Yalnız PDF qəbul olunur.");
      return;
    }
    if (next.size > MAX_BYTES) {
      setFile(null);
      onPicked(null);
      setError("PDF 40 MB-dan böyük ola bilməz.");
      return;
    }
    setFile(next);
    onPicked(next);
  }

  function pickMaterial(next: File | null) {
    setError(null);
    if (!next) {
      setMaterialFile(null);
      return;
    }
    if (next.size > MAX_MATERIAL_BYTES) {
      setMaterialFile(null);
      setError("Material faylı 10 MB-dan böyük ola bilməz.");
      return;
    }
    setMaterialFile(next);
  }

  async function analyzePdf() {
    if (!file || busy) return;
    setBusy(true);
    onBusyChange?.(true);
    setError(null);
    try {
      const result = await analyzeBooklet(file, profileSubjects);
      setDraft(result);
      onPackChange({ source: "pdf", file, draft: result });
    } catch (err) {
      setDraft(null);
      onPackChange(null);
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(false);
      onBusyChange?.(false);
    }
  }

  async function composeAi() {
    if (busy) return;
    const p = prompt.trim();
    const t = materialText.trim();
    if (!p && !t && !materialFile) {
      setError("Prompt, mətn materialı və ya fayl verin.");
      return;
    }
    setBusy(true);
    onBusyChange?.(true);
    setError(null);
    try {
      let source_type: "prompt" | "text" | "pdf" | "image" = "prompt";
      if (materialFile) {
        const name = materialFile.name.toLowerCase();
        const ctype = (materialFile.type || "").toLowerCase();
        if (name.endsWith(".pdf") || ctype.includes("pdf")) source_type = "pdf";
        else if (ctype.startsWith("image/") || /\.(png|jpe?g|webp|gif)$/.test(name))
          source_type = "image";
        else source_type = "pdf";
      } else if (t && t.length > 400) {
        source_type = "text";
      }
      const result = await composeExamFromMaterials({
        prompt: p || undefined,
        text: t || undefined,
        count: aiCount,
        qtype: aiQtype,
        difficulty: aiDifficulty,
        source_type,
        profileSubjects,
        file: materialFile,
      });
      setDraft(result);
      setFile(null);
      onPicked(null);
      onPackChange({ source: "ai", draft: result });
    } catch (err) {
      setDraft(null);
      onPackChange(null);
      setError(getApiErrorMessage(err));
    } finally {
      setBusy(false);
      onBusyChange?.(false);
    }
  }

  return (
    <div className="space-y-3 rounded-[12px] bg-[#f2f2f7]/70 p-3">
      <div>
        <p className="text-[13px] font-medium text-[#1d1d1f]">Sual kitabçası</p>
        <p className="mt-0.5 text-[12px] text-[#6e6e73]">
          {allowPdfAnalyze
            ? "Hazır PDF seçin və ya prompt + material verib AI-dan sual, tip, açar və kitabça PDF alın."
            : "Prompt + material verib AI-dan sual, tip, açar və kitabça PDF alın."}
        </p>
      </div>

      {allowPdfAnalyze ? (
        <div className="flex rounded-[10px] bg-[#e8e8ed] p-1">
          <button
            type="button"
            disabled={disabled || busy}
            className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold transition ${
              mode === "pdf" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
            onClick={() => switchMode("pdf")}
          >
            Hazır PDF
          </button>
          <button
            type="button"
            disabled={disabled || busy}
            className={`flex-1 rounded-[8px] py-1.5 text-[12px] font-semibold transition ${
              mode === "ai" ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73]"
            }`}
            onClick={() => switchMode("ai")}
          >
            AI ilə yarat
          </button>
        </div>
      ) : (
        <p className="text-[12px] font-semibold text-[#1d1d1f]">AI ilə sual yarat</p>
      )}

      {mode === "pdf" && allowPdfAnalyze ? (
        <>
          <input
            ref={pdfInputRef}
            type="file"
            accept="application/pdf,.pdf"
            className="hidden"
            onChange={(e) => {
              pickPdf(e.target.files?.[0] ?? null);
              e.target.value = "";
            }}
          />
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={disabled || busy}
              className="inline-flex min-h-10 items-center rounded-[10px] bg-white px-3 text-[13px] font-semibold text-[#1d1d1f] ring-1 ring-slate-200 disabled:opacity-40"
              onClick={() => pdfInputRef.current?.click()}
            >
              {file ? "PDF-i dəyiş" : "PDF seç"}
            </button>
            {file ? (
              <span className="min-w-0 truncate text-[13px] text-[#6e6e73]">{file.name}</span>
            ) : (
              <span className="text-[13px] text-[#8e8e93]">Hələ seçilməyib</span>
            )}
          </div>
          {file ? (
            <button
              type="button"
              disabled={disabled || busy}
              className="inline-flex min-h-10 items-center rounded-[10px] bg-[#1d1d1f] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
              onClick={() => void analyzePdf()}
            >
              {busy ? "Analiz olunur…" : "AI ilə analiz et"}
            </button>
          ) : null}
          {busy ? (
            <p className="text-[12px] text-[#6e6e73]">Kitabça oxunur. Bu bir neçə dəqiqə çəkə bilər.</p>
          ) : null}
        </>
      ) : (
        <>
          <label className="block space-y-1">
            <span className="text-[12px] font-medium text-[#1d1d1f]">Prompt / tapşırıq</span>
            <textarea
              value={prompt}
              disabled={disabled || busy}
              rows={3}
              placeholder="Məs: 9-cu sinif cəbr, kvadrat tənliklər üzrə DİM üslubunda suallar…"
              className="w-full resize-y rounded-[10px] bg-white px-3 py-2 text-[13px] text-[#1d1d1f] ring-1 ring-slate-200 outline-none focus:ring-2 focus:ring-slate-300 disabled:opacity-40"
              onChange={(e) => setPrompt(e.target.value)}
            />
          </label>
          <label className="block space-y-1">
            <span className="text-[12px] font-medium text-[#1d1d1f]">Material mətni (istəyə görə)</span>
            <textarea
              value={materialText}
              disabled={disabled || busy}
              rows={4}
              placeholder="Dərs materialı, mətn parçası və ya mövzu məzmununu yapışdırın…"
              className="w-full resize-y rounded-[10px] bg-white px-3 py-2 text-[13px] text-[#1d1d1f] ring-1 ring-slate-200 outline-none focus:ring-2 focus:ring-slate-300 disabled:opacity-40"
              onChange={(e) => setMaterialText(e.target.value)}
            />
          </label>
          <input
            ref={materialInputRef}
            type="file"
            accept="application/pdf,.pdf,image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
            className="hidden"
            onChange={(e) => {
              pickMaterial(e.target.files?.[0] ?? null);
              e.target.value = "";
            }}
          />
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={disabled || busy}
              className="inline-flex min-h-10 items-center rounded-[10px] bg-white px-3 text-[13px] font-semibold text-[#1d1d1f] ring-1 ring-slate-200 disabled:opacity-40"
              onClick={() => materialInputRef.current?.click()}
            >
              {materialFile ? "Materialı dəyiş" : "PDF / şəkil əlavə et"}
            </button>
            {materialFile ? (
              <button
                type="button"
                disabled={disabled || busy}
                className="text-[12px] text-[#6e6e73] underline"
                onClick={() => setMaterialFile(null)}
              >
                {materialFile.name} — sil
              </button>
            ) : (
              <span className="text-[13px] text-[#8e8e93]">Fayl mütləq deyil</span>
            )}
          </div>
          <div className="grid grid-cols-3 gap-2">
            <label className="space-y-1">
              <span className="text-[11px] font-medium text-[#6e6e73]">Sual sayı</span>
              <input
                type="number"
                min={1}
                max={60}
                value={aiCount}
                disabled={disabled || busy}
                className="w-full rounded-[10px] bg-white px-2 py-2 text-[13px] ring-1 ring-slate-200 disabled:opacity-40"
                onChange={(e) => setAiCount(Math.max(1, Math.min(60, Number(e.target.value) || 1)))}
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px] font-medium text-[#6e6e73]">Tip</span>
              <select
                value={aiQtype}
                disabled={disabled || busy}
                className="w-full rounded-[10px] bg-white px-2 py-2 text-[13px] ring-1 ring-slate-200 disabled:opacity-40"
                onChange={(e) => setAiQtype(e.target.value as typeof aiQtype)}
              >
                <option value="mcq">Qapalı</option>
                <option value="tf">Doğru/Yanlış</option>
                <option value="grid_in">Açıq (rəqəm)</option>
                <option value="essay">Yazılı</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[11px] font-medium text-[#6e6e73]">Çətinlik</span>
              <select
                value={aiDifficulty}
                disabled={disabled || busy}
                className="w-full rounded-[10px] bg-white px-2 py-2 text-[13px] ring-1 ring-slate-200 disabled:opacity-40"
                onChange={(e) => setAiDifficulty(e.target.value as typeof aiDifficulty)}
              >
                <option value="easy">Asan</option>
                <option value="medium">Orta</option>
                <option value="hard">Çətin</option>
              </select>
            </label>
          </div>
          <button
            type="button"
            disabled={disabled || busy}
            className="inline-flex min-h-10 items-center rounded-[10px] bg-[#1d1d1f] px-3 text-[13px] font-semibold text-white disabled:opacity-40"
            onClick={() => void composeAi()}
          >
            {busy ? "AI suallar hazırlayır…" : "AI ilə suallar hazırla"}
          </button>
          {busy ? (
            <p className="text-[12px] text-[#6e6e73]">
              Material oxunur və suallar yazılır. Bu bir neçə dəqiqə çəkə bilər. Yaratandan sonra sual
              kitabçası PDF avtomatik yığılacaq.
            </p>
          ) : null}
        </>
      )}

      {error ? <p className="whitespace-pre-wrap text-[13px] text-red-600">{error}</p> : null}
      {draft ? <DraftSummary draft={draft} /> : null}
    </div>
  );
}
