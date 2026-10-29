import { describe, expect, it } from "vitest";
import { bundleThreads, naturalBreaks, storylinePath, type BundleItem, type LayerSpec } from "./threadBundles";

const layers: LayerSpec[] = [{ kind: "free" }, { kind: "fixed", order: ["low", "mid", "high"] }, { kind: "fixed", order: ["keep", "review", "change"] }, { kind: "fixed", order: ["excluded", "undecided", "included"] }];
const item = (id: string, keys: string[]): BundleItem => ({ id, keys });

function population(): BundleItem[] {
  const contexts = ["A", "B", "C"];
  return Array.from({ length: 60 }, (_, index) => {
    const value = (index * 37) % 100 / 100;
    const cluster = value >= 0.7 ? "high" : value <= 0.2 ? "low" : "mid";
    const machine = cluster === "high" ? "change" : cluster === "low" ? "keep" : "review";
    const human = index % 7 === 0 ? "included" : index % 11 === 0 ? "excluded" : "undecided";
    return item(`n${index}`, [contexts[index % 3], cluster, machine, human]);
  });
}

describe("natural breaks", () => {
  it("finds the obvious clusters and returns indices in ascending value order", () => {
    const values = [0.91, 0.1, 0.12, 0.93, 0.5, 0.11, 0.52, 0.92, 0.51];
    const clusters = naturalBreaks(values, { maxClusters: 4, fit: 0.9 });
    expect(clusters.map(indices => indices.map(i => values[i]))).toEqual([[0.1, 0.11, 0.12], [0.5, 0.51, 0.52], [0.91, 0.92, 0.93]]);
  });

  it("uses one cluster for a narrow spread, equal values, or too few values to split", () => {
    expect(naturalBreaks([0.95, 0.951, 0.952], { minSpan: 0.01 })).toHaveLength(1);
    expect(naturalBreaks([0.5, 0.5, 0.5, 0.5])).toHaveLength(1);
    // Two values always "fit" as two clusters; a minimum size of two keeps them together.
    expect(naturalBreaks([0.91, 0.92], { minSize: 2 })).toHaveLength(1);
    expect(naturalBreaks([])).toEqual([]);
  });

  it("never splits between equal values and keeps every cluster at least minSize", () => {
    const values = [0.2, 0.2, 0.2, 0.21, 0.9, 0.9, 0.91, 0.5];
    const clusters = naturalBreaks(values, { maxClusters: 3, fit: 0.99, minSize: 2 });
    expect(clusters.flat().sort()).toEqual(values.map((_, index) => index).sort());
    for (const cluster of clusters) expect(cluster.length).toBeGreaterThanOrEqual(2);
    const ofValue = (v: number) => clusters.findIndex(cluster => cluster.some(i => values[i] === v));
    expect(new Set(values.filter(v => v === 0.2).map(ofValue)).size).toBe(1);
  });
});

describe("storyline bundling", () => {
  it("puts every occurrence in exactly one bundle and one block per row", () => {
    const items = population();
    const layout = bundleThreads(items, layers, { left: 10, right: 290 });
    const ids = layout.bundles.flatMap(bundle => bundle.ids);
    expect(ids).toHaveLength(items.length);
    expect(new Set(ids).size).toBe(items.length);
    expect(layout.bundles.length).toBeLessThan(items.length);
    expect([...layout.lineX.keys()].sort()).toEqual(items.map(entry => entry.id).sort());
    for (const blocks of layout.blocks) expect(blocks.flatMap(block => block.ids).sort()).toEqual(items.map(entry => entry.id).sort());
  });

  it("justifies every row across the full width, keeping fixed rows in order", () => {
    const layout = bundleThreads(population(), layers, { left: 10, right: 290, minGap: 6 });
    for (const blocks of layout.blocks) {
      expect(blocks[0].x).toBeCloseTo(10, 9);
      expect(blocks[blocks.length - 1].x + blocks[blocks.length - 1].w).toBeCloseTo(290, 9);
      for (let index = 1; index < blocks.length; index += 1) expect(blocks[index].x).toBeGreaterThanOrEqual(blocks[index - 1].x + blocks[index - 1].w + 6 - 1e-9);
    }
    expect(layout.blocks[2].map(block => block.key)).toEqual(["keep", "review", "change"]);
  });

  it("keeps each occurrence's line inside its block and adjacent to its bundle", () => {
    const layout = bundleThreads(population(), layers, { left: 10, right: 290 });
    layout.blocks.forEach((blocks, row) => {
      for (const block of blocks) for (const id of block.ids) {
        const x = layout.lineX.get(id)![row];
        expect(x).toBeGreaterThan(block.x);
        expect(x).toBeLessThan(block.x + block.w);
      }
    });
    for (const bundle of layout.bundles) {
      const xs = bundle.ids.map(id => layout.lineX.get(id)![0]).sort((a, b) => a - b);
      for (let index = 1; index < xs.length; index += 1) expect(xs[index] - xs[index - 1]).toBeCloseTo(layout.unit, 9);
    }
  });

  it("merges adjacent rows that group the occurrences identically, sharing positions", () => {
    const layout = bundleThreads(population(), layers, { left: 10, right: 290 });
    // Cluster and machine proposal agree everywhere in this population, so they form one run.
    expect(layout.runs).toEqual([[0, 0], [1, 2], [3, 3]]);
    for (const bundle of layout.bundles) expect(bundle.x[1]).toBe(bundle.x[2]);
  });

  it("orders a merged run by its fixed row", () => {
    // Layout and cluster group these identically, so they merge; the cluster's low → high order wins.
    const items = [...["a", "b", "c"].map(id => item(id, ["Z", "high", "change", "undecided"])), ...["d", "e", "f"].map(id => item(id, ["Y", "low", "keep", "undecided"]))];
    const layout = bundleThreads(items, [{ kind: "free", order: ["Z", "Y"] }, layers[1], layers[2], layers[3]], { left: 10, right: 290 });
    expect(layout.crossings).toBe(0);
    expect(layout.blocks[0].map(block => block.key)).toEqual(["Y", "Z"]);
  });

  it("escapes a barycentre local minimum by swapping neighbouring free blocks", () => {
    // Seen in MAmmoTab: layout D holds one Review occurrence among its Change ones. Sweeps alone
    // keep C before D, so D's Review line crosses all of C; the swap refinement removes it.
    const items = [
      ...Array.from({ length: 4 }, (_, index) => item(`e${index}`, ["E", "high", "review", "undecided"])),
      item("d-review", ["D", "high", "review", "undecided"]),
      ...Array.from({ length: 5 }, (_, index) => item(`d${index}`, ["D", "high", "change", "undecided"])),
      ...Array.from({ length: 4 }, (_, index) => item(`c${index}`, ["C", "high", "change", "undecided"])),
    ];
    const layout = bundleThreads(items, [{ kind: "free", order: ["E", "C", "D"] }, layers[1], layers[2], layers[3]], { left: 10, right: 290 });
    expect(layout.crossings).toBe(0);
    expect(layout.blocks[0].map(block => block.key)).toEqual(["E", "D", "C"]);
  });

  it("is deterministic", () => {
    expect(bundleThreads(population(), layers, { left: 10, right: 290 })).toEqual(bundleThreads(population(), layers, { left: 10, right: 290 }));
  });

  it("routes a line straight through each row and curves only between rows", () => {
    expect(storylinePath([10, 10, 30], [0, 40, 80], [20, 60, 100])).toBe("M10,0 L10,20 L10,40 L10,60 C10,70 30,70 30,80 L30,100");
    // Left → right flows swap the axes: the same route, drawn horizontally.
    expect(storylinePath([10, 10, 30], [0, 40, 80], [20, 60, 100], true)).toBe("M0,10 L20,10 L40,10 L60,10 C70,10 70,30 80,30 L100,30");
  });
});
