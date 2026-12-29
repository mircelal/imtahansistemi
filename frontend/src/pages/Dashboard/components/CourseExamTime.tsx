import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { getApiErrorMessage } from "../../../api/answerSheets";
import { setCourseExamTime } from "../../../api/courseExamSales";
import { bakuDatetimeLocalToIso, formatDateTime, nowBakuDatetimeLocal, toBakuDatetimeLocal } from "../../../utils/dateFormat";

/** Menecerin öz kursu üçün imtahan başlama vaxtı. */
export default function CourseExamTime({ courseId, examId, startsAt, canEdit }: {
  courseId: number;
  examId: number;
  startsAt?: string | null;
  canEdit: boolean;
}) {
  const qc = useQueryClient();
  const [value, setValue] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (v: string) => setCourseExamTime(courseId, examId, bakuDatetimeLocalToIso(v)),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-exam-eligible", courseId] }),
        qc.invalidateQueries({ queryKey: ["kassa-exams", courseId] }),
      ]);
      setValue(null);
    },
  });

  if (value === null) {
    return (
      <div className="mt-1 flex flex-wrap items-center gap-3 text-[13px]">
        <span className={startsAt ? "font-medium text-[#1d1d1f]" : "text-[#6e6e73]"}>
          {formatDateTime(startsAt, "Vaxt təyin edilməyib")}
        </span>
        {canEdit ? (
          <button
            type="button"
            className="font-semibold text-[#007aff] hover:underline"
            onClick={() => {
              save.reset();
              setValue(toBakuDatetimeLocal(startsAt));
            }}
          >
            {startsAt ? "Vaxtı dəyiş" : "Vaxt təyin et"}
          </button>
        ) : null}
      </div>
    );
  }
  return (
    <form
      className="mt-2 flex flex-wrap items-center gap-2 text-[13px]"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(value);
      }}
    >
      <input
        type="datetime-local"
        required
        aria-label="Başlama vaxtı"
        min={nowBakuDatetimeLocal()}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        className="rounded-[10px] bg-white px-3 py-1.5 text-[14px] ring-1 ring-[#d1d1d6] outline-none focus:ring-2 focus:ring-[#007aff]"
      />
      <button type="submit" disabled={save.isPending} className="rounded-[10px] bg-[#007aff] px-3 py-1.5 font-semibold text-white disabled:opacity-50">
        {save.isPending ? "Saxlanır…" : "Saxla"}
      </button>
      <button type="button" className="px-2 text-[#6e6e73]" onClick={() => setValue(null)}>
        Ləğv et
      </button>
      {save.isError ? <p className="w-full text-[#ff3b30]">{getApiErrorMessage(save.error)}</p> : null}
    </form>
  );
}
