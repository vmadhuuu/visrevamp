/** The one selector View 4, the dock and View 2 share: which artifact is shown, and in which state. */
import { describe, expect, it } from "vitest";
import recorded from "../test/compilationFixture.json";
import type { Compilation } from "../types";
import { activeArtifacts, artifactState } from "./activeArtifact";

const base = { caseId: recorded.taught.preview.case_id, refinement: null, previewing: false, plan: undefined, savedPlan: undefined, decisions: [] };

describe("activeArtifacts", () => {
  it("shows a convention taught by examples as a what-if against the saved plan, never as an authorized proposal", () => {
    const compiled = recorded.taught.preview as unknown as Compilation;
    const { primary, baseline } = activeArtifacts({ ...base, compiled });
    expect([primary.kind, primary.label, primary.authorization, primary.authorized]).toEqual(["draft", "Convention draft (from examples)", "not authorized", false]);
    expect(primary.plan).toBe(compiled.plan);
    expect(baseline?.kind).toBe("saved");
    expect(artifactState(primary, { compiled, decisions: [] }).label).toBe("What-if preview · not authorized");
  });

  it("a compiled interpretation is still a compiled proposal", () => {
    const compiled = recorded.table.compilation as unknown as Compilation;
    const { primary } = activeArtifacts({ ...base, caseId: compiled.case_id, compiled });
    expect(primary.kind).toBe("compiled");
    expect(artifactState(primary, { compiled, decisions: [] }).label).toBe("Proposed repairs · interpretation v1 not approved");
  });
});
