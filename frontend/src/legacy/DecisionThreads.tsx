import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { brushY, interpolateRgb, scaleLinear, select } from "d3";
import type { BoundaryInference, BoundaryInferenceNode } from "../types";
import { caseBoundaryState, type WorkingBoundary } from "../state/boundaryState";
import { contextLean, fieldMode, gateMeasure, kernelDensity, leanFill, leanInk, leanText, proposalColor, proposalWord, type ContextRow } from "../views/petal-graph/layout/evidenceField";
import { bundleThreads, naturalBreaks, storylinePath } from "./threadBundles";
import { cx } from "../styles/boundaryUi";
import { direction, humanColor as human, selection } from "../styles/semanticColors";
import { outcomeMeta, outcomeOrder, type ThreadOutcome } from "./threadOutcome";
import { useMotion } from "../hooks/useMotion";
import { useSvgSize } from "../hooks/useSvgSize";

type Suggestion = BoundaryInferenceNode["suggestion"];
type Membership = "included" | "excluded" | "deferred" | "undecided";
type StageKey = "context" | "band" | "machine" | "human" | "outcome";
// Top → bottom on every stage runs from "keep" to "change", so threads mostly run straight across.
const machineOrder: Suggestion[] = ["likely_exclude", "unresolved", "likely_include"];
const humanOrder: Membership[] = ["excluded", "deferred", "undecided", "included"];
// Human decision blocks wear the shared human colours; undecided is the neutral outline step.
const humanColor: Record<Membership, string> = { ...human, undecided: direction.neutral.line };
const humanLabel: Record<Membership, string> = { included: "Include", excluded: "Exclude", deferred: "Defer", undecided: "Undecided" };
const INK = "#0b0b0b", INK_2 = "#52514e", MUTED = "#898781", GRID = "#e1e0d9";
const fmt = (value: number) => (Math.round(value * 100) / 100).toString();
const NO_CONTEXT = "__no_layout__";
type Zone = "keep" | "between" | "change";

type Segment = { key: string; label: string; short: string; ids: string[]; x: number; w: number; color: string; ink?: string };
type Thread = { id: string; suggestion: Suggestion; points: Array<[number, number]>; hasEvidence: boolean; color: string };
type Meta = Omit<Segment, "key" | "ids" | "x" | "w">;
// Review threads in the two-sided field lean towards the side whose support dominates — the same
// share the field's split rings show — so conflict still reads as a direction, not a flat grey.
const leanTowardsKeep = interpolateRgb(proposalColor.unresolved, proposalColor.likely_exclude);
const leanTowardsChange = interpolateRgb(proposalColor.unresolved, proposalColor.likely_include);

/** A small translucent label chip: readable over crossing threads without a text halo. */
function Chip({ x, y, text, anchor = "start", strong = false, muted = false }: { x: number; y: number; text: string; anchor?: "start" | "middle" | "end"; strong?: boolean; muted?: boolean }) {
  const spacing = strong || muted ? 0 : 0.5;
  // Uppercase titles run wider than mixed-case labels at the same size.
  const perCharacter = /[A-Z]/.test(text) && text === text.toUpperCase() ? 5.1 : 4.2;
  const width = text.length * (perCharacter + spacing) + 8;
  const left = anchor === "start" ? x - 4 : anchor === "end" ? x - width + 4 : x - width / 2;
  return <g>
    <rect x={left} y={y - 7.5} width={width} height="10.5" rx="3" fill="#ffffff" fillOpacity=".95" />
    <text x={x} y={y} textAnchor={anchor} fontSize="7" fontWeight={strong ? 700 : 800} letterSpacing={spacing} fill={strong ? INK : muted ? INK_2 : MUTED}>{text}</text>
  </g>;
}

/**
 * Stage geometry for a left → right flow: each stage is a label band followed by a column, and
 * groups stack top → bottom inside the column across [top, bottom].
 */
function stageGeometry(width: number, height: number, count: number) {
  const left = 10, right = width - 10, top = 50, bottom = height - 16;
  const labels = Array.from({ length: count }, () => 66);
  const rest = Math.max(0, right - left - labels.reduce((sum, value) => sum + value, 0));
  const column = Math.max(14, (rest * 0.32) / count);
  const gap = count > 1 ? (rest - column * count) / (count - 1) : 0;
  const colLeft: number[] = [];
  let cursor = left;
  for (let stage = 0; stage < count; stage += 1) { colLeft.push(cursor + labels[stage]); cursor += labels[stage] + column + gap; }
  const colRight = colLeft.map(x => x + column);
  const centre = colLeft.map(x => x + column / 2);
  return { left, right, top, bottom, labels, column, colLeft, colRight, centre };
}

/**
 * Five-stage geometry part-way through the outcome stage's entrance (t = 0 → 1): the first four
 * stages move from their four-stage places to their five-stage ones, and the outcome stage grows
 * out of the human-decision column, so nothing jumps when the stage appears or leaves.
 */
function revealGeometry(width: number, height: number, t: number) {
  const four = stageGeometry(width, height, 4), five = stageGeometry(width, height, 5);
  const mix = (a: number, b: number) => a + (b - a) * t;
  const column = mix(four.column, five.column);
  const colLeft = five.colLeft.map((x, stage) => mix(four.colLeft[Math.min(stage, 3)], x));
  return { ...five, column, colLeft, colRight: colLeft.map(x => x + column), centre: colLeft.map(x => x + column / 2) };
}

/**
 * Decision threads (View 6): every untaught occurrence is one thread flowing left → right through
 * its table layout, the quantity the machine's binding gate tests, the machine proposal, the human
 * decision and — once scope is authorized — the outcome for its link. Threads keep the machine
 * colour, so you can follow which occurrences pass the gate, which the machine proposes, what a
 * person decided and what will actually change. Stage order runs keep → change top to bottom to
 * minimise crossings. Hovering a group or a thread highlights those cases here and in the field;
 * clicking or brushing only selects.
 *
 * By default the threads are a storyline (see threadBundles): occurrences that share a group on
 * every stage run as adjacent lines, stages that group them identically merge, and order is chosen
 * to minimise crossings. "Show all threads" draws one free thread per occurrence over the
 * continuous evidence axis instead.
 */
export function DecisionThreads({ inference, rows, working, focusId, onHighlight, onCaseSelect, onGroupSelect, outcome = null, selectedIds, onClearSelection }: {
  inference: BoundaryInference;
  rows: ContextRow[];
  working: WorkingBoundary;
  focusId: string | null;
  onHighlight: (ids: Set<string> | null) => void;
  onCaseSelect: (id: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  /** Each occurrence's outcome once scope is authorized (backend projection); null hides the stage. */
  outcome?: Map<string, ThreadOutcome> | null;
  /** The current selection; a group selection (e.g. a brush in View 5) is highlighted here too. */
  selectedIds?: Set<string>;
  /** A click on empty space releases a group selection (here and in View 5). */
  onClearSelection?: () => void;
}) {
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(420, measuredWidth);
  const height = Math.max(180, measuredHeight);
  const brushRef = useRef<SVGGElement>(null);
  const [active, setActive] = useState<Set<string> | null>(null);
  const [showAll, setShowAll] = useState(false);
  const measure = useMemo(() => gateMeasure(inference), [inference]);
  // The outcome stage eases in and out: `reveal` runs 0 → 1 when it appears, and the last outcome
  // is held while it slides back out.
  const hasOutcome = Boolean(outcome);
  const revealTarget = useMemo(() => new Map([["reveal", [hasOutcome ? 1 : 0]]]), [hasOutcome]);
  const reveal = useMotion(revealTarget, () => [0]).values.get("reveal")?.[0] ?? 0;
  const [heldOutcome, setHeldOutcome] = useState(outcome);
  if (outcome && outcome !== heldOutcome) setHeldOutcome(outcome);
  const shownOutcome = outcome ?? (reveal > 0 ? heldOutcome : null);
  const stages: StageKey[] = useMemo(() => (shownOutcome ? ["context", "band", "machine", "human", "outcome"] : ["context", "band", "machine", "human"]), [shownOutcome]);
  // The layout is computed on the final geometry; drawing uses the in-between one.
  const finalGeo = stageGeometry(width, height, stages.length);
  const geo = stages.length === 5 ? revealGeometry(width, height, reveal) : finalGeo;
  const violinHalf = Math.min(17, geo.column / 2 + 6);
  const brushHalf = Math.min(17, finalGeo.column / 2 + 6);

  const layout = useMemo(() => {
    if (!measure) return null;
    const { top, bottom, centre } = stageGeometry(width, height, stages.length);
    const y = scaleLinear().domain(measure.domain).range([top + 6, bottom - 4]).clamp(true);
    const untaught = inference.nodes.filter(node => node.teaching_role === "none");
    const value = (node: BoundaryInferenceNode) => measure.value(node);
    const order = (a: BoundaryInferenceNode, b: BoundaryInferenceNode) => (value(a) ?? -1) - (value(b) ?? -1) || a.case_id.localeCompare(b.case_id);
    const human = (id: string) => caseBoundaryState(working, id).membership as Membership;
    const outcomeOf = (id: string): ThreadOutcome => shownOutcome?.get(id) ?? "unauthorized";
    const mean = (nodes: BoundaryInferenceNode[]) => { const values = nodes.map(value).filter((item): item is number => item !== null); return values.length ? values.reduce((a, b) => a + b, 0) / values.length : -1; };

    const segmentAxis = <K extends string>(groups: Array<{ key: K; label: string; short: string; nodes: BoundaryInferenceNode[]; color: string; ink?: string }>): Array<Segment & { nodes: BoundaryInferenceNode[] }> => {
      const shown = groups.filter(group => group.nodes.length);
      const gap = 4;
      const total = shown.reduce((sum, group) => sum + group.nodes.length, 0);
      const usable = bottom - top - gap * Math.max(0, shown.length - 1);
      let cursor = top;
      return shown.map(group => {
        const w = total ? (group.nodes.length / total) * usable : 0;
        const segment = { key: group.key, label: group.label, short: group.short, ids: group.nodes.map(node => node.case_id), x: cursor, w, color: group.color, ink: group.ink, nodes: [...group.nodes].sort(order) };
        cursor += w + gap;
        return segment;
      });
    };
    // Contexts top → bottom by mean gated value, so each context's threads run near its evidence.
    // Context segments wear the same outcome tint as their petal / hull in the evidence field.
    const mode = fieldMode(inference);
    const contextSegments = segmentAxis([...rows].map(row => { const lean = contextLean(row.nodes, mode); return { key: row.key, label: `${row.label} · ${row.title}`, short: row.letter, nodes: row.nodes.filter(node => node.teaching_role === "none"), color: leanFill(lean), ink: leanInk(lean) }; }).sort((a, b) => mean(a.nodes) - mean(b.nodes)));
    const contextRows = new Map(rows.map(row => [row.key, { row, lean: contextLean(row.nodes, mode) }]));
    const machineSegments = segmentAxis(machineOrder.map(suggestion => ({ key: suggestion, label: proposalWord[suggestion], short: proposalWord[suggestion], nodes: untaught.filter(node => node.suggestion === suggestion), color: proposalColor[suggestion] })));
    const humanSegments = segmentAxis(humanOrder.map(membership => ({ key: membership, label: humanLabel[membership], short: humanLabel[membership], nodes: untaught.filter(node => human(node.case_id) === membership), color: humanColor[membership] })));
    const outcomeSegments = shownOutcome ? segmentAxis(outcomeOrder.map(key => ({ key, label: outcomeMeta[key].label, short: outcomeMeta[key].short, nodes: untaught.filter(node => outcomeOf(node.case_id) === key), color: outcomeMeta[key].color }))) : [];
    // Within a segment, order by (machine, value) on later stages so parallel threads stay parallel.
    for (const segment of [...humanSegments, ...outcomeSegments]) segment.nodes.sort((a, b) => machineOrder.indexOf(a.suggestion) - machineOrder.indexOf(b.suggestion) || order(a, b));
    const slot = (segments: Array<Segment & { nodes: BoundaryInferenceNode[] }>) => {
      const map = new Map<string, number>();
      for (const segment of segments) segment.nodes.forEach((node, index) => map.set(node.case_id, segment.x + ((index + 0.5) / segment.nodes.length) * segment.w));
      return map;
    };
    const atContext = slot(contextSegments), atMachine = slot(machineSegments), atHuman = slot(humanSegments), atOutcome = slot(outcomeSegments);
    const bipolar = fieldMode(inference) === "bipolar";
    const threads: Thread[] = untaught.map(node => {
      const v = value(node);
      const color = node.suggestion === "unresolved" && bipolar && v !== null
        ? (v < 0.5 ? leanTowardsKeep(Math.min(1, (0.5 - v) / 0.5) * 0.85) : leanTowardsChange(Math.min(1, (v - 0.5) / 0.5) * 0.85))
        : proposalColor[node.suggestion];
      const points: Array<[number, number]> = [[centre[0], atContext.get(node.case_id) ?? top], [centre[1], v === null ? top : y(v)], [centre[2], atMachine.get(node.case_id) ?? top], [centre[3], atHuman.get(node.case_id) ?? top]];
      if (shownOutcome) points.push([centre[4], atOutcome.get(node.case_id) ?? top]);
      return { id: node.case_id, suggestion: node.suggestion, hasEvidence: v !== null, color, points };
    });
    const values = untaught.map(value).filter((item): item is number => item !== null);
    const density = kernelDensity(values, measure.domain);
    const peak = Math.max(1e-9, ...density.map(point => point.density));
    const half = Math.min(17, (stageGeometry(width, height, stages.length).column) / 2 + 6);
    const violin = density.length ? `M${density.map(point => `${centre[1] - (point.density / peak) * half},${y(point.x)}`).join("L")}L${[...density].reverse().map(point => `${centre[1] + (point.density / peak) * half},${y(point.x)}`).join("L")}Z` : "";

    // Storyline layout. Stages group occurrences: table layout, then natural-break clusters of
    // the gated value (gates are hard breaks, so no cluster straddles one), then the machine
    // proposal, the human decision and the outcome. Occurrences sharing every group bundle.
    const zoneOf = (v: number): Zone => {
      for (const gate of measure.gates) if (gate.side === "above" ? v >= gate.value : v <= gate.value) return gate.kind;
      return "between";
    };
    const single = measure.gates.length === 1 ? measure.gates[0] : null;
    const zoneMeta: Record<Zone, { label: string; color: string }> = {
      between: { label: !measure.gates.length ? "Values" : single ? `${single.side === "above" ? "Below" : "Above"} ${single.label}` : "Between the gates", color: "#a9a8a1" },
      change: { label: `Change zone (${measure.gates.find(gate => gate.kind === "change")?.label ?? "Change"})`, color: proposalColor.likely_include },
      keep: { label: `Keep zone (${measure.gates.find(gate => gate.kind === "keep")?.label ?? "Keep"})`, color: proposalColor.likely_exclude },
    };
    const clusterOf = new Map<string, string>();
    const clusterMeta = new Map<string, Meta & { zone: Zone | null; low: number }>();
    const withValue = untaught.filter(node => value(node) !== null);
    if (withValue.length < untaught.length) {
      clusterMeta.set("none", { label: "No path to a teaching example", short: "No path", color: "#ffffff", ink: MUTED, zone: null, low: -Infinity });
      for (const node of untaught) if (value(node) === null) clusterOf.set(node.case_id, "none");
    }
    const span = measure.domain[1] - measure.domain[0];
    const clusters = (["keep", "between", "change"] as const).flatMap(zone => {
      const members = withValue.filter(node => zoneOf(value(node)!) === zone);
      return naturalBreaks(members.map(node => value(node)!), { maxClusters: 3, fit: 0.8, minSpan: span * 0.03, minSize: Math.max(2, Math.ceil(members.length * 0.08)) }).map((indices, index) => {
        const values = indices.map(i => value(members[i])!);
        return { key: `${zone}-${index + 1}`, zone, ids: indices.map(i => members[i].case_id), low: Math.min(...values), high: Math.max(...values) };
      });
    }).sort((a, b) => a.low - b.low);
    // Ranges use the fewest decimals at which neighbouring clusters read as distinct.
    const digits = [2, 3, 4].find(places => clusters.every((cluster, index) => index === 0 || clusters[index - 1].high.toFixed(places) !== cluster.low.toFixed(places))) ?? 4;
    const show = (v: number) => Number(v.toFixed(digits)).toString();
    for (const cluster of clusters) {
      const range = show(cluster.low) === show(cluster.high) ? show(cluster.low) : `${show(cluster.low)}–${show(cluster.high)}`;
      clusterMeta.set(cluster.key, { label: `${zoneMeta[cluster.zone].label} · ${range}`, short: range, color: zoneMeta[cluster.zone].color, zone: cluster.zone, low: cluster.low });
      for (const id of cluster.ids) clusterOf.set(id, cluster.key);
    }
    const clusterOrder = [...clusterMeta.entries()].sort((a, b) => a[1].low - b[1].low).map(([key]) => key);
    const contextOf = new Map(rows.flatMap(row => row.nodes.map(node => [node.case_id, row.key] as const)));
    const ordered = [...untaught].sort((a, b) => machineOrder.indexOf(a.suggestion) - machineOrder.indexOf(b.suggestion) || order(a, b));
    const grouped = bundleThreads(
      ordered.map(node => ({ id: node.case_id, keys: [contextOf.get(node.case_id) ?? NO_CONTEXT, clusterOf.get(node.case_id)!, node.suggestion, human(node.case_id), ...(shownOutcome ? [outcomeOf(node.case_id)] : [])] })),
      [{ kind: "free", order: contextSegments.map(segment => segment.key) }, { kind: "fixed", order: clusterOrder }, { kind: "fixed", order: machineOrder }, { kind: "fixed", order: humanOrder }, ...(shownOutcome ? [{ kind: "fixed" as const, order: outcomeOrder }] : [])],
      { left: top, right: bottom },
    );
    const contextMeta = new Map<string, Meta>(contextSegments.map(segment => [segment.key, { label: segment.label, short: segment.short, color: segment.color, ink: segment.ink }]));
    const meta = [
      (key: string): Meta => contextMeta.get(key) ?? { label: "No table layout", short: "–", color: GRID },
      (key: string): Meta => clusterMeta.get(key)!,
      (key: string): Meta => ({ label: proposalWord[key as Suggestion], short: proposalWord[key as Suggestion], color: proposalColor[key as Suggestion] }),
      (key: string): Meta => ({ label: humanLabel[key as Membership], short: humanLabel[key as Membership], color: humanColor[key as Membership] }),
      (key: string): Meta => outcomeMeta[key as ThreadOutcome],
    ];
    const zoneOfCluster = (key: string) => clusterMeta.get(key)?.zone ?? null;
    return { y, contextSegments, machineSegments, humanSegments, outcomeSegments, threads, violin, noPath: untaught.length - values.length, untaughtCount: untaught.length, grouped, meta, zoneOfCluster, contextRows };
  }, [measure, inference, rows, working, shownOutcome, stages, width, height]);

  // Motion: each thread morphs to its new route; new threads unroll from their context; groups
  // slide and resize, new ones growing from zero height.
  const targetThreads = useMemo(() => new Map((layout?.threads ?? []).map(thread => [thread.id, thread.points.flat()])), [layout]);
  const threadMotion = useMotion(targetThreads, (_, to, shown) => shown
    ? to.map((__, index) => shown[index] ?? shown[shown.length - 2 + (index % 2)])
    : to.map((__, index) => to[index % 2]));
  // Toggling between the storyline and all threads glides the groups between the two layouts.
  const targetSegments = useMemo(() => {
    const map = new Map<string, number[]>();
    if (layout && showAll) for (const [stage, segments] of [["context", layout.contextSegments], ["machine", layout.machineSegments], ["human", layout.humanSegments], ["outcome", layout.outcomeSegments]] as const) for (const segment of segments) map.set(`${stage}:${segment.key}`, [segment.x, segment.w]);
    if (layout && !showAll) layout.grouped.blocks.forEach((blocks, layer) => { for (const block of blocks) map.set(`${stages[layer]}:${block.key}`, [block.x, block.w]); });
    return map;
  }, [layout, showAll, stages]);
  const segmentMotion = useMotion(targetSegments, (_, to) => [to[0], 0]);
  const targetLines = useMemo(() => layout?.grouped.lineX ?? new Map<string, number[]>(), [layout]);
  // A line gaining (or losing) the outcome stage keeps its route and extends from its last stage.
  const lineMotion = useMotion(targetLines, (_, to, shown) => shown ? to.map((__, index) => shown[index] ?? shown[shown.length - 1]) : to.map(() => to[0]));

  const evidenceX = geo.centre[1], brushX = finalGeo.centre[1];
  useEffect(() => {
    const node = brushRef.current;
    if (!node || !layout || !measure) return;
    const behaviour = brushY()
      .extent([[brushX - brushHalf - 6, finalGeo.top], [brushX + brushHalf + 6, finalGeo.bottom]])
      .on("end", event => {
        if (!event.sourceEvent || !event.selection) return;
        const [low, high] = (event.selection as [number, number]).map(value => layout.y.invert(value)).sort((a, b) => a - b);
        const ids = inference.nodes.filter(item => item.teaching_role === "none").filter(item => { const value = measure.value(item); return value !== null && value >= low && value <= high; }).map(item => item.case_id);
        select(node).call(behaviour.move, null);
        if (ids.length) onGroupSelect?.(`threads-brush-${fmt(low)}-${fmt(high)}`, `${measure.label.startsWith("supporting share") ? "Support share" : "Connection"} ${fmt(low)}–${fmt(high)} · ${ids.length}`, ids);
      });
    const group = select(node);
    group.call(behaviour);
    return () => { group.on(".brush", null); };
  }, [layout, measure, inference, brushX, brushHalf, finalGeo.top, finalGeo.bottom, onGroupSelect, showAll]);

  if (!measure || !layout) {
    return <div data-testid="decision-threads" className="grid h-full place-items-center p-3 text-center text-[10px] text-[#52514e]">Mark a supporting example or counterexample to see each occurrence's path from context to decision.</div>;
  }

  const emphasise = (ids: Set<string> | null) => { setActive(ids); onHighlight(ids); };
  const shownThreads = layout.threads.map(thread => {
    const flat = threadMotion.values.get(thread.id);
    // Stage x follows the drawn geometry, so threads move with the columns as the outcome stage enters.
    return { ...thread, points: thread.points.map(([, y], index) => [geo.centre[index] ?? flat?.[index * 2] ?? 0, flat && flat.length === thread.points.length * 2 ? flat[index * 2 + 1] : y] as [number, number]) };
  });
  // Selections carry ids in inference order, whichever way groups are drawn.
  const rank = new Map(inference.nodes.map((node, index) => [node.case_id, index]));
  const canonical = (ids: string[]) => [...ids].sort((a, b) => rank.get(a)! - rank.get(b)!);
  const shownSegments = (stage: string, segments: Segment[]) => segments.map(segment => {
    const value = segmentMotion.values.get(`${stage}:${segment.key}`);
    return value ? { ...segment, x: value[0], w: value[1] } : segment;
  });
  // A hover here dims the rest; otherwise a group selection made anywhere (a brush in View 5, a
  // gate, a layout) does. The focused case is simply drawn on top.
  const lit = active ?? (selectedIds && selectedIds.size > 1 ? selectedIds : null);
  // Free threads curve horizontally between stages.
  const threadPath = (points: Thread["points"]) => {
    let d = `M${points[0][0]},${points[0][1]}`;
    for (let index = 1; index < points.length; index += 1) {
      const [px, py] = points[index - 1], [qx, qy] = points[index], mid = (px + qx) / 2;
      d += ` C${mid},${py} ${mid},${qy} ${qx},${qy}`;
    }
    return d;
  };
  const baseOpacity = layout.threads.length > 250 ? 0.2 : layout.threads.length > 100 ? 0.35 : 0.55;
  const pending = inference.nodes.filter(node => node.teaching_role === "none" && node.suggestion !== "unresolved" && caseBoundaryState(working, node.case_id).membership === "undecided").length;
  const stageTitles: Record<StageKey, string> = { context: "TABLE LAYOUT", band: measure.label.toUpperCase(), machine: "MACHINE PROPOSAL", human: "HUMAN DECISION", outcome: "OUTCOME" };
  // Table-layout labels: the count, then the letter in the same tinted badge View 5 uses.
  const layoutLabel = (row: ContextRow, lean: number, count: number, right: number, gy: number, gh: number) => {
    const badge = Math.max(11, row.letter.length * 4.6 + 4);
    const cy = gy + gh / 2;
    return <g data-testid="threads-layout-label" pointerEvents="none">
      <rect x={right - badge} y={cy - 5.5} width={badge} height="11" rx="3" fill={leanFill(lean)} stroke={leanInk(lean)} strokeWidth="1" />
      <text x={right - badge / 2} y={cy + 2.8} textAnchor="middle" fontSize="7.5" fontWeight="800" fill={leanText(lean)}>{row.letter}</text>
      {gh >= 6 && <text x={right - badge - 3} y={cy + 2.6} textAnchor="end" fontSize="7.5" fontWeight="700" fill={INK}>{count}</text>}
    </g>;
  };
  // A group's label sits in the band left of its column: "count name", else the name, else the count.
  const groupLabel = (count: number, short: string, room: number) => [`${count} ${short}`, short, `${count}`].find(text => text.length * 4.4 + 6 <= room) ?? "";
  const groupHandle = (stage: StageKey, index: number, key: string, info: Meta, ids: string[], gy: number, gh: number, mark: ReactNode) => {
    const layoutRow = stage === "context" ? layout.contextRows.get(key) : undefined;
    const label = !layoutRow && gh >= 6 ? groupLabel(ids.length, info.short, geo.labels[index] - 6) : "";
    const lx = geo.colLeft[index] - 4, ly = gy + gh / 2 + 2.6;
    return <g key={key} data-testid={`threads-${stage}-${key}`} role="button" tabIndex={0} aria-label={`Select ${info.label}: ${ids.length} occurrences`}
      className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-sky-500"
      onMouseEnter={() => emphasise(new Set(ids))} onMouseLeave={() => emphasise(null)} onFocus={() => emphasise(new Set(ids))} onBlur={() => emphasise(null)}
      onClick={() => onGroupSelect?.(`threads-${stage}-${key}`, `${info.label} · ${ids.length}`, ids)}>
      <title>{`${info.label}: ${ids.length} (${Math.round((ids.length / layout.untaughtCount) * 100)}%)`}</title>
      <rect x={geo.colLeft[index] - geo.labels[index] + 4} y={gy} width={geo.labels[index]} height={Math.max(4, gh)} fill="transparent" />
      {mark}
      {layoutRow && layoutLabel(layoutRow.row, layoutRow.lean, ids.length, geo.colLeft[index] - 4, gy, gh)}
      {label && <>
        <rect x={lx - label.length * 4.4 - 3} y={ly - 7.6} width={label.length * 4.4 + 6} height="9.5" rx="3" fill="#ffffff" fillOpacity=".9" />
        <text x={lx} y={ly} textAnchor="end" fontSize="7.5" fill={INK_2}>
          {label === `${ids.length} ${info.short}` ? <><tspan fontWeight="700" fill={INK}>{ids.length}</tspan> {info.short}</> : <tspan fontWeight="700" fill={INK}>{label}</tspan>}
        </text>
      </>}
    </g>;
  };

  // Storyline geometry: lines run straight through each column and curve only in the gap before
  // the next stage's label band, as in a storyline.
  const { unit, runs, blocks } = layout.grouped;
  const lineStart = geo.colLeft.map((x, stage) => stage === 0 ? x : x - geo.labels[stage] * 0.55);
  const lineFor = (id: string) => { const ys = lineMotion.values.get(id) ?? layout.grouped.lineX.get(id); return ys ? storylinePath(ys, lineStart, geo.colRight, true) : ""; };
  const shownBlock = (layer: number, block: { key: string; x: number; w: number }) => segmentMotion.values.get(`${stages[layer]}:${block.key}`) ?? [block.x, block.w];
  const lineOpacity = layout.untaughtCount > 250 ? 0.35 : layout.untaughtCount > 100 ? 0.55 : 0.8;
  const lineWidth = Math.max(0.5, Math.min(1.3, unit * 0.5));
  // Where a gate falls between two clusters of different zones on the evidence stage.
  const evidenceBlocks = blocks[1].map(block => { const [y, h] = shownBlock(1, block); return { ...block, x: y, w: h, zone: layout.zoneOfCluster(block.key) }; });
  const gateAt = (kind: Zone) => {
    for (let index = 0; index + 1 < evidenceBlocks.length; index += 1) {
      const a = evidenceBlocks[index], b = evidenceBlocks[index + 1];
      if (a.zone !== b.zone && (a.zone === kind || b.zone === kind)) return (a.x + a.w + b.x) / 2;
    }
    return null;
  };
  const unplacedGates = measure.gates.filter(gate => gateAt(gate.kind) === null);

  const storyline = <g data-testid="threads-storyline">
    {/* Blocks: one grey sleeve per group, spanning every stage of a merged run. */}
    <g data-testid="threads-sleeves" pointerEvents="none">
      {runs.flatMap(([first, last]) => blocks[first].map(block => {
        const [by, bh] = shownBlock(first, block);
        return <rect key={`sleeve-${first}-${block.key}`} data-testid="threads-sleeve" data-rows={`${first}-${last}`} x={geo.colLeft[first]} y={by} width={geo.colRight[last] - geo.colLeft[first]} height={Math.max(1.5, bh)} rx="2" fill="#f1f0f8" stroke="#dedbea" strokeWidth=".6" />;
      }))}
    </g>
    {/* Gates that fall between clusters on the evidence stage. */}
    <g pointerEvents="none">
      {measure.gates.map(gate => {
        const gy = gateAt(gate.kind);
        return gy === null ? null : <line key={`gate-${gate.label}`} x1={geo.colLeft[1] - 6} x2={geo.colRight[1] + 6} y1={gy} y2={gy} stroke={gate.color} strokeWidth="1.4" strokeDasharray="3 2" />;
      })}
    </g>
    {/* Lines: one per occurrence, machine colour, adjacent to the occurrences that share its path. */}
    <g data-testid="threads-lines" fill="none" pointerEvents="none">
      {layout.threads.map(thread => <path key={thread.id} data-testid="decision-thread" data-case-id={thread.id} d={lineFor(thread.id)} stroke={thread.color} strokeWidth={lit?.has(thread.id) ? Math.max(1.4, lineWidth) : lineWidth}
        strokeOpacity={lit ? (lit.has(thread.id) ? 0.95 : 0.07) : lineOpacity} />)}
      {focusId && layout.grouped.lineX.has(focusId) && <path data-testid="threads-focus" d={lineFor(focusId)} stroke={selection} strokeWidth="1.8" strokeOpacity=".95" />}
    </g>
    {/* Hit paths before the group handles, so labels stay hoverable over dense lines. */}
    <g fill="none">
      {layout.threads.map(thread => <path key={`hit-${thread.id}`} data-testid={`thread-hit-${thread.id}`} d={lineFor(thread.id)} stroke="transparent" strokeWidth={Math.max(3, unit)} className="cursor-pointer"
        onMouseEnter={() => emphasise(new Set([thread.id]))} onMouseLeave={() => emphasise(null)} onClick={() => onCaseSelect(thread.id)}>
        <title>{`${thread.id} · machine ${proposalWord[thread.suggestion].toLowerCase()}`}</title>
      </path>)}
    </g>
    {/* Stage headers and group handles: title, each group's side bar and label. */}
    {stages.map((stage, index) => <g key={stage} data-testid={`threads-axis-${stage}`} opacity={stage === "outcome" ? reveal : 1}>
      <Chip x={geo.colLeft[index] - geo.labels[index] + 4} y={40} text={stageTitles[stage]} />
      {blocks[index].map(block => {
        const [by, bh] = shownBlock(index, block), info = layout.meta[index](block.key);
        return groupHandle(stage, index, block.key, info, canonical(block.ids), by, bh,
          <rect x={geo.colLeft[index]} y={by} width="3.5" height={Math.max(1.5, bh)} rx="1" fill={info.color} stroke={info.ink} strokeWidth={info.ink ? 0.8 : 0} />);
      })}
    </g>)}
    <g data-testid="threads-evidence-labels" pointerEvents="none">
      {measure.gates.map(gate => {
        const gy = gateAt(gate.kind);
        return gy === null ? null : <g key={gate.label} data-testid="threads-gate"><Chip x={geo.colRight[1] + 9} y={gy + 3} text={gate.label} strong /></g>;
      })}
      {/* A gate with every cluster on one side has no boundary to sit on; it is listed instead. */}
      {unplacedGates.map((gate, index) => <g key={gate.label} data-testid="threads-gate"><Chip x={geo.colLeft[1] - geo.labels[1] + 4 + index * 70} y={height - 4} text={gate.label} strong /></g>)}
    </g>
    {pending > 0 && <Chip x={geo.right} y={height - 4} text={`${pending} proposals await a decision`} anchor="end" muted />}
  </g>;

  const segmentStage = (stage: StageKey, segments: Segment[]) => {
    const index = stages.indexOf(stage);
    if (index < 0) return null;
    const x = geo.centre[index];
    return <g data-testid={`threads-axis-${stage}`} opacity={stage === "outcome" ? reveal : 1}>
      <Chip x={geo.colLeft[index] - geo.labels[index] + 4} y={40} text={stageTitles[stage]} />
      {segments.map(segment => groupHandle(stage, index, segment.key, segment, segment.ids, segment.x, segment.w,
        <rect x={x - 3.5} y={segment.x} width="7" height={Math.max(1.5, segment.w)} rx="3" fill={segment.color} stroke={segment.ink} strokeWidth={segment.ink ? 1 : 0} />))}
    </g>;
  };

  return <div data-testid="decision-threads" data-grouped={!showAll} data-stages={stages.length} className="relative h-full min-h-0 overflow-hidden">
    <button type="button" data-testid="threads-show-all" aria-pressed={showAll} onClick={() => { setShowAll(value => !value); emphasise(null); }}
      title={showAll ? "Group occurrences that take the same path into bundles" : "Draw one free-running thread per occurrence"}
      className="absolute right-[10px] top-[4px] z-10 flex items-center gap-1 rounded-full border border-[#e1e0d9] bg-white/95 px-1.5 py-px text-[8px] font-semibold text-[#52514e] hover:border-[#898781] focus-visible:outline-2 focus-visible:outline-sky-500">
      <span aria-hidden="true" className={cx("relative h-2 w-3.5 rounded-full transition-colors", showAll ? "bg-[#0284c7]" : "bg-[#d4d3cc]")}>
        <span className={cx("absolute top-px h-1.5 w-1.5 rounded-full bg-white transition-all", showAll ? "left-[7px]" : "left-px")} />
      </span>
      Show all threads
    </button>
    <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} className="block h-full w-full"
      onClick={event => { if (!(event.target as Element).closest("[role=button], [data-testid^=thread-hit-], [data-testid=threads-brush]")) onClearSelection?.(); }}
      aria-label={`Decision threads: each occurrence from its context, through ${measure.label} and the machine gate, to the machine proposal, the human decision${outcome ? " and the outcome" : ""}`}>
      <text x={geo.left} y="11" fontSize="7.5" fontWeight="800" letterSpacing=".5" fill={INK_2}>DECISION THREADS</text>
      <g data-testid="threads-legend" transform={`translate(${geo.left + 104} 11)`} fontSize="7" fill={INK_2}>
        {machineOrder.slice().reverse().map((suggestion, index) => <g key={suggestion} transform={`translate(${index * 46} 0)`}>
          <line x1="0" x2="10" y1="-2.5" y2="-2.5" stroke={proposalColor[suggestion]} strokeWidth="2" />
          <text x="13" y="0">{proposalWord[suggestion]}</text>
        </g>)}
        <text x="140" y="0" fill={MUTED}>{showAll ? "one thread per untaught cell" : `${layout.untaughtCount} cells · ${layout.grouped.bundles.length} shared paths`}{fieldMode(inference) === "bipolar" ? " · review leans by share" : ""}</text>
      </g>

      {!showAll ? storyline : <>
      {/* Evidence axis: gate regions, density violin, gates, ticks (values run top → bottom). */}
      <g data-testid="threads-evidence" pointerEvents="none">
        {measure.gates.map(gate => {
          const gy = layout.y(gate.value);
          return <rect key={`zone-${gate.label}`} x={evidenceX - violinHalf - 5} y={gate.side === "above" ? gy : geo.top} width={2 * violinHalf + 10} height={gate.side === "above" ? geo.bottom - gy : gy - geo.top} fill={gate.color} fillOpacity=".06" />;
        })}
        <path key={inference.result_key} className="field-fade-in" data-testid="threads-violin" d={layout.violin} transform={`translate(${evidenceX - brushX} 0)`} fill="#898781" fillOpacity=".16" />
        <line x1={evidenceX} x2={evidenceX} y1={geo.top} y2={geo.bottom} stroke={GRID} />
        {measure.gates.map(gate => {
          const gy = layout.y(gate.value);
          return <line key={gate.label} x1={evidenceX - violinHalf - 6} x2={evidenceX + violinHalf + 6} y1={gy} y2={gy} stroke={gate.color} strokeWidth="1.6" />;
        })}
      </g>
      <g ref={brushRef} data-testid="threads-brush" />

      {/* Threads: one per occurrence, machine colour; the focused case on top in the selection colour. */}
      <g data-testid="threads-lines" fill="none">
        {shownThreads.map(thread => {
          const on = lit ? lit.has(thread.id) : false;
          return <path key={thread.id} data-testid="decision-thread" data-case-id={thread.id} d={threadPath(thread.points)} stroke={thread.color}
            strokeWidth={on ? 1.8 : 1.2} strokeOpacity={(lit ? (on ? 0.9 : 0.06) : baseOpacity) * (thread.hasEvidence ? 1 : 0.5)} pointerEvents="none" />;
        })}
        {/* Rug: where each thread crosses the evidence axis — its exact value against the gate. */}
        <g data-testid="threads-rug">
          {shownThreads.filter(thread => thread.hasEvidence).map(thread => {
            const on = lit ? lit.has(thread.id) : true;
            return <circle key={`rug-${thread.id}`} cx={thread.points[1][0]} cy={thread.points[1][1]} r="2.2" fill={thread.color} stroke="#ffffff" strokeWidth="1" opacity={on ? 1 : 0.15} pointerEvents="none" />;
          })}
        </g>
        {focusId && (() => { const thread = shownThreads.find(item => item.id === focusId); return thread ? <path d={threadPath(thread.points)} stroke={selection} strokeWidth="2" strokeOpacity=".95" pointerEvents="none" /> : null; })()}
        {shownThreads.map(thread => <path key={`hit-${thread.id}`} data-testid={`thread-hit-${thread.id}`} d={threadPath(thread.points)} stroke="transparent" strokeWidth="6" className="cursor-pointer"
          onMouseEnter={() => emphasise(new Set([thread.id]))} onMouseLeave={() => emphasise(null)} onClick={() => onCaseSelect(thread.id)}>
          <title>{`${thread.id} · machine ${proposalWord[thread.suggestion].toLowerCase()}`}</title>
        </path>)}
      </g>

      {/* Labels on small chips so crossing threads never bury them. */}
      <g data-testid="threads-evidence-labels" pointerEvents="none">
        <Chip x={geo.colLeft[1] - geo.labels[1] + 4} y={40} text={measure.label.toUpperCase()} />
        {measure.gates.map(gate => <g key={gate.label} data-testid="threads-gate"><Chip x={evidenceX + violinHalf + 9} y={layout.y(gate.value) + 3} text={gate.label} strong /></g>)}
        {layout.y.ticks(4).map(tick => <Chip key={tick} x={evidenceX - violinHalf - 8} y={layout.y(tick) + 3} text={fmt(tick)} anchor="end" muted />)}
        {layout.noPath > 0 && <Chip x={geo.colLeft[1] - geo.labels[1] + 4} y={height - 4} text={`${layout.noPath} no path`} muted />}
      </g>
      {segmentStage("context", shownSegments("context", layout.contextSegments))}
      {segmentStage("machine", shownSegments("machine", layout.machineSegments))}
      {segmentStage("human", shownSegments("human", layout.humanSegments))}
      {segmentStage("outcome", shownSegments("outcome", layout.outcomeSegments))}
      {pending > 0 && <Chip x={geo.right} y={height - 4} text={`${pending} proposals await a decision`} anchor="end" muted />}
      </>}
    </svg>
  </div>;
}
