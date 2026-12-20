import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import type { CourseDashboard } from "../../../api/courses";
import { getCourseSalesSummary } from "../../../api/tickets";
import SalesPeriodPicker from "../../../components/sales/SalesPeriodPicker";
import {
  applyPeriodToSearchParams,
  periodFromSearchParams,
  periodToApiParams,
  type SalesPeriodRange,
} from "../../../components/sales/salesPeriod";
import { hig } from "../../../design/tokens";
import { useAuthStore } from "../../../store/authStore";
import { formatExamDt } from "../coursePanelUtils";

type Props = {
  dashboard: CourseDashboard;
  onGoSales: (examId?: number) => void;
  onGoSalesList: () => void;
};

function money(n: number) {
  return `${n.toFixed(2)} AZN`;
}

export default function OverviewTab({ dashboard, onGoSales, onGoSalesList }: Props) {
  const { stats, exams_own, exams_platform_open } = dashboard;
  const user = useAuthStore((s) => s.user);
  const canWrite = user && user.role !== "student" && user.role !== "teacher";
  const [params, setParams] = useSearchParams();
  const period = periodFromSearchParams(params);
  const setPeriod = (next: SalesPeriodRange) => {
    setParams((prev) => applyPeriodToSearchParams(prev, next), { replace: true });
  };
  const apiDates = periodToApiParams(period);

  const summaryQ = useQuery({
    queryKey: ["course-sales-summary", dashboard.course_id, apiDates],
    queryFn: () => getCourseSalesSummary(dashboard.course_id, apiDates),
  });
  const summary = summaryQ.data;

  const sellRows = [
    ...[...exams_platform_open]
      .sort((a, b) => b.id - a.id)
      .slice(0, 6)
      .map((e) => ({
        id: e.id,
        title: e.title,
        meta: `${formatExamDt(e.scheduled_at)} · Adminə ödəniş: ${Number(e.list_price_amount).toFixed(2)} ${e.list_price_currency || "AZN"}`,
        kind: "platform" as const,
      })),
    ...exams_own.slice(0, 4).map((e) => ({
      id: e.id,
      title: e.title,
      meta: `Kurs imtahanı · ${formatExamDt(e.scheduled_at)}`,
      kind: "own" as const,
    })),
  ].slice(0, 8);

  return (
    <div className="space-y-6">
      <SalesPeriodPicker value={period} onChange={setPeriod} />

      <div className="grid gap-3 sm:grid-cols-3">
        <div className={`${hig.card} p-4`}>
          <p className="text-[13px] text-[#6e6e73]">Satılan bilet</p>
          <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
            {summary?.tickets_sold ?? "—"}
          </p>
        </div>
        <div className={`${hig.card} p-4`}>
          <p className="text-[13px] text-[#6e6e73]">Gəlir</p>
          <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
            {summary ? money(summary.revenue_total) : "—"}
          </p>
        </div>
        <div className={`${hig.card} p-4`}>
          <p className="text-[13px] text-[#6e6e73]">Kurs payı</p>
          <p className="mt-1 text-[28px] font-semibold tabular-nums text-[#1d1d1f]">
            {summary ? money(summary.course_amount) : "—"}
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-3 px-1 text-[15px]">
        <button type="button" className="font-semibold text-[#007aff]" onClick={onGoSalesList}>
          Bütün satışlar
        </button>
        <span className="text-[#d1d1d6]">·</span>
        <span className="text-[#6e6e73]">
          Balans {Number(stats.wallet_balance ?? 0).toFixed(2)} {stats.wallet_currency || "AZN"}
        </span>
      </div>

      <section className={hig.card} aria-label="Bilet sat">
        <div className="px-5 py-4">
          <h2 className="text-[17px] font-semibold text-[#1d1d1f]">Bilet sat</h2>
          <p className="text-[13px] text-[#6e6e73]">Aktiv imtahanı seçin — kassa açılır</p>
        </div>
        {sellRows.length === 0 ? (
          <p className="border-t border-[#f2f2f7] px-5 py-5 text-[15px] text-[#6e6e73]">
            Satışa açıq imtahan yoxdur.
          </p>
        ) : (
          <ul className="divide-y divide-[#f2f2f7] border-t border-[#f2f2f7]">
            {sellRows.map((e) => (
              <li key={`${e.kind}-${e.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <div className="min-w-0">
                  <p className="truncate text-[15px] font-medium text-[#1d1d1f]">{e.title}</p>
                  <p className="text-[13px] text-[#6e6e73]">{e.meta}</p>
                </div>
                {canWrite ? (
                  <button
                    type="button"
                    className="inline-flex min-h-11 items-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
                    onClick={() => onGoSales(e.id)}
                  >
                    Sat
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
