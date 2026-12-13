import { useState } from "react";
import { designAnswerSheetWithAi, getApiErrorMessage } from "../../../api/answerSheets";

type Props = {
  disabled?: boolean;
  current: Record<string, unknown>;
  examHint?: string;
  onApply: (template: Record<string, unknown>, summary: string) => void;
};

export default function AiDesignPanel({ disabled, current, examHint, onApply }: Props) {
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);

  async function run() {
    const text = prompt.trim();
    if (text.length < 8 || busy || disabled) return;
    setBusy(true);
    setError(null);
    try {
      const res = await designAnswerSheetWithAi({
        prompt: text,
        current,
        exam_hint: examHint,
      });
      setSummary(res.summary || "Kart hazırlandı.");
      setWarnings(Array.isArray(res.warnings) ? res.warnings : []);
      onApply(res.template_config || {}, res.summary || "");
    } catch (e) {
      setError(getApiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="rounded-xl bg-white p-3 shadow-sm ring-1 ring-[#c0176a]/20">
      <h3 className="text-[12px] font-semibold text-slate-900">AI ilə kart hazırla</h3>
      <p className="mt-0.5 text-[11px] leading-snug text-slate-500">
        Formatı, sual sayını, fənləri və sahələri yazın. Sonnet kartı qurur, məsafələri ölçür və düzələnə qədər yenidən işləyir.
      </p>
      <textarea
        value={prompt}
        disabled={disabled || busy}
        onChange={(e) => setPrompt(e.target.value)}
        rows={4}
        placeholder="Məs: 9-cu sinif, 81 sual, A3 qatlanır, 5 variant. Ad, soyad, ata adı, məktəb, sinif, variant A–D. Fənlər: ana dili 1–30, riyaziyyat 31–81."
        className="mt-2 w-full resize-y rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-[12px] leading-snug text-slate-800 outline-none ring-[#c0176a]/30 placeholder:text-slate-400 focus:bg-white focus:ring-2"
      />
      <button
        type="button"
        disabled={disabled || busy || prompt.trim().length < 8}
        onClick={() => void run()}
        className="mt-2 w-full rounded-lg bg-[#c0176a] px-3 py-2 text-[12px] font-semibold text-white shadow-sm transition hover:bg-[#a31259] disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        {busy ? "Ölçülür, düzəldilir…" : "Hazırla"}
      </button>
      {summary ? <p className="mt-2 text-[11px] leading-snug text-emerald-800">{summary}</p> : null}
      {warnings.length ? (
        <ul className="mt-1 space-y-0.5 text-[11px] leading-snug text-amber-800">
          {warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      ) : null}
      {error ? <p className="mt-2 text-[11px] leading-snug text-red-700">{error}</p> : null}
    </section>
  );
}
