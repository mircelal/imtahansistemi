import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses, type Course } from "../../api/courses";
import {
  getExamSession,
  listExamSessions,
  updateExamSession,
  type ExamSession,
} from "../../api/examSessions";
import {
  uploadExternalBooklet,
  fetchExternalBookletBlob,
  deleteExternalBooklet,
} from "../../api/exams";
import { getApiErrorMessage } from "../../api/answerSheets";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";

const VIS_KEY = "_visible_course_ids";
const BOOKLET_VIS_KEY = "_booklet_course_ids";

function readIds(matrix: Record<string, unknown> | undefined, key: string): number[] {
  const raw = matrix?.[key];
  if (!Array.isArray(raw)) return [];
  return raw.map((x) => Number(x)).filter((n) => Number.isFinite(n) && n > 0);
}

function withIds(
  matrix: Record<string, unknown> | undefined,
  key: string,
  ids: number[],
): Record<string, unknown> {
  return { ...(matrix ?? {}), [key]: ids };
}

function courseSummary(ids: number[], courses: Course[]): string {
  if (ids.length === 0) return "Boş — bütün kurslar görür.";
  const names = courses.filter((c) => ids.includes(c.id)).map((c) => c.name);
  if (names.length === 0) return `${ids.length} kurs seçilib.`;
  const shown = names.slice(0, 4).join(", ");
  const extra = names.length > 4 ? ` və ${names.length - 4} digər` : "";
  return `Yalnız: ${shown}${extra}.`;
}

function CoursePick({
  courses,
  selected,
  disabled,
  dense,
  onToggle,
}: {
  courses: Course[];
  selected: number[];
  disabled?: boolean;
  dense?: boolean;
  onToggle: (id: number, on: boolean) => void;
}) {
  if (courses.length === 0) {
    return <p className="text-[13px] text-[#8e8e93]">Kurs tapılmadı.</p>;
  }
  return (
    <div className="flex flex-wrap gap-2">
      {courses.map((c) => {
        const on = selected.includes(c.id);
        return (
          <label
            key={c.id}
            className={`inline-flex items-center gap-2 rounded-full ring-1 ${
              dense ? "px-2.5 py-1 text-[12px]" : "px-3 py-1.5 text-[13px]"
            } ${
              on
                ? "bg-[#007aff]/10 text-[#007aff] ring-[#007aff]/35"
                : "bg-white text-[#1d1d1f] ring-[#d2d2d7]"
            } ${disabled ? "pointer-events-none opacity-50" : "cursor-pointer"}`}
          >
            <input
              type="checkbox"
              className="accent-[#007aff]"
              checked={on}
              disabled={disabled}
              onChange={() => onToggle(c.id, on)}
            />
            {c.name}
          </label>
        );
      })}
    </div>
  );
}

/**
 * Alət: Sual kitabçaları — sessiya üzrə PDF + kurs görünürlüyü.
 */
export default function QuestionBookletsPage() {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<number | "">("");
  const [busyExamId, setBusyExamId] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });

  const session = detailQ.data;
  const courses = coursesQ.data ?? [];
  const sessions = sessionsQ.data ?? [];
  const sessionCourseIds = useMemo(
    () => readIds(session?.capacity_matrix as Record<string, unknown> | undefined, VIS_KEY),
    [session],
  );

  const saveSessionVis = useMutation({
    mutationFn: async (ids: number[]) => {
      if (sessionId === "" || !session) throw new Error("Sessiya yoxdur");
      const matrix = withIds(session.capacity_matrix as Record<string, unknown>, VIS_KEY, ids);
      return updateExamSession(Number(sessionId), {
        capacity_matrix: matrix as ExamSession["capacity_matrix"],
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      setMsg({ text: "Sessiya görünürlüyü saxlanıldı", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const saveExamBookletVis = useMutation({
    mutationFn: async ({ examId, ids }: { examId: number; ids: number[] }) => {
      if (sessionId === "" || !session) throw new Error("Sessiya yoxdur");
      const prev = { ...((session.capacity_matrix as Record<string, unknown>) ?? {}) };
      const map =
        prev[BOOKLET_VIS_KEY] && typeof prev[BOOKLET_VIS_KEY] === "object"
          ? { ...(prev[BOOKLET_VIS_KEY] as Record<string, number[]>) }
          : {};
      map[String(examId)] = ids;
      return updateExamSession(Number(sessionId), {
        capacity_matrix: { ...prev, [BOOKLET_VIS_KEY]: map } as ExamSession["capacity_matrix"],
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      setMsg({ text: "PDF görünürlüyü saxlanıldı", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  function bookletIdsForExam(examId: number): number[] {
    const raw = (session?.capacity_matrix as Record<string, unknown> | undefined)?.[BOOKLET_VIS_KEY];
    if (!raw || typeof raw !== "object") return [];
    const arr = (raw as Record<string, unknown>)[String(examId)];
    if (!Array.isArray(arr)) return [];
    return arr.map((x) => Number(x)).filter((n) => Number.isFinite(n) && n > 0);
  }

  async function onUpload(examId: number, file: File) {
    setBusyExamId(examId);
    setMsg(null);
    try {
      await uploadExternalBooklet(examId, file);
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      setMsg({ text: "PDF yükləndi", tone: "ok" });
    } catch (e) {
      setMsg({ text: getApiErrorMessage(e), tone: "err" });
    } finally {
      setBusyExamId(null);
    }
  }

  const pdfReady = session?.children.filter((ex) => ex.external_booklet_object_key).length ?? 0;
  const visBusy = saveSessionVis.isPending || saveExamBookletVis.isPending;

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual kitabçaları"
        subtitle="Sessiya üzrə PDF yükləyin və hansı kursların görəcəyini seçin."
        action={
          <Link
            to="/exams/yarat"
            className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
          >
            Sessiya yarat
          </Link>
        }
      />

      <Card className="space-y-4">
        <label className="block text-[13px] font-medium text-[#6e6e73]">
          Sessiya
          <select
            className="mt-1 min-h-11 w-full max-w-xl rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
            value={sessionId === "" ? "" : String(sessionId)}
            disabled={sessionsQ.isLoading}
            onChange={(e) => {
              setSessionId(e.target.value ? Number(e.target.value) : "");
              setMsg(null);
            }}
          >
            <option value="">{sessionsQ.isLoading ? "Sessiyalar yüklənir…" : "Seçin…"}</option>
            {sessions.map((s: ExamSession) => (
              <option key={s.id} value={s.id}>
                {s.title} · {s.children_count} imtahan
              </option>
            ))}
          </select>
        </label>

        {sessionsQ.isLoading ? (
          <p className="text-[14px] text-[#6e6e73]">Sessiyalar yüklənir…</p>
        ) : null}
        {sessionsQ.isError ? (
          <p className="text-[14px] text-[#d70015]">Sessiyalar yüklənmədi. Yenidən cəhd edin.</p>
        ) : null}
        {!sessionsQ.isLoading && !sessionsQ.isError && sessions.length === 0 ? (
          <div className="rounded-[14px] bg-[#f2f2f7] px-4 py-5 text-center">
            <p className="text-[15px] font-semibold text-[#1d1d1f]">Sessiya yoxdur</p>
            <p className="mt-1 text-[13px] text-[#6e6e73]">
              Kitabça yükləmək üçün əvvəlcə Cavablarda sessiya yaradın.
            </p>
            <Link to="/exams/yarat" className="mt-3 inline-block text-[14px] font-semibold text-[#007aff]">
              Sessiya yarat
            </Link>
          </div>
        ) : null}

        {sessionId === "" && sessions.length > 0 ? (
          <p className="text-[14px] text-[#8e8e93]">PDF yükləmək üçün sessiya seçin.</p>
        ) : null}

        {sessionId !== "" && detailQ.isLoading ? (
          <p className="text-[14px] text-[#6e6e73]">Sessiya yüklənir…</p>
        ) : null}
        {sessionId !== "" && detailQ.isError ? (
          <p className="text-[14px] text-[#d70015]">Sessiya açılmadı.</p>
        ) : null}

        {session ? (
          <div className="rounded-[14px] bg-[#f2f2f7] px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-[13px] font-semibold text-[#1d1d1f]">Sessiya — kurs görünürlüyü</p>
              <Badge variant={sessionCourseIds.length ? "info" : "neutral"}>
                {sessionCourseIds.length ? `${sessionCourseIds.length} kurs` : "Ümumi"}
              </Badge>
            </div>
            <p className="mt-0.5 text-[12px] text-[#6e6e73]">
              Heç bir kurs seçilməyibsə məhdudiyyət yoxdur — sessiya hamıya açıqdır.
            </p>
            <p className="mt-1 text-[12px] text-[#1d1d1f]">{courseSummary(sessionCourseIds, courses)}</p>
            <div className="mt-2">
              {coursesQ.isLoading ? (
                <p className="text-[13px] text-[#6e6e73]">Kurslar yüklənir…</p>
              ) : coursesQ.isError ? (
                <p className="text-[13px] text-[#d70015]">Kurslar yüklənmədi.</p>
              ) : (
                <CoursePick
                  courses={courses}
                  selected={sessionCourseIds}
                  disabled={visBusy}
                  onToggle={(id, on) => {
                    const next = on
                      ? sessionCourseIds.filter((x) => x !== id)
                      : [...sessionCourseIds, id];
                    saveSessionVis.mutate(next);
                  }}
                />
              )}
            </div>
          </div>
        ) : null}

        {msg ? (
          <p className={`text-[13px] ${msg.tone === "err" ? "text-[#d70015]" : "text-[#007aff]"}`}>
            {msg.text}
          </p>
        ) : null}

        {session ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="neutral">{session.children.length} imtahan</Badge>
              <Badge variant={pdfReady === session.children.length && pdfReady > 0 ? "success" : "warning"}>
                {pdfReady}/{session.children.length} PDF
              </Badge>
            </div>
            {session.children.length === 0 ? (
              <div className="rounded-[14px] border border-dashed border-[#d2d2d7] px-4 py-6 text-center">
                <p className="text-[15px] font-semibold text-[#1d1d1f]">Bu sessiyada imtahan yoxdur</p>
                <p className="mt-1 text-[13px] text-[#6e6e73]">
                  PDF hər imtahan vərəqinə yüklənir. Əvvəlcə sessiyaya sinif əlavə edin.
                </p>
                <Link
                  to={`/exams/yarat?session=${session.id}`}
                  className="mt-3 inline-block text-[14px] font-semibold text-[#007aff]"
                >
                  Sessiyanı Cavablarda aç
                </Link>
              </div>
            ) : (
              <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
                {session.children.map((ex) => {
                  const hasPdf = Boolean(ex.external_booklet_object_key);
                  const pdfCourses = bookletIdsForExam(ex.id);
                  return (
                    <li key={ex.id} className="space-y-3 px-4 py-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <p className="font-medium text-[#1d1d1f]">{ex.title}</p>
                          <p className="text-[12px] text-[#6e6e73]">
                            #{ex.id}
                            {ex.grade_level != null ? ` · ${ex.grade_level}-ci sinif` : ""}
                            {ex.language_section ? ` · ${ex.language_section}` : ""}
                            {ex.question_count ? ` · ${ex.question_count} sual` : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          <Badge variant={hasPdf ? "success" : "warning"}>
                            {hasPdf ? "PDF var" : "PDF yox"}
                          </Badge>
                          <Badge variant={pdfCourses.length ? "info" : "neutral"}>
                            {pdfCourses.length ? `PDF: ${pdfCourses.length} kurs` : "PDF: ümumi"}
                          </Badge>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <label className="inline-flex min-h-9 cursor-pointer items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white">
                          {busyExamId === ex.id ? "Yüklənir…" : hasPdf ? "PDF-i dəyiş" : "PDF yüklə"}
                          <input
                            type="file"
                            accept="application/pdf"
                            className="hidden"
                            disabled={busyExamId === ex.id}
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              e.target.value = "";
                              if (f) void onUpload(ex.id, f);
                            }}
                          />
                        </label>
                        {hasPdf ? (
                          <>
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              onClick={async () => {
                                try {
                                  const blob = await fetchExternalBookletBlob(ex.id);
                                  const url = URL.createObjectURL(blob);
                                  const a = document.createElement("a");
                                  a.href = url;
                                  a.download = `kitabca-${ex.id}.pdf`;
                                  a.click();
                                  URL.revokeObjectURL(url);
                                } catch (e) {
                                  setMsg({ text: getApiErrorMessage(e), tone: "err" });
                                }
                              }}
                            >
                              Endir
                            </Button>
                            <Button
                              type="button"
                              variant="danger"
                              size="sm"
                              onClick={async () => {
                                if (!window.confirm("PDF silinsin?")) return;
                                try {
                                  await deleteExternalBooklet(ex.id);
                                  await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
                                  setMsg({ text: "PDF silindi", tone: "ok" });
                                } catch (e) {
                                  setMsg({ text: getApiErrorMessage(e), tone: "err" });
                                }
                              }}
                            >
                              Sil
                            </Button>
                          </>
                        ) : null}
                      </div>
                      <div className="rounded-[12px] bg-[#f2f2f7] px-3 py-2.5">
                        <p className="text-[12px] font-medium text-[#6e6e73]">Bu PDF — kurs görünürlüyü</p>
                        <p className="mt-0.5 text-[12px] text-[#1d1d1f]">
                          {courseSummary(pdfCourses, courses)}
                        </p>
                        <div className="mt-1.5">
                          {coursesQ.isLoading ? (
                            <p className="text-[12px] text-[#6e6e73]">Kurslar yüklənir…</p>
                          ) : (
                            <CoursePick
                              courses={courses}
                              selected={pdfCourses}
                              dense
                              disabled={visBusy}
                              onToggle={(id, on) => {
                                const next = on
                                  ? pdfCourses.filter((x) => x !== id)
                                  : [...pdfCourses, id];
                                saveExamBookletVis.mutate({ examId: ex.id, ids: next });
                              }}
                            />
                          )}
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </>
        ) : null}
      </Card>
    </div>
  );
}
