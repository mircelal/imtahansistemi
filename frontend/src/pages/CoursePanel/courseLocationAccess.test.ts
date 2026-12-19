import { describe, expect, it } from "vitest";

function canEditCourseLocation(role: string | undefined): boolean {
  return role === "admin" || role === "manager";
}

describe("N0 course location UI access", () => {
  it("admin and manager can edit; operator cannot", () => {
    expect(canEditCourseLocation("admin")).toBe(true);
    expect(canEditCourseLocation("manager")).toBe(true);
    expect(canEditCourseLocation("operator")).toBe(false);
    expect(canEditCourseLocation("student")).toBe(false);
  });
});
