import { describe, expect, it } from "vitest";
import { layoutFlow, OTHER_SOURCES, OTHER_TARGETS, withCount, wrapWords, type FlowColumn, type FlowItem } from "./flowModel";

const step = (key: string) => ({ key, label: key, color: "#6250d6", hollow: false });
const item = (id: string, keys: string[], change: FlowItem["change"] = null): FlowItem => ({ id, steps: keys.map(step), change });

describe("repair flow layout", () => {
  it("two columns: accounts for every occurrence exactly once, with equal ribbon widths at both ends and changed occurrences apart", () => {
    const items = [item("a", ["s1", "target:x"]), item("b", ["s1", "target:x"], "entity"), item("c", ["s2", "target:y"]), item("d", ["s2", "target:x"], "scope")];
    const flow = layoutFlow(items, { height: 120 });
    expect(flow.total).toBe(4);
    expect(flow.columns).toHaveLength(2);
    expect(flow.ribbons.flatMap((r) => r.ids).sort()).toEqual(["a", "b", "c", "d"]);
    for (const ribbon of flow.ribbons) expect(ribbon.sy1 - ribbon.sy0).toBeCloseTo(ribbon.ty1 - ribbon.ty0, 6);
    // s1 → x is two ribbons: unchanged (a) and an entity change (b); a scope-only change stays in its unchanged ribbon.
    expect(flow.ribbons.filter((r) => r.source === "s1" && r.target === "target:x").map((r) => [r.ids.join(), r.changed])).toEqual([["a", false], ["b", true]]);
    expect(flow.ribbons.find((r) => r.ids.includes("d"))!.changed).toBe(false);
    for (const node of flow.columns.flat()) expect(node.y1 - node.y0).toBeCloseTo(node.ids.length * flow.unit, 6);
  });

  it("four columns: every segment holds every occurrence once; a change can be followed from its context to its result", () => {
    const items = [
      item("a", ["s1", "target:nil", "outcome:changed", "target:people"], "entity"),
      item("b", ["s2", "target:nil", "outcome:changed", "target:people"], "entity"),
      item("c", ["s1", "target:nil", "outcome:held", "target:nil"]),
      item("d", ["s2", "target:people", "outcome:already", "target:people"]),
    ];
    const columns: FlowColumn[] = [{ cap: 7, folded: "smaller groups", order: "size" }, { cap: 7, folded: "other entities", order: "size" },
      { cap: Infinity, folded: "other outcomes", order: "flow" }, { cap: 7, folded: "other entities", order: "flow" }];
    const flow = layoutFlow(items, { height: 200, columns });
    expect(flow.columns.map((list) => list.reduce((sum, node) => sum + node.ids.length, 0))).toEqual([4, 4, 4, 4]);
    for (let column = 0; column < 3; column += 1) {
      const ids = flow.ribbons.filter((r) => r.column === column).flatMap((r) => r.ids);
      expect(ids.sort()).toEqual(["a", "b", "c", "d"]);
    }
    // a and b are saturated in every segment; c and d never are.
    for (const ribbon of flow.ribbons) expect(ribbon.changed).toBe(ribbon.ids.every((id) => id === "a" || id === "b"));
    // Ribbons leave and enter each node exactly within it, without overlap.
    for (const node of flow.columns.flat()) {
      const out = flow.ribbons.filter((r) => r.column === node.column && r.source === node.key);
      if (out.length) expect(out.reduce((sum, r) => sum + (r.sy1 - r.sy0), 0)).toBeCloseTo(node.y1 - node.y0, 6);
      const into = flow.ribbons.filter((r) => r.column + 1 === node.column && r.target === node.key);
      if (into.length) expect(into.reduce((sum, r) => sum + (r.ty1 - r.ty0), 0)).toBeCloseTo(node.y1 - node.y0, 6);
    }
    // Outcomes sit beside the entities that feed them: the repair (from NIL) above "already" (from people).
    const outcomes = flow.columns[2].map((node) => node.key);
    expect(outcomes.indexOf("outcome:changed")).toBeLessThan(outcomes.indexOf("outcome:already"));
  });

  it("folds many groups into one labelled node per column without losing occurrence ids; status and outcome nodes are never folded", () => {
    const items = Array.from({ length: 30 }, (_, i) => item(`o${i}`, [`s${i % 10}`, i < 2 ? "status:unresolved" : `target:e${i % 12}`, `outcome:k${i % 9}`]));
    const flow = layoutFlow(items, { height: 260, columns: [{ cap: 7, folded: "groups", order: "size" }, { cap: 7, folded: "other entities", order: "size" }, { cap: 3, folded: "x", order: "flow" }] });
    expect(flow.sources).toHaveLength(7);
    const other = flow.sources.find((n) => n.key === OTHER_SOURCES)!;
    expect(other.label).toBe(`+${other.folds} groups`);
    expect(other.help).toMatch(/^\d+ groups folded together: s\d/); // the folded names are one hover away
    expect(flow.columns[1].find((n) => n.key === "status:unresolved")).toBeDefined();
    const folded = flow.columns[1].find((n) => n.key === OTHER_TARGETS)!;
    expect(folded.label).toMatch(/^\+\d+ other entities$/);
    expect(flow.columns[1][flow.columns[1].length - 1].key).toBe(OTHER_TARGETS);
    expect(flow.columns[2]).toHaveLength(9); // outcome nodes are pinned
    expect(flow.columns.flat().reduce((sum, n) => sum + n.ids.length, 0)).toBe(90);
    expect(new Set(flow.ribbons.flatMap((r) => r.ids)).size).toBe(30);
  });
});

describe("flow labels", () => {
  it("wrap words onto at most three lines and keep the count on the last line or its own", () => {
    expect(wrapWords("England national football team", 60)).toEqual(["England", "national", "football…"]);
    expect(wrapWords("science", 80)).toEqual(["science"]);
    expect(withCount("science", 14, 80)).toEqual({ lines: ["science"], count: "14", own: false });
    expect(withCount("Held back in context", 11, 70).own).toBe(false);
    const long = withCount("Convention does not apply", 4, 60);
    expect(long.lines.length + (long.own ? 1 : 0)).toBeLessThanOrEqual(4);
    expect(long.count).toBe("4");
  });
});
