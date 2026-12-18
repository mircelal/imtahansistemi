import { describe, expect, it } from "vitest";
import {
  canManageBookletSales,
  canViewBookletPdfs,
  examTypeLabel,
  groupCatalogHierarchy,
  orderStatusAz,
  showBookletSalesNav,
} from "./hierarchy";

describe("booklet sales hierarchy", () => {
  it("groups Session → type → grade → PDF", () => {
    const tree = groupCatalogHierarchy([
      {
        id: 2,
        title: "B PDF",
        grade_level: 9,
        exam_type_slug: "buraxilis",
        session_id: 1,
      },
      {
        id: 1,
        title: "A PDF",
        grade_level: 9,
        exam_type_slug: "buraxilis",
        session_id: 1,
      },
      {
        id: 3,
        title: "Blok 11",
        grade_level: 11,
        exam_type_slug: "blok",
        session_id: 1,
      },
      {
        id: 4,
        title: "Other session",
        grade_level: 9,
        exam_type_slug: "buraxilis",
        session_id: 2,
      },
    ]);
    expect(tree.map((s) => s.session_id)).toEqual([1, 2]);
    expect(tree[0]!.types.map((t) => t.exam_type_slug)).toEqual(["blok", "buraxilis"]);
    const burax = tree[0]!.types.find((t) => t.exam_type_slug === "buraxilis")!;
    expect(burax.grades[0]!.grade_level).toBe(9);
    expect(burax.grades[0]!.items.map((i) => i.title)).toEqual(["A PDF", "B PDF"]);
  });

  it("role matrix for manage vs view", () => {
    expect(canManageBookletSales("admin")).toBe(true);
    expect(canManageBookletSales("manager")).toBe(true);
    expect(canManageBookletSales("operator")).toBe(false);
    expect(canViewBookletPdfs("operator")).toBe(true);
    expect(canViewBookletPdfs("student")).toBe(false);
  });

  it("flag OFF hides nav", () => {
    expect(showBookletSalesNav(false, "admin")).toBe(false);
    expect(showBookletSalesNav(true, "admin")).toBe(true);
    expect(showBookletSalesNav(true, "operator")).toBe(true);
  });

  it("labels", () => {
    expect(examTypeLabel("buraxilis")).toBe("Buraxılış");
    expect(orderStatusAz("confirmed")).toBe("Təsdiqlənib");
    expect(orderStatusAz("pending")).toBe("Gözləyir");
  });
});

describe("navConfig booklet sales item", () => {
  it("admin nav includes booklet sales only when flag on", async () => {
    const { getStaffNavGroups } = await import("../../components/layout/navConfig");
    const off = getStaffNavGroups("admin", { bookletCourseSalesEnabled: false });
    const adminOff = off.find((g) => g.id === "admin")!;
    expect(adminOff.items.some((i) => i.to === "/admin/booklet-sales")).toBe(false);

    const on = getStaffNavGroups("admin", { bookletCourseSalesEnabled: true });
    const adminOn = on.find((g) => g.id === "admin")!;
    expect(adminOn.items.some((i) => i.to === "/admin/booklet-sales")).toBe(true);
  });

  it("manager/operator do not get admin booklet sales route", async () => {
    const { getStaffNavGroups } = await import("../../components/layout/navConfig");
    const mgr = getStaffNavGroups("manager", { bookletCourseSalesEnabled: true });
    expect(mgr.some((g) => g.items.some((i) => i.to === "/admin/booklet-sales"))).toBe(false);
    const op = getStaffNavGroups("operator", { bookletCourseSalesEnabled: true });
    expect(op.some((g) => g.items.some((i) => i.to === "/admin/booklet-sales"))).toBe(false);
  });
});
