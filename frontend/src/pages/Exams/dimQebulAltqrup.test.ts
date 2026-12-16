import { describe, expect, it } from "vitest";
import { DIM_QEBUL_GROUPS, dimAltqrupBySlug, dimGroupById, dimSelectionFromFormulaConfig } from "./dimQebulAltqrup";

describe("dimQebulAltqrup groups", () => {
  it("lists I–IV with altqrup only on I and III", () => {
    expect(DIM_QEBUL_GROUPS.map((g) => g.id)).toEqual(["I", "II", "III", "IV"]);
    expect(dimGroupById("I")?.hasAltqrup).toBe(true);
    expect(dimGroupById("I")?.altqrups.map((a) => a.id)).toEqual(["RK", "RI"]);
    expect(dimGroupById("II")?.hasAltqrup).toBe(false);
    expect(dimGroupById("II")?.altqrups.map((a) => a.slug)).toEqual(["qebul_ii"]);
    expect(dimGroupById("III")?.hasAltqrup).toBe(true);
    expect(dimGroupById("III")?.altqrups.map((a) => a.id)).toEqual(["DT", "TC", "DT+TC"]);
    expect(dimGroupById("III")?.altqrups.find((a) => a.id === "DT+TC")?.extraSubjects).toEqual([
      "Coğrafiya",
    ]);
    expect(dimGroupById("IV")?.hasAltqrup).toBe(false);
    expect(dimGroupById("IV")?.altqrups[0]?.slug).toBe("qebul_iv");
  });

  it("resolves a slug back to group and altqrup", () => {
    const hit = dimAltqrupBySlug("qebul_i_ri");
    expect(hit?.group.id).toBe("I");
    expect(hit?.alt.id).toBe("RI");
    expect(dimSelectionFromFormulaConfig({ slug: "qebul_iii_dt_tc" })).toEqual({
      groupId: "III",
      altqrupId: "DT+TC",
    });
    expect(dimSelectionFromFormulaConfig({ ixtisas_qrup: "II" })).toEqual({
      groupId: "II",
      altqrupId: "-",
    });
  });
});
