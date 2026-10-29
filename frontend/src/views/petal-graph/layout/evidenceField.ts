import type { AnnotationCase, BoundaryInference, BoundaryInferenceNode } from "../../../types";
import { divergingLean, machineColor } from "../../../styles/semanticColors";

/**
 * Geometry for View 5's evidence field. Everything here is derived from the stored inference;
 * nothing re-scores, re-labels or predicts. The backend's strongest-path search minimises
 * −ln(edge weight), and each node's `positive_connection` / `negative_connection` is exp(−that
 * distance), so −ln(connection) recovers the true graph path distance to the nearest supporting
 * example / counterexample. Those distances are what the field draws.
 */

export type FieldMode = "supporting" | "counter" | "bipolar" | "untaught";

// Diverging proposal scale (validated): Change and Keep are the two poles, Review the neutral midpoint.
export const proposalColor = machineColor;
export const proposalWord = { likely_include: "Change", unresolved: "Review", likely_exclude: "Keep" } as const;

export function pathDistance(connection: number) {
  if (!(connection > 0)) return Infinity;
  return connection >= 1 ? 0 : -Math.log(connection);
}

export function connectionAt(distance: number) {
  return Math.exp(-distance);
}

export function fieldMode(inference: Pick<BoundaryInference, "positive_example_ids" | "counterexample_ids">): FieldMode {
  const supporting = inference.positive_example_ids.length > 0;
  const counter = inference.counterexample_ids.length > 0;
  return supporting && counter ? "bipolar" : supporting ? "supporting" : counter ? "counter" : "untaught";
}

/**
 * The machine's binding connection gates, read from the stored decision parameters (never
 * assumed). With one kind of example the stricter one-sided gate applies; with both, the
 * include/exclude connection gates do. Null when the inference does not carry them.
 */
type HarmonyGates = {
  change?: { connection?: number | null; learned_share?: number | null; agreement?: number | null; relative_support?: number | null } | null;
  keep?: { connection?: number | null; learned_share_at_most?: number | null; agreement?: number | null } | null;
};
const unit = (value: unknown) => (typeof value === "number" && Number.isFinite(value) && value > 0 && value <= 1 ? value : null);

/** True when the proposal came from HarmonyGNN + R1 (the offline evaluation's mechanism). */
export function isHarmony(inference: Pick<BoundaryInference, "parameters">) {
  return inference.parameters?.mechanism === "harmonygnn_r1";
}

/** The thresholds that actually bind for this result, as the backend reports them. */
export function harmonyGates(inference: Pick<BoundaryInference, "parameters">): HarmonyGates | null {
  const gates = inference.parameters?.gates;
  return isHarmony(inference) && typeof gates === "object" && gates !== null ? (gates as HarmonyGates) : null;
}

export function connectionGates(inference: Pick<BoundaryInference, "positive_example_ids" | "counterexample_ids" | "parameters">) {
  const explicit = harmonyGates(inference);
  if (explicit) return { change: unit(explicit.change?.connection), keep: unit(explicit.keep?.connection) };
  const decision = inference.parameters?.decision;
  const read = (key: string) => {
    const value = typeof decision === "object" && decision !== null ? (decision as Record<string, unknown>)[key] : undefined;
    return typeof value === "number" && Number.isFinite(value) && value > 0 && value <= 1 ? value : null;
  };
  const mode = fieldMode(inference);
  if (mode === "supporting") return { change: read("one_sided_connection"), keep: null };
  if (mode === "counter") return { change: null, keep: read("one_sided_connection") };
  if (mode === "bipolar") return { change: read("include_connection"), keep: read("exclude_connection") };
  return { change: null, keep: null };
}

/**
 * Bipolar coordinates: the counterexample pole sits at (−D/2, 0) and the supporting pole at
 * (+D/2, 0); the returned point lies at distance dS from the supporting pole and dC from the
 * counterexample pole (upper half-plane). When the two distances cannot both be met the point is
 * placed on the axis and flagged inexact.
 */
export function bipolarPoint(dS: number, dC: number, separation: number) {
  const half = separation / 2;
  const x = (dC * dC - dS * dS) / (2 * separation);
  const y2 = dS * dS - (x - half) * (x - half);
  return { x, y: Math.sqrt(Math.max(0, y2)), exact: y2 >= -1e-9 };
}

/** Smallest dS + dC over occurrences reachable from both poles (teaching examples excluded). */
export function poleSeparation(nodes: BoundaryInferenceNode[]) {
  let best = Infinity;
  for (const node of nodes) {
    if (node.teaching_role !== "none") continue;
    const total = pathDistance(node.positive_connection) + pathDistance(node.negative_connection);
    if (Number.isFinite(total)) best = Math.min(best, total);
  }
  return Number.isFinite(best) ? Math.max(best, 1e-3) : null;
}

export type WitnessEdge = { key: string; child: string; parent: string; kind: "supporting" | "counter"; uses: number };

/**
 * The two strongest-path trees the backend stored as witnesses. Each hop points from a case
 * towards its teaching example; `uses` counts how many occurrences' strongest path runs through
 * that hop — the evidence that would be cut if that intermediate case were wrong.
 */
export function witnessEdges(nodes: BoundaryInferenceNode[]) {
  const edges = new Map<string, WitnessEdge>();
  for (const node of nodes) {
    for (const [kind, witness] of [["supporting", node.supporting_witness], ["counter", node.counterexample_witness]] as const) {
      const path = witness?.path_case_ids ?? [];
      for (let index = 0; index + 1 < path.length; index += 1) {
        const key = `${kind}:${path[index]}>${path[index + 1]}`;
        const edge = edges.get(key) ?? { key, child: path[index], parent: path[index + 1], kind, uses: 0 };
        edge.uses += 1;
        edges.set(key, edge);
      }
    }
  }
  return [...edges.values()];
}

/**
 * Angular sectors (radians, 0 = up, clockwise) sized by occurrence count, with a small gap
 * between sectors and an optional empty `wedge` centred on 12 o'clock for the radial axis.
 */
export function contextSectors(groups: Array<{ key: string; count: number }>, gap = 0.06, wedge = 0) {
  const total = groups.reduce((sum, group) => sum + group.count, 0);
  const free = Math.max(0, 2 * Math.PI - wedge - gap * groups.length);
  const minimum = Math.min(0.22, free / Math.max(1, groups.length));
  const flexible = Math.max(0, free - minimum * groups.length);
  const sectors = new Map<string, { start: number; end: number; mid: number }>();
  let cursor = wedge / 2 + gap / 2;
  for (const group of groups) {
    const span = minimum + (total ? (group.count / total) * flexible : flexible / Math.max(1, groups.length));
    sectors.set(group.key, { start: cursor, end: cursor + span, mid: cursor + span / 2 });
    cursor += span + gap;
  }
  return sectors;
}

export type ContextLayout = {
  /** How many columns the tables in this group have (0 when unknown). */
  columns: number;
  /** 0-based column holding the reviewed value, or null when unknown. */
  valueColumn: number | null;
  /** Real column names when the tables have meaningful headers; null for generic "col0…" ones. */
  headers: string[] | null;
};

export type ContextRow = {
  key: string;
  /** Stable handle ("Layout B"), shared with the threads' layout axis. */
  label: string;
  letter: string;
  /** What defines the group, in plain words: "11-column tables" or "name · country · year". */
  title: string;
  layout: ContextLayout | null;
  /** One real row from the group, with the reviewed value in quotes (for hover). */
  example: string;
  tables: number;
  nodes: BoundaryInferenceNode[];
  keys: string[];
};

const GENERIC_HEADER = /^\s*(col(umn)?|c|field|attr(ibute)?)?[\s_-]*\d+\s*$/i;
function mostCommon<T>(values: T[]) {
  const counts = new Map<T, number>();
  let best: T | undefined, bestCount = 0;
  for (const value of values) {
    const count = (counts.get(value) ?? 0) + 1;
    counts.set(value, count);
    if (count > bestCount) { best = value; bestCount = count; }
  }
  return best;
}

/**
 * The table layout that defines a group: contexts group cells whose tables share the same columns,
 * so the layout — not the values in the rows — is what separates one group from another.
 */
export function contextLayout(nodes: BoundaryInferenceNode[], cases: Map<string, AnnotationCase>): ContextLayout {
  const items = nodes.map(node => cases.get(node.case_id)).filter((item): item is AnnotationCase => Boolean(item));
  const headerKey = mostCommon(items.map(item => (Array.isArray(item.table_context?.headers) ? item.table_context.headers.map(String) : [])).filter(list => list.length).map(list => JSON.stringify(list)));
  const headers: string[] = headerKey ? JSON.parse(headerKey) : [];
  const widths = items.map(item => (Array.isArray(item.row_context?.values) ? item.row_context.values.length : 0)).filter(Boolean);
  const valueColumn = mostCommon(items.map(item => item.column_index).filter(index => Number.isInteger(index) && index >= 0));
  const meaningful = headers.some(header => header.trim() && !GENERIC_HEADER.test(header));
  return { columns: headers.length || mostCommon(widths) || 0, valueColumn: valueColumn ?? null, headers: meaningful ? headers : null };
}

const usableHeader = (header: string | undefined) => Boolean(header && header.trim() && !GENERIC_HEADER.test(header));

/**
 * A layout named by the column the reviewed value sits in: its real header, or its nearest real
 * neighbour when its own header is missing ("Column 3 · after Club"), or its position when the
 * tables have no real headers ("Column 3 of 11"). Derived from the source tables, never invented.
 */
export function layoutTitle(layout: ContextLayout, tables: number) {
  const column = layout.valueColumn;
  if (column !== null && layout.headers) {
    if (usableHeader(layout.headers[column])) return layout.headers[column].trim();
    const left = [...layout.headers.slice(0, column)].reverse().find(usableHeader);
    const right = layout.headers.slice(column + 1).find(usableHeader);
    return `Column ${column + 1} · ${left ? `after ${left.trim()}` : right ? `before ${right.trim()}` : "header unavailable"}`;
  }
  if (column !== null && layout.columns) return `Column ${column + 1} of ${layout.columns}`;
  if (layout.columns) return `${layout.columns}-column ${tables === 1 ? "table" : "tables"}`;
  return tables === 1 ? "One table" : `${tables} tables`;
}

/** When two groups would read the same, add what actually separates them: a column only one schema has, or the width. */
function distinguishTitles(rows: ContextRow[]) {
  const byTitle = new Map<string, ContextRow[]>();
  for (const row of rows) byTitle.set(row.title, [...(byTitle.get(row.title) ?? []), row]);
  for (const same of byTitle.values()) {
    if (same.length < 2) continue;
    for (const row of same) {
      const others = same.filter(other => other !== row);
      const own = row.layout?.headers?.filter(usableHeader) ?? [];
      const unique = own.find(header => others.every(other => !(other.layout?.headers ?? []).some(entry => entry.trim() === header.trim())));
      const widthDiffers = row.layout?.columns && others.every(other => other.layout?.columns !== row.layout?.columns);
      row.title = unique ? `${row.title} · with ${unique.trim()}` : widthDiffers ? `${row.title} · ${row.layout!.columns} columns` : `${row.title} · ${row.tables} ${row.tables === 1 ? "table" : "tables"}`;
    }
  }
  return rows;
}

function exampleRow(nodes: BoundaryInferenceNode[], cases: Map<string, AnnotationCase>) {
  for (const node of nodes) {
    const item = cases.get(node.case_id);
    const values = item?.row_context?.values;
    if (Array.isArray(values) && values.length) return values.map((value, index) => (index === item!.column_index ? `“${String(value)}”` : String(value))).join(" · ");
  }
  return "";
}

/** Original layout petals: genuine ordered schema when present, column layout otherwise. */
export function contextRows(nodes: BoundaryInferenceNode[], cases: Map<string, AnnotationCase>, limit = 7): ContextRow[] {
  const buckets = new Map<string, { key: string; nodes: BoundaryInferenceNode[] }>();
  for (const node of [...nodes].sort((a, b) => a.case_id.localeCompare(b.case_id))) {
    const item = cases.get(node.case_id);
    const headers = Array.isArray(item?.table_context?.headers) ? item.table_context.headers.map(String) : [];
    const meaningful = headers.some(header => header.trim() && !GENERIC_HEADER.test(header));
    const width = headers.length || (Array.isArray(item?.row_context?.values) ? item.row_context.values.length : 0);
    const column = Number.isInteger(item?.column_index) ? item!.column_index : null;
    const key = meaningful
      ? JSON.stringify(["schema", item?.dataset_id ?? "", column, headers])
      : width
        ? JSON.stringify(["layout", item?.dataset_id ?? "", column, width])
        : JSON.stringify(["source", item?.dataset_id ?? "", item?.table_id || node.case_id]);
    const group = buckets.get(key) ?? { key, nodes: [] };
    group.nodes.push(node);
    buckets.set(key, group);
  }
  const groups = [...buckets.values()].sort((a, b) => a.key.localeCompare(b.key));
  const ordered = [...groups].sort((a, b) => b.nodes.length - a.nodes.length || a.key.localeCompare(b.key));
  // Letters follow size, so "Layout A" is always the largest group.
  const names = new Map(ordered.map((group, index) => [group.key, String.fromCharCode(65 + (index % 26))]));
  const tablesOf = (nodes: BoundaryInferenceNode[]) => new Set(nodes.map(node => cases.get(node.case_id)?.table_id ?? node.case_id)).size;
  const toRow = (group: (typeof groups)[number]): ContextRow => {
    const letter = names.get(group.key) ?? "?";
    const tables = tablesOf(group.nodes);
    const layout = contextLayout(group.nodes, cases);
    return { key: group.key, label: `Layout ${letter}`, letter, title: layoutTitle(layout, tables), layout, example: exampleRow(group.nodes, cases), tables, nodes: group.nodes, keys: [group.key] };
  };
  if (ordered.length <= limit) return distinguishTitles(ordered.map(toRow));
  const rest = ordered.slice(limit - 1);
  const restNodes = rest.flatMap(group => group.nodes);
  return [
    ...distinguishTitles(ordered.slice(0, limit - 1).map(toRow)),
    { key: "__rest__", label: `+${rest.length} layouts`, letter: `+${rest.length}`, title: `${rest.length} other layouts`, layout: null, example: "", tables: tablesOf(restNodes), nodes: restNodes, keys: rest.map(group => group.key) },
  ];
}

export type GateMeasure = {
  label: string;
  value: (node: BoundaryInferenceNode) => number | null;
  domain: [number, number];
  gates: Array<{ value: number; side: "above" | "below"; kind: "change" | "keep"; label: string; color: string }>;
};

/**
 * The quantity the machine's binding gate actually tests in this teaching state: connection
 * strength to the one taught side, or — with both kinds of example — the supporting share of
 * propagated support (dominance). Thresholds come from the stored parameters, never assumed.
 */
export function gateMeasure(inference: Pick<BoundaryInference, "positive_example_ids" | "counterexample_ids" | "parameters" | "nodes">): GateMeasure | null {
  const mode = fieldMode(inference);
  const gates = connectionGates(inference);
  const round = (value: number) => Math.round(value * 100) / 100;
  const explicit = harmonyGates(inference);
  if (explicit && mode !== "untaught") {
    // HarmonyGNN: the learned share (calibrated prototype similarity) is the gated quantity in
    // every teaching state; the connection gate is the ring in the evidence field.
    const change = unit(explicit.change?.learned_share), keep = unit(explicit.keep?.learned_share_at_most);
    // Fit the axis to the observed shares and the gates (ticks keep the true values), so a
    // population HarmonyGNN sees as near-identical does not collapse into the last few pixels.
    const observed = inference.nodes.filter(node => node.teaching_role === "none").map(node => node.include_support);
    const lowestGate = Math.min(change ?? 1, keep ?? 1);
    const low = Math.max(0, Math.min(lowestGate - 0.05, Math.floor((Math.min(1, ...observed) - 0.001) / 0.05) * 0.05));
    return {
      label: "Model similarity score",
      value: node => node.include_support,
      domain: [low, 1],
      gates: [
        ...(keep !== null ? [{ value: keep, side: "below" as const, kind: "keep" as const, label: `Keep ≤ ${round(keep)}`, color: proposalColor.likely_exclude }] : []),
        ...(change !== null ? [{ value: change, side: "above" as const, kind: "change" as const, label: `Change ≥ ${round(change)}`, color: proposalColor.likely_include }] : []),
      ],
    };
  }
  if (mode === "supporting" || mode === "counter") {
    const positive = mode === "supporting";
    const pick = (node: BoundaryInferenceNode) => (positive ? node.positive_connection : node.negative_connection);
    const observed = inference.nodes.filter(node => node.teaching_role === "none").map(pick).filter(value => value > 0);
    const low = Math.max(0, Math.min(0.9, Math.floor((Math.min(1, ...observed) - 0.001) / 0.05) * 0.05));
    const gate = positive ? gates.change : gates.keep;
    return {
      label: `connection to ${positive ? "supporting" : "counter"} example`,
      value: node => (pick(node) > 0 ? pick(node) : null),
      domain: [low, 1],
      gates: gate === null ? [] : [{ value: gate, side: "above", kind: positive ? "change" : "keep", label: `${positive ? "Change" : "Keep"} gate ${gate}`, color: positive ? proposalColor.likely_include : proposalColor.likely_exclude }],
    };
  }
  if (mode === "bipolar") {
    const read = (key: string) => { const value = inference.parameters?.[key]; return typeof value === "number" && value > 0 && value <= 1 ? value : null; };
    const include = read("include_dominance"), exclude = read("exclude_dominance");
    return {
      label: "supporting share of support",
      value: node => { const mass = node.include_support + node.exclude_support; return mass > 0 ? node.include_support / mass : null; },
      domain: [0, 1],
      gates: [
        ...(exclude !== null ? [{ value: round(1 - exclude), side: "below" as const, kind: "keep" as const, label: `Keep ≤ ${round(1 - exclude)}`, color: proposalColor.likely_exclude }] : []),
        ...(include !== null ? [{ value: include, side: "above" as const, kind: "change" as const, label: `Change ≥ ${round(include)}`, color: proposalColor.likely_include }] : []),
      ],
    };
  }
  return null;
}

/** Epanechnikov kernel density of `values` on `samples` evenly spaced points across `domain`. */
export function kernelDensity(values: number[], domain: [number, number], samples = 64) {
  const span = Math.max(1e-6, domain[1] - domain[0]);
  const bandwidth = span / 14;
  return Array.from({ length: samples }, (_, index) => {
    const x = domain[0] + (index / (samples - 1)) * span;
    const density = values.reduce((sum, value) => {
      const u = (x - value) / bandwidth;
      return Math.abs(u) <= 1 ? sum + 0.75 * (1 - u * u) : sum;
    }, 0) / Math.max(1, values.length * bandwidth);
    return { x, density };
  });
}

/**
 * How far a context leans towards Change (+1) or Keep (−1), from its own untaught occurrences:
 * with one kind of example, the share the machine proposes on that side; with both, the mean
 * supporting share of propagated support mapped to [−1, 1]. 0 is "review / no lean".
 */
export function contextLean(nodes: BoundaryInferenceNode[], mode: FieldMode) {
  const untaught = nodes.filter(node => node.teaching_role === "none");
  if (!untaught.length) return 0;
  if (mode === "supporting") return untaught.filter(node => node.suggestion === "likely_include").length / untaught.length;
  if (mode === "counter") return -untaught.filter(node => node.suggestion === "likely_exclude").length / untaught.length;
  if (mode === "bipolar") {
    const shares = untaught.flatMap(node => { const mass = node.include_support + node.exclude_support; return mass > 0 ? [node.include_support / mass] : []; });
    return shares.length ? shares.reduce((sum, share) => sum + (2 * share - 1), 0) / shares.length : 0;
  }
  return 0;
}

// Context tint: the shared diverging lean scale (semanticColors), pale for fills, a mid step for
// outlines, and the dark step for label ink (≥ 4.5:1 on white).
export const leanFill = (lean: number) => divergingLean(lean, "pale");
export const leanText = (lean: number) => divergingLean(lean, "text");
export const leanInk = (lean: number) => divergingLean(lean, "line");

/**
 * Neighbourhood agreement — the rule's third gate: the weighted share of a case's graph
 * neighbours that the propagation layer already labels on one side. With one kind of example it
 * is that side's agreement; with both, the agreement for the side the case's support leans to.
 * The gate is read from the stored decision parameters (include vs exclude thresholds differ).
 */
export function neighbourhoodAgreement(node: BoundaryInferenceNode, inference: Pick<BoundaryInference, "positive_example_ids" | "counterexample_ids" | "parameters">) {
  const mode = fieldMode(inference);
  const decision = inference.parameters?.decision;
  const read = (key: string) => {
    const value = typeof decision === "object" && decision !== null ? (decision as Record<string, unknown>)[key] : undefined;
    return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1 ? value : null;
  };
  const mass = node.include_support + node.exclude_support;
  const side: "supporting" | "counter" = mode === "counter" || (mode === "bipolar" && mass > 0 && node.include_support / mass < 0.5) ? "counter" : "supporting";
  const raw = side === "supporting" ? node.positive_local_consistency : node.negative_local_consistency;
  const value = mode === "untaught" || raw === null || raw === undefined || !Number.isFinite(raw) ? null : Math.max(0, Math.min(1, raw));
  const explicit = harmonyGates(inference);
  if (explicit) return { value, gate: unit(side === "supporting" ? explicit.change?.agreement : explicit.keep?.agreement), side };
  return { value, gate: side === "supporting" ? read("local_consistency") : read("exclude_local_consistency"), side };
}

/**
 * Wraps a context name into at most `maxLines` lines of about `maxChars` characters. It breaks
 * between names first ("Sagan Tosu · Ventforet Kofu" → two lines), and inside a name only when
 * that name cannot fit on a line by itself. Anything that does not fit ends with an ellipsis.
 */
export function wrapLabel(text: string, maxChars: number, maxLines = 2) {
  const limit = Math.max(4, Math.floor(maxChars));
  const tokens: Array<{ text: string; before: string }> = [];
  text.split(" · ").forEach((part, partIndex) => {
    const pieces = part.length <= limit ? [part] : part.split(/\s+/).filter(Boolean);
    pieces.forEach((piece, pieceIndex) => tokens.push({ text: piece, before: pieceIndex ? " " : partIndex ? " · " : "" }));
  });
  const lines: string[] = [];
  let current = "";
  for (const token of tokens) {
    const next = current ? `${current}${token.before}${token.text}` : token.text;
    if (!current || next.length <= limit) current = next;
    else { lines.push(current); current = token.text; }
  }
  if (current) lines.push(current);
  const clip = (line: string) => (line.length > limit ? `${line.slice(0, limit - 1).trimEnd()}…` : line);
  const kept = lines.slice(0, maxLines).map(clip);
  if (lines.length > maxLines) kept[maxLines - 1] = clip(`${kept[maxLines - 1].replace(/…$/, "")}…`);
  return kept;
}

/**
 * Names the inference View 5 draws, from the result's own metadata (never assumed). View 5 shows
 * the running backend's proposal — not the HarmonyGNN model of the offline corpus evaluation in
 * reproduce/ — and the label says so wherever the view might be screenshotted.
 */
export function liveModelLabel(inference: Pick<BoundaryInference, "model_version" | "parameters">) {
  if (isHarmony(inference)) {
    const backbone = inference.parameters?.backbone as { checkpoint_sha256?: string; framework?: string } | undefined;
    const decision = inference.parameters?.decision as { tau?: number } | undefined;
    const framework = typeof backbone?.framework === "string" && backbone.framework.trim() ? `${backbone.framework.trim()}, ` : "";
    return {
      label: "Live backend · HarmonyGNN + R1",
      detail: `Proposals come from the running backend: HarmonyGNN prototype scoring with τ = ${decision?.tau ?? "?"} and the R1 authorization policy — the mechanism of the offline corpus evaluation (${framework}checkpoint ${String(backbone?.checkpoint_sha256 ?? "").slice(0, 12)}, model ${inference.model_version}). This view shows this session's live proposals, not the evaluation's reported corpus results.`,
    };
  }
  const fallback = typeof inference.parameters?.mechanism_fallback === "string" ? inference.parameters.mechanism_fallback : null;
  const raw = inference.parameters?.operator;
  const operator = typeof raw === "string" && raw.trim() ? raw.trim() : null;
  const operatorName = operator === "clamped" ? "clamped propagation" : operator === "poisson_hybrid" ? "Poisson-hybrid propagation" : operator ? `${operator} propagation` : "graph propagation";
  return {
    label: `Live backend · ${operatorName}${fallback ? " (HarmonyGNN unavailable)" : ""}`,
    detail: `Proposals come from the running backend: model ${inference.model_version}${operator ? `, ${operator} operator` : ""}.${fallback ? ` HarmonyGNN could not run: ${fallback}.` : ""} This is not the HarmonyGNN model used in the offline corpus evaluation, and this view does not show that evaluation's reported results.`,
  };
}

export type ColumnOutlier = { label: string; majorityLabel: string; majorityCount: number; total: number; basis: "column" | "family" };

/**
 * Suspected errors: cells whose current link differs from the clear majority of their group. The
 * group is the cell's own table column when it holds at least three cells of the mention;
 * otherwise (a column too small to judge, e.g. 1 vs 1) it is the cell's table family, the layout
 * petal of View 5, when `familyOf` is given. A clear majority is at least 60% of the group and two
 * or more cells. Observed links only: no model, and evidence rather than proof.
 */
export function columnOutliers(cases: AnnotationCase[], familyOf?: Map<string, string>): Map<string, ColumnOutlier> {
  const linkKey = (item: AnnotationCase) => item.current_predicted_entity?.uri || item.current_predicted_entity?.entity_id || "NIL";
  const linkLabel = (item: AnnotationCase) => (/^nil$/i.test(linkKey(item)) ? "no link" : String(item.current_predicted_entity?.label || linkKey(item)));
  const groupBy = (keyOf: (item: AnnotationCase) => string | undefined) => {
    const groups = new Map<string, AnnotationCase[]>();
    for (const item of cases) { const key = keyOf(item); if (key !== undefined) groups.set(key, [...(groups.get(key) ?? []), item]); }
    return groups;
  };
  const majorityOf = (items: AnnotationCase[]) => {
    const counts = new Map<string, AnnotationCase[]>();
    for (const item of items) counts.set(linkKey(item), [...(counts.get(linkKey(item)) ?? []), item]);
    const [key, members] = [...counts.entries()].sort((a, b) => b[1].length - a[1].length)[0];
    return members.length >= 2 && members.length / items.length >= 0.6 ? { key, members } : null;
  };
  const columns = groupBy((item) => `${item.table_id}\u0000${item.column_index}`);
  const families = familyOf ? groupBy((item) => familyOf.get(item.annotation_id)) : new Map<string, AnnotationCase[]>();
  const flagged = new Map<string, ColumnOutlier>();
  for (const item of cases) {
    const column = columns.get(`${item.table_id}\u0000${item.column_index}`) ?? [];
    const family = familyOf?.get(item.annotation_id);
    const [items, basis] = column.length >= 3 ? [column, "column" as const] : family !== undefined && (families.get(family)?.length ?? 0) >= 3 ? [families.get(family)!, "family" as const] : [null, null];
    if (!items || !basis) continue;
    const majority = majorityOf(items);
    if (!majority || linkKey(item) === majority.key) continue;
    flagged.set(item.annotation_id, { label: linkLabel(item), majorityLabel: linkLabel(majority.members[0]), majorityCount: majority.members.length, total: items.length, basis });
  }
  return flagged;
}

