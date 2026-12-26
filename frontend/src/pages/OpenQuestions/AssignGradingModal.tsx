import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  configureExamGrading,
  type MarkerProfile,
  type OpenQuestionCourseExam,
} from "../../api/openQuestions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";

type Props = {
  exam: OpenQuestionCourseExam;
  markers: MarkerProfile[];
  onClose: () => void;
};

const MODES: { id: "ai" | "marker" | "mixed"; title: string; desc: string }[] = [
  {
    id: "ai",
    title: "Süni intellekt yoxlasın",
    desc: "Cavablar avtomatik AI ilə yoxlanılır və ballar hesablanır.",
  },
  {
    id: "marker",
    title: "Müəllimlər yoxlasın",
    desc: "Seçilən marker müəllimlərin şəxsi kabinetinə göndərilir.",
  },
  {
    id: "mixed",
    title: "Qarışıq yoxlama (AI + Müəllim)",
    desc: "AI ilkin qiymətləndirir, marker müəllimlər yoxlayıb təsdiqləyir.",
  },
];

export default function AssignGradingModal({ exam, markers, onClose }: Props) {
  const qc = useQueryClient();
  const initialMode =
    exam.grading_mode === "ai" || exam.grading_mode === "marker" || exam.grading_mode === "mixed"
      ? exam.grading_mode
      : "marker";
  const [mode, setMode] = useState<"ai" | "marker" | "mixed">(initialMode);
  const [selectedIds, setSelectedIds] = useState<number[]>(
    exam.assigned_markers.map((m) => m.user_id)
  );
  const [runAiNow, setRunAiNow] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const activeMarkers = markers.filter((m) => m.is_active);
  const toggleMarker = (uid: number) => {
    setSelectedIds((prev) => (prev.includes(uid) ? prev.filter((x) => x !== uid) : [...prev, uid]));
  };

  const saveMut = useMutation({
    mutationFn: () =>
      configureExamGrading(exam.exam_id, {
        mode,
        marker_user_ids: mode === "ai" ? [] : selectedIds,
        run_ai_now: runAiNow,
      }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["open-q-course-exams"] });
      await qc.invalidateQueries({ queryKey: ["open-q-courses"] });
      await qc.invalidateQueries({ queryKey: ["open-q-dashboard"] });
      await qc.invalidateQueries({ queryKey: ["open-q-markers"] });
      onClose();
    },
    onError: (e) => setErr(getApiErrorMessage(e)),
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Yoxlama üsulunu təyin et</h2>
            <p className="text-xs text-slate-500">
              {exam.title} · {exam.total_items} açıq cavab ({exam.pending_items} gözləyir)
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2.5 py-1 text-sm text-slate-500 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        <div className="mt-4 space-y-2.5">
          {MODES.map((m) => {
            const on = mode === m.id;
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setMode(m.id)}
                className={`w-full rounded-xl border p-3.5 text-left transition ${
                  on
                    ? "border-[#007aff] bg-[#007aff]/5 ring-2 ring-[#007aff]/20"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <p className="text-sm font-semibold text-slate-900">{m.title}</p>
                <p className="mt-0.5 text-xs text-slate-600">{m.desc}</p>
              </button>
            );
          })}
        </div>

        {mode !== "ai" ? (
          <div className="mt-4">
            <p className="text-xs font-semibold text-slate-700">
              Marker müəllimləri seçin ({selectedIds.length} seçilib)
            </p>
            {activeMarkers.length === 0 ? (
              <p className="mt-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
                Aktiv marker müəllim yoxdur. Əvvəlcə «Marker müəllimlər» tabından profil yaradın.
              </p>
            ) : (
              <div className="mt-2 max-h-56 space-y-1.5 overflow-y-auto pr-1">
                {activeMarkers.map((mk) => {
                  const checked = selectedIds.includes(mk.user_id);
                  return (
                    <label
                      key={mk.id}
                      className={`flex cursor-pointer items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-sm transition ${
                        checked ? "border-[#007aff] bg-blue-50/40" : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleMarker(mk.user_id)}
                        />
                        <div className="min-w-0">
                          <p className="truncate font-medium text-slate-900">{mk.full_name}</p>
                          <p className="truncate text-xs text-slate-500">
                            {mk.subjects.length ? mk.subjects.join(", ") : "Fənn təyin edilməyib"}
                            {mk.grades.length ? ` · Sinif: ${mk.grades.join(",")}` : ""}
                          </p>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-lg bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                        {mk.default_rate_azn.toFixed(2)} ₼/sual
                      </span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
        ) : null}

        {mode === "ai" || mode === "mixed" ? (
          <label className="mt-4 flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={runAiNow}
              onChange={(e) => setRunAiNow(e.target.checked)}
            />
            Təyin edən kimi mövcud gözləyən cavablarda AI yoxlamasını başlat
          </label>
        ) : null}

        {err ? <p className="mt-3 text-sm text-red-600">{err}</p> : null}

        <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-3">
          <Button type="button" variant="secondary" onClick={onClose}>
            Ləğv et
          </Button>
          <Button
            type="button"
            disabled={saveMut.isPending || (mode !== "ai" && selectedIds.length === 0)}
            onClick={() => {
              setErr(null);
              saveMut.mutate();
            }}
          >
            {saveMut.isPending ? "Təyin edilir…" : "Yoxlamanı təyin et"}
          </Button>
        </div>
      </div>
    </div>
  );
}
