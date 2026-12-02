// ── flowModel.ts ──────────────────────────────────────────────────────────────────────────────
/**
 * The repair flow under View 4's field: each occurrence's path through a few columns, left to right: its source-context
 * group (the dataset adapter's selected grouping), its current entity, what the shown plan (A or B) does with it, and
 * the entity it ends with. Before anything is proposed only the first two columns exist.
 * Pure. Every node and ribbon is an exact set of occurrence ids; a width is a count, never a score. Groups beyond a
 * column's cap fold into one explicitly labelled node ("+5 groups", "+12 other entities"; the folded names are its hover text) that still carries
 * every occurrence id. Status and outcome nodes are never folded.
 */

export type FlowChange = "entity" | "scope" | null;

/** Where an occurrence sits in one column. */
export type FlowStep = {
  key: string;
  label: string;
  /** The entity's colour on the field, an outcome's colour, or neutral grey for a context group. */
  color: string;
  /** No entity: NIL, missing, unresolved or conflicting (drawn hollow). */
  hollow: boolean;
  /** What the node means, in a sentence (its hover text). */
  help?: string;
};

/** One occurrence: its step in every column, and how A and B differ for it. */
export type FlowItem = {
  id: string;
  steps: FlowStep[];
  /** "entity": the annotation differs between A and B (a repair added, withdrawn or retargeted); "scope": only the
   * outcome differs (held back, conflict, unresolved, out of scope); null: the same in both. */
  change: FlowChange;
};

export type FlowNode = {
  key: string;
  label: string;
  column: number;
  ids: string[];
  /** How many groups this node folds together (1 for an ordinary group). */
  folds: number;
  color: string;
  hollow: boolean;
  help?: string;
  y0: number;
  y1: number;
};

/** A band between column `column` and the next: one (source node, target node, changed) triple. */
export type FlowRibbon = {
  key: string;
  column: number;
  source: string;
  target: string;
  ids: string[];
  changed: boolean;
  sy0: number;
  sy1: number;
  ty0: number;
  ty1: number;
};

/** How a column is folded and ordered: the largest groups first ("size"), or beside the groups that feed them ("flow"). */
export type FlowColumn = { cap: number; folded: string; order: "size" | "flow" };

export const OTHER_SOURCES = "__other_sources__";
export const OTHER_TARGETS = "__other_targets__";
const OTHER_COLOR = "#a9a8a1";
const UNFOLDED = (key: string) => key.startsWith("status:") || key.startsWith("outcome:");
const otherKey = (column: number) => (column === 0 ? OTHER_SOURCES : OTHER_TARGETS);
const isOther = (key: string) => key === OTHER_SOURCES || key === OTHER_TARGETS;

/** Context groups (largest first, folded beyond 7), then entity columns (folded beyond 7); outcome columns follow their feeders. */
export const defaultColumns = (count: number): FlowColumn[] => Array.from({ length: count }, (_, column) =>
  column === 0 ? { cap: 7, folded: "groups", order: "size" } : { cap: 7, folded: "other entities", order: "size" });

/** Keep the largest groups of one column and fold the rest into one labelled node (occurrence ids are kept). */
function fold(items: FlowItem[], column: number, spec: FlowColumn) {
  const sizes = new Map<string, number>();
  for (const item of items) sizes.set(item.steps[column].key, (sizes.get(item.steps[column].key) ?? 0) + 1);
  if (sizes.size <= spec.cap) return { items, folded: 0 };
  const pinned = [...sizes.keys()].filter(UNFOLDED);
  const ranked = [...sizes.entries()].filter(([key]) => !pinned.includes(key)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const keep = new Set([...pinned, ...ranked.slice(0, Math.max(1, spec.cap - 1 - pinned.length)).map(([key]) => key)]);
  const folded = sizes.size - keep.size;
  const names = [...new Set(items.filter((item) => !keep.has(item.steps[column].key)).map((item) => item.steps[column].label))];
  const step: FlowStep = { key: otherKey(column), label: `+${folded} ${spec.folded}`, color: column === 0 ? "#94a3b8" : OTHER_COLOR, hollow: false,
    help: `${folded} ${spec.folded.replace(/^(smaller |other )/, "")} folded together: ${names.slice(0, 8).join(", ")}${names.length > 8 ? ", …" : ""}` };
  return {
    folded,
    items: items.map((item) => (keep.has(item.steps[column].key) ? item : { ...item, steps: item.steps.map((s, i) => (i === column ? step : s)) })),
  };
}

/**
 * Nodes in every column, stacked top-down (folded and status nodes last), sharing one unit (pixels per occurrence) so a
 * ribbon has the same width at both ends and every column the same total height; at each node, ribbons are stacked in
 * the other column's order so they cross as little as possible. Between two nodes, unchanged occurrences and entity
 * changes are separate ribbons, so a change can be followed from its context to its result.
 */
export function layoutFlow(input: FlowItem[], { height, top = 4, bottom = 4, gap = 4, columns }: {
  height: number; top?: number; bottom?: number; gap?: number; columns?: FlowColumn[];
}) {
  const count = Math.max(1, input[0]?.steps.length ?? 2);
  const specs = columns ?? defaultColumns(count);
  let items = input;
  const folds: number[] = [];
  for (let column = 0; column < count; column += 1) { const result = fold(items, column, specs[column] ?? specs[specs.length - 1]); items = result.items; folds.push(result.folded); }

  const nodes: FlowNode[][] = [];
  for (let column = 0; column < count; column += 1) {
    const byKey = new Map<string, FlowNode>();
    for (const item of items) {
      const step = item.steps[column];
      const node = byKey.get(step.key) ?? { key: step.key, label: step.label, column, ids: [], folds: isOther(step.key) ? folds[column] : 1, color: step.color, hollow: step.hollow, help: step.help, y0: 0, y1: 0 };
      node.ids.push(item.id);
      byKey.set(step.key, node);
    }
    const last = (key: string) => (isOther(key) ? 2 : key.startsWith("status:") ? 1 : 0);
    const list = [...byKey.values()];
    const spec = specs[column] ?? specs[specs.length - 1];
    if (spec.order === "flow" && column > 0) {
      // Beside the groups that feed it: the mean position of its occurrences in the previous column.
      const before = new Map(nodes[column - 1].flatMap((node, index) => node.ids.map((id) => [id, index] as const)));
      const centre = (node: FlowNode) => node.ids.reduce((sum, id) => sum + (before.get(id) ?? 0), 0) / node.ids.length;
      list.sort((a, b) => last(a.key) - last(b.key) || centre(a) - centre(b) || b.ids.length - a.ids.length || a.label.localeCompare(b.label));
    } else list.sort((a, b) => last(a.key) - last(b.key) || b.ids.length - a.ids.length || a.label.localeCompare(b.label));
    nodes.push(list);
  }

  const total = Math.max(1, items.length);
  const room = Math.max(10, height - top - bottom);
  const unit = Math.min(...nodes.map((list) => (room - gap * Math.max(0, list.length - 1)) / total));
  for (const list of nodes) {
    const used = total * unit + gap * Math.max(0, list.length - 1);
    let y = top + Math.max(0, (room - used) / 2);
    for (const node of list) { node.y0 = y; node.y1 = y + node.ids.length * unit; y = node.y1 + gap; }
  }

  const ribbons: FlowRibbon[] = [];
  for (let column = 0; column + 1 < count; column += 1) {
    const groups = new Map<string, FlowRibbon>();
    for (const item of items) {
      const changed = item.change === "entity";
      const source = item.steps[column].key, target = item.steps[column + 1].key;
      const key = `${column}|${source}→${target}${changed ? "·changed" : ""}`;
      const ribbon = groups.get(key) ?? { key, column, source, target, ids: [], changed, sy0: 0, sy1: 0, ty0: 0, ty1: 0 };
      ribbon.ids.push(item.id);
      groups.set(key, ribbon);
    }
    const list = [...groups.values()];
    const sourceIndex = new Map(nodes[column].map((node, index) => [node.key, index]));
    const targetIndex = new Map(nodes[column + 1].map((node, index) => [node.key, index]));
    const sourceCursor = new Map(nodes[column].map((node) => [node.key, node.y0]));
    for (const ribbon of [...list].sort((a, b) => targetIndex.get(a.target)! - targetIndex.get(b.target)! || Number(a.changed) - Number(b.changed))) {
      const at = sourceCursor.get(ribbon.source)!;
      ribbon.sy0 = at; ribbon.sy1 = at + ribbon.ids.length * unit;
      sourceCursor.set(ribbon.source, ribbon.sy1);
    }
    const targetCursor = new Map(nodes[column + 1].map((node) => [node.key, node.y0]));
    for (const ribbon of [...list].sort((a, b) => sourceIndex.get(a.source)! - sourceIndex.get(b.source)! || Number(a.changed) - Number(b.changed))) {
      const at = targetCursor.get(ribbon.target)!;
      ribbon.ty0 = at; ribbon.ty1 = at + ribbon.ids.length * unit;
      targetCursor.set(ribbon.target, ribbon.ty1);
    }
    ribbons.push(...list);
  }
  return { columns: nodes, sources: nodes[0], targets: nodes[nodes.length - 1], ribbons, unit, total: items.length };
}

const CHAR = 5.4; // average character width of a 10.5px label
const LINES = 3; // a name wraps onto at most three lines

/** Words wrapped onto at most `max` lines of `room` pixels; the last line ends in an ellipsis when the rest does not fit. */
export function wrapWords(text: string, room: number, max = LINES) {
  const per = Math.max(4, Math.floor(room / CHAR));
  const lines: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const line = lines[lines.length - 1];
    if (line !== undefined && `${line} ${word}`.length <= per) lines[lines.length - 1] = `${line} ${word}`;
    else lines.push(word);
  }
  const kept = lines.length > max ? [...lines.slice(0, max - 1), lines.slice(max - 1).join(" ")] : lines;
  // A cut line ends at a word boundary when it has one.
  const cut = (line: string) => { const head = line.slice(0, per - 1), space = head.lastIndexOf(" "); return `${(space > 2 ? head.slice(0, space) : head).trimEnd()}…`; };
  return kept.map((line, index) => (line.length > per || (index === max - 1 && lines.length > max) ? cut(line) : line));
}

/** A name wrapped like wrapWords, with its count closing the last line (on a line of its own, or shortening the name, when needed). */
export function withCount(name: string, count: number, room: number, max = LINES) {
  const per = Math.max(4, Math.floor(room / CHAR));
  const lines = wrapWords(name, room, max);
  const tail = String(count);
  const last = lines[lines.length - 1];
  if (`${last} ${tail}`.length <= per) return { lines, count: tail, own: false };
  if (lines.length < max) return { lines, count: tail, own: true };
  const cut = Math.max(1, per - tail.length - 2);
  return { lines: [...lines.slice(0, -1), last.length > cut ? `${last.slice(0, cut).trimEnd()}…` : last], count: tail, own: false };
}

/** A ribbon as a filled band between two node columns. */
export function ribbonPath(ribbon: Pick<FlowRibbon, "sy0" | "sy1" | "ty0" | "ty1">, x0: number, x1: number) {
  const xm = (x0 + x1) / 2;
  const f = (n: number) => n.toFixed(2);
  return `M${f(x0)},${f(ribbon.sy0)}C${f(xm)},${f(ribbon.sy0)} ${f(xm)},${f(ribbon.ty0)} ${f(x1)},${f(ribbon.ty0)}`
    + `L${f(x1)},${f(ribbon.ty1)}C${f(xm)},${f(ribbon.ty1)} ${f(xm)},${f(ribbon.sy1)} ${f(x0)},${f(ribbon.sy1)}Z`;
}
