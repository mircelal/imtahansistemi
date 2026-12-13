import type { ReactNode } from "react";
import type { ReportOverview } from "../../../api/reports";
import { IconExam, IconPulse, IconScan, IconStudent } from "../../../components/icons";

type Props = {
  totals: ReportOverview["totals"];
};

function KpiCard({
  title,
  value,
  subtitle,
  icon,
}: {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: ReactNode;
}) {
  return (
    <div className="rounded-[20px] bg-white p-5 shadow-[0_1px_2px_rgb(0_0_0/0.06)]">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[13px] text-[#6e6e73]">{title}</p>
          <p className="mt-1 text-[28px] font-semibold leading-none tabular-nums tracking-tight text-[#1d1d1f]">
            {value}
          </p>
          {subtitle ? <p className="mt-1 text-[12px] text-[#86868b]">{subtitle}</p> : null}
        </div>
        <div className="shrink-0 text-[#86868b]">{icon}</div>
      </div>
    </div>
  );
}

export default function ReportsOverviewKpis({ totals }: Props) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <KpiCard
        title="İmtahanlar"
        value={totals.exam_count}
        subtitle={`${totals.exams_with_results} nəticəli`}
        icon={<IconExam className="h-5 w-5" />}
      />
      <KpiCard
        title="İştirakçılar"
        value={totals.total_participants}
        subtitle="Unikal şagird"
        icon={<IconStudent className="h-5 w-5" />}
      />
      <KpiCard
        title="Skan sətirləri"
        value={totals.total_scan_rows}
        subtitle="Bütün imtahanlar"
        icon={<IconScan className="h-5 w-5" />}
      />
      <KpiCard
        title="Aktivlik"
        value={totals.exams_with_results > 0 ? "Var" : "Gözləyir"}
        subtitle={totals.exams_with_results > 0 ? "Skan məlumatı mövcuddur" : "İlk skanı başladın"}
        icon={<IconPulse className="h-5 w-5" />}
      />
    </div>
  );
}
