import { describe, expect, it } from "vitest";
import type { BoundaryProposal } from "../types";
import { emptyWorkingBoundary } from "../state/boundaryState";
import { proposalDelta, proposalMatchesWorking } from "./proposalState";

const proposal = (suggestions: Record<string, string>) =>
  ({ inference: { nodes: Object.entries(suggestions).map(([case_id, suggestion]) => ({ case_id, suggestion })) } }) as unknown as BoundaryProposal;

describe("proposal state", () => {
  it("reports no delta for the first proposal", () => {
    expect(proposalDelta(null, proposal({ a: "likely_include" }))).toBeNull();
  });

  it("lists cells that entered, left and changed proposed status", () => {
    const before = proposal({ a: "likely_include", b: "likely_include", c: "unresolved" });
    const after = proposal({ a: "likely_include", b: "unresolved", c: "likely_include", d: "likely_include" });
    expect(proposalDelta(before, after)).toEqual({ entered: ["c", "d"], left: ["b"], changed: ["b", "c"] });
  });

  it("never matches while a historical version is shown or without a proposal", () => {
    const working = emptyWorkingBoundary(["a"]);
    const ids = { boundaryId: null, boundaryVersion: null };
    expect(proposalMatchesWorking(null, working, { historicalVersion: null, ...ids })).toBe(false);
    expect(proposalMatchesWorking(proposal({ a: "likely_include" }), working, { historicalVersion: 2, ...ids })).toBe(false);
  });
});
