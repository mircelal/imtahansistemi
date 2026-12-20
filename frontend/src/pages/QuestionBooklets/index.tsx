import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import EmptyState from "../../components/ui/EmptyState";
import { listCourses } from "../../api/courses";
import { listCourseBooklets, openCourseBookletViewer } from "../../api/bookletSales";
import { getApiErrorMessage } from "../../api/answerSheets";
import { examTypeLabel } from "../bookletSales/hierarchy";

/** Alət: Sual kitabçaları — kursa satışa açılmış imtahanların PDF-ləri (yalnız baxış). */
export default function QuestionBookletsPage() {
  const [pickedCourse, setPickedCourse] = useState<number | "">("");
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = coursesQ.data ?? [];
  const courseId = pickedCourse === "" ? (courses[0]?.id ?? null) : pickedCourse;

  const bookletsQ = useQuery({
    queryKey: ["course-booklets", courseId],
    queryFn: () => listCourseBooklets(courseId as number),
    enabled: courseId != null,
  });

  async function onView(examId: number) {
    if (courseId == null) return;
    setBusy(examId);
    setErr(null);
    try {
      await openCourseBookletViewer(courseId, examId);
    } catch (e) {
      setErr(e instanceof Error ? e.message : getApiErrorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  const rows = bookletsQ.data ?? [];

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual kitabçaları"
        subtitle="Kursunuza satışa açılmış imtahanların PDF kitabçaları. Yalnız baxış və çap."
        action={
          <Link
            to="/exams/yarat"
            className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
          >
            Sessiya yarat
          </Link>
        }
      />

      {courses.length > 1 ? (
        <label className="flex flex-col gap-1 text-[13px] text-[#6e6e73] sm:max-w-xs">
          Kurs
          <select
            className="min-h-11 rounded-[12px] border border-[#d2d2d7] bg-white px-3 text-[15px] text-[#1d1d1f]"
            value={courseId ?? ""}
            onChange={(e) => setPickedCourse(e.target.value ? Number(e.target.value) : "")}
          >
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
      ) : null}

      {err ? (
        <div className="rounded-[14px] bg-[#ff3b30]/10 px-4 py-3 text-[14px] text-[#1d1d1f]">{err}</div>
      ) : null}

      {coursesQ.isLoading || bookletsQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : bookletsQ.isError ? (
        <EmptyState title="Kitabçalar yüklənmədi" description={getApiErrorMessage(bookletsQ.error)} />
      ) : rows.length === 0 ? (
        <EmptyState
          title="Hələ kitabça yoxdur"
          description="Admin imtahanı kursunuza satışa açanda və PDF yükləyəndə burada görünəcək."
        />
      ) : (
        <div className="space-y-2">
          {rows.map((b) => (
            <Card key={b.exam_id} className="flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="min-w-0">
                <p className="truncate text-[15px] font-semibold text-[#1d1d1f]">{b.title}</p>
                <p className="text-[13px] text-[#6e6e73]">
                  {[
                    b.session_title,
                    examTypeLabel(b.exam_type_slug),
                    b.grade_level != null ? `${b.grade_level}-ci sinif` : null,
                    b.language_section,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </div>
              <Button type="button" onClick={() => void onView(b.exam_id)} disabled={busy === b.exam_id}>
                {busy === b.exam_id ? "Açılır…" : "Bax"}
              </Button>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
