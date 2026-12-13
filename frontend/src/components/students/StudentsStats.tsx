import type { StudentsSummary } from "../../api/studentsAdmin";

function SummaryCard({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-[20px] bg-white px-4 py-3 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <p className="text-[13px] text-[#6e6e73]">{label}</p>
      <p className="mt-1 text-xl font-semibold tabular-nums tracking-tight text-[#1d1d1f]">{value}</p>
    </div>
  );
}

type Props = {
  summary: StudentsSummary | undefined;
  loading?: boolean;
};

export default function StudentsStats({ summary, loading }: Props) {
  if (loading) {
    return (
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="h-20 animate-pulse rounded-[20px] bg-white shadow-[0_1px_2px_rgb(0_0_0/0.06)]" />
        ))}
      </div>
    );
  }
  if (!summary) return null;

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <SummaryCard label="Ümumi şagird" value={summary.total} />
      <SummaryCard label="Kabineti olan" value={summary.with_cabinet} />
      <SummaryCard label="Nəticəsi olan" value={summary.with_results} />
      <SummaryCard
        label="Orta imtahan sayı"
        value={summary.avg_exams_per_student != null ? summary.avg_exams_per_student : "—"}
      />
    </div>
  );
}
