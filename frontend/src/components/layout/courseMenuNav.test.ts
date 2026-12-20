import { describe, expect, it } from "vitest";
import { getStaffNavGroups } from "./navConfig";

const paths = (groups: ReturnType<typeof getStaffNavGroups>) => groups.flatMap((g) => g.items.map((i) => i.to));

describe("course menu permissions nav", () => {
  it("shows only the dashboard when nothing is granted", () => {
    expect(paths(getStaffNavGroups("manager", { menuPermissions: new Set() }))).toEqual(["/"]);
  });

  it("shows granted items, including admin-only tools", () => {
    const visible = paths(getStaffNavGroups("manager", { menuPermissions: new Set(["scan", "question_bank"]) }));
    expect(visible).toEqual(["/", "/scan", "/question-bank"]);
  });

  it("never shows AI questions or online exam to course staff", () => {
    const visible = paths(
      getStaffNavGroups("operator", { menuPermissions: new Set(["ai_questions", "online_exam", "sales"]) }),
    );
    expect(visible).toEqual(["/", "/sales-tools"]);
  });

  it("does not restrict admin", () => {
    const visible = paths(getStaffNavGroups("admin", { menuPermissions: new Set() }));
    expect(visible).toContain("/question-bank");
    expect(visible).toContain("/admin/users");
    expect(visible).not.toContain("/question-booklets");
  });

  it("still lets course staff see question booklets when granted", () => {
    const visible = paths(getStaffNavGroups("manager", { menuPermissions: new Set(["question_booklets"]) }));
    expect(visible).toEqual(["/", "/question-booklets"]);
  });
});
