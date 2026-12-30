import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { listExamSessions } from "../../api/examSessions";
import { listExams } from "../../api/exams";
import { COURSE_EXAM_MODE_LABEL, listCheckableExams } from "../../api/courseExams";
import { isCourseStaffRole } from "../../components/layout/courseMenu";
import { useAuthStore } from "../../store/authStore";
import { childShortLabel } from "../Exams/examListUtils";

type Props = {
  examId: number | null;
  onPickExam: (examId: number) => void;
};

const selectCls =
  "min-h-11 w-full rounded-[12px] border border-[#d2d2d7] bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f] outline-none focus:border-[#007aff] focus:bg-white";

function CourseScanPicker({ examId, onPickExam }: Props) {
  const q = useQuery({ queryKey: ["course-exams", "checkable"], queryFn: listCheckableExams });
  const rows = q.data ?? [];
  const own = rows.filter((e) => e.sale_mode === "own");
  const center = rows.filter((e) => e.sale_mode !== "own");
  const picked = rows.find((e) => e.exam_id === examId);
  return (
    <div className="space-y-2 rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <label className="block">
        <span className="mb-1 block text-[12px] font-medium text-[#6e6e73]">İmtahan (cavab açarı)</span>
        <select className={selectCls} value={examId ?? ""} onChange={(e) => Number(e.target.value) > 0 && onPickExam(Number(e.target.value))}>
          <option value="">
            {q.isLoading ? "İmtahanlar yüklənir…" : rows.length ? "İmtahan seçin…" : "Yoxlamaq üçün imtahan yoxdur"}
          </option>
          {examId != null && !picked && !q.isLoading ? <option value={examId}>İmtahan #{examId}</option> : null}
          {own.length ? (
            <optgroup label="Mənim imtahanlarım">
              {own.map((e) => <option key={e.exam_id} value={e.exam_id}>{e.title}</option>)}
            </optgroup>
          ) : null}
          {center.length ? (
            <optgroup label="Mərkəzin imtahanları">
              {center.map((e) => (
                <option key={e.exam_id} value={e.exam_id}>{e.title} · {COURSE_EXAM_MODE_LABEL[e.sale_mode]}</option>
              ))}
            </optgroup>
          ) : null}
        </select>
      </label>
      {picked ? (
        <p className="text-[13px] text-[#6e6e73]">
          {picked.sale_mode === "ticket"
            ? `Yalnız bilet almış şagirdlərin kartları qəbul olunur (${picked.tickets} bilet). Skan pulsuzdur.`
            : picked.scan_price
              ? `Hər yoxlanan kart: ${picked.scan_price.toFixed(2)} AZN.`
              : "Skan pulsuzdur."}
        </p>
      ) : null}
    </div>
  );
}

export default function ScanExamPickerBar(props: Props) {
  const role = useAuthStore((s) => s.user?.role);
  return isCourseStaffRole(role) ? <CourseScanPicker {...props} /> : <AdminScanPicker {...props} />;
}

function AdminScanPicker({ examId, onPickExam }: Props) {
  const [selectedSessionId, setSelectedSessionId] = useState<string>("");

  const sessionsQ = useQuery({
    queryKey: ["exam-sessions"],
    queryFn: () => listExamSessions(),
  });

  const examsQ = useQuery({
    queryKey: ["exams"],
    queryFn: () => listExams(),
  });

  const exams = useMemo(() => examsQ.data ?? [], [examsQ.data]);
  const sessions = useMemo(() => sessionsQ.data ?? [], [sessionsQ.data]);

  // URL-dən imtahan gəlibsə onun sessiyasını uyğunlaşdır
  useEffect(() => {
    if (examId == null || exams.length === 0) return;
    const found = exams.find((e) => e.id === examId);
    if (!found) return;
    setSelectedSessionId(found.session_id != null ? String(found.session_id) : "none");
  }, [examId, exams]);

  const sessionTitleMap = useMemo(() => {
    const m = new Map<number, string>();
    for (const s of sessions) m.set(s.id, s.title);
    return m;
  }, [sessions]);

  const sessionCountMap = useMemo(() => {
    const m = new Map<number, number>();
    for (const e of exams) {
      if (e.session_id != null) m.set(e.session_id, (m.get(e.session_id) ?? 0) + 1);
    }
    return m;
  }, [exams]);

  const hasUnassigned = useMemo(() => exams.some((e) => e.session_id == null), [exams]);

  const filteredExams = useMemo(() => {
    if (!selectedSessionId) return exams;
    if (selectedSessionId === "none") return exams.filter((e) => e.session_id == null);
    const sid = Number(selectedSessionId);
    return exams.filter((e) => e.session_id === sid);
  }, [exams, selectedSessionId]);

  return (
    <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-[12px] font-medium text-[#6e6e73]">Sessiya</span>
          <select
            className="min-h-11 w-full rounded-[12px] border border-[#d2d2d7] bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f] outline-none focus:border-[#007aff] focus:bg-white"
            value={selectedSessionId}
            onChange={(e) => setSelectedSessionId(e.target.value)}
          >
            <option value="">Bütün sessiyalar</option>
            {sessions.map((s) => {
              const cnt = sessionCountMap.get(s.id);
              return (
                <option key={s.id} value={String(s.id)}>
                  {s.title}
                  {cnt != null ? ` (${cnt})` : ""}
                </option>
              );
            })}
            {hasUnassigned && <option value="none">Sessiyasız imtahanlar</option>}
          </select>
        </label>

        <label className="block">
          <span className="mb-1 block text-[12px] font-medium text-[#6e6e73]">İmtahan (cavab açarı)</span>
          <select
            className="min-h-11 w-full rounded-[12px] border border-[#d2d2d7] bg-[#f9f9fb] px-3 text-[14px] text-[#1d1d1f] outline-none focus:border-[#007aff] focus:bg-white"
            value={examId != null ? String(examId) : ""}
            onChange={(e) => {
              const id = Number(e.target.value);
              if (Number.isFinite(id) && id > 0) onPickExam(id);
            }}
          >
            <option value="">
              {examsQ.isLoading
                ? "İmtahanlar yüklənir…"
                : filteredExams.length === 0
                  ? "Bu sessiyada imtahan yoxdur"
                  : "İmtahan seçin…"}
            </option>
            {filteredExams.map((e) => {
              const sTitle = e.session_id != null ? (sessionTitleMap.get(e.session_id) ?? "") : "";
              const short = childShortLabel(e, sTitle);
              const label = short && short !== e.title ? `${e.title} · ${short}` : e.title;
              return (
                <option key={e.id} value={String(e.id)}>
                  {label}
                </option>
              );
            })}
          </select>
        </label>
      </div>
    </div>
  );
}
