import { describe, expect, it } from "vitest";
import { cavablarVisibleToRealStep, examWizardStepMetaCavablar } from "./examWizardSteps";

describe("examWizardSteps Cavablar", () => {
  it("shows two steps: Sessiya then Açar", () => {
    expect(examWizardStepMetaCavablar.map((s) => s.label)).toEqual(["Sessiya", "Açar"]);
  });

  it("maps visible indexes to real wizard steps 0 and 2", () => {
    expect([...cavablarVisibleToRealStep]).toEqual([0, 2]);
  });
});
