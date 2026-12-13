import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import axios from "axios";
import {
  getExamGradingSummary,
  listTeachers,
  putExamGraders,
  reopenExamGrading
} from "../api/essayGrading";
import Button from "./ui/Button";

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Xəta baş verdi.";
}

function statusLabel(s: string) {
  switch (s) {
    case "not_required":
      return "Açıq sual yoxdur";
    case "awaiting_assignment":
      return "Müəllim təyin edilməyib";
    case "in_review":
      return "Yoxlanır";
    case "submitted":
      return "Nəticələr göndərilib";
    default:
      return s;
  }
}

export default function ExamGradersPanel({ examId }: { examId: number }) {
  const qc = useQueryClient();
  const summaryQ = useQuery({
    queryKey: ["exam-grading-summary", examId],
    queryFn: () => getExamGradingSummary(examId),
    enabled: examId > 0
  });
  const teachersQ = useQuery({
    queryKey: ["users-teachers"],
    queryFn: listTeachers,
    enabled: examId > 0
  });

  const summary = summaryQ.data;
  const [selected, setSelected] = useState<number[]>([]);

  useEffect(() => {
    if (summary) {
      setSelected(summary.graders.map((g) => g.teacher_id));
    }
  }, [summary]);

  const saveMut = useMutation({
    mutationFn: () => putExamGraders(examId, selected),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-grading-summary", examId] });
      await qc.invalidateQueries({ queryKey: ["exam-readiness", examId] });
      await qc.invalidateQueries({ queryKey: ["exam-dashboard", examId] });
    }
  });
  const reopenMut = useMutation({
    mutationFn: () => reopenExamGrading(examId),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-grading-summary", examId] });
      await qc.invalidateQueries({ queryKey: ["exam-dashboard", examId] });
    }
  });

  if (summaryQ.isLoading) {
    return <div className="h-32 animate-pulse rounded-2xl bg-slate-100" />;
  }
  if (!summary || summary.essay_grading_status === "not_required") {
    return null;
  }

  const teachers = teachersQ.data ?? [];

  return (
    <section className="rounded-2xl border border-teal-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Açıq sual yoxlaması</h3>
          <p className="mt-1 text-sm text-slate-600">
            {statusLabel(summary.essay_grading_status)}
            {summary.counts.total > 0
              ? ` · ${summary.counts.graded}/${summary.counts.total} cavab yoxlanılıb`
              : ""}
          </p>
        </div>
        <Link
          to={`/yoxlama/${examId}`}
          className="rounded-lg bg-teal-700 px-3 py-2 text-sm font-semibold text-white hover:bg-teal-800"
        >
          Yoxlama iş sahəsi
        </Link>
      </div>

      <div className="mt-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Yoxlayan müəllimlər</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {teachers.length === 0 ? (
            <p className="text-sm text-slate-500">
              Müəllim hesabı yoxdur.{" "}
              <Link to="/admin/users" className="font-medium text-teal-800 underline">
                İstifadəçilər
              </Link>{" "}
              səhifəsindən yaradın.
            </p>
          ) : (
            teachers.map((t) => {
              const on = selected.includes(t.id);
              return (
                <button
                  key={t.id}
                  type="button"
                  disabled={summary.essay_grading_status === "submitted"}
                  onClick={() => {
                    setSelected(on ? selected.filter((id) => id !== t.id) : [...selected, t.id]);
                  }}
                  className={`rounded-full px-3 py-1 text-sm font-medium ring-1 ${
                    on
                      ? "bg-teal-700 text-white ring-teal-700"
                      : "bg-white text-slate-700 ring-slate-200 hover:bg-slate-50"
                  } disabled:opacity-50`}
                >
                  {t.full_name}
                </button>
              );
            })
          )}
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={saveMut.isPending || summary.essay_grading_status === "submitted"}
            onClick={() => saveMut.mutate()}
          >
            {saveMut.isPending ? "Saxlanılır…" : "Təyini saxla"}
          </Button>
          {summary.can_reopen ? (
            <Button
              size="sm"
              variant="secondary"
              disabled={reopenMut.isPending}
              onClick={() => {
                if (window.confirm("Yoxlama yenidən açılsın? Tələbə nəticələri gizlədiləcək.")) {
                  reopenMut.mutate();
                }
              }}
            >
              Yoxlamanı aç
            </Button>
          ) : null}
        </div>
        {saveMut.isError ? <p className="mt-2 text-sm text-red-600">{errMsg(saveMut.error)}</p> : null}
        {reopenMut.isError ? <p className="mt-2 text-sm text-red-600">{errMsg(reopenMut.error)}</p> : null}
      </div>
    </section>
  );
}
