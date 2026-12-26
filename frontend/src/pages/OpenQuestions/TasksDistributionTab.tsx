import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  COMMON_SUBJECTS,
  distributeOpenQuestionTasks,
  listOpenQuestionCourseExams,
  listOpenQuestionCourses,
  listOpenQuestionTasks,
  reassignOpenQuestionTask,
  type MarkerProfile,
} from "../../api/openQuestions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Badge from "../../components/ui/Badge";
import Button from "../../components/ui/Button";
import Card from "../../components/ui/Card";

type Props = {
  markers: MarkerProfile[];
  canAssign: boolean;
};

function taskStatusMeta(st: string) {
  switch (st) {
    case "pending":
      return { text: "Gözləyir", variant: "neutral" as const };
    case "assigned":
      return { text: "Təyin edilib", variant: "info" as const };
    case "in_progress":
      return { text: "Yoxlanılır", variant: "info" as const };
    case "graded":
      return { text: "Yoxlanılıb", variant: "warning" as const };
    case "revision_requested":
      return { text: "Düzəliş tələb edir", variant: "error" as const };
    case "approved":
      return { text: "Təsdiqlənib", variant: "success" as const };
    case "published":
      return { text: "Nəticəyə ötürülüb", variant: "success" as const };
    default:
      return { text: st, variant: "neutral" as const };
  }
}

export default function TasksDistributionTab({ markers, canAssign }: Props) {
  const qc = useQueryClient();
  const [courseId, setCourseId] = useState<number | "">("");
  const [examId, setExamId] = useState<number | "">("");
  const [distMode, setDistMode] = useState<"manual" | "auto" | "mixed">("auto");
  const [gradingMode, setGradingMode] = useState<"marker" | "mixed">("marker");
  const [subject, setSubject] = useState("");
  const [pickedMarkers, setPickedMarkers] = useState<number[]>([]);
  const [quantity, setQuantity] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [markerFilter, setMarkerFilter] = useState<number | "">("");
  const [feedback, setFeedback] = useState<{ text: string; tone: "ok" | "err" } | null>(null);

  const coursesQ = useQuery({ queryKey: ["open-q-courses"], queryFn: listOpenQuestionCourses });
  const examsQ = useQuery({
    queryKey: ["open-q-course-exams", courseId],
    queryFn: () => listOpenQuestionCourseExams(Number(courseId)),
    enabled: courseId !== "",
  });

  const tasksQ = useQuery({
    queryKey: ["open-q-tasks", examId, courseId, statusFilter, markerFilter],
    queryFn: () =>
      listOpenQuestionTasks({
        ...(examId !== "" ? { exam_id: Number(examId) } : {}),
        ...(courseId !== "" ? { course_id: Number(courseId) } : {}),
        ...(statusFilter ? { status: statusFilter } : {}),
        ...(markerFilter !== "" ? { marker_user_id: Number(markerFilter) } : {}),
        limit: 200,
      }),
  });

  const activeMarkers = useMemo(() => markers.filter((m) => m.is_active), [markers]);

  const distMut = useMutation({
    mutationFn: () =>
      distributeOpenQuestionTasks({
        exam_id: Number(examId),
        distribution_mode: distMode,
        grading_mode: gradingMode,
        subject_name: subject.trim() || null,
        marker_user_ids: distMode === "auto" ? [] : pickedMarkers,
        quantity: quantity.trim() ? Math.max(1, Math.floor(Number(quantity) || 0)) : null,
      }),
    onSuccess: async (res) => {
      const detail = res.allocations
        .map((a) => `${a.marker_name}: ${a.assigned_count} sual (${a.rate_azn.toFixed(2)} ₼)`)
        .join(" · ");
      setFeedback({ text: detail ? `${res.message} — ${detail}` : res.message, tone: "ok" });
      await qc.invalidateQueries({ queryKey: ["open-q-tasks"] });
      await qc.invalidateQueries({ queryKey: ["open-q-markers"] });
      await qc.invalidateQueries({ queryKey: ["open-q-dashboard"] });
      await qc.invalidateQueries({ queryKey: ["open-q-course-exams"] });
    },
    onError: (e) => setFeedback({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const reassignMut = useMutation({
    mutationFn: ({ taskId, markerUserId }: { taskId: number; markerUserId: number | null }) =>
      reassignOpenQuestionTask(taskId, { marker_user_id: markerUserId }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["open-q-tasks"] });
      await qc.invalidateQueries({ queryKey: ["open-q-markers"] });
    },
    onError: (e) => setFeedback({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const toggleMarker = (uid: number) => {
    setPickedMarkers((prev) => (prev.includes(uid) ? prev.filter((x) => x !== uid) : [...prev, uid]));
  };

  return (
    <div className="space-y-5">
      {canAssign ? (
        <Card className="space-y-4">
          <div>
            <h3 className="text-base font-semibold text-slate-900">İş bölgüsü yarat</h3>
            <p className="text-xs text-slate-500">
              İmtahanın gözləyən açıq suallarını əl ilə, avtomatik (fənn, sinif, iş yükü və gündəlik limitə
              görə) və ya qarışıq üsulla markerlərə bölüşdürün. Eyni sual heç vaxt iki markerə düşmür.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-xs font-medium text-slate-600">
              Kurs
              <select
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm"
                value={courseId === "" ? "" : String(courseId)}
                onChange={(e) => {
                  setCourseId(e.target.value === "" ? "" : Number(e.target.value));
                  setExamId("");
                }}
              >
                <option value="">Kurs seçin…</option>
                {(coursesQ.data ?? []).map((c) => (
                  <option key={c.course_id} value={c.course_id}>
                    {c.course_name} ({c.exams_count})
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-slate-600">
              İmtahan
              <select
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm disabled:bg-slate-50"
                disabled={courseId === ""}
                value={examId === "" ? "" : String(examId)}
                onChange={(e) => setExamId(e.target.value === "" ? "" : Number(e.target.value))}
              >
                <option value="">{courseId === "" ? "Əvvəl kurs seçin" : "İmtahan seçin…"}</option>
                {(examsQ.data ?? []).map((ex) => (
                  <option key={ex.exam_id} value={ex.exam_id}>
                    {ex.title} ({ex.pending_items} gözləyir)
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-slate-600">
              Fənn (istəyə bağlı)
              <select
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
              >
                <option value="">Bütün fənlər</option>
                {COMMON_SUBJECTS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-slate-600">
              Göndəriləcək sual sayı
              <input
                type="number"
                min={1}
                placeholder="Boş = hamısı"
                className="mt-1 min-h-10 w-full rounded-xl border border-slate-200 px-3 text-sm"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </label>
          </div>

          <div className="grid gap-2 sm:grid-cols-3">
            {[
              {
                id: "auto" as const,
                title: "Avtomatik bölgü",
                desc: "Fənn, sinif, gündəlik limit və cari iş yükünə görə sistem balanslı paylayır.",
              },
              {
                id: "manual" as const,
                title: "Əl ilə bölgü",
                desc: "Aşağıdan seçdiyiniz konkret marker müəllim(lər)ə göndərilir.",
              },
              {
                id: "mixed" as const,
                title: "Qarışıq bölgü",
                desc: "Seçilənlər + fənn/sinfə uyğun digər aktiv markerlər arasında bölünür.",
              },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setDistMode(m.id)}
                className={`rounded-xl border p-3 text-left transition ${
                  distMode === m.id
                    ? "border-[#007aff] bg-[#007aff]/5 ring-2 ring-[#007aff]/20"
                    : "border-slate-200 hover:bg-slate-50"
                }`}
              >
                <p className="text-sm font-semibold text-slate-900">{m.title}</p>
                <p className="mt-0.5 text-xs text-slate-500">{m.desc}</p>
              </button>
            ))}
          </div>

          {distMode !== "auto" ? (
            <div>
              <p className="text-xs font-semibold text-slate-700">
                Marker müəllimlər ({pickedMarkers.length} seçilib)
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {activeMarkers.map((mk) => {
                  const on = pickedMarkers.includes(mk.user_id);
                  return (
                    <button
                      key={mk.id}
                      type="button"
                      onClick={() => toggleMarker(mk.user_id)}
                      className={`rounded-full px-3 py-1.5 text-xs font-medium transition ${
                        on
                          ? "bg-[#007aff] text-white"
                          : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {mk.full_name}
                      {mk.subjects.length ? ` · ${mk.subjects[0]}` : ""} ({mk.pending_count}/{mk.daily_limit})
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={gradingMode === "mixed"}
                onChange={(e) => setGradingMode(e.target.checked ? "mixed" : "marker")}
              />
              Qarışıq rejim (AI + Marker birlikdə)
            </label>
            <Button
              type="button"
              disabled={
                distMut.isPending ||
                examId === "" ||
                (distMode === "manual" && pickedMarkers.length === 0)
              }
              onClick={() => {
                setFeedback(null);
                distMut.mutate();
              }}
            >
              {distMut.isPending ? "Bölüşdürülür…" : "Bölgünü icra et"}
            </Button>
          </div>

          {feedback ? (
            <p
              className={`rounded-xl px-3.5 py-2.5 text-xs font-medium ${
                feedback.tone === "ok"
                  ? "bg-emerald-50 text-emerald-800"
                  : "bg-red-50 text-red-700"
              }`}
            >
              {feedback.text}
            </p>
          ) : null}
        </Card>
      ) : null}

      <Card padding="none" className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
          <p className="text-sm font-semibold text-slate-900">
            Tapşırıq siyahısı ({tasksQ.data?.length ?? 0})
          </p>
          <div className="flex flex-wrap gap-2">
            <select
              className="min-h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">Bütün statuslar</option>
              <option value="pending">Gözləyir</option>
              <option value="assigned">Təyin edilib</option>
              <option value="graded">Yoxlanılıb</option>
              <option value="revision_requested">Düzəliş tələb edir</option>
              <option value="approved">Təsdiqlənib</option>
              <option value="published">Nəticəyə ötürülüb</option>
            </select>
            <select
              className="min-h-9 rounded-lg border border-slate-200 bg-white px-2.5 text-xs"
              value={markerFilter === "" ? "" : String(markerFilter)}
              onChange={(e) => setMarkerFilter(e.target.value === "" ? "" : Number(e.target.value))}
            >
              <option value="">Bütün markerlər</option>
              {markers.map((mk) => (
                <option key={mk.id} value={mk.user_id}>
                  {mk.full_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {tasksQ.isLoading ? (
          <p className="p-5 text-sm text-slate-500">Tapşırıqlar yüklənir…</p>
        ) : (tasksQ.data?.length ?? 0) === 0 ? (
          <p className="p-6 text-center text-sm text-slate-500">
            Hələ tapşırıq yoxdur. Yuxarıdan kurs və imtahan seçərək bölgü yaradın.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-xs">
              <thead className="bg-slate-50 uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">İmtahan / Sual</th>
                  <th className="px-3 py-2.5">Fənn / Sinif</th>
                  <th className="px-3 py-2.5">Marker</th>
                  <th className="px-3 py-2.5">Tarif</th>
                  <th className="px-3 py-2.5">Bal (Marker / AI)</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Ötür / Aç</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {tasksQ.data?.map((t) => {
                  const st = taskStatusMeta(t.status);
                  const locked = t.status === "approved" || t.status === "published";
                  return (
                    <tr key={t.id} className="hover:bg-slate-50/70">
                      <td className="px-4 py-2.5">
                        <p className="font-medium text-slate-900">{t.exam_title}</p>
                        <p className="text-xs text-slate-500">
                          {t.course_name} · Sual #{t.question_number}
                        </p>
                      </td>
                      <td className="px-3 py-2.5 text-xs text-slate-600">
                        <p>{t.subject_name ?? "—"}</p>
                        <p>{t.grade_level != null ? `${t.grade_level}-ci sinif` : ""}</p>
                      </td>
                      <td className="px-3 py-2.5 text-xs font-medium text-slate-800">
                        {t.marker_name ?? <span className="text-slate-400">Təyin edilməyib</span>}
                      </td>
                      <td className="px-3 py-2.5 tabular-nums text-xs text-slate-700">
                        {t.rate_azn.toFixed(2)} ₼
                      </td>
                      <td className="px-3 py-2.5 tabular-nums text-xs text-slate-700">
                        {t.marker_points ?? "—"} / {t.ai_points ?? "—"}
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge variant={st.variant}>{st.text}</Badge>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {canAssign && !locked ? (
                            <select
                              aria-label="Markeri dəyiş"
                              className="min-h-8 rounded-lg border border-slate-200 bg-white px-2 text-xs"
                              value={t.marker_user_id != null ? String(t.marker_user_id) : ""}
                              disabled={reassignMut.isPending}
                              onChange={(e) =>
                                reassignMut.mutate({
                                  taskId: t.id,
                                  markerUserId: e.target.value ? Number(e.target.value) : null,
                                })
                              }
                            >
                              <option value="">Təyini sil</option>
                              {activeMarkers.map((mk) => (
                                <option key={mk.id} value={mk.user_id}>
                                  {mk.full_name}
                                </option>
                              ))}
                            </select>
                          ) : null}
                          <Link
                            to={`/yoxlama/${t.exam_id}/cavab/${encodeURIComponent(t.item_id)}`}
                            className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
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
    </div>
  );
}
