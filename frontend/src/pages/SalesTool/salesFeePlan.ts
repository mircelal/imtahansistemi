export type SalesFeeMode = "ticket" | "pdf_and_scan" | "scan_only";

export type SalesFeePlan = {
  mode: SalesFeeMode;
  per_ticket_amount: number;
  per_scan_amount: number;
};

export const SALES_FEE_PLAN_KEY = "_sales_fee_plan";

export const SALES_FEE_MODES: SalesFeeMode[] = ["ticket", "pdf_and_scan", "scan_only"];

export const DEFAULT_SALES_FEE_PLAN: SalesFeePlan = {
  mode: "ticket",
  per_ticket_amount: 0,
  per_scan_amount: 0,
};

export function readSalesFeePlan(matrix: Record<string, unknown> | undefined | null): SalesFeePlan {
  const raw = matrix?.[SALES_FEE_PLAN_KEY];
  if (!raw || typeof raw !== "object") return { ...DEFAULT_SALES_FEE_PLAN };
  const o = raw as Record<string, unknown>;
  const mode = SALES_FEE_MODES.includes(o.mode as SalesFeeMode)
    ? (o.mode as SalesFeeMode)
    : "ticket";
  const pt = Math.max(0, Number(o.per_ticket_amount) || 0);
  const ps = Math.max(0, Number(o.per_scan_amount) || 0);
  return {
    mode,
    per_ticket_amount: mode === "ticket" ? pt : 0,
    per_scan_amount: mode === "ticket" ? 0 : ps > 0 ? ps : pt,
  };
}

/** Platformaya ödənilən məbləğ (n bilet, m skan). */
export function estimatePlatformDue(
  plan: SalesFeePlan,
  ticketsSold: number,
  scansDone: number,
): number {
  const t = Math.max(0, ticketsSold);
  const s = Math.max(0, scansDone);
  if (plan.mode === "ticket") return t * plan.per_ticket_amount;
  return s * plan.per_scan_amount;
}
