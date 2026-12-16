import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses } from "../../api/courses";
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

/**
 * Alət: Sual kitabçaları — sessiya üzrə PDF + kurs görünürlüyü.
 */
export default function QuestionBookletsPage() {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<number | "">("");
  const [busyExamId, setBusyExamId] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const sessionsQ = useQuery({ queryKey: ["exam-sessions"], queryFn: () => listExamSessions() });
  const detailQ = useQuery({
    queryKey: ["exam-session", sessionId],
    queryFn: () => getExamSession(Number(sessionId)),
    enabled: sessionId !== "",
  });

  const session = detailQ.data;
  const sessionCourseIds = useMemo(
    () => readIds(session?.capacity_matrix as Record<string, unknown> | undefined, VIS_KEY),
    [session],
  );

  const saveSessionVis = useMutation({
    mutationFn: async (ids: number[]) => {
      if (sessionId === "" || !session) throw new Error("Sessiya yoxdur");
      const matrix = withIds(
        session.capacity_matrix as Record<string, unknown>,
        VIS_KEY,
        ids,
      );
      return updateExamSession(Number(sessionId), {
        capacity_matrix: matrix as ExamSession["capacity_matrix"],
      });
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
      await qc.invalidateQueries({ queryKey: ["exam-sessions"] });
      setMsg("Sessiya görünürlüyü saxlanıldı");
    },
    onError: (e) => setMsg(getApiErrorMessage(e)),
  });

  const saveExamBookletVis = useMutation({
    mutationFn: async ({ examId, ids }: { examId: number; ids: number[] }) => {
      if (sessionId === "" || !session) throw new Error("Sessiya yoxdur");
      const prev = {
        ...((session.capacity_matrix as Record<string, unknown>) ?? {}),
      };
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
      setMsg("PDF görünürlüyü saxlanıldı");
    },
    onError: (e) => setMsg(getApiErrorMessage(e)),
  });

  const courses = coursesQ.data ?? [];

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
      setMsg("PDF yükləndi");
    } catch (e) {
      setMsg(getApiErrorMessage(e));
    } finally {
      setBusyExamId(null);
    }
  }

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual kitabçaları"
        subtitle="Sessiya üzrə PDF yükləyin və hansı kursların görəcəyini seçin."
      />

      <Card className="space-y-4">
        <label className="block text-[13px] font-medium text-[#6e6e73]">
          Sessiya
          <select
            className="mt-1 min-h-11 w-full max-w-xl rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px] outline-none focus:bg-white focus:ring-4 focus:ring-[#007aff]/20"
            value={sessionId === "" ? "" : String(sessionId)}
            onChange={(e) => {
              setSessionId(e.target.value ? Number(e.target.value) : "");
              setMsg(null);
            }}
          >
            <option value="">Seçin…</option>
            {(sessionsQ.data ?? []).map((s: ExamSession) => (
              <option key={s.id} value={s.id}>
                {s.title} · {s.children_count} imtahan
              </option>
            ))}
          </select>
        </label>

        {session ? (
          <div className="rounded-[14px] bg-[#f2f2f7] px-4 py-3">
            <p className="text-[13px] font-semibold text-[#1d1d1f]">Sessiya — kurs görünürlüyü</p>
            <p className="mt-0.5 text-[12px] text-[#6e6e73]">
              Boş saxlasanız məhdudiyyət yoxdur (ümumi).
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {courses.map((c) => {
                const on = sessionCourseIds.includes(c.id);
                return (
                  <label
                    key={c.id}
                    className={`inline-flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-[13px] ring-1 ${
                      on ? "bg-white ring-[#007aff]/40" : "bg-[#e8e8ed]/70 ring-transparent"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={on}
                      onChange={() => {
                        const next = on
                          ? sessionCourseIds.filter((id) => id !== c.id)
                          : [...sessionCourseIds, c.id];
                        saveSessionVis.mutate(next);
                      }}
                    />
                    {c.name}
                  </label>
                );
              })}
            </div>
          </div>
        ) : null}

        {msg ? <p className="text-[13px] text-[#007aff]">{msg}</p> : null}

        {sessionId !== "" && detailQ.isLoading ? (
          <p className="text-[14px] text-[#6e6e73]">Yüklənir…</p>
        ) : null}

        {session ? (
          <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
            {session.children.map((ex) => {
              const hasPdf = Boolean(ex.external_booklet_object_key);
              const pdfCourses = bookletIdsForExam(ex.id);
              return (
                <li key={ex.id} className="space-y-3 px-4 py-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-[#1d1d1f]">{ex.title}</p>
                      <p className="text-[12px] text-[#6e6e73]">#{ex.id}</p>
                    </div>
                    <Badge variant={hasPdf ? "success" : "neutral"}>
                      {hasPdf ? "PDF var" : "PDF yox"}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <label className="inline-flex min-h-9 cursor-pointer items-center rounded-[10px] bg-[#007aff] px-3 text-[13px] font-semibold text-white">
                      {busyExamId === ex.id ? "Yüklənir…" : "PDF yüklə"}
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
                            const blob = await fetchExternalBookletBlob(ex.id);
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement("a");
                            a.href = url;
                            a.download = `kitabca-${ex.id}.pdf`;
                            a.click();
                            URL.revokeObjectURL(url);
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
                            await deleteExternalBooklet(ex.id);
                            await qc.invalidateQueries({ queryKey: ["exam-session", sessionId] });
                          }}
                        >
                          Sil
                        </Button>
                      </>
                    ) : null}
                  </div>
                  <div>
                    <p className="text-[12px] font-medium text-[#6e6e73]">
                      Bu PDF — kurs görünürlüyü
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-2">
                      {courses.map((c) => {
                        const on = pdfCourses.includes(c.id);
                        return (
                          <label
                            key={c.id}
                            className={`inline-flex items-center gap-2 rounded-lg px-2 py-1 text-[12px] ring-1 ${
                              on ? "bg-white ring-[#007aff]/40" : "bg-[#f2f2f7] ring-transparent"
                            }`}
                          >
                            <input
                              type="checkbox"
                              checked={on}
                              onChange={() => {
                                const next = on
                                  ? pdfCourses.filter((id) => id !== c.id)
                                  : [...pdfCourses, c.id];
                                saveExamBookletVis.mutate({ examId: ex.id, ids: next });
                              }}
                            />
                            {c.name}
                          </label>
                        );
                      })}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : null}
      </Card>
    </div>
  );
}
