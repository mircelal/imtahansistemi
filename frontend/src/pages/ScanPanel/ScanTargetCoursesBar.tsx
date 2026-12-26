import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { listCourses } from "../../api/courses";
import { updateScanSessionCourses } from "../../api/scans";

type Props = {
  sessionId: number;
  targetCourseIds: number[];
};

function sameIds(a: number[], b: number[]): boolean {
  if (a.length !== b.length) return false;
  const sa = [...a].sort((x, y) => x - y);
  const sb = [...b].sort((x, y) => x - y);
  return sa.every((v, i) => v === sb[i]);
}

export default function ScanTargetCoursesBar({ sessionId, targetCourseIds }: Props) {
  const qc = useQueryClient();
  const coursesQ = useQuery({
    queryKey: ["courses"],
    queryFn: listCourses,
  });

  const activeCourses = useMemo(
    () => (coursesQ.data ?? []).filter((c) => c.is_active !== false),
    [coursesQ.data],
  );

  const [selected, setSelected] = useState<number[]>(targetCourseIds);
  const [savedNotice, setSavedNotice] = useState(false);

  const syncKey = `${sessionId}:${[...targetCourseIds].sort((a, b) => a - b).join(",")}`;
  useEffect(() => {
    setSelected(targetCourseIds);
    setSavedNotice(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [syncKey]);

  const dirty = !sameIds(selected, targetCourseIds);

  const saveMut = useMutation({
    mutationFn: (ids: number[]) => updateScanSessionCourses(sessionId, ids),
    onSuccess: async () => {
      setSavedNotice(true);
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["scan-session", sessionId] }),
        qc.invalidateQueries({ queryKey: ["scan-sessions"] }),
        qc.invalidateQueries({ queryKey: ["scan-results", sessionId] }),
      ]);
    },
  });

  const toggle = (courseId: number) => {
    setSavedNotice(false);
    setSelected((prev) =>
      prev.includes(courseId) ? prev.filter((id) => id !== courseId) : [...prev, courseId],
    );
  };

  return (
    <div className="rounded-[20px] bg-white px-5 py-4 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[15px] font-semibold text-[#1d1d1f]">Nəticə gedəcək kurslar</h2>
            <span className="rounded-full bg-[#f2f2f7] px-2.5 py-0.5 text-[12px] font-medium text-[#6e6e73]">
              {selected.length > 0 ? `${selected.length} kurs seçilib` : "Seçilməyib"}
            </span>
          </div>
          <p className="mt-1 text-[13px] text-[#6e6e73]">
            Yoxlanan nəticələr seçilmiş kursların menecer profilinə düşür. Şagirdlər öz 6 rəqəmli iş nömrəsi ilə şəxsi
            kabinetdə avtomatik görür.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {activeCourses.length > 1 && (
            <>
              <button
                type="button"
                className="text-[13px] font-medium text-[#007aff] hover:underline"
                onClick={() => {
                  setSavedNotice(false);
                  setSelected(activeCourses.map((c) => c.id));
                }}
              >
                Hamısı
              </button>
              {selected.length > 0 && (
                <button
                  type="button"
                  className="text-[13px] font-medium text-[#6e6e73] hover:text-[#1d1d1f]"
                  onClick={() => {
                    setSavedNotice(false);
                    setSelected([]);
                  }}
                >
                  Təmizlə
                </button>
              )}
            </>
          )}
          <button
            type="button"
            disabled={!dirty || saveMut.isPending}
            onClick={() => saveMut.mutate(selected)}
            className="inline-flex min-h-9 items-center rounded-[10px] bg-[#007aff] px-3.5 text-[13px] font-semibold text-white hover:bg-[#0066d6] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {saveMut.isPending ? "Saxlanılır…" : "Saxla və göndər"}
          </button>
        </div>
      </div>

      {coursesQ.isLoading ? (
        <p className="mt-3 text-[13px] text-[#6e6e73]">Kurslar yüklənir…</p>
      ) : activeCourses.length === 0 ? (
        <p className="mt-3 text-[13px] text-[#6e6e73]">Aktiv kurs tapılmadı.</p>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          {activeCourses.map((course) => {
            const on = selected.includes(course.id);
            return (
              <button
                key={course.id}
                type="button"
                onClick={() => toggle(course.id)}
                className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3.5 text-[13px] font-medium transition ${
                  on
                    ? "border-[#007aff] bg-[#007aff]/10 text-[#007aff]"
                    : "border-[#d2d2d7] bg-[#f9f9fb] text-[#1d1d1f] hover:border-[#aeaeb2]"
                }`}
              >
                <span aria-hidden="true">{on ? "✓" : "+"}</span>
                <span>{course.name}</span>
              </button>
            );
          })}
        </div>
      )}

      {saveMut.isError && (
        <p className="mt-2.5 text-[13px] text-[#ff3b30]">Kurs seçimi saxlanıla bilmədi. Yenidən cəhd edin.</p>
      )}
      {savedNotice && !dirty && (
        <p className="mt-2.5 text-[13px] font-medium text-emerald-700">
          {selected.length > 0
            ? "Saxlanıldı — nəticələr seçilmiş kursların menecer profilində görünür."
            : "Kurs seçimi təmizləndi."}
        </p>
      )}
    </div>
  );
}
