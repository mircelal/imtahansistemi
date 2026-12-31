import { useMutation, useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { downloadReportExport, fetchExamReportDetail, fetchReportsOverview } from "../../api/reports";
import PageHeader from "../../components/ui/PageHeader";
import ReportsExamDetailPanel from "./components/ReportsExamDetailPanel";
import ReportsExamPicker from "./components/ReportsExamList";
import ReportsOverviewKpis from "./components/ReportsOverviewKpis";

export default function ReportsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const fromUrl = Number(searchParams.get("exam") || "0");
  const [examId, setExamId] = useState<number | null>(fromUrl > 0 ? fromUrl : null);
  const autoPickedRef = useRef(false);

  const overviewQ = useQuery({
    queryKey: ["reports-overview"],
    queryFn: fetchReportsOverview,
    staleTime: 30_000,
  });

  useEffect(() => {
    if (fromUrl > 0) {
      setExamId(fromUrl);
      return;
    }
    if (autoPickedRef.current || overviewQ.isLoading || !overviewQ.data) return;
    const suggested = overviewQ.data.totals.suggested_exam_id;
    if (suggested) {
      autoPickedRef.current = true;
      setExamId(suggested);
      const next = new URLSearchParams(searchParams);
      next.set("exam", String(suggested));
      setSearchParams(next, { replace: true });
    }
  }, [fromUrl, overviewQ.data, overviewQ.isLoading, searchParams, setSearchParams]);

  const selectExam = useCallback(
    (id: number) => {
      setExamId(id);
      const next = new URLSearchParams(searchParams);
      next.set("exam", String(id));
      setSearchParams(next, { replace: true });
    },
    [searchParams, setSearchParams],
  );

  const detailQ = useQuery({
    queryKey: ["report-detail", examId],
    queryFn: () => fetchExamReportDetail(examId!),
    enabled: examId != null && examId > 0,
    staleTime: 20_000,
  });

  const exportMut = useMutation({
    mutationFn: (kind: "pdf" | "excel") => downloadReportExport(examId!, kind),
  });

  const overview = overviewQ.data;
  const exams = overview?.exams ?? [];
  const pickerExams = useMemo(() => {
    const detail = detailQ.data;
    if (!detail || exams.some((e) => e.exam_id === detail.exam.id)) return exams;
    return [
      {
        exam_id: detail.exam.id,
        title: detail.exam.title,
        course_id: detail.exam.course_id,
        course_name: detail.exam.course_name,
        question_count: detail.exam.question_count,
        scheduled_at: detail.exam.scheduled_at,
        has_results: detail.summary.scan_rows > 0,
        unique_students: detail.summary.unique_students,
        scan_rows: detail.summary.scan_rows,
        average_score: detail.summary.average,
        last_processed_at: null,
      },
      ...exams,
    ];
  }, [detailQ.data, exams]);

  return (
    <div className="page-container-wide space-y-6 pb-8">
      <PageHeader title="Nəticələr və analitika" subtitle="İmtahan balı, reyting və export." />

      {overviewQ.isLoading ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-28 animate-pulse rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]" />
          ))}
        </div>
      ) : overview ? (
        <ReportsOverviewKpis totals={overview.totals} />
      ) : null}

      {overviewQ.isError && (
        <div className="rounded-[20px] bg-white px-5 py-4 text-[15px] text-[#1d1d1f] shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          Hesabat xülasəsi yüklənmədi. Səhifəni yeniləyin.
        </div>
      )}

      {exams.length === 0 && !overviewQ.isLoading && !(examId != null && examId > 0) ? (
        <div className="rounded-[20px] bg-white px-6 py-12 text-center shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
          <h2 className="text-[20px] font-semibold text-[#1d1d1f]">Hələ imtahan yoxdur</h2>
          <p className="mt-2 text-[15px] leading-snug text-[#6e6e73]">
            İlk imtahanı yaradın, cavab kartlarını skan edin — hesabatlar avtomatik dolacaq.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            <Link
              to="/exams"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              İmtahan yarat
            </Link>
            <Link
              to="/scan"
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f] hover:bg-[#dcdcde]"
            >
              Skana keç
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-5">
          <ReportsExamPicker exams={pickerExams} selectedId={examId} onSelect={selectExam} />
          <ReportsExamDetailPanel
            detail={detailQ.data}
            loading={detailQ.isLoading && examId != null}
            examId={examId ?? 0}
            onExport={(kind) => exportMut.mutate(kind)}
            exporting={exportMut.isPending}
          />
        </div>
      )}
    </div>
  );
}
