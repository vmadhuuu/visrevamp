import { describe, expect, it } from "vitest";
import { groupingOptions, groupOf } from "../../../governance/model";
import type { PlanCase } from "../../../types";
import { bridgedCases, cases } from "../../../test/referencePlanFixtures";
import { consequenceLayout, contextDistance, overlayItems } from "./consequenceLayout";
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

describe("consequence field layout", () => {
  it("is a pure function of context: identical for any plan or selection, and blind to reference labels", () => {
    for (const id of ids) {
      const first = consequenceLayout(overlayItems(cases[id], bridgedCases(id)), size);
      const again = consequenceLayout(overlayItems(cases[id], bridgedCases(id)), size);
      const scrambled = consequenceLayout(overlayItems(relabelled(cases[id]), bridgedCases(id)), size);
      expect(positions(again)).toEqual(positions(first));
      expect(positions(scrambled)).toEqual(positions(first));
    }
  });

  it("groups occurrences into one petal per source document, never by outcome", () => {
    const osce = overlayItems(cases.osce, bridgedCases("osce"));
    const wall = overlayItems(cases["wall-street"], bridgedCases("wall-street"));
    expect(consequenceLayout(osce, size).rows).toHaveLength(3);
    expect(consequenceLayout(wall, size).rows).toHaveLength(4);
    expect(osce).toHaveLength(11);
    expect(wall).toHaveLength(10);
  });

  it("keeps every occurrence inside its petal, fills petals ring by ring from the hub, most typical context first", () => {
    for (const id of ids) {
      const options = groupingOptions(cases[id]);
      const grouping = options[options.length - 1];
      const items = overlayItems(cases[id], bridgedCases(id), (occurrence) => groupOf(grouping, occurrence), grouping.label);
      const layout = consequenceLayout(items, size);
      const pole = layout.radialPole;
      const distance = new Map(items.map((item) => [item.caseId, item.distance]));
      expect(layout.placed).toHaveLength(items.length);
      for (const item of layout.placed) {
        const sector = layout.sectors.get(layout.rows[item.row].key)!;
        const angle = (Math.atan2(item.x - pole.x, -(item.y - pole.y)) + 2 * Math.PI) % (2 * Math.PI);
        expect(angle).toBeGreaterThanOrEqual(sector.start - 1e-6);
        expect(angle).toBeLessThanOrEqual(sector.end + 1e-6);
        expect(Math.hypot(item.x - pole.x, item.y - pole.y)).toBeGreaterThan(layout.hub); // the hub stays clear
      }
      layout.rows.forEach((row, index) => {
        const members = layout.placed.filter((item) => item.row === index);
        const radii = members.map((item) => Math.round(Math.hypot(item.x - pole.x, item.y - pole.y) * 100) / 100);
        const order = members.map((item) => distance.get(item.node.case_id)!);
        // Inner rings hold the more typical mentions: ring radius never decreases as typicality falls.
        for (let i = 1; i < members.length; i += 1) {
          expect(radii[i]).toBeGreaterThanOrEqual(radii[i - 1] - 0.02);
          expect(order[i]).toBeGreaterThanOrEqual(order[i - 1] - 1e-9);
        }
      });
    }
  });

  it("packs a single large group into a filled disc of rings, not one empty rim", () => {
    const items = overlayItems(cases.england, bridgedCases("england"), () => ({ value: "all", label: "all" }), "Context");
    const layout = consequenceLayout(items, size);
    const rings = new Set(layout.placed.map((item) => Math.round(item.exactRadius!)));
    expect(rings.size).toBeGreaterThan(1);
    expect(Math.min(...rings)).toBeLessThan(layout.hub + 30);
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
