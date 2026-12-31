import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import PageHeader from "../../components/ui/PageHeader";
import Card from "../../components/ui/Card";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import EmptyState from "../../components/ui/EmptyState";
import { listCourses } from "../../api/courses";
import { listCourseBooklets, type CourseBooklet } from "../../api/bookletSales";
import { getApiErrorMessage } from "../../api/answerSheets";
import { examTypeLabel } from "../bookletSales/hierarchy";
import ProtectedBookletViewer from "./ProtectedBookletViewer";

/** Alət: Sual kitabçaları — kursa satışa açılmış imtahanların PDF-ləri (yalnız qorunan baxış və çap). */
export default function QuestionBookletsPage() {
  const [searchParams] = useSearchParams();
  const examFromUrl = Number(searchParams.get("exam") || "0");
  const courseFromUrl = Number(searchParams.get("course") || "0");
  const [pickedCourse, setPickedCourse] = useState<number | "">(courseFromUrl > 0 ? courseFromUrl : "");
  const [activeBooklet, setActiveBooklet] = useState<CourseBooklet | null>(null);

  const coursesQ = useQuery({ queryKey: ["courses"], queryFn: listCourses });
  const courses = coursesQ.data ?? [];
  const courseId = pickedCourse === "" ? (courses[0]?.id ?? null) : pickedCourse;

  const bookletsQ = useQuery({
    queryKey: ["course-booklets", courseId],
    queryFn: () => listCourseBooklets(courseId as number),
    enabled: courseId != null,
  });

  const rows = bookletsQ.data ?? [];

  useEffect(() => {
    if (courseFromUrl > 0) setPickedCourse(courseFromUrl);
  }, [courseFromUrl]);

  useEffect(() => {
    if (!(examFromUrl > 0) || rows.length === 0) return;
    const found = rows.find((b) => b.exam_id === examFromUrl);
    if (found) setActiveBooklet(found);
  }, [examFromUrl, rows]);

  return (
    <div className="page-container-wide space-y-5">
      <PageHeader
        title="Sual kitabçaları"
        subtitle="Kursunuza satışa açılmış imtahanların PDF kitabçaları. Yalnız baxış və çap."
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

      {coursesQ.isLoading || bookletsQ.isLoading ? (
        <p className="text-[15px] text-[#6e6e73]">Yüklənir…</p>
      ) : bookletsQ.isError ? (
        <EmptyState title="Kitabçalar yüklənmədi" description={getApiErrorMessage(bookletsQ.error)} />
      ) : rows.length === 0 ? (
        <EmptyState
          title="Hələ kitabça yoxdur"
          description="«PDF + skan» növü ilə kursunuza açılan imtahanların kitabçaları burada görünəcək."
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
              <div className="flex items-center gap-2">
                {(b.print_count ?? 0) > 0 ? (
                  <Badge variant="neutral">Çap: {b.print_count}</Badge>
                ) : null}
                <Button type="button" onClick={() => setActiveBooklet(b)}>
                  Bax
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {activeBooklet && courseId != null ? (
        <ProtectedBookletViewer
          courseId={courseId}
          examId={activeBooklet.exam_id}
          fallbackTitle={activeBooklet.title}
          onClose={() => setActiveBooklet(null)}
        />
      ) : null}
    </div>
  );
}
