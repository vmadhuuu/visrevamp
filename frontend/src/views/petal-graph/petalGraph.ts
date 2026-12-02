import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { path, type SimulationNodeDatum, Delaunay, forceCollide, forceSimulation, forceX, forceY, pointRadial, quantile, arc, curveCatmullRomClosed, line, polygonContains, polygonHull } from "d3";
import type { AnnotationCase, BoundaryHypothesis, ProvisionalPattern, BoundaryInference, TeachNextResponse, TeachingPreviewResponse, BoundaryInferenceNode } from "../../types";
import { normalizedRecordValue, recordHeaders } from "../../lib/recordComparison";
import { api } from "../../services/api";
import { divergingLean, machineColor, agreement as agreementColor, humanColor } from "../../styles/semanticColors";

// ── view4Mode.ts ──────────────────────────────────────────────────────────────────────────────
export type View4Mode = "boundary" | "consequences";

/** A planner region opens in Consequences, the governed planner's outcomes for any medium. The
 * HarmonyGNN Boundary mode is kept as a legacy capability: `?view4=boundary` opens it. */
export const initialView4Mode = (search: string): View4Mode => (new URLSearchParams(search).get("view4") === "boundary" ? "boundary" : "consequences");

// ── boundaryClue.ts ───────────────────────────────────────────────────────────────────────────
/** How one source field from the Enquiry Lens applies across a repair population. */
export type BoundaryClue = {
  header: string;
  value: string;
  /** Cells whose own row has the field with the seed's value. */
  same: string[];
  /** Cells whose own row has the field with another value, and the most common other values. */
  differ: string[];
  otherValues: { value: string; count: number }[];
  /** Cells whose table has no such field (or no value in it): no comparable evidence. */
  missing: string[];
  /** False when the field name carries no meaning across tables (no header, or a generic col0). */
  comparable: boolean;
};

const GENERIC = /^(?:col(?:umn)?\s*\d+|column \d+ · header unavailable)$/i;

/** The case's own value under `header`, or null when its table has no single column of that name. */
export function rowValueUnder(item: AnnotationCase, header: string): string | null {
  const headers = recordHeaders(item);
  const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const target = normalizedRecordValue(header);
  const matches = headers.flatMap((name, index) => (normalizedRecordValue(name) === target ? [index] : []));
  if (matches.length !== 1) return null;
  const value = String(values[matches[0]] ?? "").trim();
  return value || null;
}

/**
 * Tests the hypothesis against every cell of the repair population by the cells' own source rows:
 * same value, another value, or no comparable field. It counts; it never decides which cells are
 * correct, and a field the seed's row has is never assumed to exist elsewhere.
 */
export function evaluateBoundaryClue(hypothesis: BoundaryHypothesis, seed: AnnotationCase, cases: AnnotationCase[]): BoundaryClue {
  const header = (hypothesis.header || recordHeaders(seed)[hypothesis.column] || "").trim();
  const value = hypothesis.value.trim();
  const comparable = Boolean(header) && !GENERIC.test(header);
  const same: string[] = [], differ: string[] = [], missing: string[] = [];
  const others = new Map<string, number>();
  for (const item of cases) {
    const observed = comparable ? rowValueUnder(item, header) : null;
    if (observed === null) missing.push(item.annotation_id);
    else if (normalizedRecordValue(observed) === normalizedRecordValue(value)) same.push(item.annotation_id);
    else {
      differ.push(item.annotation_id);
      others.set(observed, (others.get(observed) ?? 0) + 1);
    }
  }
  const otherValues = [...others].map(([other, count]) => ({ value: other, count })).sort((a, b) => b.count - a.count || a.value.localeCompare(b.value)).slice(0, 4);
  return { header, value, same, differ, otherValues, missing, comparable };
}

/** The explicit, repair-scoped condition the reviewer may choose: the field must hold the seed's value. */
export const clueCondition = (clue: BoundaryClue) => ({ field: "row_value", header: clue.header, operator: "equals", value: clue.value, source: "enquiry_lens_clue" });

export const isClueCondition = (condition: Record<string, unknown>, clue?: BoundaryClue | null) =>
  condition.field === "row_value" && (!clue || (condition.header === clue.header && condition.value === clue.value));

// ── patternEvidence.ts ────────────────────────────────────────────────────────────────────────
export function patternEvidenceLabels(pattern: ProvisionalPattern): string[] {
  const stored = pattern.grouping_evidence.why_grouped;
  if (Array.isArray(stored)) return stored.filter((item): item is string => typeof item === "string");
  const labels: string[] = [];
  if (pattern.grouping_evidence.common_header) labels.push("Similar table/column context");
  if (pattern.grouping_evidence.shared_normalized_target) labels.push("Recurring surface values");
  const components = pattern.grouping_evidence.average_similarity_components;
  if (components && typeof components === "object") {
    const values = components as Record<string, unknown>;
    if (Number(values.candidate ?? 0) > 0) labels.push("Shared candidate evidence");
    if (Number(values.structural ?? 0) >= 0.5) labels.push("Structural similarity");
    if (Number(values.semantic ?? 0) >= 0.25) labels.push("Similar semantic context");
  }
  if (typeof pattern.grouping_evidence.signal === "string") labels.push(pattern.grouping_evidence.signal);
  return labels.length ? labels : ["Mixed or weak grouping evidence"];
}

// ── useBoundaryTeaching.ts ────────────────────────────────────────────────────────────────────
type Alternative = "supporting" | "counterexample";
type Input = {
  inference: BoundaryInference | null;
  proposalId: string | null;
  signature: string;
  includedIds: string[];
  excludedIds: string[];
  deferredIds: string[];
  disabled: boolean;
  onCaseSelect: (caseId: string) => void;
};

/** Request metadata is local; selected case and real teaching/authorization remain page-owned. */
export function useBoundaryTeaching(input: Input) {
  const key = JSON.stringify([input.signature, input.proposalId, input.inference?.result_key, input.disabled]);
  const queryKey = JSON.stringify([key, input.includedIds, input.excludedIds, input.deferredIds]);
  const currentKey = useRef(key);
  currentKey.current = key;
  const currentQueryKey = useRef(queryKey);
  currentQueryKey.current = queryKey;
  const generation = useRef(0);
  const [queryRecord, setQueryRecord] = useState<{ key: string; result: TeachNextResponse } | null>(null);
  const [previewRecord, setPreviewRecord] = useState<{ key: string; result: TeachingPreviewResponse } | null>(null);
  const [highlight, setHighlight] = useState<{ key: string; alternative: Alternative } | null>(null);
  const previewMutation = useMutation({
    mutationFn: async (variables: { key: string; generation: number; proposalId: string; caseId: string; baseKey: string; graphKey: string }) => {
      const result = await api.previewBoundaryTeaching({ proposal_id: variables.proposalId, case_id: variables.caseId });
      if (result.base_result_key !== variables.baseKey || result.graph_key !== variables.graphKey || result.case_id !== variables.caseId) throw new Error("Preview evidence changed. Refresh the boundary proposal.");
      return { variables, result };
    },
    onSuccess: ({ variables, result }) => {
      if (variables.key === currentKey.current && variables.generation === generation.current) setPreviewRecord({ key: variables.key, result });
    },
  });
  const queryMutation = useMutation({
    mutationFn: async (variables: { key: string; queryKey: string; generation: number; proposalId: string; baseKey: string; graphKey: string; includedIds: string[]; excludedIds: string[]; deferredIds: string[] }) => {
      const result = await api.teachNext({ proposal_id: variables.proposalId, explicitly_included_ids: variables.includedIds, explicitly_excluded_ids: variables.excludedIds, deferred_ids: variables.deferredIds });
      if (result.base_result_key !== variables.baseKey || result.graph_key !== variables.graphKey) throw new Error("Teaching evidence changed. Refresh the boundary proposal.");
      return { variables, result };
    },
    onSuccess: ({ variables, result }) => {
      if (variables.key !== currentKey.current || variables.queryKey !== currentQueryKey.current || variables.generation !== generation.current) return;
      setQueryRecord({ key: variables.key, result });
      setPreviewRecord(null);
      setHighlight(null);
      if (result.recommendation) {
        input.onCaseSelect(result.recommendation.case_id);
        previewMutation.mutate({ ...variables, caseId: result.recommendation.case_id });
      }
    },
  });
  const query = queryRecord?.key === key ? queryRecord.result : null;
  const preview = previewRecord?.key === key && previewRecord.result.case_id === query?.recommendation?.case_id ? previewRecord.result : null;
  const alternative = highlight?.key === key ? highlight.alternative : null;
  const pending = queryMutation.isPending && queryMutation.variables?.queryKey === queryKey;
  const previewPending = previewMutation.isPending && previewMutation.variables?.key === key;
  return {
    query, preview, alternative, pending, previewPending,
    error: queryMutation.variables?.queryKey === queryKey ? queryMutation.error : null,
    previewError: previewMutation.variables?.key === key ? previewMutation.error : null,
    canRequest: Boolean(!input.disabled && input.inference && input.proposalId && !pending && !previewPending),
    request: () => {
      if (input.disabled || !input.inference || !input.proposalId) return;
      setQueryRecord(null); setPreviewRecord(null); setHighlight(null);
      queryMutation.mutate({ key, queryKey, generation: ++generation.current, proposalId: input.proposalId, baseKey: input.inference.result_key, graphKey: input.inference.graph_key, includedIds: input.includedIds, excludedIds: input.excludedIds, deferredIds: input.deferredIds });
    },
    showAlternative: (value: Alternative | null) => setHighlight(value ? { key, alternative: value } : null),
    closePreview: () => {
      if (!preview) return;
      generation.current += 1;
      setQueryRecord(null); setPreviewRecord(null); setHighlight(null);
      queryMutation.reset(); previewMutation.reset();
    },
    canTeach: (caseId: string) => query?.recommendation?.case_id !== caseId || Boolean(preview),
    retryPreview: () => {
      if (!query?.recommendation || !input.proposalId || !input.inference) return;
      previewMutation.mutate({ key, generation: generation.current, proposalId: input.proposalId, caseId: query.recommendation.case_id, baseKey: input.inference.result_key, graphKey: input.inference.graph_key });
    },
  };
}

export type BoundaryTeachingController = ReturnType<typeof useBoundaryTeaching>;

// ── evidenceField.ts ──────────────────────────────────────────────────────────────────────────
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

// ── boundaryFlowGeometry.ts ───────────────────────────────────────────────────────────────────
export type ContextNeighborhood={key:string;label:string;relationship:string;nodes:BoundaryInferenceNode[]};
/** Exact runtime schema equality; no inference label, score or visual position participates. */
export function contextNeighborhoods(nodes:BoundaryInferenceNode[],cases:Map<string,AnnotationCase>){
  const buckets=new Map<string,ContextNeighborhood>();
  for(const node of [...nodes].sort((a,b)=>a.case_id.localeCompare(b.case_id))){
    const item=cases.get(node.case_id),header=typeof item?.column_context.header==="string"?item.column_context.header:"";
    const headers=Array.isArray(item?.table_context.headers)?item.table_context.headers.map(String):[];
    const hasSchema=Boolean(header.trim()||headers.some(value=>value.trim()));
    const key=hasSchema?JSON.stringify(["schema",item?.dataset_id??"",header,headers]):JSON.stringify(["source",item?.dataset_id??"",item?.table_id||node.case_id]);
    const context=hasSchema?[header,...headers.filter(value=>value!==header)].filter(Boolean).slice(0,3).join(" · "):item?.table_id||"Context unavailable";
    const group=buckets.get(key)??{key,label:`${item?.dataset_id?`${item.dataset_id} · `:""}${context}`,relationship:hasSchema?"Same dataset, target header and ordered table schema. Row meaning may differ.":item?.table_id?"Same source table; schema context is unavailable.":"No contextual relationship available; separate occurrence.",nodes:[]};
    group.nodes.push(node);buckets.set(key,group);
  }
  return [...buckets.values()].sort((a,b)=>a.key.localeCompare(b.key));
}
export function occurrenceHexPolygon(x:number,y:number,radius:number){return Array.from({length:6},(_,i)=>{const angle=Math.PI/6+i*Math.PI/3;return `${x+radius*Math.cos(angle)},${y+radius*Math.sin(angle)}`;}).join(" ");}
export function ribbonPath(x0:number,y0:number,x1:number,y1:number,width:number){const p=path(),mid=(x0+x1)/2;p.moveTo(x0,y0);p.bezierCurveTo(mid,y0,mid,y1,x1,y1);p.lineTo(x1,y1+width);p.bezierCurveTo(mid,y1+width,mid,y0+width,x0,y0+width);p.closePath();return p.toString();}
export function occurrenceScale(population:number,neighborhoods:number,height:number){return (height-150-neighborhoods*14)/Math.max(1,population);}

// ── fieldConstants.ts ─────────────────────────────────────────────────────────────────────────
/** Palette, metrics, types and small helpers shared by the evidence field and its layout. */
// Rings sit beneath the context petals and stay lighter than their pale fills; the gate circle
// shares the ring grey over a soft glow in its direction colour (blue Change, red Keep).
export const INK = "#0b0b0b",
  INK_2 = "#52514e",
  MUTED = "#898781",
  GRID = "#e4e3ee",
  GATE_RING = "#cbc7e0",
  AXIS = "#c3c0d6",
  SURFACE = "#ffffff";
export const humanWord = {
  included: "include",
  excluded: "exclude",
  deferred: "defer",
  undecided: "undecided",
} as const;
export const humanFill = humanColor;
// Neighbourhood agreement is an evidence-quality gate, so it takes violet, never a direction hue.
export const AGREEMENT = agreementColor.mark;
// The link-assignment purple of View 1: a suspected error, i.e. a cell linked differently from
// most of its own table column. "Suspected": the column majority is evidence, not proof.
export const DIFFERS = "#6d4ab1";
// The layout-tint colour bar: its width, and the panel width from which it fits beside the caption.
export const LEAN_LEGEND_W = 208,
  LEAN_LEGEND_BESIDE = 640;
export const suggestions = ["likely_include", "unresolved", "likely_exclude"] as const;
// The empty wedge at 12 o'clock that carries the radial axis labels, so they never sit on data.
export const AXIS_WEDGE = 0.42;

export type Placed = SimulationNodeDatum & {
  node: BoundaryInferenceNode;
  row: number;
  teacher: "supporting" | "counter" | null;
  anchorX: number;
  anchorY: number;
  x: number;
  y: number;
  exactRadius?: number;
  reach: "both" | "supporting" | "counter" | "none";
  hit?: number;
};
export type Card = { ids: string[]; label: string; x: number; y: number };
export type Region = {
  index: number;
  d: string;
  transform?: string;
  label: {
    x: number;
    y: number;
    anchor: "start" | "middle" | "end";
    side: "above" | "below" | "beside";
  };
  contains: (x: number, y: number) => boolean;
};
export type LabelLayout = {
  index: number;
  x0: number;
  top: number;
  lines: string[];
  counts: string;
  width: number;
  height: number;
  badge: number;
  shown: number;
  box: number;
  rowWidth: number;
};
// Label metrics: bold 9px names, 7px detail line (≈ average advance per character).
export const NAME_CHAR = 4.9,
  META_CHAR = 3.5,
  NAME_LINE = 10.5,
  META_LINE = 9.5,
  BADGE_GAP = 4,
  MAX_BOXES = 24;

export function rowValues(item?: AnnotationCase) {
  const raw = item?.row_context?.values;
  return Array.isArray(raw)
    ? raw
        .map(String)
        .filter((value) => value.trim() && value !== item?.surface_value)
        .slice(0, 3)
    : [];
}
export const fmt = (value: number) => value.toFixed(2);
export const clip = (text: string, length: number) =>
  text.length > length ? `${text.slice(0, length - 1)}…` : text;
// d3 radial convention: 0 = 12 o'clock, clockwise; returns [0, 2π).
export const radialAngle = (dx: number, dy: number) => {
  const angle = Math.atan2(dx, -dy);
  return angle < 0 ? angle + 2 * Math.PI : angle;
};

// ── fieldLayout.ts ────────────────────────────────────────────────────────────────────────────
/**
 * Places every occurrence of the evidence field (radial or bipolar), fits the drawing inside the
 * plot frame, and sizes each glyph's hit area. Pure: same inputs, same layout (the force pass is
 * deterministic and runs a fixed number of ticks).
 */
export function computeFieldLayout({
  inference,
  rows,
  width,
  plotHeight,
  captionHeight,
  radius,
  mode,
  gates,
}: {
  inference: BoundaryInference;
  rows: ContextRow[];
  width: number;
  plotHeight: number;
  captionHeight: number;
  radius: number;
  mode: ReturnType<typeof fieldMode>;
  gates: ReturnType<typeof connectionGates>;
}) {
  const supportingIds = new Set(inference.positive_example_ids);
  const counterIds = new Set(inference.counterexample_ids);
  const teacherOf = (id: string) =>
    supportingIds.has(id)
      ? "supporting"
      : counterIds.has(id)
        ? "counter"
        : null;
  const gateS = gates.change !== null ? pathDistance(gates.change) : 0;
  const gateC = gates.keep !== null ? pathDistance(gates.keep) : 0;
  const finite = inference.nodes
    .filter((node) => node.teaching_role === "none")
    .flatMap((node) => [
      pathDistance(node.positive_connection),
      pathDistance(node.negative_connection),
    ])
    .filter(Number.isFinite);
  const q90 = finite.length ? (quantile(finite, 0.9) ?? 0) : 0;
  const maxFinite = finite.length ? Math.max(...finite) : 0;
  const cap = Math.max(
    Math.max(gateS, gateC) * 1.3,
    Math.min(maxFinite, q90 * 2.5),
    0.05,
  );
  const clampD = (d: number) => Math.min(d, cap);
  const sectors = contextSectors(
    rows.map((row) => ({ key: row.key, count: row.nodes.length })),
    0.07,
    AXIS_WEDGE,
  );
  const plotTop = captionHeight;
  const available = { x0: 8, x1: width - 8, y0: plotTop, y1: plotHeight - 4 };
  const placed: Placed[] = [];
  let polePx: {
    supporting: { x: number; y: number } | null;
    counter: { x: number; y: number } | null;
  } = { supporting: null, counter: null };
  let radialPole: { x: number; y: number } | null = null;
  let toRadius = (d: number) => d;
  let scale = 1;

  if (mode === "bipolar") {
    const separation =
      poleSeparation(inference.nodes) ?? Math.max(gateS + gateC, 0.2);
    const half = separation / 2;
    const raws: Array<{
      node: BoundaryInferenceNode;
      row: number;
      teacher: Placed["teacher"];
      x: number;
      y: number;
      reach: Placed["reach"];
    }> = [];
    let maxY = 0.02;
    rows.forEach((row, rowIndex) => {
      const sign = rowIndex % 2 === 0 ? -1 : 1;
      row.nodes.forEach((node) => {
        const teacher = teacherOf(node.case_id);
        const dS = pathDistance(node.positive_connection),
          dC = pathDistance(node.negative_connection);
        const reach: Placed["reach"] =
          Number.isFinite(dS) && Number.isFinite(dC)
            ? "both"
            : Number.isFinite(dS)
              ? "supporting"
              : Number.isFinite(dC)
                ? "counter"
                : "none";
        let x = 0,
          y = 0;
        if (teacher === "supporting") x = half;
        else if (teacher === "counter") x = -half;
        else if (reach === "both") {
          const point = bipolarPoint(clampD(dS), clampD(dC), separation);
          x = point.x;
          y = sign * point.y;
        } else if (reach === "supporting") {
          const angle = (sign * Math.PI) / 4;
          x = half + clampD(dS) * Math.cos(angle);
          y = clampD(dS) * Math.sin(angle);
        } else if (reach === "counter") {
          const angle = (sign * Math.PI) / 4;
          x = -half - clampD(dC) * Math.cos(angle);
          y = clampD(dC) * Math.sin(angle);
        }
        maxY = Math.max(maxY, Math.abs(y));
        raws.push({ node, row: rowIndex, teacher, x, y, reach });
      });
    });
    for (const raw of raws)
      if (raw.reach === "none" && !raw.teacher) raw.y = maxY * 1.2;
    // Fit the occurrences and both gate circles, so each gate is seen whole: the supporting
    // gate (radius gateS) around +half and the counterexample gate (gateC) around -half.
    const xs = raws.map((raw) => raw.x),
      ys = raws.map((raw) => raw.y);
    const reach = Math.max(gateS, gateC);
    const x0 = Math.min(-half, ...xs, half - gateS, -half - gateC),
      x1 = Math.max(half, ...xs, half + gateS, -half + gateC);
    const y0 = Math.min(0, ...ys, -reach),
      y1 = Math.max(0, ...ys, reach);
    // Data alone gets generous margins; once a gate circle sets the extent, a thin margin keeps
    // its outline (and the glyphs inside it) clear of the frame.
    const gateBound = reach > 0 && x1 - x0 <= 2 * reach + 2 * half + 1e-9;
    const padX = (x1 - x0) * (gateBound ? 0.03 : 0.16) + 1e-3,
      padY =
        (y1 - y0) * (gateBound ? 0.04 : 0.22) +
        (gateBound ? 0 : (x1 - x0) * 0.06);
    scale = Math.min(
      (available.x1 - available.x0) / (x1 - x0 + 2 * padX),
      (available.y1 - available.y0) / (y1 - y0 + 2 * padY),
    );
    const offsetX =
      (available.x0 + available.x1) / 2 - ((x0 + x1) / 2) * scale;
    const offsetY =
      (available.y0 + available.y1) / 2 - ((y0 + y1) / 2) * scale;
    polePx = {
      supporting: { x: offsetX + half * scale, y: offsetY },
      counter: { x: offsetX - half * scale, y: offsetY },
    };
    for (const raw of raws) {
      const x = offsetX + raw.x * scale,
        y = offsetY + raw.y * scale;
      placed.push({
        node: raw.node,
        row: raw.row,
        teacher: raw.teacher,
        anchorX: x,
        anchorY: y,
        x,
        y,
        reach: raw.reach,
      });
    }
  } else {
    // Radial: square-root radius so the crowded neighbourhood of the pole opens up, starting at
    // a small inner hole that holds the pole itself. Rings and gates use the same mapping, so
    // every reading stays exact.
    const rim = cap * 1.14;
    const hole = radius * 3.6 + 4;
    const room = Math.min(
      (available.x1 - available.x0) / 2 - 58,
      (available.y1 - available.y0) / 2 - 24,
    );
    scale = Math.max(10, room - hole) / Math.sqrt(rim);
    toRadius = (d: number) => hole + scale * Math.sqrt(Math.max(0, d));
    radialPole = {
      x: (available.x0 + available.x1) / 2,
      y: (available.y0 + available.y1) / 2 + 4,
    };
    polePx =
      mode === "counter"
        ? { supporting: null, counter: radialPole }
        : mode === "supporting"
          ? { supporting: radialPole, counter: null }
          : { supporting: null, counter: null };
    const toPole = (node: BoundaryInferenceNode) =>
      pathDistance(
        mode === "counter"
          ? node.negative_connection
          : node.positive_connection,
      );
    rows.forEach((row, rowIndex) => {
      const sector = sectors.get(row.key)!;
      // An optional layout rank (View 4's origin bands) orders first; without it, distance to the pole.
      const rankOf = (node: BoundaryInferenceNode) => (node as { layout_rank?: number }).layout_rank ?? 0;
      const ordered = [...row.nodes].sort(
        (a, b) => rankOf(a) - rankOf(b) || toPole(a) - toPole(b) || a.case_id.localeCompare(b.case_id),
      );
      ordered.forEach((node, index) => {
        const teacher = teacherOf(node.case_id);
        const d = toPole(node);
        const r =
          mode === "untaught"
            ? toRadius(rim)
            : teacher
              ? 0
              : toRadius(Number.isFinite(d) ? clampD(d) : rim);
        const angle =
          sector.start +
          ((index + 0.5) / ordered.length) * (sector.end - sector.start);
        const [dx, dy] = pointRadial(angle, r);
        const x = radialPole!.x + dx,
          y = radialPole!.y + dy;
        placed.push({
          node,
          row: rowIndex,
          teacher,
          anchorX: x,
          anchorY: y,
          x,
          y,
          exactRadius: teacher ? undefined : r,
          reach: Number.isFinite(d)
            ? mode === "counter"
              ? "counter"
              : "supporting"
            : "none",
        });
      });
    });
  }

  // Teaching examples sit on their pole, fanned out when there are several.
  for (const kind of ["supporting", "counter"] as const) {
    const pole = polePx[kind];
    const teachers = placed.filter((item) => item.teacher === kind);
    teachers.forEach((item, index) => {
      const [dx, dy] =
        teachers.length > 1
          ? pointRadial((index / teachers.length) * 2 * Math.PI, radius * 2.6)
          : [0, 0];
      item.fx = (pole?.x ?? item.anchorX) + dx;
      item.fy = (pole?.y ?? item.anchorY) + dy;
      item.x = item.fx;
      item.y = item.fy;
    });
  }
  const simulation = forceSimulation(placed)
    .force("x", forceX<Placed>((item) => item.anchorX).strength(0.5))
    .force("y", forceY<Placed>((item) => item.anchorY).strength(0.5))
    .force(
      "collide",
      forceCollide<Placed>((item) =>
        item.teacher ? radius + 5 : radius + 3.2,
      ).iterations(3),
    )
    .stop();
  for (let tick = 0; tick < 160; tick += 1) simulation.tick();
  // Radial: the distance to the pole is data, so restore it exactly; only the angle moved, and it
  // stays inside the context's own petal.
  if (radialPole) {
    for (const item of placed) {
      if (item.teacher || item.exactRadius === undefined) continue;
      const sector = sectors.get(rows[item.row].key)!;
      const pad = Math.min(
        (radius + 2) / Math.max(1, item.exactRadius),
        (sector.end - sector.start) / 2,
      );
      const angle = Math.max(
        sector.start + pad,
        Math.min(
          sector.end - pad,
          radialAngle(item.x - radialPole.x, item.y - radialPole.y),
        ),
      );
      const [dx, dy] = pointRadial(angle, item.exactRadius);
      item.x = radialPole.x + dx;
      item.y = radialPole.y + dy;
    }
  }
  // Never let a glyph cross the frame. If the collision pass pushed any occurrence (with its ring
  // and selection halo) past the plot edge, shrink the whole drawing toward its centre; rings,
  // gates and petals scale with it, so every reading stays exact. A transition only interpolates
  // between two fitted layouts, so no frame of it can cut a circle off either.
  const margin = radius + 8;
  const box = {
    x0: available.x0 + margin,
    x1: available.x1 - margin,
    y0: available.y0 + margin,
    y1: available.y1 - margin,
  };
  const centre = radialPole ?? {
    x: (box.x0 + box.x1) / 2,
    y: (box.y0 + box.y1) / 2,
  };
  let fit = 1;
  for (const item of placed) {
    const dx = item.x - centre.x,
      dy = item.y - centre.y;
    if (item.x > box.x1 && dx > 0)
      fit = Math.min(fit, (box.x1 - centre.x) / dx);
    if (item.x < box.x0 && dx < 0)
      fit = Math.min(fit, (box.x0 - centre.x) / dx);
    if (item.y > box.y1 && dy > 0)
      fit = Math.min(fit, (box.y1 - centre.y) / dy);
    if (item.y < box.y0 && dy < 0)
      fit = Math.min(fit, (box.y0 - centre.y) / dy);
  }
  if (fit < 1) {
    const shrink = (point: { x: number; y: number }) => ({
      x: centre.x + (point.x - centre.x) * fit,
      y: centre.y + (point.y - centre.y) * fit,
    });
    for (const item of placed) {
      ({ x: item.x, y: item.y } = shrink(item));
      ({ x: item.anchorX, y: item.anchorY } = shrink({
        x: item.anchorX,
        y: item.anchorY,
      }));
      if (item.exactRadius !== undefined) item.exactRadius *= fit;
    }
    polePx = {
      supporting: polePx.supporting && shrink(polePx.supporting),
      counter: polePx.counter && shrink(polePx.counter),
    };
    const unfitted = toRadius;
    toRadius = (d: number) =>
      centre === radialPole ? unfitted(d) * fit : unfitted(d);
    scale *= fit;
  }
  // Hit areas: as large as 12px (a 24px target) but never past half the distance to the
  // nearest neighbour, so dense areas never let one glyph steal another's click.
  const delaunay = Delaunay.from(
    placed,
    (item) => item.x,
    (item) => item.y,
  );
  placed.forEach((item, index) => {
    let nearest = Infinity;
    for (const neighbour of delaunay.neighbors(index))
      nearest = Math.min(
        nearest,
        Math.hypot(
          placed[neighbour].x - item.x,
          placed[neighbour].y - item.y,
        ),
      );
    item.hit = Math.max(radius + 1, Math.min(12, nearest / 2));
  });
  const gatePx = {
    supporting:
      gates.change !== null
        ? radialPole
          ? toRadius(gateS)
          : gateS * scale
        : 0,
    counter:
      gates.keep !== null
        ? radialPole
          ? toRadius(gateC)
          : gateC * scale
        : 0,
  };
  return {
    placed,
    polePx,
    radialPole,
    toRadius,
    sectors,
    cap,
    gatePx,
    frame: available,
  };
}

// ── labelLayout.ts ────────────────────────────────────────────────────────────────────────────
/**
 * Group labels: a letter badge, the layout in plain words, and a mini row (one box per column)
 * with the counts. Each label fits the room on its side of the chart, stays inside the frame, and
 * is pushed clear of any label it would overlap.
 */
export function layoutGroupLabels(
  regions: Array<Region | null | undefined>,
  rows: ContextRow[],
  { width, captionHeight, plotHeight }: { width: number; captionHeight: number; plotHeight: number },
): LabelLayout[] {
  const items: LabelLayout[] = [];
  for (const region of regions) {
    if (!region) continue;
    const row = rows[region.index];
    const { anchor, x: ax, y: ay, side } = region.label;
    const room =
      anchor === "end"
        ? ax - 8
        : anchor === "start"
          ? width - 8 - ax
          : 2 * Math.min(ax - 8, width - 8 - ax);
    const badge = Math.max(11, row.letter.length * 4.6 + 4);
    const textRoom = Math.max(60, Math.min(170, room)) - badge - BADGE_GAP;
    const lines = wrapLabel(row.title, textRoom / NAME_CHAR, 2);
    const shown = Math.min(row.layout?.columns ?? 0, MAX_BOXES);
    const box = shown
      ? Math.max(
          2.5,
          Math.min(5, (Math.min(textRoom * 0.62, 92) - (shown - 1)) / shown),
        )
      : 0;
    const rowWidth = shown ? shown * box + (shown - 1) : 0;
    const cellCount = `${row.nodes.length} ${row.nodes.length === 1 ? "cell" : "cells"}`,
      tableCount = `${row.tables} ${row.tables === 1 ? "table" : "tables"}`;
    const countsRoom = textRoom - (rowWidth ? rowWidth + 5 : 0);
    const counts =
      [`${cellCount} · ${tableCount}`, cellCount].find(
        (variant) => variant.length * META_CHAR <= countsRoom,
      ) ?? cellCount;
    const lineWidth = Math.max(
      ...lines.map((text) => text.length * NAME_CHAR),
      (rowWidth ? rowWidth + 5 : 0) + counts.length * META_CHAR,
    );
    const labelWidth = badge + BADGE_GAP + lineWidth;
    const labelHeight = lines.length * NAME_LINE + META_LINE + 1;
    const x0 = Math.max(
      8,
      Math.min(
        width - 8 - labelWidth,
        anchor === "end"
          ? ax - labelWidth
          : anchor === "start"
            ? ax
            : ax - labelWidth / 2,
      ),
    );
    const top =
      side === "above"
        ? ay - labelHeight
        : side === "below"
          ? ay
          : ay - labelHeight / 2;
    items.push({
      index: region.index,
      x0,
      top,
      lines,
      counts,
      width: labelWidth,
      height: labelHeight,
      badge,
      shown,
      box,
      rowWidth,
    });
  }
  items.sort((a, b) => a.top - b.top);
  items.forEach((item, index) => {
    for (const earlier of items.slice(0, index)) {
      const overlapX =
        earlier.x0 < item.x0 + item.width &&
        item.x0 < earlier.x0 + earlier.width;
      if (overlapX && item.top < earlier.top + earlier.height + 2)
        item.top = earlier.top + earlier.height + 2;
    }
  });
  for (const item of items)
    item.top = Math.max(
      captionHeight + 2,
      Math.min(plotHeight - item.height - 2, item.top),
    );
  return items;
}

// ── petalRegions.ts ───────────────────────────────────────────────────────────────────────────
/**
 * Context regions of the evidence field: petals (annular sectors) around a radial pole, smoothed
 * hulls in the bipolar field. Each carries its label anchor and a hit test for brushing.
 */
export function contextRegions({
  rows,
  placed,
  radialPole,
  sectors,
  radius,
  axisY,
}: {
  rows: ContextRow[];
  /** Occurrences at their currently shown (animated) positions. */
  placed: Placed[];
  radialPole: { x: number; y: number } | null;
  sectors: Map<string, { start: number; end: number; mid: number }>;
  radius: number;
  /** The bipolar axis height: hulls above it label upward, below it downward. */
  axisY: number;
}): Array<Region | null> {
  return rows.map((row, index) => {
  const members = placed.filter(
    (item) => item.row === index && !item.teacher,
  );
  if (!members.length) return null;
  const pole = radialPole;
  if (pole) {
    const sector = sectors.get(row.key)!;
    const radii = members.map((item) =>
      Math.hypot(item.x - pole.x, item.y - pole.y),
    );
    const inner = Math.max(0, Math.min(...radii) - radius - 7),
      outer = Math.max(...radii) + radius + 7;
    const d =
      arc().cornerRadius(7)({
        innerRadius: inner,
        outerRadius: outer,
        startAngle: sector.start,
        endAngle: sector.end,
      }) ?? "";
    const [lx, ly] = pointRadial(sector.mid, outer + 10);
    const anchor: Region["label"]["anchor"] =
      Math.abs(lx) < 12 ? "middle" : lx > 0 ? "start" : "end";
    const vertical = ly / (outer + 10);
    const side: Region["label"]["side"] =
      vertical < -0.55 ? "above" : vertical > 0.55 ? "below" : "beside";
    return {
      index,
      d,
      transform: `translate(${pole.x} ${pole.y})`,
      label: { x: pole.x + lx, y: pole.y + ly, anchor, side },
      contains: (x: number, y: number) => {
        const r = Math.hypot(x - pole.x, y - pole.y),
          angle = radialAngle(x - pole.x, y - pole.y);
        return (
          r >= inner &&
          r <= outer &&
          angle >= sector.start &&
          angle <= sector.end
        );
      },
    };
  }
  const cloud: Array<[number, number]> = members.flatMap((item) =>
    Array.from(
      { length: 12 },
      (_, k) =>
        [
          item.x + Math.cos((k / 12) * 2 * Math.PI) * (radius + 8),
          item.y + Math.sin((k / 12) * 2 * Math.PI) * (radius + 8),
        ] as [number, number],
    ),
  );
  const hull = polygonHull(cloud) ?? cloud;
  const top = hull.reduce(
    (best, point) => (point[1] < best[1] ? point : best),
    hull[0],
  );
  const bottom = hull.reduce(
    (best, point) => (point[1] > best[1] ? point : best),
    hull[0],
  );
  const above = (top[1] + bottom[1]) / 2 < axisY;
  return {
    index,
    d: line().curve(curveCatmullRomClosed.alpha(0.5))(hull) ?? "",
    label: {
      x: (above ? top : bottom)[0],
      y: above ? top[1] - 4 : bottom[1] + 4,
      anchor: "middle",
      side: above ? "above" : "below",
    },
    contains: (x: number, y: number) => polygonContains(hull, [x, y]),
  };
  });
}
