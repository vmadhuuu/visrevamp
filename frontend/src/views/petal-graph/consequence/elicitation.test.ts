import { describe, expect, it } from "vitest";
import { bridgedCases, cases } from "../../../test/referencePlanFixtures";
import { overlayItems } from "./consequenceLayout";
import type { OverlayOutcome } from "./consequenceModel";
import { contrastingExamples, nearestContexts, sourceKeys } from "./elicitation";

const outcome = (caseId: string, status: OverlayOutcome["status"], currentKey: string, extra: Partial<OverlayOutcome> = {}): OverlayOutcome => ({
  caseId, occurrenceId: caseId, status, currentKey, proposedKey: null, towards: [], reason: "", decidedBy: [], blocked: [], conflicting: [], disputedBy: [], ...extra,
});
const changed = (caseId: string, to: string) => outcome(caseId, "changed", "entity:Q1", { proposedKey: to, towards: [to], decidedBy: ["d1"] });

describe("decision-sensitive evidence elicitation (experimental)", () => {
  it("stays silent when the decisions affect only a few mentions", () => {
    const outcomes = new Map([changed("a", "entity:Q2"), outcome("b", "retained", "entity:Q1")].map((item) => [item.caseId, item]));
    expect(contrastingExamples({ outcomes, groupOf: new Map(), sources: new Map(), nearest: new Map() })).toEqual([]);
  });

  it("ranks by disagreement in outcomes and evidence, spreads across context groups, and never picks a mention for a minority label alone", () => {
    const list = [
      changed("a", "entity:Q2"), changed("b", "entity:Q2"), changed("c", "entity:Q2"), changed("d", "entity:Q2"),
      outcome("conflict", "conflicting", "entity:Q1", { towards: ["entity:Q2", "nil:"], decidedBy: ["d1", "d2"] }),
      outcome("blocked", "blocked", "entity:Q1", { blocked: [{ decision_id: "d1", would_assign: { kind: "entity", id: "Q2" }, by: "constraint", detail: "" }] }),
      // A minority current label with no decision and no evidence against it: not "worth a look".
      outcome("minority", "retained", "entity:Q9"),
    ];
    const outcomes = new Map(list.map((item) => [item.caseId, item]));
    const groupOf = new Map([["a", "g1"], ["b", "g1"], ["c", "g2"], ["d", "g2"], ["conflict", "g1"], ["blocked", "g2"], ["minority", "g3"]]);
    // Two of three sources say Q1 for "c", against the proposed Q2.
    const sources = new Map([["c", [{ source: "ref", key: "entity:Q1" }, { source: "ai", key: "entity:Q1" }, { source: "x", key: "entity:Q2" }]]]);
    // "d"'s most similar context is retained.
    const nearest = new Map([["d", "minority"]]);
    const examples = contrastingExamples({ outcomes, groupOf, sources, nearest, limit: 4 });
    expect(examples[0].caseId).toBe("conflict");
    expect(examples.map((item) => item.caseId)).toContain("blocked");
    expect(examples.map((item) => item.caseId)).not.toContain("minority");
    expect(examples.find((item) => item.caseId === "c")?.reasons.join(" ")).toMatch(/2 of 3 sources label it differently/);
    expect(examples.find((item) => item.caseId === "d")?.contrastWith).toBe("minority");
    // Group spread: the first two picks come from different context groups.
    expect(groupOf.get(examples[0].caseId)).not.toBe(groupOf.get(examples[1].caseId));
    for (const item of examples) expect(item.reasons.join(" ")).not.toMatch(/error|wrong|incorrect/);
  });

  it("shows one representative per kind of disagreement in a group, carrying the others as similar", () => {
    const list = ["a", "b", "c", "d", "e"].map((id) => changed(id, "nil:"));
    const outcomes = new Map(list.map((item) => [item.caseId, item]));
    const groupOf = new Map(list.map((item) => [item.caseId, "politics"]));
    const sources = new Map(list.map((item) => [item.caseId, [{ source: "ref", key: "entity:Q1" }]]));
    const examples = contrastingExamples({ outcomes, groupOf, sources, nearest: new Map() });
    expect(examples).toHaveLength(1);
    expect(examples[0].similar).toHaveLength(4);
  });

  it("finds context neighbours and source labels from text and sources only (label-blind neighbours)", () => {
    const items = overlayItems(cases.osce, bridgedCases("osce"));
    const nearest = nearestContexts(cases.osce, items);
    expect(nearest.size).toBe(items.length);
    for (const [from, to] of nearest) expect(from).not.toBe(to);
    const sources = sourceKeys(cases.osce, items);
    for (const list of sources.values()) for (const item of list) expect(item.source).not.toBe(cases.osce.working_reference);
  });
});
