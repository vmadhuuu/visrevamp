import { describe, expect, it } from "vitest";
import { groupingOptions, groupOf } from "../../../governance/model";
import type { PlanCase } from "../../../types";
import { bridgedCases, cases } from "../../../test/referencePlanFixtures";
import { consequenceLayout, contextDistance, contextSeed, overlayItems } from "./consequenceLayout";
import { clusterCount, contextGroups } from "./contextGroups";

const size = { width: 640, height: 420 };
const positions = (layout: ReturnType<typeof consequenceLayout>) =>
  Object.fromEntries(layout.placed.map((item) => [item.node.case_id, [Math.round(item.x * 100) / 100, Math.round(item.y * 100) / 100]]));

/** The same case with every reference and prediction label scrambled: the layout must not move. */
function relabelled(planCase: PlanCase): PlanCase {
  const nil = { kind: "nil" as const };
  return {
    ...planCase,
    occurrences: planCase.occurrences.map((occurrence) => ({
      ...occurrence,
      references: Object.fromEntries(Object.keys(occurrence.references).map((name) => [name, nil])),
      predictions: occurrence.predictions.map((prediction) => ({ ...prediction, label: nil, score: 0 })),
      panel: undefined,
    })),
  };
}

const ids = ["osce", "wall-street", "england", "world-cup", "washington"] as const;
/** Each case under its finest label-free grouping (most petals). */
const finest = (id: (typeof ids)[number]) => {
  const options = groupingOptions(cases[id]);
  const grouping = options[options.length - 1];
  return overlayItems(cases[id], bridgedCases(id), (occurrence) => groupOf(grouping, occurrence), grouping.label);
};

const layoutOf = (planCase: PlanCase, items: ReturnType<typeof overlayItems>) => consequenceLayout(items, contextSeed(planCase, items), size);

describe("consequence field layout (the original evidence field's engine, context inputs only)", () => {
  it("is a pure function of context: identical for any plan or selection, and blind to reference labels", () => {
    for (const id of ids) {
      const items = overlayItems(cases[id], bridgedCases(id));
      const first = layoutOf(cases[id], items);
      const again = layoutOf(cases[id], overlayItems(cases[id], bridgedCases(id)));
      const scrambled = layoutOf(relabelled(cases[id]), overlayItems(relabelled(cases[id]), bridgedCases(id)));
      expect(positions(again)).toEqual(positions(first));
      expect(positions(scrambled)).toEqual(positions(first));
      expect(scrambled.regions.map((region) => region?.d)).toEqual(first.regions.map((region) => region?.d));
    }
  });

  it("draws one petal per source document, never by outcome, and folds one-mention documents together", () => {
    for (const id of ["osce", "wall-street"] as const) {
      const items = overlayItems(cases[id], bridgedCases(id));
      const layout = layoutOf(cases[id], items);
      const documentOf = new Map(cases[id].occurrences.map((item) => [item.id, item.document_id]));
      const documents = new Map<string, number>();
      for (const item of items) documents.set(documentOf.get(item.occurrenceId)!, (documents.get(documentOf.get(item.occurrenceId)!) ?? 0) + 1);
      const singles = [...documents.values()].filter((n) => n === 1).length;
      expect(layout.rows).toHaveLength(documents.size - (singles >= 2 ? singles - 1 : 0));
      expect(layout.placed).toHaveLength(items.length);
    }
  });

  it("puts the most typical context on the pole and every other mention inside its own petal at its context similarity, inside the frame", () => {
    for (const id of ids) {
      const items = finest(id);
      const seed = contextSeed(cases[id], items);
      const layout = consequenceLayout(items, seed, size);
      const pole = layout.radialPole!;
      const others = layout.placed.filter((item) => item.node.case_id !== seed.seed);
      for (const item of layout.placed) {
        expect(item.x).toBeGreaterThan(0);
        expect(item.x).toBeLessThan(size.width);
        expect(item.y).toBeGreaterThan(0);
        expect(item.y).toBeLessThan(size.height);
      }
      const seedItem = layout.placed.find((item) => item.node.case_id === seed.seed)!;
      expect(Math.hypot(seedItem.x - pole.x, seedItem.y - pole.y)).toBeLessThan(1e-6);
      for (const item of others) {
        const region = layout.regions[item.row];
        expect(region?.contains(item.x, item.y)).toBe(true);
      }
      // The radius is data (restored exactly after the collision pass): more similar, never further out.
      const ranked = [...others].sort((a, b) => seed.similarity.get(b.node.case_id)! - seed.similarity.get(a.node.case_id)!);
      const radius = (item: (typeof others)[number]) => Math.hypot(item.x - pole.x, item.y - pole.y);
      for (let i = 1; i < ranked.length; i += 1) expect(radius(ranked[i])).toBeGreaterThanOrEqual(radius(ranked[i - 1]) - 0.01);
    }
  });

  it("links every mention by context paths that end at the typical context, each step more similar to it", () => {
    for (const id of ids) {
      const items = finest(id);
      const seed = contextSeed(cases[id], items);
      expect(seed.similarity.get(seed.seed!)).toBe(1);
      for (const item of items) {
        if (item.caseId === seed.seed) { expect(seed.parent.has(item.caseId)).toBe(false); continue; }
        const up = seed.parent.get(item.caseId)!;
        expect(up === seed.seed || seed.similarity.get(up)! > seed.similarity.get(item.caseId)!).toBe(true);
        let at: string | undefined = item.caseId, steps = 0;
        while (at && at !== seed.seed && steps < items.length) { at = seed.parent.get(at); steps += 1; }
        expect(at).toBe(seed.seed);
      }
      expect(seed.uses.get(seed.seed!)).toBe(items.length);
      expect(contextSeed(relabelled(cases[id]), overlayItems(relabelled(cases[id]), bridgedCases(id), (o) => ({ value: o.document_id, label: o.document_id }))).seed)
        .toBe(contextSeed(cases[id], overlayItems(cases[id], bridgedCases(id), (o) => ({ value: o.document_id, label: o.document_id }))).seed);
    }
  });

  it("measures context distance as token Jaccard", () => {
    expect(contextDistance("shares on Wall Street fell", "shares on Wall Street fell")).toBe(0);
    expect(contextDistance("a b", "c d")).toBe(1);
    expect(contextDistance("a b c", "a b d")).toBeCloseTo(0.5);
  });
});

describe("context groups (petals when metadata cannot separate mentions)", () => {
  it("cluster every mention deterministically from its text alone, into a few readable petals", () => {
    for (const id of ids) {
      const planCase = cases[id];
      const first = contextGroups(planCase, () => null);
      expect(first.source).toBe("words");
      expect([...first.groupOf.keys()].sort()).toEqual(planCase.occurrences.map((item) => item.id).sort());
      const groups = new Set([...first.groupOf.values()].map((group) => group.value));
      expect(groups.size).toBeLessThanOrEqual(clusterCount(planCase.occurrences.length));
      if (planCase.occurrences.length >= 8) expect(groups.size).toBeGreaterThanOrEqual(2);
      expect(contextGroups(relabelled(planCase), () => null).groupOf).toEqual(first.groupOf);
      for (const group of first.groupOf.values()) expect(group.label).not.toBe("");
    }
  });

  it("use the context map's positions when every mention has one", () => {
    const planCase = cases["world-cup"];
    const map = new Map(planCase.occurrences.map((item, index) => [item.id, [index < 10 ? 0 : 1, index % 3 * 0.01] as [number, number]]));
    const groups = contextGroups(planCase, (id) => map.get(id) ?? null);
    expect(groups.source).toBe("map");
    // Two far-apart regions of the map never share a petal.
    const side = (id: string) => map.get(id)![0];
    for (const value of new Set([...groups.groupOf.values()].map((group) => group.value)))
      expect(new Set(planCase.occurrences.filter((item) => groups.groupOf.get(item.id)!.value === value).map((item) => side(item.id))).size).toBe(1);
  });
});
