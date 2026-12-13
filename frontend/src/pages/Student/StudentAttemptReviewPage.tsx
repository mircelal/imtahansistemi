import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { fetchScanAttemptReview } from "../../api/studentPortal";
import QuestionReviewCard from "../../components/QuestionReviewCard";
import PageHeader from "../../components/ui/PageHeader";
import { hig } from "../../design/tokens";

export default function StudentAttemptReviewPage() {
  const { examId, scanResultId } = useParams<{ examId: string; scanResultId: string }>();
  const eid = Number(examId);
  const sid = Number(scanResultId);

  const q = useQuery({
    queryKey: ["scan-review", eid, sid],
    queryFn: () => fetchScanAttemptReview(eid, sid),
    enabled: eid > 0 && sid > 0
  });

  if (q.isLoading) {
    return (
      <div className="page-container space-y-4 pb-10">
        <div className="h-8 w-48 animate-pulse rounded-lg bg-[#e8e8ed]" />
        <div className="h-40 animate-pulse rounded-2xl bg-[#e8e8ed]" />
      </div>
    );
  }

  if (q.isError || !q.data) {
    return (
      <div className="page-container-narrow">
        <div className={`${hig.card} p-6`}>
          <h1 className="text-[20px] font-semibold">Cavablar açıla bilmədi</h1>
          <p className="mt-2 text-[15px] text-[#6e6e73]">Nəticələr hələ açıqlanmayıb və ya cəhd tapılmadı.</p>
          <Link to={`/profil/imtahan/${eid}`} className="mt-4 inline-block text-[#007aff]">
            Geri
          </Link>
        </div>
      </div>
    );
  }

  const d = q.data;

  return (
    <div className="page-container space-y-4 pb-10">
      <PageHeader
        title="Cavabların yoxlanması"
        subtitle={d.exam_title}
        action={
          <Link to={`/profil/imtahan/${eid}`} className="text-[15px] font-medium text-[#007aff]">
            İmtahana qayıt
          </Link>
        }
      />

      <section className={`${hig.card} grid grid-cols-2 gap-3 p-4 sm:grid-cols-4`}>
        <Stat label="Bal" value={d.score != null && d.max_score != null ? `${d.score}/${d.max_score}` : "—"} />
        <Stat label="Düzgün" value={String(d.summary.correct)} />
        <Stat label="Səhv" value={String(d.summary.wrong)} />
        <Stat label="Boş" value={String(d.summary.blank)} />
      </section>

      <div className="space-y-3">
        {d.questions.map((item) => (
          <QuestionReviewCard
            key={item.question_id}
            questionId={item.question_id}
            displayNo={item.display_no}
            stem={item.stem}
            options={item.options}
            verdict={item.verdict}
            studentAnswer={item.student_answer}
            correctAnswer={item.correct_answer}
            explanation={item.explanation || {}}
          />
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-[12px] text-[#6e6e73]">{label}</p>
      <p className="text-[20px] font-semibold tabular-nums text-[#1d1d1f]">{value}</p>
    </div>
  );
}
