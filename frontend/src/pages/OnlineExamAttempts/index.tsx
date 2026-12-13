import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useAuthStore } from "../../store/authStore";
import { getExam } from "../../api/exams";
import {
  getOnlineAttempt,
  listOnlineAttempts,
  publishOnlineResults,
  type AdminOnlineAttemptDetail,
} from "../../api/onlineExams";
import PageHeader from "../../components/ui/PageHeader";
import { formatDateTime } from "../../utils/dateFormat";

function statusLabel(s: string) {
  switch (s) {
    case "in_progress":
      return "Davam edir";
    case "submitted":
      return "Təhvil verilib";
    case "auto_submitted":
      return "Avtomatik təhvil";
    default:
      return s;
  }
}

function closeReasonLabel(reason: string | null | undefined) {
  switch (reason) {
    case "timeout":
      return "Vaxt bitdi";
    case "leave_limit":
      return "Tərk limiti aşıldı";
    case "manual":
      return "Özü təhvil verdi";
    default:
      return null;
  }
}

function closeReasonBadgeClass(reason: string | null | undefined) {
  switch (reason) {
    case "leave_limit":
      return "bg-rose-100 text-rose-800";
    case "timeout":
      return "bg-amber-100 text-amber-900";
    case "manual":
      return "bg-emerald-100 text-emerald-800";
    default:
      return "bg-slate-100 text-slate-700";
  }
}

function proctorEventLabel(event: string) {
  switch (event) {
    case "started":
      return "Başladı";
    case "submitted":
      return "Təhvil verildi";
    case "auto_submitted":
      return "Avtomatik təhvil";
    case "app_paused":
      return "Tətbiq arxa plana keçdi";
    case "app_resumed":
      return "Tətbiqə qayıtdı";
    case "focus_lost":
      return "Fokus itirildi";
    case "left_app":
      return "Tətbiqdən çıxış";
    default:
      return event;
  }
}

export default function OnlineExamAttemptsPage() {
  const isAdmin = useAuthStore((s) => s.user?.role === "admin");
  const { examId: raw } = useParams();
  const examId = Number(raw);
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const examQ = useQuery({
    queryKey: ["exam", examId],
    queryFn: () => getExam(examId),
    enabled: isAdmin && Number.isFinite(examId) && examId > 0,
  });

  const listQ = useQuery({
    queryKey: ["online-attempts", examId],
    queryFn: () => listOnlineAttempts(examId),
    enabled: isAdmin && Number.isFinite(examId) && examId > 0,
    refetchInterval: 12000,
  });

  const detailQ = useQuery({
    queryKey: ["online-attempt", selectedId],
    queryFn: () => getOnlineAttempt(selectedId!),
    enabled: isAdmin && selectedId != null,
  });

  const publishMut = useMutation({
    mutationFn: () => publishOnlineResults(examId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["exam", examId] });
      window.alert("Nəticələr şagirdlərə açıqdır.");
    },
    onError: (e) => window.alert(e instanceof Error ? e.message : "Yayımlama alınmadı"),
  });

  const detail: AdminOnlineAttemptDetail | undefined = detailQ.data;
  const essayQs = useMemo(
    () => (detail?.questions ?? []).filter((q) => q.qtype === "essay"),
    [detail]
  );
  const resultsPolicy = examQ.data?.results_policy || "immediate";
  const resultsPublished = Boolean(examQ.data?.results_published_at);

  if (!isAdmin) {
    return <Navigate to="/exams" replace />;
  }

  if (!Number.isFinite(examId) || examId <= 0) {
    return <p className="p-6 text-sm text-red-600">İmtahan tapılmadı.</p>;
  }

  const mode = examQ.data?.delivery_mode || "in_person";
  const isOnline = mode === "online" || mode === "hybrid";

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title={examQ.data?.title ?? `İmtahan #${examId}`}
        subtitle="Onlayn cəhdlər, nəzarət (tətbiqdən çıxış) və açıq sual qiymətləndirməsi"
        action={
          <div className="flex flex-wrap gap-2">
            {isOnline && resultsPolicy === "manual" ? (
              <button
                type="button"
                disabled={publishMut.isPending || resultsPublished}
                onClick={() => publishMut.mutate()}
                className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {resultsPublished
                  ? "Nəticələr yayımlandı"
                  : publishMut.isPending
                    ? "Yayımlanır…"
                    : "Nəticələri yayımla"}
              </button>
            ) : null}
            <Link
              to={`/exams/${examId}/dashboard`}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              Panel
            </Link>
            <Link
              to={`/exams/yarat?exam=${examId}`}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50"
            >
              Quruluş
            </Link>
          </div>
        }
      />

      {!isOnline && examQ.data ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          Bu imtahan onlayn rejimdə deyil ({mode}). Onlayn cəhdlər yalnız onlayn və ya hibrid imtahanlarda yaranır.
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[1fr_1.1fr]">
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-semibold tracking-tight text-slate-900">Cəhdlər</p>
            <p className="text-xs leading-relaxed text-slate-500">{listQ.data?.length ?? 0} nəticə</p>
          </div>
          {listQ.isLoading ? (
            <p className="p-4 text-sm text-slate-500">Yüklənir…</p>
          ) : (listQ.data?.length ?? 0) === 0 ? (
            <p className="p-4 text-sm text-slate-500">Hələ cəhd yoxdur.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {(listQ.data ?? []).map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(a.id)}
                    className={`flex w-full flex-col gap-1 px-4 py-3 text-left hover:bg-slate-50 ${
                      selectedId === a.id ? "bg-indigo-50/60" : ""
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-900">
                        {a.buyer_name || `İstifadəçi #${a.user_id}`}
                        {a.attempt_no != null && a.attempt_no > 1 ? (
                          <span className="ml-1 text-xs font-normal text-indigo-700">
                            · cəhd {a.attempt_no}
                          </span>
                        ) : (
                          <span className="ml-1 text-xs font-normal text-slate-400">
                            · #{a.attempt_no ?? 1}
                          </span>
                        )}
                      </span>
                      <div className="flex flex-wrap items-center justify-end gap-1.5">
                        {closeReasonLabel(a.close_reason) ? (
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${closeReasonBadgeClass(a.close_reason)}`}
                          >
                            {closeReasonLabel(a.close_reason)}
                          </span>
                        ) : null}
                        <span className="text-xs font-medium text-slate-600">{statusLabel(a.status)}</span>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
                      <span>
                        Bal: {a.score != null ? `${a.score}/${a.max_score ?? "—"}` : "—"}
                      </span>
                      <span className={a.leave_count > 0 ? "font-semibold text-rose-700" : ""}>
                        Çıxış: {a.leave_count}× / {a.leave_seconds_total} san
                      </span>
                      {a.essay_pending > 0 ? (
                        <span className="font-semibold text-amber-700">{a.essay_pending} açıq sual gözləyir</span>
                      ) : null}
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          {!selectedId ? (
            <p className="text-sm text-slate-500">Detallar üçün soldan cəhd seçin.</p>
          ) : detailQ.isLoading ? (
            <p className="text-sm text-slate-500">Yüklənir…</p>
          ) : !detail ? (
            <p className="text-sm text-red-600">Yüklənə bilmədi.</p>
          ) : (
            <div className="space-y-4">
              <div>
                <p className="text-base font-semibold tracking-tight text-slate-900">
                  {detail.buyer_name} · {detail.buyer_email}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">
                  Başladı: {formatDateTime(detail.started_at)}
                  {detail.submitted_at ? ` · Təhvil: ${formatDateTime(detail.submitted_at)}` : ""}
                </p>
                <p className="mt-2 text-sm leading-relaxed text-slate-800">
                  Nəticə:{" "}
                  <strong className="font-semibold tabular-nums">
                    {detail.score != null ? `${detail.score} / ${detail.max_score}` : "—"}
                  </strong>
                  {" · "}
                  Tətbiqdən çıxış:{" "}
                  <strong className={detail.leave_count > 0 ? "text-rose-700" : ""}>
                    {detail.leave_count} dəfə ({detail.leave_seconds_total} san)
                  </strong>
                </p>
                {closeReasonLabel(detail.close_reason) ? (
                  <p className="mt-2">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-1 text-[11px] font-semibold ${closeReasonBadgeClass(detail.close_reason)}`}
                    >
                      Bağlanma səbəbi: {closeReasonLabel(detail.close_reason)}
                    </span>
                  </p>
                ) : null}
              </div>

              {essayQs.length > 0 ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold tracking-tight text-slate-900">Açıq suallar</p>
                    <Link
                      to={`/yoxlama/${examId}`}
                      className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-800"
                    >
                      Müəllim yoxlama paneli
                    </Link>
                  </div>
                  {essayQs.map((q) => {
                    const existing = detail.essay_grades.find((g) => g.question_id === q.id);
                    return (
                      <div key={q.id} className="rounded-xl border border-slate-200 bg-slate-50/80 p-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                          Sual #{q.order_index}
                        </p>
                        <p className="mt-1 text-sm leading-relaxed text-slate-900 whitespace-pre-wrap">{q.stem}</p>
                        <p className="mt-2 rounded-lg bg-white px-3 py-2 text-sm leading-relaxed text-slate-800 whitespace-pre-wrap">
                          {q.student_answer || <span className="text-slate-400">Cavab yoxdur</span>}
                        </p>
                        <p className="mt-2 text-xs text-slate-600">
                          {existing
                            ? `Bal: ${existing.awarded_points} / ${q.points}${existing.notes ? ` · ${existing.notes}` : ""}`
                            : "Qiymət hələ verilməyib — yoxlama panelindən bal yazın."}
                        </p>
                      </div>
                    );
                  })}
                </div>
              ) : null}

              <div>
                <p className="text-sm font-semibold tracking-tight text-slate-900">Nəzarət jurnalı</p>
                <ul className="mt-2 max-h-48 overflow-y-auto rounded-xl border border-slate-100 bg-slate-50 text-xs">
                  {(detail.proctor_events ?? []).length === 0 ? (
                    <li className="px-3 py-2 text-slate-500">Hadisə yoxdur</li>
                  ) : (
                    [...(detail.proctor_events ?? [])].reverse().map((ev, i) => (
                      <li key={i} className="border-b border-slate-100 px-3 py-1.5 text-slate-700">
                        <span className="font-medium">{proctorEventLabel(ev.event)}</span>
                        {ev.leave_seconds != null ? ` · ${ev.leave_seconds} san` : ""}
                        {ev.at ? ` · ${ev.at}` : ""}
                      </li>
                    ))
                  )}
                </ul>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
