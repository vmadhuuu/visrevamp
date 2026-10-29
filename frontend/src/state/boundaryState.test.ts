import { describe, expect, it } from "vitest";
import { boundaryCounts, caseBoundaryState, changeMembership, emptyWorkingBoundary, setTeachingLabel, workingBoundaryFromBoundary } from "./boundaryState";
import { boundaryDevelopmentBoundary, boundaryDevelopmentRegion } from "../test/developmentFixture";
import type { BoundaryMembershipDecision, BoundaryTeachingLabel } from "../types";

describe("independent repair boundary dimensions", () => {
  it("starts undecided and distinguishes explicit defer from reset", () => {
    let working = emptyWorkingBoundary(["one", "two"]);
    expect(boundaryCounts(["one", "two"], working)).toEqual({ included: 0, excluded: 0, deferred: 0, undecided: 2, positiveExamples: 0, counterexamples: 0 });
    working = changeMembership(working, ["one"], "deferred");
    expect(caseBoundaryState(working, "one").membership).toBe("deferred");
    expect(caseBoundaryState(working, "two").membership).toBe("undecided");
    working = changeMembership(working, ["one"], "undecided");
    expect(working.deferred_ids).toEqual([]);
    expect(working.explicitly_deferred_ids).toEqual([]);
  });

  it("preserves authorization through every teaching transition, and teaching through every authorization transition", () => {
    const authorizations: BoundaryMembershipDecision[] = ["included", "excluded", "deferred", "undecided"];
    const roles: BoundaryTeachingLabel[] = ["positive_example", "counterexample", null];
    for (const authorization of authorizations) {
      let working = changeMembership(emptyWorkingBoundary(["case"]), ["case"], authorization);
      for (const role of roles) {
        working = setTeachingLabel(working, "case", role);
        expect(caseBoundaryState(working, "case")).toEqual({ membership: authorization, teachingLabel: role });
        for (const next of authorizations) {
          expect(caseBoundaryState(changeMembership(working, ["case"], next), "case")).toEqual({ membership: next, teachingLabel: role });
        }
      }
    }
  });

  it("reads historical effective authorization without re-inferring it from teaching", () => {
    const { working, contradictions } = workingBoundaryFromBoundary(boundaryDevelopmentRegion.case_ids, boundaryDevelopmentBoundary);
    expect(contradictions).toEqual([]);
    expect(working.explicitly_included_ids).toEqual([...boundaryDevelopmentBoundary.membership.included].sort());
    expect(working.deferred_ids).toEqual([...boundaryDevelopmentBoundary.explicitly_deferred_ids].sort());
    expect(setTeachingLabel(working, "mammo-ourimbah", null).explicitly_included_ids).toContain("mammo-ourimbah");
  });

  it("hydrates v2 teaching evidence without giving it authorization", () => {
    const { working } = workingBoundaryFromBoundary(["case"], {
      ...boundaryDevelopmentBoundary, state_semantics_version: 2,
      positive_example_ids: ["case"], counterexample_ids: [], explicitly_included_ids: [], explicitly_excluded_ids: [], deferred_ids: [], explicitly_deferred_ids: [],
      membership: { included: [], excluded: [], deferred: [], ambiguous: [], undecided: ["case"] },
    });
    expect(caseBoundaryState(working, "case")).toEqual({ membership: "undecided", teachingLabel: "positive_example" });
  });
});
