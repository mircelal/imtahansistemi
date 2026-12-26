import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { api } from "../../api/client";
import {
  getMyMarkerTaskDetail,
  gradeMyMarkerTask,
  markerTaskCropPath,
} from "../../api/openQuestions";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  taskId: number;
  onBack: () => void;
  onSelectTask: (nextId: number) => void;
};

const DEFAULT_STEPS = [
  { label: "0", share: 0 },
  { label: "1/3", share: 1 / 3 },
  { label: "1/2", share: 1 / 2 },
  { label: "2/3", share: 2 / 3 },
  { label: "1", share: 1 },
];

function buildSteps(scale?: number | null) {
  if (!scale || scale < 1) return DEFAULT_STEPS;
  return Array.from({ length: scale + 1 }, (_, k) => ({
    label: scale <= 2 ? String(k / scale) : String(k),
    share: k / scale,
  }));
}

function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data as { detail?: string } | undefined;
    if (typeof d?.detail === "string") return d.detail;
  }
  return "Qiymət yadda saxlanmadı.";
}

function statusBadge(st: string) {
  if (st === "revision_requested") return { text: "Düzəlişə qaytarılıb", variant: "warning" as const };
  if (st === "graded") return { text: "Yoxlanılıb (təsdiq gözləyir)", variant: "info" as const };
  if (st === "approved" || st === "published") return { text: "Təsdiqlənib", variant: "success" as const };
  return { text: "Yoxlama gözləyir", variant: "neutral" as const };
}

export default function MarkerGradingWorkspace({ taskId, onBack, onSelectTask }: Props) {
  const qc = useQueryClient();
  const [pts, setPts] = useState("");
  const [notes, setNotes] = useState("");
  const [cropUrl, setCropUrl] = useState<string | null>(null);
  const [cropLoading, setCropLoading] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [rotation, setRotation] = useState(0);
  const [highContrast, setHighContrast] = useState(false);
  const [flashMsg, setFlashMsg] = useState<string | null>(null);

  const detailQ = useQuery({
    queryKey: ["marker-task-detail", taskId],
    queryFn: () => getMyMarkerTaskDetail(taskId),
    enabled: taskId > 0,
  });

  const task = detailQ.data;
  const isLocked = task?.status === "approved" || task?.status === "published";

  useEffect(() => {
    if (!task) return;
    setPts(task.marker_points != null ? String(Math.round(task.marker_points * 1000) / 1000) : "");
    setNotes(task.notes ?? "");
    setZoom(100);
    setRotation(0);
    setFlashMsg(null);
  }, [task?.task_id, task?.marker_points, task?.notes]);

  useEffect(() => {
    if (!task?.has_crop) {
      setCropUrl(null);
      return;
    }
    let revoked: string | null = null;
    let cancelled = false;
    setCropLoading(true);
    (async () => {
      try {
        const { data } = await api.get<Blob>(markerTaskCropPath(task.task_id), { responseType: "blob" });
        if (cancelled) return;
        const url = URL.createObjectURL(data);
        revoked = url;
        setCropUrl(url);
      } catch {
        if (!cancelled) setCropUrl(null);
      } finally {
        if (!cancelled) setCropLoading(false);
      }
    })();
    return () => {
      cancelled = true;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [task?.task_id, task?.has_crop]);

  const steps = useMemo(() => buildSteps(task?.scale), [task?.scale]);

  const saveMut = useMutation({
    mutationFn: async (opts: { advance: boolean }) => {
      const val = Number(pts);
      if (!Number.isFinite(val) || val < 0) {
        throw new Error("Düzgün bal seçin.");
      }
      const res = await gradeMyMarkerTask(taskId, {
        awarded_points: val,
        notes: notes.trim() || null,
      });
      return { res, advance: opts.advance };
    },
    onSuccess: async ({ res, advance }) => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["marker-task-detail", taskId] }),
        qc.invalidateQueries({ queryKey: ["marker-tasks"] }),
        qc.invalidateQueries({ queryKey: ["marker-cabinet"] }),
      ]);
      if (advance && res.next_pending_task_id) {
        onSelectTask(res.next_pending_task_id);
      } else {
        setFlashMsg(
          `Saxlandı (${res.awarded_points} bal · +${res.rate_azn.toFixed(2)} ₼ gözləyən balans).`
        );
      }
    },
  });

  const handleSave = useCallback(
    (advance: boolean) => {
      if (isLocked || saveMut.isPending || pts.trim() === "") return;
      saveMut.mutate({ advance });
    },
    [isLocked, pts, saveMut]
  );

  useEffect(() => {
    if (!task) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName?.toLowerCase();
      const isTyping = tag === "textarea" || tag === "input";

      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        handleSave(true);
        return;
      }
      if (isTyping) return;

      if (e.key === "Escape") {
        e.preventDefault();
        onBack();
        return;
      }
      if (e.key === "ArrowLeft" && task.prev_task_id) {
        e.preventDefault();
        onSelectTask(task.prev_task_id);
        return;
      }
      if (e.key === "ArrowRight" && task.next_task_id) {
        e.preventDefault();
        onSelectTask(task.next_task_id);
        return;
      }
      if (e.key === "+" || e.key === "=") {
        e.preventDefault();
        setZoom((z) => Math.min(300, z + 25));
        return;
      }
      if (e.key === "-") {
        e.preventDefault();
        setZoom((z) => Math.max(50, z - 25));
        return;
      }
      if (e.key === "r" || e.key === "R") {
        e.preventDefault();
        setRotation((r) => (r + 90) % 360);
        return;
      }
      if (e.key === "Enter") {
        e.preventDefault();
        handleSave(true);
        return;
      }
      if (!isLocked && /^[0-9]$/.test(e.key)) {
        const idx = Number(e.key);
        if (idx < steps.length) {
          e.preventDefault();
          const val = Math.round(steps[idx].share * task.max_points * 1000) / 1000;
          setPts(String(val));
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleSave, isLocked, onBack, onSelectTask, steps, task]);

  if (detailQ.isLoading) {
    return <p className="text-sm text-slate-500">Tapşırıq yüklənir…</p>;
  }
  if (detailQ.isError || !task) {
    return (
      <Card className="space-y-3">
        <p className="text-sm text-red-600">Tapşırıq tapılmadı və ya sizə aid deyil.</p>
        <Button type="button" variant="secondary" onClick={onBack}>
          Siyahıya qayıt
        </Button>
      </Card>
    );
  }

  const badge = statusBadge(task.status);

  return (
    <div className="space-y-4">
      {/* Anonim yoxlama üst paneli */}
      <Card className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <Button type="button" variant="secondary" size="sm" onClick={onBack}>
            ← Siyahı
          </Button>
          <span className="rounded-lg bg-slate-900 px-2.5 py-1 font-mono text-xs font-bold tracking-wide text-white">
            {task.anonymous_code}
          </span>
          <Badge variant={badge.variant}>{badge.text}</Badge>
          <span className="text-sm font-semibold text-slate-900">
            Sual #{task.question_number}
          </span>
          <span className="text-xs text-slate-500">
            {task.exam_title}
            {task.subject_name ? ` · ${task.subject_name}` : ""}
            {task.grade_level ? ` · ${task.grade_level}-ci sinif` : ""}
          </span>
          <Badge variant="neutral">+{task.rate_azn.toFixed(2)} ₼</Badge>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={!task.prev_task_id}
            onClick={() => task.prev_task_id && onSelectTask(task.prev_task_id)}
          >
            ← Əvvəlki
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={!task.next_task_id}
            onClick={() => task.next_task_id && onSelectTask(task.next_task_id)}
          >
            Növbəti →
          </Button>
          {task.next_pending_task_id ? (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => onSelectTask(task.next_pending_task_id!)}
            >
              Növbəti gözləyən ⏭
            </Button>
          ) : null}
        </div>
      </Card>

      {task.status === "revision_requested" && task.review_notes ? (
        <div className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <p className="font-semibold">Mərkəzi yoxlamadan düzəliş qeydi:</p>
          <p className="mt-1 whitespace-pre-wrap">{task.review_notes}</p>
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* SOL PANEL: Əlyazma / Şagirdin anonim cavabı */}
        <Card className="space-y-3 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Anonim cavab ({task.source === "online" ? "Onlayn mətn" : "Əlyazma skan"})
              </h3>
              <p className="text-xs text-slate-500">
                Şagirdin adı və nömrəsi obyektiv qiymətləndirmə üçün gizlədilib.
              </p>
            </div>
            {task.has_crop ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setZoom((z) => Math.max(50, z - 25))}
                >
                  −
                </Button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(100);
                    setRotation(0);
                  }}
                  className="rounded-lg border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  {zoom}%
                </button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setZoom((z) => Math.min(300, z + 25))}
                >
                  +
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setRotation((r) => (r + 270) % 360)}
                  title="Sola çevir"
                >
                  ↺
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => setRotation((r) => (r + 90) % 360)}
                  title="Sağa çevir (R)"
                >
                  ↻
                </Button>
                <button
                  type="button"
                  onClick={() => setHighContrast((v) => !v)}
                  className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                    highContrast
                      ? "border-slate-900 bg-slate-900 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  Kontrast
                </button>
              </div>
            ) : null}
          </div>

          {task.has_crop ? (
            <div
              className="flex min-h-[380px] max-h-[68vh] items-center justify-center overflow-auto rounded-xl border border-slate-200 bg-slate-100 p-4"
              onWheel={(e) => {
                if (!e.ctrlKey) return;
                e.preventDefault();
                setZoom((z) => Math.max(50, Math.min(300, z + (e.deltaY < 0 ? 15 : -15))));
              }}
            >
              {cropLoading ? (
                <p className="text-sm text-slate-500">Əlyazma şəkli yüklənir…</p>
              ) : cropUrl ? (
                <img
                  src={cropUrl}
                  alt={`Sual #${task.question_number} anonim cavab`}
                  style={{
                    transform: `scale(${zoom / 100}) rotate(${rotation}deg)`,
                    transformOrigin: "center center",
                    filter: highContrast ? "contrast(1.45) brightness(1.05)" : undefined,
                  }}
                  className="max-w-full rounded-lg shadow transition-transform duration-150"
                />
              ) : (
                <p className="text-sm text-slate-500">Əlyazma şəkli yüklənə bilmədi.</p>
              )}
            </div>
          ) : (
            <div className="min-h-[260px] rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed text-slate-900 whitespace-pre-wrap">
              {task.student_answer?.trim() || (
                <span className="italic text-slate-400">Şagird cavab yazmayıb.</span>
              )}
            </div>
          )}
        </Card>

        {/* SAĞ PANEL: Sual, meyar və sürətli balvermə */}
        <div className="space-y-4 lg:col-span-5">
          <Card className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">Sual və meyar</h3>
              <Badge variant="info">Maks. {task.max_points} bal</Badge>
            </div>
            {task.stem ? (
              <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-800 whitespace-pre-wrap">
                {task.stem}
              </div>
            ) : (
              <p className="text-xs text-slate-400">Sual mətni daxil edilməyib.</p>
            )}
            {task.model_answer ? (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-950">
                <p className="font-semibold">Nümunə cavab:</p>
                <p className="mt-1 whitespace-pre-wrap">{task.model_answer}</p>
              </div>
            ) : null}
            {task.rubric ? (
              <div className="rounded-lg border border-sky-200 bg-sky-50/70 p-3 text-xs text-sky-950">
                <p className="font-semibold">Qiymətləndirmə meyarı:</p>
                <p className="mt-1 whitespace-pre-wrap">{task.rubric}</p>
              </div>
            ) : null}
          </Card>

          <Card className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">Qiymətləndirmə</h3>
              {isLocked ? (
                <Badge variant="success">Təsdiqlənib — kilidli</Badge>
              ) : null}
            </div>

            <div className="flex flex-wrap gap-2">
              {steps.map((step, i) => {
                const val = Math.round(step.share * task.max_points * 1000) / 1000;
                const active = pts !== "" && Math.abs(Number(pts) - val) < 1e-4;
                return (
                  <button
                    key={step.label}
                    type="button"
                    disabled={isLocked}
                    onClick={() => setPts(String(val))}
                    className={`flex min-w-[60px] flex-col items-center rounded-xl border px-3 py-2 text-sm font-semibold transition ${
                      active
                        ? "border-[#007aff] bg-[#007aff] text-white shadow-sm"
                        : "border-slate-200 bg-white text-slate-800 hover:border-slate-300 hover:bg-slate-50"
                    } disabled:opacity-50`}
                  >
                    <span>{step.label}</span>
                    <span className={`text-[10px] ${active ? "text-white/80" : "text-slate-400"}`}>
                      {val} bal · [{i}]
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Bal (0 – {task.max_points})
                </label>
                <input
                  type="number"
                  min={0}
                  max={task.max_points}
                  step="any"
                  disabled={isLocked}
                  value={pts}
                  onChange={(e) => setPts(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold tabular-nums text-slate-900 focus:border-[#007aff] focus:outline-none disabled:bg-slate-50"
                />
              </div>
              <div className="flex flex-col justify-end text-xs text-slate-500">
                <span>Tarif: <strong className="text-slate-900">{task.rate_azn.toFixed(2)} ₼</strong></span>
                <span>Təsdiqdən sonra təsdiqlənmiş balansa keçir.</span>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Marker qeydi (istəyə bağlı)
              </label>
              <textarea
                rows={2}
                disabled={isLocked}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Məs.: Düstur doğrudur, son hesablamada xəta var..."
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-[#007aff] focus:outline-none disabled:bg-slate-50"
              />
            </div>

            {saveMut.isError ? (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
                {errMsg(saveMut.error)}
              </p>
            ) : null}
            {flashMsg ? (
              <p className="rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
                {flashMsg}
              </p>
            ) : null}

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                disabled={isLocked || saveMut.isPending || pts.trim() === ""}
                onClick={() => handleSave(true)}
                className="flex-1"
              >
                {saveMut.isPending
                  ? "Saxlanır…"
                  : task.next_pending_task_id
                    ? "Saxla və növbəti →"
                    : "Saxla"}
              </Button>
              {task.next_pending_task_id ? (
                <Button
                  type="button"
                  variant="secondary"
                  disabled={isLocked || saveMut.isPending || pts.trim() === ""}
                  onClick={() => handleSave(false)}
                >
                  Yalnız saxla
                </Button>
              ) : null}
            </div>

            <div className="rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
              Qısa yollar: <kbd className="rounded bg-white px-1 py-0.5 font-mono shadow-sm">0-9</kbd> bal ·{" "}
              <kbd className="rounded bg-white px-1 py-0.5 font-mono shadow-sm">Enter</kbd> saxla+növbəti ·{" "}
              <kbd className="rounded bg-white px-1 py-0.5 font-mono shadow-sm">←/→</kbd> keçid ·{" "}
              <kbd className="rounded bg-white px-1 py-0.5 font-mono shadow-sm">+/−</kbd> zoom ·{" "}
              <kbd className="rounded bg-white px-1 py-0.5 font-mono shadow-sm">R</kbd> çevir
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
