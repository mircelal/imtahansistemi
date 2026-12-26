import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { api } from "../../api/client";
import {
  approvalTaskCropPath,
  bulkApproveOpenQuestionTasks,
  listApprovalQueue,
  listExamPublishReadiness,
  publishExamOpenResults,
  reviewApprovalTask,
  type ApprovalQueueItem,
  type MarkerProfile,
} from "../../api/openQuestions";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  markers: MarkerProfile[];
};

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Əməliyyat zamanı xəta baş verdi.";
}

function statusBadge(st: string) {
  if (st === "graded") return { text: "Təsdiq gözləyir", variant: "warning" as const };
  if (st === "approved" || st === "published") return { text: "Təsdiqlənib", variant: "success" as const };
  if (st === "revision_requested") return { text: "Düzəlişə qaytarılıb", variant: "info" as const };
  if (st === "rejected") return { text: "Rədd edilib", variant: "error" as const };
  return { text: st, variant: "neutral" as const };
}

export default function CentralApprovalTab({ markers }: Props) {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("graded");
  const [markerFilter, setMarkerFilter] = useState("");
  const [discrepancyOnly, setDiscrepancyOnly] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [inspectItem, setInspectItem] = useState<ApprovalQueueItem | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  // Modal state
  const [editPoints, setEditPoints] = useState("");
  const [reviewNotes, setReviewNotes] = useState("");
  const [cropUrl, setCropUrl] = useState<string | null>(null);
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);

  const queueQ = useQuery({
    queryKey: ["open-q-approvals", statusFilter, markerFilter, discrepancyOnly],
    queryFn: () =>
      listApprovalQueue({
        status: statusFilter,
        marker_user_id: markerFilter ? Number(markerFilter) : undefined,
        discrepancy_only: discrepancyOnly,
        limit: 300,
      }),
  });

  const readinessQ = useQuery({
    queryKey: ["open-q-publish-readiness"],
    queryFn: listExamPublishReadiness,
  });

  const publishMut = useMutation({
    mutationFn: (examId: number) => publishExamOpenResults(examId),
    onSuccess: async (res) => {
      await invalidateAll();
      await qc.invalidateQueries({ queryKey: ["open-q-publish-readiness"] });
      setBanner(res.message);
    },
  });

  const rows = queueQ.data ?? [];

  useEffect(() => {
    setSelectedIds([]);
  }, [statusFilter, markerFilter, discrepancyOnly]);

  useEffect(() => {
    if (!inspectItem) {
      setCropUrl(null);
      return;
    }
    const initialPts =
      inspectItem.approved_points ?? inspectItem.marker_points ?? inspectItem.ai_points;
    setEditPoints(initialPts != null ? String(initialPts) : "");
    setReviewNotes(inspectItem.review_notes ?? "");
    setZoom(100);
    setRotation(0);

    if (!inspectItem.has_crop) {
      setCropUrl(null);
      return;
    }
    let revoked: string | null = null;
    let cancelled = false;
    (async () => {
      try {
        const { data } = await api.get<Blob>(approvalTaskCropPath(inspectItem.task_id), {
          responseType: "blob",
        });
        if (cancelled) return;
        const url = URL.createObjectURL(data);
        revoked = url;
        setCropUrl(url);
      } catch {
        if (!cancelled) setCropUrl(null);
      }
    })();
    return () => {
      cancelled = true;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [inspectItem]);

  const invalidateAll = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["open-q-approvals"] }),
      qc.invalidateQueries({ queryKey: ["open-q-publish-readiness"] }),
      qc.invalidateQueries({ queryKey: ["open-q-dashboard"] }),
      qc.invalidateQueries({ queryKey: ["open-q-finance"] }),
      qc.invalidateQueries({ queryKey: ["open-q-markers"] }),
      qc.invalidateQueries({ queryKey: ["open-q-tasks"] }),
    ]);
  };

  const decisionMut = useMutation({
    mutationFn: ({
      taskId,
      action,
      points,
      notes,
    }: {
      taskId: number;
      action: "approve" | "edit_approve" | "return_revision" | "reject";
      points?: number | null;
      notes?: string | null;
    }) =>
      reviewApprovalTask(taskId, {
        action,
        approved_points: points,
        review_notes: notes,
      }),
    onSuccess: async (updated) => {
      await invalidateAll();
      setInspectItem(null);
      setBanner(
        `${updated.anonymous_code} üzrə qərar saxlandı (${statusBadge(updated.status).text}).`
      );
    },
  });

  const bulkMut = useMutation({
    mutationFn: (ids: number[]) => bulkApproveOpenQuestionTasks(ids),
    onSuccess: async (res) => {
      await invalidateAll();
      setSelectedIds([]);
      setBanner(res.message);
    },
  });

  const selectableRows = useMemo(
    () =>
      rows.filter(
        (r) =>
          r.status !== "approved" &&
          r.status !== "published" &&
          (r.marker_points != null || r.ai_points != null)
      ),
    [rows]
  );

  const toggleAll = () => {
    if (selectedIds.length === selectableRows.length) setSelectedIds([]);
    else setSelectedIds(selectableRows.map((r) => r.task_id));
  };

  const toggleOne = (id: number) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-4">
      {(readinessQ.data ?? []).length > 0 ? (
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">
              İmtahan nəticələrinin yayımlanması
            </h3>
            <span className="text-xs text-slate-500">
              Bütün açıq sualları təsdiqlənən imtahanları bir kliklə şagirdə yayımlayın
            </span>
          </div>
          {publishMut.isError ? (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
              {errMsg(publishMut.error)}
            </p>
          ) : null}
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {(readinessQ.data ?? []).slice(0, 9).map((ex) => {
              const isPublished = ex.essay_grading_status === "submitted";
              return (
                <div
                  key={ex.exam_id}
                  className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-slate-900">{ex.exam_title}</p>
                    <p className="text-[11px] text-slate-500">
                      Təsdiq: {ex.approved_tasks} / {ex.total_tasks}
                      {ex.pending_tasks > 0 ? ` · ${ex.pending_tasks} qalıb` : ""}
                    </p>
                  </div>
                  {isPublished ? (
                    <Badge variant="success">Yayımlanıb ✓</Badge>
                  ) : (
                    <Button
                      type="button"
                      size="sm"
                      disabled={!ex.can_publish || publishMut.isPending}
                      onClick={() => publishMut.mutate(ex.exam_id)}
                    >
                      Yayımla
                    </Button>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      ) : null}

      <Card className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Status</label>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="graded">Təsdiq gözləyir</option>
                <option value="all">Hamısı</option>
                <option value="approved">Təsdiqlənib</option>
                <option value="revision_requested">Düzəlişə qaytarılıb</option>
                <option value="rejected">Rədd edilib</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500">Marker</label>
              <select
                value={markerFilter}
                onChange={(e) => setMarkerFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              >
                <option value="">Bütün markerlər</option>
                {markers.map((m) => (
                  <option key={m.user_id} value={String(m.user_id)}>
                    {m.full_name}
                  </option>
                ))}
              </select>
            </div>
            <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={discrepancyOnly}
                onChange={(e) => setDiscrepancyOnly(e.target.checked)}
              />
              Yalnız Marker vs AI fərqli / şübhəli
            </label>
          </div>

          {selectedIds.length > 0 ? (
            <Button
              type="button"
              disabled={bulkMut.isPending}
              onClick={() => bulkMut.mutate(selectedIds)}
            >
              {bulkMut.isPending
                ? "Təsdiqlənir…"
                : `✓ Seçilənləri təsdiqlə (${selectedIds.length})`}
            </Button>
          ) : null}
        </div>

        {banner ? (
          <div className="rounded-xl bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-800">
            {banner}
          </div>
        ) : null}
        {decisionMut.isError ? (
          <div className="rounded-xl bg-red-50 px-4 py-2.5 text-xs text-red-700">
            {errMsg(decisionMut.error)}
          </div>
        ) : null}
        {bulkMut.isError ? (
          <div className="rounded-xl bg-red-50 px-4 py-2.5 text-xs text-red-700">
            {errMsg(bulkMut.error)}
          </div>
        ) : null}

        {queueQ.isLoading ? (
          <p className="text-sm text-slate-500">Təsdiq növbəsi yüklənir…</p>
        ) : rows.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500">
            Seçilən filtrə uyğun tapşırıq yoxdur.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="py-2 pr-2">
                    <input
                      type="checkbox"
                      checked={
                        selectableRows.length > 0 && selectedIds.length === selectableRows.length
                      }
                      onChange={toggleAll}
                      aria-label="Hamısını seç"
                    />
                  </th>
                  <th className="py-2 pr-3">Kod / Şagird</th>
                  <th className="py-2 pr-3">İmtahan / Sual</th>
                  <th className="py-2 pr-3">Marker</th>
                  <th className="py-2 pr-3">Marker vs AI</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Tarif</th>
                  <th className="py-2 text-right">Əməliyyat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => {
                  const sb = statusBadge(r.status);
                  const canQuickApprove =
                    r.status !== "approved" &&
                    r.status !== "published" &&
                    (r.marker_points != null || r.ai_points != null);
                  const hasDiff = r.points_diff != null && r.points_diff > 0.01;
                  return (
                    <tr key={r.task_id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 pr-2">
                        {canQuickApprove ? (
                          <input
                            type="checkbox"
                            checked={selectedIds.includes(r.task_id)}
                            onChange={() => toggleOne(r.task_id)}
                          />
                        ) : null}
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="font-mono text-xs font-semibold text-slate-900">
                          {r.anonymous_code}
                        </div>
                        <div className="text-xs text-slate-500">{r.student_name || "—"}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="font-medium text-slate-900">
                          {r.exam_title} · Sual #{r.question_number}
                        </div>
                        <div className="text-xs text-slate-500">
                          {r.course_name || "—"}
                          {r.subject_name ? ` · ${r.subject_name}` : ""}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 text-xs text-slate-700">
                        {r.marker_name || <span className="text-slate-400">AI / təyinsiz</span>}
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex flex-wrap items-center gap-1.5 text-xs tabular-nums">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-semibold text-slate-900">
                            M: {r.marker_points != null ? r.marker_points : "—"}
                          </span>
                          <span className="rounded bg-sky-50 px-1.5 py-0.5 font-semibold text-sky-800">
                            AI: {r.ai_points != null ? r.ai_points : "—"}
                          </span>
                          <span className="text-slate-400">/ {r.max_points}</span>
                          {hasDiff ? (
                            <Badge variant="warning">Δ {r.points_diff}</Badge>
                          ) : null}
                          {r.approved_points != null ? (
                            <Badge variant="success">Yekun: {r.approved_points}</Badge>
                          ) : null}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge variant={sb.variant}>{sb.text}</Badge>
                        {r.reviewed_by_name ? (
                          <div className="mt-0.5 text-[11px] text-slate-400">
                            {r.reviewed_by_name}
                          </div>
                        ) : null}
                      </td>
                      <td className="py-2.5 pr-3 text-xs font-medium tabular-nums text-slate-700">
                        {r.rate_azn.toFixed(2)} ₼
                      </td>
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {canQuickApprove ? (
                            <Button
                              type="button"
                              size="sm"
                              disabled={decisionMut.isPending}
                              onClick={() =>
                                decisionMut.mutate({ taskId: r.task_id, action: "approve" })
                              }
                            >
                              ✓ Təsdiqlə
                            </Button>
                          ) : null}
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            onClick={() => setInspectItem(r)}
                          >
                            İncələ
                          </Button>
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

      {/* İNCƏLƏMƏ VƏ QƏRAR MODALI */}
      {inspectItem ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  {inspectItem.anonymous_code} · {inspectItem.exam_title} · Sual #{inspectItem.question_number}
                </h3>
                <p className="text-xs text-slate-500">
                  Şagird: {inspectItem.student_name || "—"} · Marker: {inspectItem.marker_name || "—"} · Tarif: {inspectItem.rate_azn.toFixed(2)} ₼
                </p>
              </div>
              <Button type="button" size="sm" variant="secondary" onClick={() => setInspectItem(null)}>
                Bağla ✕
              </Button>
            </div>

            <div className="grid gap-4 md:grid-cols-12">
              <div className="space-y-2 md:col-span-7">
                {inspectItem.has_crop ? (
                  <>
                    <div className="flex items-center gap-1.5">
                      <Button type="button" size="sm" variant="secondary" onClick={() => setZoom((z) => Math.max(50, z - 25))}>
                        −
                      </Button>
                      <span className="text-xs font-medium text-slate-600">{zoom}%</span>
                      <Button type="button" size="sm" variant="secondary" onClick={() => setZoom((z) => Math.min(250, z + 25))}>
                        +
                      </Button>
                      <Button type="button" size="sm" variant="secondary" onClick={() => setRotation((r) => (r + 90) % 360)}>
                        ↻ Çevir
                      </Button>
                    </div>
                    <div className="flex max-h-[420px] min-h-[260px] items-center justify-center overflow-auto rounded-xl border border-slate-200 bg-slate-100 p-3">
                      {cropUrl ? (
                        <img
                          src={cropUrl}
                          alt="Cavab əlyazması"
                          style={{ transform: `scale(${zoom / 100}) rotate(${rotation}deg)` }}
                          className="max-w-full rounded transition-transform"
                        />
                      ) : (
                        <p className="text-xs text-slate-500">Şəkil yüklənir…</p>
                      )}
                    </div>
                  </>
                ) : (
                  <div className="min-h-[180px] rounded-xl border border-slate-200 bg-slate-50 p-3 text-sm whitespace-pre-wrap text-slate-800">
                    {inspectItem.student_answer || "Cavab mətni yoxdur."}
                  </div>
                )}
              </div>

              <div className="space-y-3 md:col-span-5">
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-xl border border-slate-200 p-3">
                    <p className="text-[11px] font-medium text-slate-500">Marker balı</p>
                    <p className="text-xl font-bold tabular-nums text-slate-900">
                      {inspectItem.marker_points != null ? inspectItem.marker_points : "—"}
                      <span className="text-xs font-normal text-slate-400"> / {inspectItem.max_points}</span>
                    </p>
                    {inspectItem.marker_notes ? (
                      <p className="mt-1 text-xs text-slate-600">{inspectItem.marker_notes}</p>
                    ) : null}
                  </div>
                  <div className="rounded-xl border border-sky-200 bg-sky-50/50 p-3">
                    <p className="text-[11px] font-medium text-sky-700">AI balı</p>
                    <p className="text-xl font-bold tabular-nums text-sky-900">
                      {inspectItem.ai_points != null ? inspectItem.ai_points : "—"}
                      <span className="text-xs font-normal text-sky-600"> / {inspectItem.max_points}</span>
                    </p>
                    {inspectItem.ai_confidence != null ? (
                      <p className="text-[11px] text-sky-700">
                        Əminlik: {Math.round(inspectItem.ai_confidence * 100)}%
                      </p>
                    ) : null}
                  </div>
                </div>

                {inspectItem.ai_reason ? (
                  <div className="rounded-xl bg-slate-50 p-2.5 text-xs text-slate-700">
                    <strong>AI izahı:</strong> {inspectItem.ai_reason}
                  </div>
                ) : null}

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Yekun bal (Düzəlt və təsdiqlə üçün, maks. {inspectItem.max_points})
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={inspectItem.max_points}
                    step="any"
                    value={editPoints}
                    onChange={(e) => setEditPoints(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold tabular-nums text-slate-900"
                  />
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    Mərkəzi nəzarət qeydi (düzəlişə qaytarma / rədd səbəbi)
                  </label>
                  <textarea
                    rows={2}
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    placeholder="İstəyə bağlı qeyd və ya markerə göstəriş…"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm text-slate-900"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2 pt-1">
                  <Button
                    type="button"
                    disabled={decisionMut.isPending}
                    onClick={() =>
                      decisionMut.mutate({
                        taskId: inspectItem.task_id,
                        action: "approve",
                        notes: reviewNotes.trim() || null,
                      })
                    }
                  >
                    ✓ Təsdiqlə
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={decisionMut.isPending || editPoints.trim() === ""}
                    onClick={() =>
                      decisionMut.mutate({
                        taskId: inspectItem.task_id,
                        action: "edit_approve",
                        points: Number(editPoints),
                        notes: reviewNotes.trim() || null,
                      })
                    }
                  >
                    ✎ Düzəlt və təsdiqlə
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={decisionMut.isPending}
                    onClick={() =>
                      decisionMut.mutate({
                        taskId: inspectItem.task_id,
                        action: "return_revision",
                        notes: reviewNotes.trim() || "Yenidən yoxlanılması xahiş olunur",
                      })
                    }
                  >
                    ↺ Düzəlişə qaytar
                  </Button>
                  <Button
                    type="button"
                    variant="danger"
                    disabled={decisionMut.isPending}
                    onClick={() =>
                      decisionMut.mutate({
                        taskId: inspectItem.task_id,
                        action: "reject",
                        notes: reviewNotes.trim() || "Qiymətləndirmə rədd edildi",
                      })
                    }
                  >
                    ✕ Rədd et
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
