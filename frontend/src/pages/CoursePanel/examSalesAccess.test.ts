import { describe, expect, it } from "vitest";

function canManageExamSales(role: string | undefined): boolean {
  return role === "admin" || role === "manager" || role === "operator";
}

function showExamSalesTab(flagOn: boolean, role: string | undefined): boolean {
  return Boolean(flagOn) && canManageExamSales(role);
}

describe("N1 course exam sales UI access", () => {
  it("flag OFF hides the section for every role", () => {
    expect(showExamSalesTab(false, "admin")).toBe(false);
    expect(showExamSalesTab(false, "manager")).toBe(false);
    expect(showExamSalesTab(false, "operator")).toBe(false);
  });

  it("admin, manager and operator can manage own-course sales when flag is on", () => {
    expect(showExamSalesTab(true, "admin")).toBe(true);
    expect(showExamSalesTab(true, "manager")).toBe(true);
    expect(showExamSalesTab(true, "operator")).toBe(true);
    expect(showExamSalesTab(true, "student")).toBe(false);
  });
});
