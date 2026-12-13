import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { fetchQuestionAIChat, postQuestionAIChat } from "../api/studentPortal";
import { SafeHtml } from "./SafeHtml";

type Explanation = { text?: string | null; audio_url?: string | null; video_url?: string | null };

type Choice = { key: string; html?: string; text?: string };

type Props = {
  questionId: number;
  displayNo: number;
  stem: string;
  options: unknown;
  verdict: string | null;
  studentAnswer: string | number | boolean | null;
  correctAnswer: string | null;
  explanation: Explanation;
  enableAi?: boolean;
};

function parseChoices(options: unknown): Choice[] {
  if (options && typeof options === "object" && Array.isArray((options as { choices?: unknown }).choices)) {
    return ((options as { choices: Choice[] }).choices || []).filter(Boolean);
  }
  if (options && typeof options === "object") {
    return Object.entries(options as Record<string, string>)
      .filter(([k]) => !["correct_key", "correct", "correct_answer", "answer"].includes(k))
      .map(([key, html]) => ({ key, html: String(html) }));
  }
  return [];
}

function verdictLabel(v: string | null) {
  const x = (v || "").toLowerCase();
  if (x === "correct" || x === "ok") return { t: "Düzgün", c: "bg-emerald-100 text-emerald-800" };
  if (x === "wrong" || x === "incorrect") return { t: "Səhv", c: "bg-rose-100 text-rose-800" };
  if (x === "blank" || x === "empty") return { t: "Boş", c: "bg-slate-100 text-slate-700" };
  return { t: v || "—", c: "bg-slate-100 text-slate-700" };
}

export default function QuestionReviewCard({
  questionId,
  displayNo,
  stem,
  options,
  verdict,
  studentAnswer,
  correctAnswer,
  explanation,
  enableAi = true
}: Props) {
  const choices = parseChoices(options);
  const vl = verdictLabel(verdict);
  const [msg, setMsg] = useState("");
  const [aiOpen, setAiOpen] = useState(false);
  const qc = useQueryClient();

  const chatQ = useQuery({
    queryKey: ["ai-chat", questionId],
    queryFn: () => fetchQuestionAIChat(questionId),
    enabled: aiOpen
  });

  const sendMut = useMutation({
    mutationFn: () => postQuestionAIChat(questionId, msg.trim()),
    onSuccess: async () => {
      setMsg("");
      await qc.invalidateQueries({ queryKey: ["ai-chat", questionId] });
    }
  });

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-slate-900">Sual {displayNo}</span>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${vl.c}`}>{vl.t}</span>
      </div>
      <SafeHtml html={stem} className="prose prose-sm max-w-none text-slate-800" />

      {choices.length ? (
        <ul className="mt-3 space-y-2">
          {choices.map((c) => {
            const key = String(c.key || "").toUpperCase();
            const isCorrect = String(correctAnswer || "").toUpperCase() === key;
            const isStudent = String(studentAnswer || "").toUpperCase() === key;
            return (
              <li
                key={key}
                className={`rounded-xl border px-3 py-2 text-sm ${
                  isCorrect
                    ? "border-emerald-300 bg-emerald-50"
                    : isStudent
                      ? "border-rose-300 bg-rose-50"
                      : "border-slate-200 bg-slate-50"
                }`}
              >
                <span className="mr-2 font-semibold">{key}.</span>
                {c.html ? <SafeHtml html={c.html} className="inline" /> : <span>{c.text || ""}</span>}
                {isCorrect ? <span className="ml-2 text-xs font-medium text-emerald-700">Doğru</span> : null}
                {isStudent && !isCorrect ? <span className="ml-2 text-xs font-medium text-rose-700">Sizin</span> : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="mt-2 text-sm text-slate-600">
          Sizin: <strong>{String(studentAnswer ?? "—")}</strong> · Doğru:{" "}
          <strong>{String(correctAnswer ?? "—")}</strong>
        </p>
      )}

      {(explanation?.text || explanation?.audio_url || explanation?.video_url) && (
        <div className="mt-4 rounded-xl bg-slate-50 p-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">İzah</p>
          {explanation.text ? <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800">{explanation.text}</p> : null}
          {explanation.audio_url ? <audio controls src={explanation.audio_url} className="mt-2 w-full" /> : null}
          {explanation.video_url ? (
            <video controls src={explanation.video_url} className="mt-2 max-h-56 w-full rounded-lg bg-black" />
          ) : null}
        </div>
      )}

      {enableAi ? (
        <div className="mt-3">
          <button
            type="button"
            className="text-sm font-medium text-[#007aff]"
            onClick={() => setAiOpen((v) => !v)}
          >
            {aiOpen ? "AI chatı bağla" : "AI-yə sual ver"}
          </button>
          {aiOpen ? (
            <div className="mt-2 space-y-2 rounded-xl border border-slate-200 p-3">
              <div className="max-h-48 space-y-2 overflow-y-auto">
                {(chatQ.data || []).map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-lg px-3 py-2 text-sm ${
                      m.role === "user" ? "bg-[#007aff]/10 text-slate-900" : "bg-slate-100 text-slate-800"
                    }`}
                  >
                    <p className="text-[10px] font-semibold uppercase text-slate-500">
                      {m.role === "user" ? "Siz" : "AI"}
                    </p>
                    <p className="whitespace-pre-wrap">{m.content}</p>
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  className="min-h-10 flex-1 rounded-lg border border-slate-200 px-3 text-sm"
                  value={msg}
                  placeholder="Bu sual haqqında soruşun…"
                  onChange={(e) => setMsg(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && msg.trim() && !sendMut.isPending) sendMut.mutate();
                  }}
                />
                <button
                  type="button"
                  className="rounded-lg bg-[#007aff] px-3 text-sm font-medium text-white disabled:opacity-50"
                  disabled={!msg.trim() || sendMut.isPending}
                  onClick={() => sendMut.mutate()}
                >
                  Göndər
                </button>
              </div>
              {sendMut.isError ? (
                <p className="text-xs text-rose-600">
                  {sendMut.error instanceof Error ? sendMut.error.message : "AI cavab vermədi"}
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}
