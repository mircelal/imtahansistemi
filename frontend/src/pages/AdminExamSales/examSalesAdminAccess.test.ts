import { describe, expect, it } from "vitest";
import { getStaffNavGroups } from "../../components/layout/navConfig";

describe("N4 admin B2C exam sales nav", () => {
  it("flag OFF hides exam-sales for admin", () => {
    const groups = getStaffNavGroups("admin", {
      bookletCourseSalesEnabled: false,
      courseExamB2cSalesEnabled: false,
    });
    const admin = groups.find((g) => g.id === "admin");
    expect(admin?.items.some((i) => i.to === "/admin/exam-sales")).toBe(false);
  });

  it("flag ON shows exam-sales only for admin", () => {
    const admin = getStaffNavGroups("admin", {
      courseExamB2cSalesEnabled: true,
    }).find((g) => g.id === "admin");
    expect(admin?.items.some((i) => i.to === "/admin/exam-sales")).toBe(true);

    const mgr = getStaffNavGroups("manager", { courseExamB2cSalesEnabled: true });
    expect(mgr.some((g) => g.items.some((i) => i.to === "/admin/exam-sales"))).toBe(false);

    const op = getStaffNavGroups("operator", { courseExamB2cSalesEnabled: true });
    expect(op.some((g) => g.items.some((i) => i.to === "/admin/exam-sales"))).toBe(false);
  });

  it("shows single unified exam-sales item whenever either flag is on", () => {
    const onlyBooklet = getStaffNavGroups("admin", {
      bookletCourseSalesEnabled: true,
      courseExamB2cSalesEnabled: false,
    }).find((g) => g.id === "admin");
    expect(onlyBooklet?.items.filter((i) => i.to === "/admin/exam-sales").length).toBe(1);
    expect(onlyBooklet?.items.some((i) => i.to === "/admin/booklet-sales")).toBe(false);

    const onlyExam = getStaffNavGroups("admin", {
      bookletCourseSalesEnabled: false,
      courseExamB2cSalesEnabled: true,
    }).find((g) => g.id === "admin");
    expect(onlyExam?.items.filter((i) => i.to === "/admin/exam-sales").length).toBe(1);
    expect(onlyExam?.items.some((i) => i.to === "/admin/booklet-sales")).toBe(false);

    const both = getStaffNavGroups("admin", {
      bookletCourseSalesEnabled: true,
      courseExamB2cSalesEnabled: true,
    }).find((g) => g.id === "admin");
    expect(both?.items.filter((i) => i.to === "/admin/exam-sales").length).toBe(1);
    expect(both?.items.some((i) => i.to === "/admin/booklet-sales")).toBe(false);
  });
});
