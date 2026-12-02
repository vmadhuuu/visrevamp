import { describe, expect, it } from "vitest";
import { REVIEW_REASON, reviewDiagnostics, selectReviewSuggestions, wordingNeighbours, type Neighbours, type ReviewOccurrence } from "./reviewSuggestions";
import { contextDistance } from "./consequenceModel";

const occ = (id: string, group: string, outcome: string, repair = outcome.startsWith("changed")): ReviewOccurrence => ({ id, group, outcome, repair });
/** Symmetric neighbour lists from weighted pairs, most similar first, ties by id. */
function near(pairs: Array<[string, string, number]>): Neighbours {
  const map: Neighbours = new Map();
  for (const [a, b, s] of pairs) { map.set(a, [...(map.get(a) ?? []), [b, s]]); map.set(b, [...(map.get(b) ?? []), [a, s]]); }
  for (const list of map.values()) list.sort((x, y) => y[1] - x[1] || x[0].localeCompare(y[0]));
  return map;
}

describe("boundary-aware contrastive review suggestions", () => {
  const population = [
    occ("a1", "news", "changed|Q1|in_scope|applies"), occ("a2", "news", "retained||in_scope|does_not_apply"),
    occ("a3", "news", "changed|Q1|in_scope|applies"), occ("b1", "sport", "changed|Q1|in_scope|applies"),
    occ("b2", "sport", "changed|Q1|in_scope|applies"), occ("c1", "money", "changed|Q1|in_scope|applies"),
  ];
  const neighbours = near([["a1", "a2", 0.9], ["a1", "a3", 0.8], ["b1", "b2", 0.85], ["b1", "c1", 0.3], ["a3", "b1", 0.2]]);

  it("contrast: similar occurrences with different computed outcomes; the repair is suggested, the other is its partner", () => {
    const [first] = selectReviewSuggestions({ occurrences: population, neighbours });
    expect(first).toEqual({ id: "a1", kind: "contrast", reason: REVIEW_REASON.contrast, partner: "a2", group: "news" });
  });

  it("never a contrast between identical outcomes, and none at all without a similarity", () => {
    const same = population.map((o) => ({ ...o, outcome: "changed|Q1|in_scope|applies", repair: true }));
    expect(selectReviewSuggestions({ occurrences: same, neighbours }).some((s) => s.kind === "contrast")).toBe(false);
    expect(selectReviewSuggestions({ occurrences: population, neighbours: null }).every((s) => s.kind === "diversity")).toBe(true);
  });

  it("with a refinement, what it changes comes first: repair changes before scope-only, never the challenged or an inspected one", () => {
    const picks = selectReviewSuggestions({ occurrences: population, neighbours, challenged: ["a1"], inspected: ["b2"],
      changed: [{ id: "a1", tier: "repair" }, { id: "c1", tier: "scope" }, { id: "b2", tier: "repair" }, { id: "a3", tier: "repair" }] });
    expect(picks[0]).toMatchObject({ id: "a3", kind: "boundary", reason: REVIEW_REASON.boundary, tier: "repair" });
    expect(picks.map((p) => p.id)).not.toContain("a1");
    expect(picks.map((p) => p.id)).not.toContain("b2");
  });

  it("different context: a repair from a group nothing selected, inspected or confirmed covers; near-duplicates are skipped", () => {
    const picks = selectReviewSuggestions({ occurrences: population, neighbours, confirmed: ["b2"] });
    const diverse = picks.filter((p) => p.kind === "diversity");
    expect(diverse.map((p) => p.group)).not.toContain("sport"); // covered by the confirmed example
    expect(diverse.map((p) => p.group)).not.toContain("news"); // covered by the contrast
    expect(diverse.map((p) => p.id)).toEqual(["c1"]);
    // b1 is b2's nearest neighbour (a near-duplicate of a covered example's context) and its group is covered.
    expect(picks.map((p) => p.id)).not.toContain("b1");
  });

  it("a confirmed example is never suggested, but may be a contrast's partner", () => {
    const picks = selectReviewSuggestions({ occurrences: population, neighbours, confirmed: ["a2"] });
    expect(picks[0]).toMatchObject({ id: "a1", partner: "a2" });
    expect(picks.map((p) => p.id)).not.toContain("a2");
  });

  it("is deterministic and independent of input order; never more than three; sparse and empty cases give fewer or none", () => {
    const once = selectReviewSuggestions({ occurrences: population, neighbours });
    expect(selectReviewSuggestions({ occurrences: [...population].reverse(), neighbours })).toEqual(once);
    expect(once.length).toBeLessThanOrEqual(3);
    expect(selectReviewSuggestions({ occurrences: [], neighbours: null })).toEqual([]);
    const lone = [occ("x", "g", "retained||in_scope|applies", false)];
    expect(selectReviewSuggestions({ occurrences: lone, neighbours: null })).toEqual([]); // nothing consequential: none invented
  });

  it("actionable first: with proposed repairs, a challengeable suggestion leads and non-actionable contrasts only fill what is left", () => {
    // One proposed repair (r1, alone in its group) and a strong contrast between two occurrences nobody would repair.
    const few = [occ("n1", "g1", "retained||in_scope|applies", false), occ("n2", "g1", "blocked||in_scope|applies", false),
      occ("n3", "g2", "retained||out_of_scope|", false), occ("r1", "g3", "changed|Q1|in_scope|applies")];
    const sims = near([["n1", "n2", 0.95], ["n2", "n3", 0.4], ["r1", "n3", 0.3]]);
    const picks = selectReviewSuggestions({ occurrences: few, neighbours: sims });
    expect(picks[0]).toMatchObject({ id: "r1", kind: "contrast", partner: "n3" }); // the repair, across its edge
    expect(picks.map((p) => p.id)).toContain("n1"); // the strong non-actionable contrast is kept, after it
    // In a refinement, a repair change is suggested before any scope-only change, even from a covered group.
    const changed = selectReviewSuggestions({ occurrences: population, neighbours, challenged: ["a1"],
      changed: [{ id: "c1", tier: "scope" }, { id: "a3", tier: "repair" }] });
    expect(changed[0]).toMatchObject({ id: "a3", tier: "repair" });
    expect(changed.findIndex((p) => p.id === "c1")).toBeGreaterThan(0);
  });

  it("the wording fallback ranks by the field's context distance, ties by id", () => {
    const n = wordingNeighbours(new Map([["p", "the people of madagascar"], ["q", "the people of nigeria"], ["r", "rich people"]]), contextDistance, 2);
    expect(n.get("p")!.map(([id]) => id)).toEqual(["q", "r"]);
    const d = reviewDiagnostics(["a1", "b1"], { occurrences: population, neighbours });
    expect(d).toMatchObject({ count: 2, groups: 2, nearDuplicatePairs: 0, repairs: 2 });
  });
});
