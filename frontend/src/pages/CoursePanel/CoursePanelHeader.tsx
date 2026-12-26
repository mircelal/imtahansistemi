import { Link } from "react-router-dom";
import type { CourseDashboard } from "../../api/courses";
import { hig } from "../../design/tokens";
import CourseSoldExports from "./CourseSoldExports";

type Props = {
  courseId: number;
  dashboard: CourseDashboard | undefined;
  isLoading: boolean;
  canEdit?: boolean;
  onEdit?: () => void;
  canEditLocation?: boolean;
  onEditLocation?: () => void;
  canAddOperator?: boolean;
  onAddOperator?: () => void;
  showBackLink?: boolean;
};

export default function CoursePanelHeader({
  courseId,
  dashboard,
  isLoading,
  canEdit = false,
  onEdit,
  canEditLocation = false,
  onEditLocation,
  canAddOperator = false,
  onAddOperator,
  showBackLink = true,
}: Props) {
  const stats = dashboard?.stats;

  return (
    <header className="space-y-4">
      {showBackLink ? (
        <Link to="/courses" className="inline-flex items-center text-[15px] font-medium text-[#007aff]">
          ‹ Kurslar
        </Link>
      ) : null}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          {dashboard?.has_logo ? (
            <img
              src={`/api/courses/${courseId}/logo?t=${courseId}`}
              alt=""
              className="h-14 w-14 rounded-[16px] object-cover"
            />
          ) : (
            <div className="flex h-14 w-14 items-center justify-center rounded-[16px] bg-[#e8e8ed] text-[20px] font-semibold text-[#1d1d1f]">
              {(dashboard?.course_name ?? "K").charAt(0).toUpperCase()}
            </div>
          )}
          <div className="min-w-0">
            <h1 className="text-[28px] font-semibold tracking-tight text-[#1d1d1f] sm:text-[32px]">
              {isLoading ? "Yüklənir…" : dashboard?.course_name ?? `Kurs №${courseId}`}
            </h1>
            {dashboard?.manager_name ? (
              <p className="mt-1 text-[13px] text-[#6e6e73]">Menecer: {dashboard.manager_name}</p>
            ) : null}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <CourseSoldExports courseId={courseId} />
          {dashboard && !dashboard.is_active ? (
            <span className="rounded-full bg-[#e8e8ed] px-2.5 py-1 text-[12px] font-medium text-[#6e6e73]">
              Qeyri-aktiv
            </span>
          ) : null}
          {canEdit && dashboard ? (
            <button
              type="button"
              onClick={onEdit}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white"
            >
              Redaktə
            </button>
          ) : null}
          {canEditLocation && dashboard ? (
            <button
              type="button"
              onClick={onEditLocation}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#e8e8ed] px-4 text-[15px] font-semibold text-[#1d1d1f]"
            >
              Yerləşmə
            </button>
          ) : null}
          {canAddOperator && dashboard ? (
            <button
              type="button"
              onClick={onAddOperator}
              className="inline-flex min-h-11 items-center justify-center rounded-[12px] bg-[#007aff] px-4 text-[15px] font-semibold text-white hover:bg-[#0066d6]"
            >
              Operator əlavə et
            </button>
          ) : null}
        </div>
      </div>

      {stats ? (
        <div className={`${hig.grouped} grid grid-cols-2 sm:grid-cols-4`}>
          <StatChip label="Şagird" value={stats.students_count} />
          <StatChip label="Aktiv bilet" value={stats.tickets_active_count} />
          <StatChip label="Bu gün satış" value={stats.orders_confirmed_today} />
          <StatChip
            label="Balans"
            value={`${Number(stats.wallet_balance ?? 0).toFixed(2)} ${stats.wallet_currency || "AZN"}`}
            last
          />
        </div>
      ) : null}
    </header>
  );
}

function StatChip({ label, value, last }: { label: string; value: number | string; last?: boolean }) {
  return (
    <div
      className={`px-4 py-3 ${last ? "" : "border-r border-[rgb(60_60_67/0.12)]"}`}
    >
      <p className="text-[12px] text-[#6e6e73]">{label}</p>
      <p className="mt-0.5 text-[17px] font-semibold tabular-nums text-[#1d1d1f]">{value}</p>
    </div>
  );
}
