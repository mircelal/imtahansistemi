import { describe, expect, it } from "vitest";
import {
  DEFAULT_SALES_FEE_PLAN,
  SALES_FEE_MODES,
  SALES_FEE_PLAN_KEY,
  estimatePlatformDue,
  readSalesFeePlan,
  type SalesFeePlan,
} from "./salesFeePlan";

const plan = (mode: SalesFeePlan["mode"], ticket: number, scan: number): SalesFeePlan => ({
  mode,
  per_ticket_amount: ticket,
  per_scan_amount: scan,
});

describe("salesFeePlan", () => {
  it("exposes the three billing modes", () => {
    expect(SALES_FEE_MODES).toEqual(["ticket", "pdf_and_scan", "scan_only"]);
  });

  it("estimates platform due for each mode", () => {
    expect(estimatePlatformDue(plan("ticket", 2, 9), 3, 4)).toBe(6);
    expect(estimatePlatformDue(plan("scan_only", 2, 0.5), 3, 4)).toBe(2);
    expect(estimatePlatformDue(plan("pdf_and_scan", 1, 0.5), 3, 4)).toBe(5);
  });

  it("ignores negative ticket and scan counts", () => {
    expect(estimatePlatformDue(plan("pdf_and_scan", 2, 3), -1, -4)).toBe(0);
  });

  it("reads a stored plan and falls back when the matrix is empty", () => {
    expect(readSalesFeePlan(null)).toEqual(DEFAULT_SALES_FEE_PLAN);
    expect(
      readSalesFeePlan({
        [SALES_FEE_PLAN_KEY]: {
          mode: "scan_only",
          per_ticket_amount: 1,
          per_scan_amount: 0.4,
        },
      }),
    ).toEqual(plan("scan_only", 1, 0.4));
  });

  it("rejects an unknown mode and negative amounts", () => {
    expect(
      readSalesFeePlan({
        [SALES_FEE_PLAN_KEY]: {
          mode: "nope",
          per_ticket_amount: -3,
          per_scan_amount: "2",
        },
      }),
    ).toEqual(plan("ticket", 0, 2));
  });
});
