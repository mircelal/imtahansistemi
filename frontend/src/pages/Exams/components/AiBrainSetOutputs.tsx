import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { listCourses } from "../../../api/courses";
import { listExams } from "../../../api/exams";
import {
  commitSet,
  downloadSetDocx,
  downloadSetPdf,
  downloadSetXlsx,
  importSetXlsx,
  listBankTargetSubjects,
  type AiBrainSet,
  type SetPdfKind,
} from "../../../api/aiBrainSets";
import { examPrimaryBtn, examSecondaryBtn } from "./examUiTokens";

const smallBtn = `${examSecondaryBtn} !min-h-8 !px-3 !text-[13px]`;
const selectCls = "min-h-8 rounded-[8px] bg-white px-2 text-[13px] ring-1 ring-slate-200";

export default function AiBrainSetOutputs({ set, approved, onChanged }: { set: AiBrainSet; approved: number; onChanged: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [onlyApproved, setOnlyApproved] = useState(false);
  const [commitOpen, setCommitOpen] = useState(false);
  const [courseId, setCourseId] = useState<number | null>(null);
  const [subjectId, setSubjectId] = useState<number | null>(null);
  const [examId, setExamId] = useState<number | null>(null);
  const [commitApproved, setCommitApproved] = useState(true);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses, enabled: commitOpen });
  const subjectsQ = useQuery({ queryKey: ["bank-target-subjects", courseId], queryFn: () => listBankTargetSubjects(courseId), enabled: commitOpen });
  const examsQ = useQuery({ queryKey: ["exams-grade", set.grade_level], queryFn: () => listExams(undefined, { gradeLevel: set.grade_level }), enabled: commitOpen });

  const fail = (e: unknown) => setMsg({ ok: false, text: getApiErrorMessage(e) || "Alınmadı" });
  const docxMut = useMutation({ mutationFn: (teacher: boolean) => downloadSetDocx(set, teacher, onlyApproved), onError: fail });
  const pdfMut = useMutation({ mutationFn: (kind: SetPdfKind) => downloadSetPdf(set, kind, onlyApproved), onError: fail });
  const xlsxMut = useMutation({ mutationFn: () => downloadSetXlsx(set), onError: fail });
  const importMut = useMutation({
    mutationFn: (f: File) => importSetXlsx(set.id, f),
    onSuccess: (r) => {
      setMsg({ ok: !r.errors.length, text: `Excel-dən ${r.changed} sual yeniləndi` + (r.errors.length ? ` · ${r.errors.join("; ")}` : "") });
      onChanged();
    },
    onError: fail,
  });
  const commitMut = useMutation({
    mutationFn: () => commitSet(set.id, { course_id: courseId, subject_id: subjectId, exam_id: examId, only_approved: commitApproved }),
    onSuccess: (r) => {
      const parts = [`Banka yazıldı: ${r.bank_created}`];
      if (r.bank_linked) parts.push(`bankda artıq vardı: ${r.bank_linked}`);
      if (examId) parts.push(`imtahana əlavə olundu: ${r.exam_imported}`);
      setMsg({ ok: !r.errors.length, text: parts.join(" · ") + (r.errors.length ? ` · ${r.errors.slice(0, 5).join("; ")}` : "") });
      setCommitOpen(false);
      onChanged();
    },
    onError: fail,
  });
  const busy = set.status === "queued" || set.status === "processing";

  return (
    <div className="space-y-2 rounded-[12px] bg-[#f5f5f7] p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-semibold text-[#1d1d1f]">Hazır materiallar</span>
        <button type="button" className={smallBtn} disabled={pdfMut.isPending} onClick={() => pdfMut.mutate("student")}>Şagird kitabçası (PDF)</button>
        <button type="button" className={smallBtn} disabled={pdfMut.isPending} onClick={() => pdfMut.mutate("teacher")}>Müəllim nüsxəsi (PDF)</button>
        <button type="button" className={smallBtn} disabled={pdfMut.isPending} onClick={() => pdfMut.mutate("key")}>Cavab açarı (PDF)</button>
        <button type="button" className={smallBtn} disabled={docxMut.isPending} onClick={() => docxMut.mutate(false)}>Şagird kitabçası (Word)</button>
        <button type="button" className={smallBtn} disabled={docxMut.isPending} onClick={() => docxMut.mutate(true)}>Müəllim nüsxəsi (Word)</button>
        {pdfMut.isPending ? <span className="text-[12px] text-[#6e6e73]">PDF hazırlanır…</span> : null}
        <button type="button" className={smallBtn} disabled={xlsxMut.isPending} onClick={() => xlsxMut.mutate()}>Excel</button>
        <button type="button" className={smallBtn} disabled={busy || importMut.isPending} onClick={() => fileRef.current?.click()}>
          {importMut.isPending ? "Yüklənir…" : "Düzəldilmiş Excel-i yüklə"}
        </button>
        <input
          ref={fileRef}
          type="file"
          accept=".xlsx"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) importMut.mutate(f);
            e.target.value = "";
          }}
        />
        <label className="flex items-center gap-1.5 text-[12px] text-[#3a3a3c]">
          <input type="checkbox" checked={onlyApproved} onChange={(e) => setOnlyApproved(e.target.checked)} />
          Kitabçaya yalnız təsdiqlənənlər
        </label>
        <button type="button" className={`${examPrimaryBtn} !min-h-8 !px-3 !text-[13px] ml-auto`} disabled={busy} onClick={() => setCommitOpen(!commitOpen)}>
          Banka yaz / imtahana əlavə et
        </button>
      </div>
      {commitOpen ? (
        <div className="flex flex-wrap items-center gap-2 rounded-[10px] bg-white p-2 ring-1 ring-slate-200">
          <select
            className={selectCls}
            value={courseId ?? ""}
            onChange={(e) => {
              setCourseId(e.target.value ? Number(e.target.value) : null);
              setSubjectId(null);
            }}
          >
            <option value="">Sistem bankı</option>
            {(coursesQ.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>Kurs bankı: {c.name}</option>
            ))}
          </select>
          <select className={selectCls} value={subjectId ?? ""} onChange={(e) => setSubjectId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Bank fənni: seçilməyib</option>
            {(subjectsQ.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>{s.name}</option>
            ))}
          </select>
          <select className={selectCls} value={examId ?? ""} onChange={(e) => setExamId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">İmtahana əlavə etmə (yalnız bank)</option>
            {(examsQ.data ?? []).map((x) => (
              <option key={x.id} value={x.id}>{x.title} · {x.question_count} sual</option>
            ))}
          </select>
          <label className="flex items-center gap-1.5 text-[12px] text-[#3a3a3c]">
            <input type="checkbox" checked={commitApproved} onChange={(e) => setCommitApproved(e.target.checked)} />
            Yalnız təsdiqlənənlər ({approved})
          </label>
          <button type="button" className={`${examPrimaryBtn} !min-h-8 !px-3 !text-[13px]`} disabled={commitMut.isPending} onClick={() => commitMut.mutate()}>
            {commitMut.isPending ? "Yazılır…" : "Təsdiq et"}
          </button>
          <p className="w-full text-[11px] text-[#6e6e73]">
            Təsdiqlənən suallar bankda «Təsdiqlənmiş», qalanları «Qaralama» statusu ilə yazılır. Bankda mətni eyni olan sual varsa, yenisi yaradılmır, mövcud suala bağlanır. İmtahanda suallar öz nömrələri ilə yerləşir və cavab açarı avtomatik qurulur.
          </p>
        </div>
      ) : null}
      {msg ? <p className={`text-[12px] ${msg.ok ? "text-emerald-700" : "text-rose-600"}`}>{msg.text}</p> : null}
    </div>
  );
}
