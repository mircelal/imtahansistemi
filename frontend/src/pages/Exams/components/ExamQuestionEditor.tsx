import { useEffect, useState } from "react";
import type { Question } from "../../../api/questions";
import { updateQuestion } from "../../../api/questions";
import ExplanationFields from "../../../components/ExplanationFields";
import { RichHtmlEditor } from "../../../components/RichHtmlEditor";
import { SafeHtml } from "../../../components/SafeHtml";
import { examInput, examLabel, examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

type Choice = { key: string; html: string };

function parseChoices(options: unknown): { choices: Choice[]; correctKey: string } {
  if (options && typeof options === "object" && Array.isArray((options as { choices?: unknown }).choices)) {
    const raw = (options as { choices: Choice[]; correct_key?: string }).choices;
    const choices = raw
      .filter((c) => c && typeof c === "object")
      .map((c) => ({ key: String(c.key || "").toUpperCase(), html: String(c.html || "") }));
    const correctKey = String((options as { correct_key?: string }).correct_key || choices[0]?.key || "A").toUpperCase();
    return { choices: choices.length >= 2 ? choices : defaultChoices(), correctKey };
  }
  return { choices: defaultChoices(), correctKey: "A" };
}

function defaultChoices(): Choice[] {
  return [
    { key: "A", html: "<p></p>" },
    { key: "B", html: "<p></p>" },
    { key: "C", html: "<p></p>" },
    { key: "D", html: "<p></p>" }
  ];
}

type Props = {
  examId: number;
  question: Question;
  onClose: () => void;
  onSaved: () => void;
};

export default function ExamQuestionEditor({ examId, question, onClose, onSaved }: Props) {
  const initial = parseChoices(question.options);
  const [stem, setStem] = useState(question.stem || "");
  const [points, setPoints] = useState(question.points ?? 1);
  const [choices, setChoices] = useState<Choice[]>(initial.choices);
  const [correctKey, setCorrectKey] = useState(initial.correctKey);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [explText, setExplText] = useState(question.explanation_text || "");
  const [explAudio, setExplAudio] = useState(question.explanation_audio_url || "");
  const [explVideo, setExplVideo] = useState(question.explanation_video_url || "");
  const isMcq = question.qtype === "mcq";

  useEffect(() => {
    const p = parseChoices(question.options);
    setStem(question.stem || "");
    setPoints(question.points ?? 1);
    setChoices(p.choices);
    setCorrectKey(p.correctKey);
    setExplText(question.explanation_text || "");
    setExplAudio(question.explanation_audio_url || "");
    setExplVideo(question.explanation_video_url || "");
  }, [question]);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await updateQuestion(examId, question.id, {
        stem,
        points,
        explanation_text: explText.trim() || null,
        explanation_audio_url: explAudio.trim() || null,
        explanation_video_url: explVideo.trim() || null,
        ...(isMcq
          ? {
              options: {
                choices: choices.map((c) => ({ key: c.key, html: c.html })),
                correct_key: correctKey
              }
            }
          : {})
      });
      onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Saxlanmadı");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/40 p-3 sm:items-center">
      <div className="max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-4 shadow-xl sm:p-6">
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-slate-900">Sual #{question.order_index} redaktə</h3>
            <p className="text-xs text-slate-500">Riyazi düstur (∑/∫) və şəkil əlavə edə bilərsiniz.</p>
          </div>
          <button type="button" className={examSecondaryBtn} onClick={onClose}>
            Bağla
          </button>
        </div>

        <label className={examLabel}>
          Sual mətni
          <RichHtmlEditor value={stem} onChange={setStem} minHeightClass="min-h-[140px]" />
        </label>

        <label className={`${examLabel} mt-3 block max-w-[8rem]`}>
          Xal
          <input
            className={examInput}
            type="number"
            min={0}
            step={0.5}
            value={points}
            onChange={(e) => setPoints(Number(e.target.value))}
          />
        </label>

        {isMcq ? (
          <div className="mt-4 space-y-3">
            <p className="text-sm font-semibold text-slate-800">Variantlar</p>
            {choices.map((ch, idx) => (
              <div key={ch.key} className="rounded-xl border border-slate-200 p-3">
                <div className="mb-2 flex items-center gap-3">
                  <label className="flex items-center gap-2 text-sm font-semibold text-slate-800">
                    <input
                      type="radio"
                      name="correct"
                      checked={correctKey === ch.key}
                      onChange={() => setCorrectKey(ch.key)}
                    />
                    {ch.key} — doğru
                  </label>
                  {choices.length > 2 ? (
                    <button
                      type="button"
                      className="ml-auto text-xs font-medium text-rose-600"
                      onClick={() => {
                        const next = choices.filter((_, i) => i !== idx);
                        setChoices(next);
                        if (correctKey === ch.key) setCorrectKey(next[0]?.key || "A");
                      }}
                    >
                      Sil
                    </button>
                  ) : null}
                </div>
                <RichHtmlEditor
                  value={ch.html}
                  onChange={(html) => {
                    setChoices((prev) => prev.map((c, i) => (i === idx ? { ...c, html } : c)));
                  }}
                  minHeightClass="min-h-[72px]"
                  placeholder={`Variant ${ch.key}`}
                />
              </div>
            ))}
            {choices.length < 6 ? (
              <button
                type="button"
                className={examSecondaryBtn}
                onClick={() => {
                  const letters = "ABCDEF";
                  const used = new Set(choices.map((c) => c.key));
                  const nextKey = letters.split("").find((l) => !used.has(l)) || String(choices.length + 1);
                  setChoices([...choices, { key: nextKey, html: "<p></p>" }]);
                }}
              >
                + Variant
              </button>
            ) : null}
          </div>
        ) : (
          <div className="mt-4 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
            Bu sual tipi üçün variant redaktəsi yoxdur. Mətn:
            <div className="mt-2 rounded-lg bg-white p-2">
              <SafeHtml html={stem} />
            </div>
          </div>
        )}

        <ExplanationFields
          text={explText}
          audioUrl={explAudio}
          videoUrl={explVideo}
          busy={busy}
          onBusy={setBusy}
          onError={setError}
          onChange={({ text, audioUrl, videoUrl }) => {
            setExplText(text);
            setExplAudio(audioUrl);
            setExplVideo(videoUrl);
          }}
        />

        {error ? <p className="mt-3 text-sm text-rose-600">{error}</p> : null}

        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" className={examPrimaryBtn} disabled={busy} onClick={() => void save()}>
            {busy ? "Saxlanır…" : "Saxla"}
          </button>
          <button type="button" className={examSecondaryBtn} onClick={onClose}>
            Ləğv et
          </button>
        </div>
      </div>
    </div>
  );
}
