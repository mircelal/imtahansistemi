/** Satış tarix aralığı — Bakı günü (UTC+4) ilə hesablanır. */

export type SalesPeriodKey = "today" | "7d" | "month" | "all" | "custom";

export type SalesPeriodRange = {
  key: SalesPeriodKey;
  dateFrom?: string; // YYYY-MM-DD
  dateTo?: string;
};

const BAKU_OFFSET_MS = 4 * 60 * 60 * 1000;

function bakuNow(): Date {
  return new Date(Date.now() + BAKU_OFFSET_MS);
}

function toYmd(d: Date): string {
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, "0");
  const day = String(d.getUTCDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function addDaysYmd(ymd: string, days: number): string {
  const [y, m, d] = ymd.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() + days);
  return toYmd(dt);
}

export function resolveSalesPeriod(period: SalesPeriodRange): {
  date_from?: string;
  date_to?: string;
} {
  const today = toYmd(bakuNow());
  switch (period.key) {
    case "today":
      return { date_from: today, date_to: today };
    case "7d":
      return { date_from: addDaysYmd(today, -6), date_to: today };
    case "month": {
      const [y, m] = today.split("-");
      return { date_from: `${y}-${m}-01`, date_to: today };
    }
    case "custom":
      return {
        date_from: period.dateFrom || undefined,
        date_to: period.dateTo || undefined,
      };
    case "all":
    default:
      return {};
  }
}

/** URL üçün ISO sərhədləri (API-yə göndərmək). */
export function periodToApiParams(period: SalesPeriodRange): {
  date_from?: string;
  date_to?: string;
} {
  const { date_from, date_to } = resolveSalesPeriod(period);
  if (!date_from && !date_to) return {};
  return {
    date_from: date_from ? `${date_from}T00:00:00` : undefined,
    date_to: date_to ? `${date_to}T23:59:59` : undefined,
  };
}

export function periodFromSearchParams(params: URLSearchParams): SalesPeriodRange {
  const key = (params.get("period") || "month") as SalesPeriodKey;
  if (!["today", "7d", "month", "all", "custom"].includes(key)) {
    return { key: "month" };
  }
  if (key === "custom") {
    return {
      key: "custom",
      dateFrom: params.get("from") || undefined,
      dateTo: params.get("to") || undefined,
    };
  }
  return { key };
}

export function applyPeriodToSearchParams(
  prev: URLSearchParams,
  period: SalesPeriodRange
): URLSearchParams {
  const next = new URLSearchParams(prev);
  if (period.key === "month") next.delete("period");
  else next.set("period", period.key);
  if (period.key === "custom") {
    if (period.dateFrom) next.set("from", period.dateFrom);
    else next.delete("from");
    if (period.dateTo) next.set("to", period.dateTo);
    else next.delete("to");
  } else {
    next.delete("from");
    next.delete("to");
  }
  return next;
}

export const PERIOD_OPTIONS: { id: SalesPeriodKey; label: string }[] = [
  { id: "today", label: "Bu gün" },
  { id: "7d", label: "7 gün" },
  { id: "month", label: "Bu ay" },
  { id: "all", label: "Hamısı" },
  { id: "custom", label: "Xüsusi" },
];
