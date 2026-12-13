import { PERIOD_OPTIONS, type SalesPeriodKey, type SalesPeriodRange } from "./salesPeriod";

type Props = {
  value: SalesPeriodRange;
  onChange: (next: SalesPeriodRange) => void;
  className?: string;
};

export default function SalesPeriodPicker({ value, onChange, className = "" }: Props) {
  return (
    <div className={className}>
      <div
        className="flex h-11 max-w-full flex-wrap gap-1 rounded-[12px] bg-[#e8e8ed] p-1 sm:flex-nowrap"
        role="group"
        aria-label="Tarix aralığı"
      >
        {PERIOD_OPTIONS.map((opt) => {
          const active = value.key === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() =>
                onChange(
                  opt.id === "custom"
                    ? { key: "custom", dateFrom: value.dateFrom, dateTo: value.dateTo }
                    : { key: opt.id as SalesPeriodKey }
                )
              }
              className={`min-h-9 flex-1 rounded-[10px] px-2.5 text-center text-[13px] font-semibold transition sm:text-[15px] ${
                active ? "bg-white text-[#1d1d1f] shadow-sm" : "text-[#6e6e73] hover:bg-white/60"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>
      {value.key === "custom" ? (
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="min-w-[9rem]">
            <span className="text-[13px] font-medium text-[#6e6e73]">Başlanğıc</span>
            <input
              type="date"
              className="mt-1 min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
              value={value.dateFrom ?? ""}
              onChange={(e) => onChange({ ...value, key: "custom", dateFrom: e.target.value || undefined })}
            />
          </label>
          <label className="min-w-[9rem]">
            <span className="text-[13px] font-medium text-[#6e6e73]">Son</span>
            <input
              type="date"
              className="mt-1 min-h-11 w-full rounded-[10px] border-0 bg-[#e8e8ed] px-3 text-[15px] text-[#1d1d1f] outline-none focus:ring-2 focus:ring-[#007aff]/30"
              value={value.dateTo ?? ""}
              onChange={(e) => onChange({ ...value, key: "custom", dateTo: e.target.value || undefined })}
            />
          </label>
        </div>
      ) : null}
    </div>
  );
}
