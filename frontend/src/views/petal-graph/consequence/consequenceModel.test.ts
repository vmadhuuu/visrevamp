import { describe, expect, it } from "vitest";
import { bridgedCases, cases, plans } from "../../../test/referencePlanFixtures";
import { appliesIn, compareOutcomes, entityDistribution, groupSummary, overlapParts, overlayOutcomes, targetLegend, TARGET_HUES } from "./consequenceModel";

const caseIdOf = (occurrenceId: string) => `reference-plan:${occurrenceId}`;
const text = (caseId: keyof typeof cases) => {
  const legend = targetLegend(cases[caseId]);
  return (key: string | null) => legend.get(key ?? "")?.text ?? "no label";
};

describe("consequence overlay data contract", () => {
  it("colours targets from the case's own labels, so every candidate plan shares one legend", () => {
    const legend = targetLegend(cases["wall-street"]);
    const nyse = legend.get("entity:Q13677")!, street = legend.get("entity:Q11690")!;
    expect(nyse.color).not.toBe(street.color);
    expect(TARGET_HUES).toContain(nyse.color);
    expect(nyse.letter).toMatch(/^[A-Z]$/);
    expect(street.letter).toMatch(/^[A-Z]$/);
    expect(nyse.letter).not.toBe(street.letter);
    // A legend built for plan A and one built with plan B's extra labels agree on every shared key.
    const withPlan = targetLegend(cases["wall-street"], plans.wallStreetConstraintPreview.outcomes.flatMap((outcome) => (outcome.proposed ? [outcome.proposed] : [])));
    for (const [key, item] of legend) expect(withPlan.get(key)).toEqual(item);
    expect(withPlan.get("missing:us financial industry (metonymy); no distinct kb entity")?.letter).toBe("?");
  });

  it("encodes every outcome status with its target and reason (recorded planner output)", () => {
    const changed = overlayOutcomes(plans.wallStreetCleanconllPreview, caseIdOf);
    const moved = [...changed.values()].filter((outcome) => outcome.status === "changed");
    expect(moved.map((outcome) => outcome.towards[0]).sort()).toEqual(["entity:Q11690", "entity:Q13677"]);
    const constrained = overlayOutcomes(plans.wallStreetConstraintPreview, caseIdOf);
    const statuses = [...constrained.values()].map((outcome) => outcome.status);
    for (const status of ["changed", "retained", "blocked", "unresolved"] as const) expect(statuses).toContain(status);
    const blocked = constrained.get("reference-plan:aida:1008:3")!;
    expect(blocked.status).toBe("blocked");
    expect(blocked.towards).toEqual([]);
    expect(blocked.blocked[0]).toMatchObject({ decision_id: "draft-1", by: "constraint" });
    const unresolved = constrained.get("reference-plan:aida:1031:15")!;
    expect(unresolved.reason).toMatch(/forbidden/);
  });

  it("keeps every competing target of a conflict, so a conflict is never drawn as one proposal", () => {
    const outcomes = overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf);
    const conflicts = [...outcomes.values()].filter((outcome) => outcome.status === "conflicting");
    expect(conflicts).toHaveLength(3);
    for (const outcome of conflicts) {
      expect(outcome.towards).toHaveLength(2);
      expect(outcome.conflicting.map((item) => item.decision_id).sort()).toEqual(["dec_saved", "draft-1"]);
    }
  });

  it("compares two candidates: exactly the occurrences whose status or target differs, with why", () => {
    const a = overlayOutcomes(plans.wallStreetSaved, caseIdOf), b = overlayOutcomes(plans.wallStreetCleanconllPreview, caseIdOf);
    expect(compareOutcomes(a, a, text("wall-street"))).toEqual([]);
    const diffs = compareOutcomes(a, b, text("wall-street"));
    expect(diffs.map((diff) => diff.occurrenceId).sort()).toEqual(["aida:1008:0", "aida:1031:23"]);
    expect(diffs.every((diff) => diff.change === "status+target")).toBe(true);
    expect(diffs.find((diff) => diff.occurrenceId === "aida:1008:0")!.why).toMatch(/^A: retained → .* · B: changed → Wall Street \(Q11690\) \(draft-1\)$/);

    const osce = compareOutcomes(overlayOutcomes(plans.osceSavedCleanconll, caseIdOf), overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf), text("osce"));
    const conflicts = osce.filter((diff) => diff.b?.status === "conflicting");
    expect(conflicts).toHaveLength(3);
    expect(conflicts[0].why).toMatch(/B: conflicting → NIL vs .*\(dec_saved vs draft-1\)/);
  });

  it("summarises outcomes and differences per petal (document)", () => {
    const groups = new Map(bridgedCases("osce").map((item) => [item.annotation_id, item.table_id]));
    const a = overlayOutcomes(plans.osceSavedCleanconll, caseIdOf), b = overlayOutcomes(plans.osceNilPolicyConflictPreview, caseIdOf);
    const summary = groupSummary(groups, b, compareOutcomes(a, b, text("osce")));
    const rows = [...summary.values()];
    expect(rows.reduce((sum, row) => sum + row.total, 0)).toBe(11);
    expect(rows.reduce((sum, row) => sum + row.conflicting, 0)).toBe(3);
    expect(rows.reduce((sum, row) => sum + row.differs, 0)).toBe(3);
    // All three conflicts sit in one document: the one where CleanCoNLL keeps NIL.
    expect(rows.filter((row) => row.conflicting > 0)).toHaveLength(1);
  });

  it("reads applicability only from the planner's scope members, apart from outcomes; overlap is a four-part split", () => {
    const base = plans.wallStreetConstraintPreview;
    expect(appliesIn(base, Object.keys(base.decisions), caseIdOf)).toBeNull(); // recorded plans predate scope_members: unavailable, not guessed
    const occurrences = base.outcomes.map((outcome) => outcome.occurrence_id);
    const plan = { ...base, scope_members: { d1: { in: occurrences.slice(0, 4), excluded: [], stopped: [] }, d2: { in: occurrences.slice(2, 6), excluded: occurrences.slice(6, 7), stopped: [] } } };
    const a = appliesIn(plan, ["d1"], caseIdOf)!, b = appliesIn(plan, ["d2"], caseIdOf)!;
    const parts = overlapParts(occurrences.map(caseIdOf), a, b);
    expect([parts.aOnly.length, parts.both.length, parts.bOnly.length, parts.neither.length]).toEqual([2, 2, 2, occurrences.length - 6]);
    expect(parts.neither).toContain(caseIdOf(occurrences[6])); // an exception of d2 is not where d2 applies
    expect(entityDistribution([caseIdOf(occurrences[0])], overlayOutcomes(base, caseIdOf))).toHaveLength(1);
  });
});
