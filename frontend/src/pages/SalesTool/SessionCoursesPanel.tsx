import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listCourses, type Course } from "../../api/courses";
import { getSessionCourses, putSessionCourses, type SessionCourse } from "../../api/examSessions";
import { getApiErrorMessage } from "../../api/answerSheets";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";

const inputCls =
  "min-h-10 w-full rounded-[10px] border-0 bg-white px-3 text-[14px] outline-none focus:ring-4 focus:ring-[#007aff]/20";

function parseAmount(raw: string): number | null {
  if (raw.trim() === "") return null;
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

type Props = {
  sessionId: number;
  generalTicket: number;
  generalScan: number;
};

export default function SessionCoursesPanel({ sessionId, generalTicket, generalScan }: Props) {
  const qc = useQueryClient();
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const rowsQ = useQuery({
    queryKey: ["exam-session-courses", sessionId],
    queryFn: () => getSessionCourses(sessionId),
  });
  const [draft, setDraft] = useState<SessionCourse[] | null>(null);
  const [msg, setMsg] = useState<{ text: string; tone: "ok" | "err" } | null>(null);
  const rows = draft ?? rowsQ.data ?? [];
  const courses = (coursesQ.data ?? []).filter((c: Course) => c.is_active !== false);
  const nameOf = (r: SessionCourse) =>
    (coursesQ.data ?? []).find((c) => c.id === r.course_id)?.name ?? r.course_name ?? `Kurs #${r.course_id}`;
  const available = courses.filter((c) => !rows.some((r) => r.course_id === c.id));

  const saveMut = useMutation({
    mutationFn: () => putSessionCourses(sessionId, rows),
    onSuccess: async () => {
      setDraft(null);
      await qc.invalidateQueries({ queryKey: ["exam-session-courses", sessionId] });
      setMsg({ text: "Kurslar saxlanıldı", tone: "ok" });
    },
    onError: (e) => setMsg({ text: getApiErrorMessage(e), tone: "err" }),
  });

  const patch = (courseId: number, change: Partial<SessionCourse>) => {
    setMsg(null);
    setDraft(rows.map((r) => (r.course_id === courseId ? { ...r, ...change } : r)));
  };

  return (
    <div className="space-y-3 rounded-[14px] bg-[#f2f2f7] px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-[13px] font-semibold text-[#1d1d1f]">Satan kurslar</p>
        <Badge variant={draft ? "warning" : rows.length ? "success" : "neutral"}>
          {draft ? "Dəyişiklik saxlanmayıb" : rows.length ? `${rows.length} kurs` : "Bütün kurslar"}
        </Badge>
      </div>
      <p className="text-[12px] text-[#6e6e73]">
        Kurs seçilməyibsə bütün kurslar ümumi tariflə satır. Seçilibsə yalnız onlar satır; məbləğ boşdursa ümumi
        tarif tətbiq olunur.
      </p>

      {rowsQ.isLoading ? (
        <p className="text-[13px] text-[#6e6e73]">Yüklənir…</p>
      ) : rowsQ.isError ? (
        <p className="text-[13px] text-[#d70015]">Kurslar yüklənmədi.</p>
      ) : (
        <>
          {rows.length ? (
            <div className="space-y-2">
              {rows.map((r) => (
                <div
                  key={r.course_id}
                  className="grid items-end gap-2 rounded-[12px] bg-white/60 p-2 sm:grid-cols-[1fr_9rem_9rem_auto]"
                >
                  <p className="self-center text-[14px] font-medium text-[#1d1d1f]">{nameOf(r)}</p>
                  <label className="text-[11px] font-medium text-[#6e6e73]">
                    Bilet (AZN)
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      className={inputCls}
                      placeholder={`Ümumi: ${generalTicket}`}
                      value={r.per_ticket_amount ?? ""}
                      onChange={(e) => patch(r.course_id, { per_ticket_amount: parseAmount(e.target.value) })}
                    />
                  </label>
                  <label className="text-[11px] font-medium text-[#6e6e73]">
                    Skan (AZN)
                    <input
                      type="number"
                      min={0}
                      step="0.01"
                      className={inputCls}
                      placeholder={`Ümumi: ${generalScan}`}
                      value={r.per_scan_amount ?? ""}
                      onChange={(e) => patch(r.course_id, { per_scan_amount: parseAmount(e.target.value) })}
                    />
                  </label>
                  <button
                    type="button"
                    className="min-h-10 rounded-[10px] px-3 text-[13px] font-medium text-[#d70015] hover:bg-white"
                    onClick={() => {
                      setMsg(null);
                      setDraft(rows.filter((x) => x.course_id !== r.course_id));
                    }}
                  >
                    Sil
                  </button>
                </div>
              ))}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Kurs əlavə et"
              className="min-h-10 max-w-sm flex-1 rounded-[10px] border-0 bg-white px-3 text-[14px] outline-none focus:ring-4 focus:ring-[#007aff]/20"
              value=""
              disabled={coursesQ.isLoading || available.length === 0}
              onChange={(e) => {
                const id = Number(e.target.value);
                if (!id) return;
                setMsg(null);
                setDraft([...rows, { course_id: id, per_ticket_amount: null, per_scan_amount: null }]);
              }}
            >
              <option value="">
                {coursesQ.isLoading ? "Kurslar yüklənir…" : available.length ? "Kurs əlavə et…" : "Bütün kurslar seçilib"}
              </option>
              {available.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <Button type="button" disabled={!draft || saveMut.isPending} onClick={() => saveMut.mutate()}>
              {saveMut.isPending ? "Saxlanır…" : "Kursları saxla"}
            </Button>
          </div>
        </>
      )}

      {msg ? (
        <p className={`text-[13px] ${msg.tone === "err" ? "text-[#d70015]" : "text-[#007aff]"}`}>{msg.text}</p>
      ) : null}
    </div>
  );
}
