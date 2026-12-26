import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import {
  getMarkerCabinet,
  listMyMarkerTasks,
  markMarkerNotificationsRead,
} from "../../api/openQuestions";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";
import PageHeader from "../../components/ui/PageHeader";
import TeacherGradingQueuePage from "../TeacherGrading/QueuePage";
import MarkerGradingWorkspace from "./MarkerGradingWorkspace";

type SubTab = "tasks" | "wallet" | "legacy";

function money(n: number) {
  return `${Number(n || 0).toFixed(2)} ₼`;
}

function taskStatusBadge(st: string) {
  if (st === "revision_requested") return { text: "Düzəlişə qaytarılıb", variant: "warning" as const };
  if (st === "graded") return { text: "Yoxlanılıb", variant: "info" as const };
  if (st === "approved" || st === "published") return { text: "Təsdiqlənib", variant: "success" as const };
  return { text: "Gözləyir", variant: "neutral" as const };
}

function txTypeLabel(t: string) {
  if (t === "earning_pending") return { text: "Gözləyən qazanc", variant: "warning" as const };
  if (t === "earning_approved") return { text: "Təsdiqlənmiş qazanc", variant: "success" as const };
  if (t === "payout") return { text: "Ödəniş", variant: "info" as const };
  if (t === "reversal") return { text: "Geri qaytarma", variant: "error" as const };
  return { text: t, variant: "neutral" as const };
}

export default function MarkerCabinetPage({ embedded = false }: { embedded?: boolean }) {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [subTab, setSubTab] = useState<SubTab>("tasks");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [subjectFilter, setSubjectFilter] = useState<string>("");
  const [examFilter, setExamFilter] = useState<string>("");

  const readNotifMut = useMutation({
    mutationFn: (id?: number) => markMarkerNotificationsRead(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["marker-cabinet"] }),
  });

  const activeTaskIdRaw = params.get("taskId");
  const activeTaskId = activeTaskIdRaw ? Number(activeTaskIdRaw) : null;

  const openTask = (taskId: number | null) => {
    const next = new URLSearchParams(params);
    if (taskId && Number.isFinite(taskId)) next.set("taskId", String(taskId));
    else next.delete("taskId");
    setParams(next, { replace: false });
  };

  const cabinetQ = useQuery({
    queryKey: ["marker-cabinet"],
    queryFn: getMarkerCabinet,
  });

  const tasksQ = useQuery({
    queryKey: ["marker-tasks", statusFilter, subjectFilter, examFilter],
    queryFn: () =>
      listMyMarkerTasks({
        status: statusFilter !== "all" ? statusFilter : undefined,
        subject_name: subjectFilter || undefined,
        exam_id: examFilter ? Number(examFilter) : undefined,
      }),
    enabled: subTab === "tasks",
  });

  const cabinet = cabinetQ.data;
  const tasks = tasksQ.data ?? [];

  const uniqueExams = useMemo(() => {
    const map = new Map<number, string>();
    for (const t of tasks) {
      if (!map.has(t.exam_id)) map.set(t.exam_id, t.exam_title);
    }
    return Array.from(map.entries());
  }, [tasks]);

  const uniqueSubjects = useMemo(() => {
    const set = new Set<string>(cabinet?.subjects ?? []);
    for (const t of tasks) {
      if (t.subject_name) set.add(t.subject_name);
    }
    return Array.from(set).sort();
  }, [cabinet?.subjects, tasks]);

  const firstPendingTask = useMemo(
    () =>
      tasks.find((t) =>
        ["revision_requested", "assigned", "pending", "in_progress"].includes(t.status)
      ),
    [tasks]
  );

  if (activeTaskId && Number.isFinite(activeTaskId)) {
    return (
      <div className={embedded ? "space-y-4" : "page-container-wide space-y-5"}>
        <MarkerGradingWorkspace
          taskId={activeTaskId}
          onBack={() => openTask(null)}
          onSelectTask={(nextId) => openTask(nextId)}
        />
      </div>
    );
  }

  return (
    <div className={embedded ? "space-y-5" : "page-container-wide space-y-5"}>
      {!embedded ? (
        <PageHeader
          title="Marker müəllim kabineti"
          subtitle="Sizə təyin edilmiş anonim açıq sual tapşırıqları, gündəlik yoxlama limiti və balans tarixçəniz."
          action={
            firstPendingTask ? (
              <Button type="button" onClick={() => openTask(firstPendingTask.task_id)}>
                ▶ Növbəti tapşırığı yoxla
              </Button>
            ) : null
          }
        />
      ) : null}

      {/* KPI Kartları */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Gözləyən tapşırıq</p>
          <p className="text-2xl font-bold tabular-nums text-[#007aff]">
            {(cabinet?.pending_count ?? 0) + (cabinet?.revision_count ?? 0)}
          </p>
          <p className="text-xs text-slate-500">
            {cabinet?.revision_count ? `${cabinet.revision_count} düzəlişə qaytarılıb` : `Cəmi təyin: ${cabinet?.assigned_count ?? 0}`}
          </p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Bu gün yoxlanan</p>
          <p className="text-2xl font-bold tabular-nums text-slate-900">
            {cabinet?.today_graded_count ?? 0}
            <span className="text-sm font-normal text-slate-400">
              {" "}/ {cabinet?.daily_limit ?? 200}
            </span>
          </p>
          <p className="text-xs text-slate-500">
            Yoxlanılıb: {cabinet?.graded_count ?? 0} · Təsdiq: {cabinet?.approved_count ?? 0}
          </p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Gözləyən balans</p>
          <p className="text-2xl font-bold tabular-nums text-amber-600">
            {money(cabinet?.pending_balance_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Mərkəzi təsdiq gözləyir</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Təsdiqlənmiş balans</p>
          <p className="text-2xl font-bold tabular-nums text-emerald-600">
            {money(cabinet?.approved_balance_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">Ödənişə hazır qalıq</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-medium text-slate-500">Ödənilmiş cəmi</p>
          <p className="text-2xl font-bold tabular-nums text-slate-900">
            {money(cabinet?.paid_out_azn ?? 0)}
          </p>
          <p className="text-xs text-slate-500">
            Əsas tarif: {money(cabinet?.default_rate_azn ?? 0.03)} / sual
          </p>
        </Card>
      </div>

      {/* Bildirişlər */}
      {(cabinet?.notifications ?? []).length > 0 ? (
        <Card className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">Bildirişlər</h3>
              {(cabinet?.unread_notifications_count ?? 0) > 0 ? (
                <Badge variant="warning">{cabinet?.unread_notifications_count} yeni</Badge>
              ) : (
                <Badge variant="neutral">Oxunub</Badge>
              )}
            </div>
            {(cabinet?.unread_notifications_count ?? 0) > 0 ? (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={readNotifMut.isPending}
                onClick={() => readNotifMut.mutate(undefined)}
              >
                Hamısını oxundu et
              </Button>
            ) : null}
          </div>
          <div className="space-y-1.5 max-h-48 overflow-y-auto">
            {(cabinet?.notifications ?? []).slice(0, 8).map((n) => (
              <div
                key={n.id}
                className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs ${
                  n.is_read
                    ? "border-slate-100 bg-slate-50/50 text-slate-600"
                    : "border-amber-200 bg-amber-50/70 text-slate-900"
                }`}
              >
                <div className="min-w-0 flex-1">
                  <span className="font-semibold">{n.title}:</span>{" "}
                  <span>{n.body}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-400">
                    {new Date(n.created_at).toLocaleString("az-AZ")}
                  </span>
                  {n.task_id ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        if (!n.is_read) readNotifMut.mutate(n.id);
                        openTask(n.task_id!);
                      }}
                    >
                      Aç
                    </Button>
                  ) : !n.is_read ? (
                    <button
                      type="button"
                      onClick={() => readNotifMut.mutate(n.id)}
                      className="text-[11px] font-medium text-[#007aff] hover:underline"
                    >
                      Oxundu
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      {/* Sub-tablar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex flex-wrap gap-1 rounded-[12px] bg-[#e8e8ed] p-1">
          {(
            [
              { id: "tasks", label: "Mənim tapşırıqlarım" },
              { id: "wallet", label: "Balans və ödənişlər" },
              ...(!embedded ? [{ id: "legacy" as const, label: "İmtahan növbəsi" }] : []),
            ] as { id: SubTab; label: string }[]
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`rounded-[9px] px-3.5 py-1.5 text-sm font-semibold transition ${
                subTab === t.id
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:bg-white/60 hover:text-slate-900"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {embedded && firstPendingTask ? (
          <Button type="button" size="sm" onClick={() => openTask(firstPendingTask.task_id)}>
            ▶ Növbəti tapşırığı yoxla
          </Button>
        ) : null}
      </div>

      {/* SUBTAB 1: MƏNİM TAPŞIRIQLARIM */}
      {subTab === "tasks" ? (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Status</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="all">Hamısı</option>
                <option value="pending">Yoxlama gözləyir</option>
                <option value="revision_requested">Düzəlişə qaytarılıb</option>
                <option value="graded">Yoxlanılıb (təsdiq gözləyir)</option>
                <option value="approved">Təsdiqlənib</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Fənn</label>
              <select
                value={subjectFilter}
                onChange={(e) => setSubjectFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">Bütün fənlər</option>
                {uniqueSubjects.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">İmtahan</label>
              <select
                value={examFilter}
                onChange={(e) => setExamFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">Bütün imtahanlar</option>
                {uniqueExams.map(([id, title]) => (
                  <option key={id} value={String(id)}>
                    {title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {tasksQ.isLoading ? (
            <p className="text-sm text-slate-500">Tapşırıqlar yüklənir…</p>
          ) : tasks.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500">
              Seçilən filtrə uyğun tapşırıq yoxdur.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-3">Anonim kod</th>
                    <th className="py-2 pr-3">İmtahan</th>
                    <th className="py-2 pr-3">Sual</th>
                    <th className="py-2 pr-3">Fənn / Sinif</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Tarif</th>
                    <th className="py-2 pr-3">Bal</th>
                    <th className="py-2 text-right">Əməliyyat</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {tasks.map((t) => {
                    const b = taskStatusBadge(t.status);
                    const locked = t.status === "approved" || t.status === "published";
                    return (
                      <tr key={t.task_id} className="hover:bg-slate-50/70">
                        <td className="py-2.5 pr-3 font-mono text-xs font-semibold text-slate-900">
                          {t.anonymous_code}
                        </td>
                        <td className="py-2.5 pr-3">
                          <div className="font-medium text-slate-900">{t.exam_title}</div>
                          {t.course_name ? (
                            <div className="text-xs text-slate-500">{t.course_name}</div>
                          ) : null}
                        </td>
                        <td className="py-2.5 pr-3 font-semibold text-slate-800">
                          #{t.question_number}
                        </td>
                        <td className="py-2.5 pr-3 text-xs text-slate-600">
                          {t.subject_name || "—"}
                          {t.grade_level ? ` · ${t.grade_level}-ci sinif` : ""}
                        </td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={b.variant}>{b.text}</Badge>
                          {t.status === "revision_requested" && t.review_notes ? (
                            <p className="mt-1 max-w-[200px] truncate text-[11px] text-amber-700" title={t.review_notes}>
                              {t.review_notes}
                            </p>
                          ) : null}
                        </td>
                        <td className="py-2.5 pr-3 tabular-nums text-xs font-medium text-slate-700">
                          {money(t.rate_azn)}
                        </td>
                        <td className="py-2.5 pr-3 tabular-nums text-xs font-semibold text-slate-900">
                          {t.approved_points != null
                            ? `${t.approved_points} / ${t.max_points}`
                            : t.marker_points != null
                              ? `${t.marker_points} / ${t.max_points}`
                              : "—"}
                        </td>
                        <td className="py-2.5 text-right">
                          <Button
                            type="button"
                            size="sm"
                            variant={locked ? "secondary" : "primary"}
                            onClick={() => openTask(t.task_id)}
                          >
                            {locked ? "Bax" : t.marker_points != null ? "Düzəlt" : "Yoxla"}
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      ) : null}

      {/* SUBTAB 2: BALANS VƏ ÖDƏNİŞLƏR */}
      {subTab === "wallet" ? (
        <div className="space-y-4">
          <Card className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Profil və fənn tarifləri</h3>
            <div className="flex flex-wrap gap-2 text-xs">
              <Badge variant="neutral">Əsas tarif: {money(cabinet?.default_rate_azn ?? 0.03)}</Badge>
              <Badge variant="neutral">Gündəlik limit: {cabinet?.daily_limit ?? 200} sual</Badge>
              {(cabinet?.subjects ?? []).map((s) => (
                <Badge key={s} variant="info">
                  {s}
                  {cabinet?.subject_rates?.[s] != null
                    ? `: ${money(cabinet.subject_rates[s])}`
                    : ""}
                </Badge>
              ))}
              {(cabinet?.grades ?? []).length > 0 ? (
                <Badge variant="neutral">
                  Siniflər: {(cabinet?.grades ?? []).join(", ")}
                </Badge>
              ) : null}
            </div>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Balans əməliyyatları tarixçəsi</h3>
            {(cabinet?.recent_transactions ?? []).length === 0 ? (
              <p className="text-sm text-slate-500">Hələ balans əməliyyatı yoxdur.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-3">Tarix</th>
                      <th className="py-2 pr-3">Növ</th>
                      <th className="py-2 pr-3">İmtahan / Fənn</th>
                      <th className="py-2 pr-3">Qeyd</th>
                      <th className="py-2 text-right">Məbləğ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(cabinet?.recent_transactions ?? []).map((tx) => {
                      const lbl = txTypeLabel(tx.tx_type);
                      return (
                        <tr key={tx.id}>
                          <td className="py-2 pr-3 whitespace-nowrap text-xs text-slate-500">
                            {new Date(tx.created_at).toLocaleString("az-AZ")}
                          </td>
                          <td className="py-2 pr-3">
                            <Badge variant={lbl.variant}>{lbl.text}</Badge>
                          </td>
                          <td className="py-2 pr-3 text-xs text-slate-700">
                            {tx.exam_title || "—"}
                            {tx.subject_name ? ` · ${tx.subject_name}` : ""}
                          </td>
                          <td className="py-2 pr-3 text-xs text-slate-500">
                            {tx.note || "—"}
                          </td>
                          <td className="py-2 text-right font-semibold tabular-nums text-slate-900">
                            {tx.tx_type === "payout" || tx.tx_type === "reversal" ? "−" : "+"}
                            {money(tx.amount_azn)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {/* SUBTAB 3: Köhnə ümumi imtahan növbəsi */}
      {subTab === "legacy" && !embedded ? <TeacherGradingQueuePage /> : null}
    </div>
  );
}
