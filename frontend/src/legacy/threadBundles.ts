/**
 * Storyline layout for the decision threads, after T-Foresight's Worker Flowline (Fig. 4-C2) and
 * StoryFlow (Liu et al. 2013). Every occurrence stays one line. On each row (axis) occurrences are
 * grouped into blocks, and occurrences that share a block on every row form a bundle of adjacent
 * lines. Adjacent rows that group occurrences identically merge into one tall block. Block and line
 * order are chosen by barycentre sweeps and adjacent swaps to minimise crossings, and every row is
 * justified across the full width. Pure geometry: nothing here changes a proposal or a decision,
 * and identities are path signatures and case ids, never screen positions.
 */

export type BundleItem = { id: string; keys: string[] };

/** A row's blocks keep a semantic `fixed` order, or a `free` order chosen to reduce crossings. */
export type LayerSpec = { kind: "fixed"; order: string[] } | { kind: "free"; order?: string[] };

export type Bundle = { key: string; keys: string[]; ids: string[]; x: number[]; w: number };
export type Block = { key: string; layer: number; run: number; ids: string[]; bundles: string[]; x: number; w: number };
export type BundleLayout = {
  bundles: Bundle[];
  blocks: Block[][];
  /** Inclusive [first, last] row of each merged run, top to bottom. */
  runs: Array<[number, number]>;
  /** Width given to one occurrence's line. */
  unit: number;
  /** Line crossings (pairs of occurrences) between consecutive rows. */
  crossings: number;
  /** Each occurrence's line position on every row. */
  lineX: Map<string, number[]>;
};

type Options = { left: number; right: number; minGap?: number; pad?: number; sweeps?: number };
type RunBlock = { key: string; bundles: number[] };

/**
 * Natural breaks (optimal 1-D k-means, Jenks): splits `values` into the fewest contiguous clusters
 * whose goodness of variance fit reaches `fit`, at most `maxClusters`, each of at least `minSize`
 * values. Equal values never split, and a spread narrower than `minSpan` stays one cluster. Returns input indices per cluster, in
 * ascending value order.
 */
export function naturalBreaks(values: number[], { maxClusters = 3, fit = 0.8, minSpan = 0, minSize = 2 } = {}): number[][] {
  const order = values.map((_, index) => index).sort((a, b) => values[a] - values[b] || a - b);
  const sorted = order.map(index => values[index]);
  const n = sorted.length;
  if (n === 0) return [];
  if (n === 1 || sorted[n - 1] - sorted[0] <= minSpan) return [order];
  const s1 = [0], s2 = [0];
  sorted.forEach(value => { s1.push(s1[s1.length - 1] + value); s2.push(s2[s2.length - 1] + value * value); });
  // Sum of squared deviations of sorted[i..j] (inclusive).
  const cost = (i: number, j: number) => { const sum = s1[j + 1] - s1[i], count = j - i + 1; return Math.max(0, s2[j + 1] - s2[i] - (sum * sum) / count); };
  const total = cost(0, n - 1);
  const limit = Math.min(maxClusters, new Set(sorted).size, Math.floor(n / Math.max(1, minSize)));
  // best[k][j]: lowest cost of sorted[0..j] in k + 1 clusters; start[k][j]: where the last begins.
  const best: number[][] = [sorted.map((_, j) => (j + 1 >= minSize ? cost(0, j) : Infinity))];
  const start: number[][] = [sorted.map(() => 0)];
  let chosen = 0;
  for (let k = 1; k < limit && total > 0 && 1 - best[k - 1][n - 1] / total < fit; k += 1) {
    best.push(new Array<number>(n).fill(Infinity));
    start.push(new Array<number>(n).fill(0));
    for (let j = k; j < n; j += 1) for (let i = k; i <= j - minSize + 1; i += 1) {
      if (sorted[i - 1] === sorted[i] || !Number.isFinite(best[k - 1][i - 1])) continue;
      const candidate = best[k - 1][i - 1] + cost(i, j);
      if (candidate < best[k][j]) { best[k][j] = candidate; start[k][j] = i; }
    }
    if (!Number.isFinite(best[k][n - 1])) { best.pop(); start.pop(); break; }
    chosen = k;
  }
  const clusters: number[][] = [];
  let end = n - 1;
  for (let k = chosen; k >= 0; k -= 1) {
    const from = k === 0 ? 0 : start[k][end];
    clusters.unshift(order.slice(from, end + 1));
    end = from - 1;
  }
  return clusters;
}

export function bundleThreads(items: BundleItem[], layers: LayerSpec[], options: Options): BundleLayout {
  const { left, right, minGap = 6, pad = 2, sweeps = 6 } = options;
  const depth = layers.length, span = right - left;

  // 1. Bundles: one per distinct path, members in the caller's order.
  const byPath = new Map<string, { keys: string[]; ids: string[] }>();
  for (const item of items) {
    const key = item.keys.join("␟");
    const bundle = byPath.get(key) ?? { keys: item.keys, ids: [] };
    bundle.ids.push(item.id);
    byPath.set(key, bundle);
  }
  const paths = [...byPath.entries()].map(([key, bundle]) => ({ key, ...bundle }));
  const count = paths.map(path => path.ids.length);
  const total = items.length;

  // 2. Partitions per row, and runs of adjacent rows that group the bundles identically.
  const partitions = layers.map((_, layer) => {
    const blocks = new Map<string, number[]>();
    paths.forEach((path, index) => { const key = path.keys[layer]; blocks.set(key, [...(blocks.get(key) ?? []), index]); });
    return blocks;
  });
  const signature = (blocks: Map<string, number[]>) => [...blocks.values()].map(members => members.join(",")).sort().join("|");
  const runs: Array<[number, number]> = [];
  for (let layer = 0; layer < depth; layer += 1) {
    const last = runs[runs.length - 1];
    if (last && signature(partitions[last[1]]) === signature(partitions[layer])) last[1] = layer;
    else runs.push([layer, layer]);
  }
  // A merged run keeps the semantic order of its first fixed row, so merging never reorders one.
  const lead = runs.map(([first, last]) => {
    for (let layer = first; layer <= last; layer += 1) if (layers[layer].kind === "fixed") return layer;
    return first;
  });

  // One pitch for every row, sized so the row with the most blocks fills the width at minimum gap;
  // every other row is justified across the same width with wider gaps.
  const widest = Math.max(1, ...partitions.map(blocks => blocks.size));
  const unit = total ? Math.max(0.3, (span - minGap * (widest - 1) - 2 * pad * widest) / total) : 0;

  // 3. Initial order: the semantic order, or the caller's order for free rows.
  const firstSeen = new Map<string, number>();
  items.forEach((item, index) => { const key = item.keys.join("␟"); if (!firstSeen.has(key)) firstSeen.set(key, index); });
  let runBlocks: RunBlock[][] = lead.map(layer => {
    const spec = layers[layer];
    const blocks = [...partitions[layer].entries()].map(([key, members]) => ({ key, bundles: [...members].sort((a, b) => firstSeen.get(paths[a].key)! - firstSeen.get(paths[b].key)!) }));
    const order = spec.order ?? [];
    const rank = (key: string) => { const index = order.indexOf(key); return index < 0 ? order.length : index; };
    return blocks.sort((a, b) => rank(a.key) - rank(b.key) || a.key.localeCompare(b.key));
  });

  // Justified placement: blocks left to right with equal gaps spanning [left, right]; a lone
  // block spans the whole width with its lines centred.
  const sizeOf = (block: RunBlock) => block.bundles.reduce((sum, member) => sum + count[member], 0) * unit;
  const placed = (run: number) => {
    const blocks = runBlocks[run];
    const widths = blocks.map(block => sizeOf(block) + 2 * pad);
    const slack = span - widths.reduce((sum, w) => sum + w, 0);
    const gap = blocks.length > 1 ? slack / (blocks.length - 1) : 0;
    let cursor = left;
    return blocks.map((block, index) => {
      const lone = blocks.length === 1;
      const x = cursor, w = lone ? span : widths[index];
      cursor += w + gap;
      return { x, w, inset: lone ? (span - sizeOf(block)) / 2 : pad };
    });
  };
  const centres = runBlocks.map(() => new Array<number>(paths.length).fill(left));
  const place = (run: number) => {
    placed(run).forEach(({ x, inset }, index) => {
      let cursor = x + inset;
      for (const member of runBlocks[run][index].bundles) { const w = count[member] * unit; centres[run][member] = cursor + w / 2; cursor += w; }
    });
  };
  runBlocks.forEach((_, run) => place(run));

  const crossingsOf = () => {
    let crossings = 0;
    for (let run = 0; run + 1 < runBlocks.length; run += 1) {
      const a = centres[run], b = centres[run + 1];
      for (let i = 0; i < paths.length; i += 1) for (let j = i + 1; j < paths.length; j += 1) if ((a[i] - a[j]) * (b[i] - b[j]) < 0) crossings += count[i] * count[j];
    }
    return crossings;
  };
  const wiggle = () => {
    let sum = 0;
    for (let run = 0; run + 1 < runBlocks.length; run += 1) paths.forEach((_, index) => { sum += count[index] * Math.abs(centres[run][index] - centres[run + 1][index]); });
    return sum;
  };
  const snapshot = () => runBlocks.map(blocks => blocks.map(block => ({ ...block, bundles: [...block.bundles] })));
  const restore = (blocks: RunBlock[][]) => { runBlocks = blocks.map(run => run.map(block => ({ ...block, bundles: [...block.bundles] }))); runBlocks.forEach((_, run) => place(run)); };
  let best = { crossings: crossingsOf(), wiggle: wiggle(), blocks: snapshot() };
  const better = (crossings: number, wiggles: number) => crossings < best.crossings || (crossings === best.crossings && wiggles < best.wiggle - 1e-6);
  const keepIfBetter = () => { const crossings = crossingsOf(), wiggles = wiggle(); if (better(crossings, wiggles)) { best = { crossings, wiggle: wiggles, blocks: snapshot() }; return true; } return false; };

  // 4. Barycentre sweeps: order the bundles in each block (and the blocks of free rows) by where
  //    they sit on the neighbouring row, re-place, and keep the best layout seen.
  const reorder = (run: number, from: number[], locked: number) => {
    for (const block of runBlocks[run]) {
      const position = new Map(block.bundles.map((member, index) => [member, index]));
      block.bundles.sort((a, b) => from[a] - from[b] || position.get(a)! - position.get(b)!);
    }
    if (layers[lead[run]].kind === "free" && run !== locked) {
      const mean = (block: RunBlock) => block.bundles.reduce((sum, member) => sum + count[member] * from[member], 0) / block.bundles.reduce((sum, member) => sum + count[member], 0);
      const position = new Map(runBlocks[run].map((block, index) => [block, index]));
      runBlocks[run].sort((a, b) => mean(a) - mean(b) || position.get(a)! - position.get(b)!);
    }
    place(run);
  };
  const sweep = (locked = -1) => {
    for (let run = 1; run < runBlocks.length; run += 1) reorder(run, centres[run - 1], locked);
    for (let run = runBlocks.length - 2; run >= 0; run -= 1) reorder(run, centres[run + 1], locked);
  };
  for (let pass = 0; pass < sweeps && runBlocks.length > 1; pass += 1) { sweep(); keepIfBetter(); }
  restore(best.blocks);
  // Sweeps settle in local minima, so refine free rows by adjacent swaps: swap two neighbouring
  // blocks, let the other rows re-sweep around the locked order, and keep it only if better.
  for (let pass = 0; pass < 3 && best.crossings > 0; pass += 1) {
    let improved = false;
    lead.forEach((layer, run) => {
      if (layers[layer].kind !== "free") return;
      for (let index = 0; index + 1 < runBlocks[run].length; index += 1) {
        const blocks = runBlocks[run];
        [blocks[index], blocks[index + 1]] = [blocks[index + 1], blocks[index]];
        place(run);
        sweep(run); sweep(run);
        if (keepIfBetter()) improved = true; else restore(best.blocks);
      }
    });
    if (!improved) break;
  }
  restore(best.blocks);

  // 5. Expand runs back to rows: every row in a run shares its positions.
  const runOf = new Array<number>(depth);
  runs.forEach(([first, last], run) => { for (let layer = first; layer <= last; layer += 1) runOf[layer] = run; });
  const bundles: Bundle[] = paths.map((path, index) => ({ key: path.key, keys: path.keys, ids: path.ids, w: count[index] * unit, x: layers.map((_, layer) => centres[runOf[layer]][index]) }));
  const geometry = runBlocks.map((_, run) => placed(run));
  const blocks: Block[][] = layers.map((_, layer) => {
    const run = runOf[layer];
    return runBlocks[run].map((block, index) => ({
      key: paths[block.bundles[0]].keys[layer], layer, run, x: geometry[run][index].x, w: geometry[run][index].w,
      bundles: block.bundles.map(member => paths[member].key), ids: block.bundles.flatMap(member => paths[member].ids),
    }));
  });
  const lineX = new Map<string, number[]>();
  for (const bundle of bundles) bundle.ids.forEach((id, index) => lineX.set(id, bundle.x.map(x => x - bundle.w / 2 + (index + 0.5) * unit)));
  return { bundles, blocks, runs, unit, crossings: best.crossings, lineX };
}

/**
 * A storyline route: straight through each row's block between `rowStart` and `rowEnd` (along the
 * flow), then an S-curve across the gap to the next row. `positions` are each row's cross-flow
 * coordinate. Vertical flows emit (position, along) points; horizontal flows (left → right)
 * emit (along, position).
 */
export function storylinePath(positions: number[], rowStart: number[], rowEnd: number[], horizontal = false) {
  const pt = (across: number, along: number) => (horizontal ? `${along},${across}` : `${across},${along}`);
  let d = `M${pt(positions[0], rowStart[0])} L${pt(positions[0], rowEnd[0])}`;
  for (let row = 1; row < positions.length; row += 1) {
    const from = rowEnd[row - 1], to = rowStart[row], mid = (from + to) / 2;
    d += positions[row] === positions[row - 1] ? ` L${pt(positions[row], to)}` : ` C${pt(positions[row - 1], mid)} ${pt(positions[row], mid)} ${pt(positions[row], to)}`;
    d += ` L${pt(positions[row], rowEnd[row])}`;
  }
  return d;
}
