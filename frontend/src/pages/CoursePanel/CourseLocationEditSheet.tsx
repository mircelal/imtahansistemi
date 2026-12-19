import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { updateCourse, type CourseDashboard } from "../../api/courses";
import { hig } from "../../design/tokens";
import CourseLocationFields from "./CourseLocationFields";

type Props = {
  courseId: number;
  dashboard: CourseDashboard;
  onClose: () => void;
};

function errMsg(e: unknown): string {
  if (typeof e === "object" && e && "response" in e) {
    const d = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
    if (typeof d === "string") return d;
  }
  if (e instanceof Error) return e.message;
  return "Saxlanılmadı";
}

/** Menecer: yalnız öz kursunun yerləşməsi. */
export default function CourseLocationEditSheet({ courseId, dashboard, onClose }: Props) {
  const qc = useQueryClient();
  const [regionId, setRegionId] = useState<number | "">(dashboard.region_id ?? "");
  const [areaId, setAreaId] = useState<number | "">(dashboard.area_id ?? "");
  const [error, setError] = useState<string | null>(null);

  const saveMut = useMutation({
    mutationFn: () =>
      updateCourse(courseId, {
        region_id: regionId === "" ? null : Number(regionId),
        area_id: areaId === "" ? null : Number(areaId),
      }),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["course-dashboard", courseId] }),
        qc.invalidateQueries({ queryKey: ["courses"] }),
        qc.invalidateQueries({ queryKey: ["course", courseId] }),
      ]);
      onClose();
    },
    onError: (e) => setError(errMsg(e)),
  });

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-t-[20px] bg-white p-5 shadow-xl sm:rounded-[20px] sm:p-6"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="course-location-title"
      >
        <p className={hig.kicker}>Kurs</p>
        <h2 id="course-location-title" className="mb-4 text-[22px] font-semibold text-[#1d1d1f]">
          Yerləşmə
        </h2>
        <p className="mb-4 text-[14px] text-[#6e6e73]">
          Bölgə və ərazi şagirdlərin yaxın kursları görməsi üçündür. Boş buraxıla bilər.
        </p>
        <CourseLocationFields
          regionId={regionId}
          areaId={areaId}
          disabled={saveMut.isPending}
          onRegionChange={setRegionId}
          onAreaChange={setAreaId}
        />
        {error ? <p className="mt-3 text-[14px] text-[#ff3b30]">{error}</p> : null}
        <div className="mt-5 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={saveMut.isPending}
            className="inline-flex min-h-11 flex-1 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[17px] font-semibold text-white disabled:opacity-50"
            onClick={() => saveMut.mutate()}
          >
            {saveMut.isPending ? "Saxlanır…" : "Yadda saxla"}
          </button>
          <button
            type="button"
            className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#007aff]"
            onClick={onClose}
            disabled={saveMut.isPending}
          >
            Ləğv et
          </button>
        </div>
      </div>
    </div>
  );
}
