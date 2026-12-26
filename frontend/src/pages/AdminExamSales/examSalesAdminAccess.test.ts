import { describe, expect, it } from "vitest";
import { getStaffNavGroups } from "../../components/layout/navConfig";

describe("N4 admin sales nav consolidation", () => {
  it("admin has single /sales-tools entry and no separate /admin/exam-sales or /admin/booklet-sales", () => {
    for (const opts of [
      { bookletCourseSalesEnabled: false, courseExamB2cSalesEnabled: false },
      { bookletCourseSalesEnabled: true, courseExamB2cSalesEnabled: false },
      { bookletCourseSalesEnabled: false, courseExamB2cSalesEnabled: true },
      { bookletCourseSalesEnabled: true, courseExamB2cSalesEnabled: true },
    ]) {
      const items = getStaffNavGroups("admin", opts).flatMap((g) => g.items);
      expect(items.filter((i) => i.to === "/sales-tools").length).toBe(1);
      expect(items.some((i) => i.to === "/admin/exam-sales")).toBe(false);
      expect(items.some((i) => i.to === "/admin/booklet-sales")).toBe(false);
    }
  });

  it("manager/operator keep /sales-tools and never see admin sales routes", () => {
    const mgr = getStaffNavGroups("manager", { courseExamB2cSalesEnabled: true });
    expect(mgr.some((g) => g.items.some((i) => i.to === "/sales-tools"))).toBe(true);
    expect(mgr.some((g) => g.items.some((i) => i.to === "/admin/exam-sales"))).toBe(false);

    const op = getStaffNavGroups("operator", { courseExamB2cSalesEnabled: true });
    expect(op.some((g) => g.items.some((i) => i.to === "/sales-tools"))).toBe(true);
    expect(op.some((g) => g.items.some((i) => i.to === "/admin/exam-sales"))).toBe(false);
  });
});
