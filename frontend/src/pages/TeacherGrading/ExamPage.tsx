import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { fetchGradingItems, submitExamGrading } from "../../api/essayGrading";
import PageHeader from "../../components/ui/PageHeader";
import Button from "../../components/ui/Button";
import { useAuthStore } from "../../store/authStore";
import axios from "axios";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

export default function TeacherGradingExamPage() {
  const { examId: raw } = useParams();
  const examId = Number(raw);
  const navigate = useNavigate();
  const qc = useQueryClient();
  const role = useAuthStore((s) => s.user?.role);
  const [pendingOnly, setPendingOnly] = useState(false);
  const [doubtfulOnly, setDoubtfulOnly] = useState(false);
  const [qFilter, setQFilter] = useState<string>("");

  const listQ = useQuery({
    queryKey: ["grading-items", examId, pendingOnly, doubtfulOnly, qFilter],
    queryFn: () =>
      fetchGradingItems(examId, {
        pendingOnly,
        doubtfulOnly,
        questionNumber: qFilter ? Number(qFilter) : undefined
      }),
    enabled: Number.isFinite(examId) && examId > 0
  });

  const submitMut = useMutation({
    mutationFn: () => submitExamGrading(examId),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["grading-items", examId] });
      await qc.invalidateQueries({ queryKey: ["grading-queue"] });
      navigate("/yoxlama/yekun");
    }
  });

  const data = listQ.data;
  const questionNumbers = useMemo(() => {
    const set = new Set((data?.items ?? []).map((i) => i.question_number));
    return Array.from(set).sort((a, b) => a - b);
  }, [data]);

  if (!Number.isFinite(examId) || examId <= 0) {
    return <p className="p-6 text-sm text-red-600">İmtahan tapılmadı.</p>;
  }

  const locked = data?.essay_grading_status === "submitted";
  const canSubmit = Boolean(data?.can_submit) && !locked;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title={data?.exam_title ?? `İmtahan #${examId}`}
        subtitle="Hər açıq suala tələbə cavabını ayrı-ayrılıqda açın, bal və rəy yazın. Hamısı bitəndə nəticələri göndərin."
        action={
          <div className="flex flex-wrap gap-2">
            <Link
              to="/yoxlama"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              Növbə
            </Link>
            {role !== "teacher" ? (
              <Link
                to={`/exams/${examId}/dashboard`}
                className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Panel
              </Link>
            ) : null}
            <Button
              disabled={!canSubmit || submitMut.isPending}
              onClick={() => {
                if (window.confirm("Nəticələr göndərilsin? Bundan sonra ballar kilidlənəcək.")) {
                  submitMut.mutate();
                }
              }}
            >
              {submitMut.isPending ? "Göndərilir…" : "Nəticələri göndər"}
            </Button>
          </div>
        }
      />

      {submitMut.isError ? (
        <p className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{errMsg(submitMut.error)}</p>
      ) : null}

      {locked ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          Nəticələr göndərilib. Bu imtahan aktiv növbədən çıxıb.
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3">
        <p className="text-sm font-semibold text-slate-900">
          {data ? `${data.counts.graded} / ${data.counts.total} yoxlanılıb` : "…"}
        </p>
        {data && (data.counts.doubtful ?? 0) > 0 ? (
          <p className="text-sm text-orange-800">{data.counts.doubtful} şübhəli AI yoxlaması</p>
        ) : null}
        {data && data.counts.pending > 0 ? (
          <p className="text-sm text-amber-800">{data.counts.pending} cavab qalıb — göndərmək üçün hamısını qiymətləndirin.</p>
        ) : null}
        <label className="ml-auto flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={pendingOnly} onChange={(e) => setPendingOnly(e.target.checked)} />
          Yalnız gözləyənlər
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={doubtfulOnly}
            onChange={(e) => {
              setDoubtfulOnly(e.target.checked);
              if (e.target.checked) setPendingOnly(false);
            }}
          />
          Şübhəli
        </label>
        <select
          className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
          value={qFilter}
          onChange={(e) => setQFilter(e.target.value)}
        >
          <option value="">Bütün suallar</option>
          {questionNumbers.map((n) => (
            <option key={n} value={String(n)}>
              Sual {n}
            </option>
          ))}
        </select>
      </div>

      {listQ.isLoading ? (
        <p className="text-sm text-slate-500">Yüklənir…</p>
      ) : (data?.items.length ?? 0) === 0 ? (
        <p className="rounded-2xl border border-slate-200 bg-white px-5 py-8 text-center text-sm text-slate-600">
          Yoxlanılacaq cavab yoxdur. Tələbə cəhdləri və ya skan nəticələri gələndə burada görünəcək.
        </p>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3">Sual</th>
                <th className="px-4 py-3">Tələbə</th>
                <th className="px-4 py-3">Mənbə</th>
                <th className="px-4 py-3">AI</th>
                <th className="px-4 py-3">Bal</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.items ?? []).map((it) => (
                <tr key={it.item_id} className="hover:bg-slate-50/80">
                  <td className="px-4 py-3 font-semibold tabular-nums text-slate-800">#{it.question_number}</td>
                  <td className="px-4 py-3">
                    <span className="font-medium text-slate-900">{it.student_name}</span>
                    {it.student_number ? (
                      <span className="mt-0.5 block font-mono text-[11px] text-slate-500">{it.student_number}</span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3 text-slate-600">{it.source === "online" ? "Onlayn" : "Kağız"}</td>
                  <td className="px-4 py-3 text-slate-600">
                    {it.ai_status === "confirmed"
                      ? "Təsdiq"
                      : it.ai_status === "doubtful"
                        ? "Şübhəli"
                        : it.ai_status === "mismatch"
                          ? "Uyğunsuz"
                          : it.ai_status === "error"
                            ? "Xəta"
                            : "—"}
                  </td>
                  <td className="px-4 py-3 tabular-nums">
                    {it.is_graded ? (
                      <span className="font-semibold text-slate-900">
                        {it.awarded_points} / {it.max_points}
                      </span>
                    ) : (
                      <span className="text-amber-700">Gözləyir</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <Link
                      to={`/yoxlama/${examId}/cavab/${encodeURIComponent(it.item_id)}`}
                      className="text-sm font-semibold text-teal-800 hover:underline"
                    >
                      Aç
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
