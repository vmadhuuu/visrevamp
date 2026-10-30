import { describe, expect, it } from "vitest";
import type { PlanCase } from "../../../types";
import { bridgedCases, cases } from "../../../test/referencePlanFixtures";
import { consequenceLayout, contextDistance, overlayItems } from "./consequenceLayout";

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
    })),
  };
}

describe("consequence overlay layout", () => {
  it("is a pure function of context and focus: identical for any plan, and blind to reference labels", () => {
    for (const id of ["osce", "wall-street"] as const) {
      const focus = cases[id].occurrences[0].id;
      const items = overlayItems(cases[id], bridgedCases(id), focus);
      const first = consequenceLayout(items, `reference-plan:${focus}`, size);
      const again = consequenceLayout(overlayItems(cases[id], bridgedCases(id), focus), `reference-plan:${focus}`, size);
      const scrambled = consequenceLayout(overlayItems(relabelled(cases[id]), bridgedCases(id), focus), `reference-plan:${focus}`, size);
      expect(positions(again)).toEqual(positions(first));
      expect(positions(scrambled)).toEqual(positions(first));
    }
  });

  it("groups occurrences into one petal per source document, never by outcome", () => {
    const osce = overlayItems(cases.osce, bridgedCases("osce"), null);
    const wall = overlayItems(cases["wall-street"], bridgedCases("wall-street"), null);
    expect(consequenceLayout(osce, null, size).rows).toHaveLength(3);
    expect(consequenceLayout(wall, null, size).rows).toHaveLength(4);
    expect(osce).toHaveLength(11);
    expect(wall).toHaveLength(10);
  });

  it("puts the focus on the pole and keeps every other occurrence inside its own petal", () => {
    const focus = "aida:1008:0";
    const items = overlayItems(cases["wall-street"], bridgedCases("wall-street"), focus);
    const layout = consequenceLayout(items, `reference-plan:${focus}`, size);
    const pole = layout.radialPole!;
    const focused = layout.placed.find((item) => item.node.case_id === `reference-plan:${focus}`)!;
    expect(Math.hypot(focused.x - pole.x, focused.y - pole.y)).toBeLessThan(1);
    for (const item of layout.placed) {
      if (item.teacher) continue;
      const sector = layout.sectors.get(layout.rows[item.row].key)!;
      const angle = (Math.atan2(item.x - pole.x, -(item.y - pole.y)) + 2 * Math.PI) % (2 * Math.PI);
      expect(angle).toBeGreaterThanOrEqual(sector.start - 1e-6);
      expect(angle).toBeLessThanOrEqual(sector.end + 1e-6);
    }
  });

  it("measures context distance as token Jaccard", () => {
    expect(contextDistance("shares on Wall Street fell", "shares on Wall Street fell")).toBe(0);
    expect(contextDistance("a b", "c d")).toBe(1);
    expect(contextDistance("a b c", "a b d")).toBeCloseTo(0.5);
  });
});
