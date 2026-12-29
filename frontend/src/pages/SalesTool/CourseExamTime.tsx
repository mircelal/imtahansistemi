import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../api/answerSheets";
import { setCourseExamTime } from "../../api/courseExamSales";
import Button from "../../components/ui/Button";
import { bakuDatetimeLocalToIso, formatDateTime, nowBakuDatetimeLocal, toBakuDatetimeLocal } from "../../utils/dateFormat";

const labelCls = "mb-1 block text-[13px] text-[#6e6e73]";

/** Menecerin öz kursu üçün imtahan başlama vaxtı. */
export default function CourseExamTime({ courseId, examId, startsAt, canEdit, onSaved, onError }: {
  courseId: number;
  examId: number;
  startsAt?: string | null;
  canEdit: boolean;
  onSaved: (text: string) => void;
  onError: (text: string) => void;
}) {
  const qc = useQueryClient();
  const saved = toBakuDatetimeLocal(startsAt);
  const [draft, setDraft] = useState<string | null>(null);
  const value = draft ?? saved;
  const save = useMutation({
    mutationFn: (v: string) => setCourseExamTime(courseId, examId, bakuDatetimeLocalToIso(v)),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-exam-eligible", courseId] }),
        qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }),
      ]);
      setDraft(null);
      onSaved("Vaxt saxlanıldı");
    },
    onError: (e) => onError(getApiErrorMessage(e) || "Vaxt saxlanılmadı"),
  });

  if (!canEdit) {
    return (
      <div className="sm:ml-6">
        <span className={labelCls}>Başlama vaxtı</span>
        <p className="flex min-h-11 items-center text-[15px] text-[#1d1d1f]">{formatDateTime(startsAt, "Təyin edilməyib")}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-end gap-2 sm:ml-6">
      <label className="block">
        <span className={labelCls}>Başlama vaxtı</span>
        <input
          type="datetime-local"
          min={nowBakuDatetimeLocal()}
          value={value}
          onChange={(e) => setDraft(e.target.value)}
          className="min-h-11 rounded-[12px] border-0 bg-[#e8e8ed] px-3 text-[15px]"
        />
      </label>
      <Button type="button" size="sm" disabled={save.isPending || !value || value === saved} onClick={() => save.mutate(value)}>
        Vaxtı saxla
      </Button>
    </div>
  );
}
