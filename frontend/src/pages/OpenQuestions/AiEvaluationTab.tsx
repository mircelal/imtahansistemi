import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { getAiOverview, runExamAiGrading } from "../../api/openQuestions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  canRunAi: boolean;
};

export default function AiEvaluationTab({ canRunAi }: Props) {
  const qc = useQueryClient();
  const [runningExamId, setRunningExamId] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);

  const q = useQuery({
    queryKey: ["open-q-ai-overview"],
    queryFn: getAiOverview,
  });

  const runMut = useMutation({
    mutationFn: ({ examId, retryErrors }: { examId: number; retryErrors: boolean }) => {
      setRunningExamId(examId);
      return runExamAiGrading(examId, retryErrors);
    },
    onSuccess: async (res) => {
      setMsg({ text: res.message, tone: "ok" });
      await qc.invalidateQueries({ queryKey: ["open-q-ai-overview"] });
      await qc.invalidateQueries({ queryKey: ["open-q-dashboard"] });
      await qc.invalidateQueries({ queryKey: ["open-q-tasks"] });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
    onSettled: () => setRunningExamId(null),
  });

  const data = q.data;

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Card className="space-y-0.5">
          <p className="text-xs text-slate-500">Gözləyən (AI yoxlamayıb)</p>
          <p className="text-2xl font-bold tabular-nums text-slate-900">{data?.pending ?? 0}</p>
        </Card>
        <Card className="space-y-0.5">
          <p className="text-xs text-slate-500">Təsdiqlənmiş (yüksək inam)</p>
          <p className="text-2xl font-bold tabular-nums text-emerald-600">{data?.confirmed ?? 0}</p>
        </Card>
        <Card className="space-y-0.5">
          <p className="text-xs text-slate-500">Şübhəli (müəllim baxışı)</p>
          <p className="text-2xl font-bold tabular-nums text-amber-600">{data?.doubtful ?? 0}</p>
        </Card>
        <Card className="space-y-0.5">
          <p className="text-xs text-slate-500">Uyğunsuz</p>
          <p className="text-2xl font-bold tabular-nums text-orange-600">{data?.mismatch ?? 0}</p>
        </Card>
        <Card className="space-y-0.5">
          <p className="text-xs text-slate-500">AI xətası</p>
          <p className="text-2xl font-bold tabular-nums text-red-600">{data?.error ?? 0}</p>
        </Card>
      </div>

      {msg ? (
        <p
          className={`rounded-xl px-4 py-2.5 text-sm font-medium ${
            msg.tone === "ok" ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-700"
          }`}
        >
          {msg.text}
        </p>
      ) : null}

      <Card padding="none" className="overflow-hidden">
        <div className="border-b border-slate-100 px-4 py-3">
          <h3 className="text-sm font-semibold text-slate-900">İmtahanlar üzrə AI yoxlaması</h3>
          <p className="text-xs text-slate-500">
            Gözləyən cavablara AI qiymətləndirməsini işə salın və ya xətalıları yenidən yoxlatdırın.
          </p>
        </div>
        {q.isLoading ? (
          <p className="p-5 text-sm text-slate-500">Yüklənir…</p>
        ) : (data?.exams.length ?? 0) === 0 ? (
          <p className="p-6 text-center text-sm text-slate-500">AI yoxlaması üçün açıq cavab tapılmadı.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">İmtahan</th>
                  <th className="px-3 py-3">Cəmi</th>
                  <th className="px-3 py-3">Gözləyir</th>
                  <th className="px-3 py-3">Təsdiq</th>
                  <th className="px-3 py-3">Şübhəli</th>
                  <th className="px-3 py-3">Xəta</th>
                  <th className="px-4 py-3 text-right">Əməliyyat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data?.exams.map((ex) => {
                  const busy = runningExamId === ex.exam_id;
                  return (
                    <tr key={ex.exam_id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{ex.exam_title}</p>
                        <p className="text-xs text-slate-500">{ex.course_name}</p>
                      </td>
                      <td className="px-3 py-3 tabular-nums">{ex.total}</td>
                      <td className="px-3 py-3 tabular-nums">{ex.pending}</td>
                      <td className="px-3 py-3 tabular-nums text-emerald-700 font-semibold">{ex.confirmed}</td>
                      <td className="px-3 py-3 tabular-nums text-amber-700">{ex.doubtful + ex.mismatch}</td>
                      <td className="px-3 py-3 tabular-nums text-red-600">{ex.error}</td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {canRunAi ? (
                            <>
                              <Button
                                type="button"
                                size="sm"
                                disabled={runMut.isPending}
                                onClick={() => {
                                  setMsg(null);
                                  runMut.mutate({ examId: ex.exam_id, retryErrors: false });
                                }}
                              >
                                {busy ? "İşlənir…" : "AI yoxla"}
                              </Button>
                              {ex.error > 0 ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="secondary"
                                  disabled={runMut.isPending}
                                  onClick={() => {
                                    setMsg(null);
                                    runMut.mutate({ examId: ex.exam_id, retryErrors: true });
                                  }}
                                >
                                  Xətaları təkrarla
                                </Button>
                              ) : null}
                            </>
                          ) : null}
                          <Link
                            to={`/yoxlama/${ex.exam_id}`}
                            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            Aç
                          </Link>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {(data?.alerts.length ?? 0) > 0 ? (
        <Card padding="none" className="overflow-hidden">
          <div className="border-b border-slate-100 px-4 py-3">
            <h3 className="text-sm font-semibold text-slate-900">
              Müəllim / mərkəzi baxış tələb edən AI nəticələri ({data?.alerts.length})
            </h3>
          </div>
          <div className="divide-y divide-slate-100">
            {data?.alerts.map((al) => (
              <div
                key={`${al.exam_id}-${al.item_id}`}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-900">
                      {al.exam_title} · Sual #{al.question_number}
                    </span>
                    <Badge variant={al.ai_status === "error" ? "error" : "warning"}>
                      {al.ai_status === "doubtful"
                        ? "Şübhəli"
                        : al.ai_status === "mismatch"
                          ? "Uyğunsuz"
                          : "Xəta"}
                      {al.ai_confidence != null ? ` · ${Math.round(al.ai_confidence * 100)}%` : ""}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {al.student_name}
                    {al.ai_suggested_points != null
                      ? ` · AI balı: ${al.ai_suggested_points}/${al.max_points}`
                      : ""}
                    {al.ai_reason ? ` — ${al.ai_reason}` : ""}
                  </p>
                </div>
                <Link
                  to={`/yoxlama/${al.exam_id}/cavab/${encodeURIComponent(al.item_id)}`}
                  className="rounded-lg border border-slate-200 px-3 py-1 text-xs font-semibold text-slate-800 hover:bg-slate-50"
                >
                  Yoxla
                </Link>
              </div>
            ))}
          </div>
        </Card>
      ) : null}
    </div>
  );
}
