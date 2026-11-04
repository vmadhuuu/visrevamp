import { arc, brush, line, pointer, select, zoom, zoomIdentity, type ZoomBehavior, type ZoomTransform } from "d3";
import { Blend, Minus, Plus, RotateCcw } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { labelKey } from "../../../governance/decisionForm";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { useSvgSize } from "../../../hooks/useSvgSize";
import { evidencePath, hoverFocus, selection } from "../../../styles/semanticColors";
import type { OutcomeStatus, PlanBlock, PlanOutcome } from "../../../types";
import { BADGE_GAP, GRID, INK, INK_2, MUTED, NAME_LINE, SURFACE } from "../evidence-field/fieldConstants";
import { leanFill, leanInk, leanText, pathDistance } from "../layout/evidenceField";
import { CAPTION_HEIGHT, consequenceLayout, type ContextSeed, type OverlayItem } from "./consequenceLayout";
import { type OutcomeDiff, type OverlapPart, type OverlayOutcome, type OverlayTarget, OVERLAP_PARTS, entityDistribution, groupSummary, overlapParts, petalDistribution } from "./consequenceModel";

const blockKey = (block: PlanBlock) => labelKey(block.would_assign);
const conflictKey = (item: PlanOutcome["conflicting"][number]) => labelKey(item.proposed);
const NO_TARGET: OverlayTarget = { key: "unresolved", letter: "?", text: "no label", color: "#ffffff", kind: "missing" };
/** A/B outcome difference: a dashed dark-amber ring (conflict uses the lighter amber). */
export const DIFFER = "#7c3d06";
/** Applicability of candidate A and B: blue and gold glows that multiply where both apply (the original gate glows). */
export const APPLIES = { A: "#2a78d6", B: "#cca21e" } as const;
const NEUTRAL_RING = "#b8b6c4";
/** Retained in summaries: a light tint of its hue, so what changes stands out. */
const RETAINED_TINT = "#c5dccb";
const summaryColor = (status: OutcomeStatus) => (status === "retained" ? RETAINED_TINT : OUTCOME[status].color);

/** Ring per status: the outcome grammar's colour plus a form, so status is never colour alone. */
const RING: Record<OutcomeStatus, { width: number; dash?: string }> = {
  changed: { width: 1.9 },
  retained: { width: 1 },
  blocked: { width: 1.3 },
  conflicting: { width: 1.8 },
  unresolved: { width: 1.1, dash: "1.8 1.4" },
};

/** What the shown candidate is. */
export type Hub = { letter: string; title: string; detail: string };
/** Where the candidates' own decisions apply (planner scope membership), or why that is not shown. */
export type Applicability = { a: Set<string>; b: Set<string>; aLabel: string; bLabel: string } | { unavailable: string };

type Props = {
  items: OverlayItem[];
  /** The population's most typical context (the pole) and context similarities, label-blind. */
  seed: ContextSeed;
  outcomes: Map<string, OverlayOutcome>;
  /** No decision applies to the shown candidate: show context and current labels, not outcomes. */
  structure?: boolean;
  diffs: OutcomeDiff[];
  comparing?: boolean;
  applicability?: Applicability;
  targets: Map<string, OverlayTarget>;
  hub: Hub;
  surfaceOf: (caseId: string) => string;
  documentOf: (caseId: string) => string;
  panelOf?: (caseId: string) => { marked: number; size: number } | null;
  decisionText: (decisionId: string) => string;
  selectedCaseId: string | null;
  groupingLabel?: string;
  emphasis?: Set<string> | null;
  workingName?: string;
  onInspectGroup?: (key: string, label: string, caseIds: string[]) => void;
  onInspectOverlap?: (label: string, caseIds: string[]) => void;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

const PART_WORDS: Record<OverlapPart, string> = { aOnly: "A only", both: "both A and B", bOnly: "B only", neither: "neither" };

/** Proportional segments with a surface gap (petal label bars). */
function Segments({ parts, width, height = 4 }: { parts: Array<{ key: string; count: number; color: string; title: string; hollow?: boolean }>; width: number; height?: number }) {
  const total = Math.max(1, parts.reduce((sum, part) => sum + part.count, 0));
  let x = 0;
  return <>{parts.filter((part) => part.count > 0).map((part) => {
    const w = (part.count / total) * width;
    const at = x; x += w;
    return <rect key={part.key} x={at + 0.4} width={Math.max(1, w - 0.8)} height={height} rx=".8" fill={part.color} stroke={part.hollow ? MUTED : "none"} strokeWidth=".6"><title>{part.title}: {part.count}</title></rect>;
  })}</>;
}

/**
 * View 4's Consequences field: the original evidence field (its layout engine, petal regions,
 * reference rings, labels, links and glyphs) with governance semantics. The pole is the
 * population's most typical context; a mention's radius is its context similarity to it; petals
 * are context groups. Cores are current (working) entities, rings the reference planner's outcomes,
 * a chip the proposed target. A petal leans blue where the planner changes its mentions, green
 * where a decision keeps them, and stays gold (no lean) otherwise, as in the original. An optional
 * layer shows where candidate A's and B's own decisions apply, from the planner's scope membership.
 * Read-only: it selects, brushes, zooms and inspects; it never decides, saves or applies.
 */
export function ConsequenceField({ items, seed, outcomes, structure = false, diffs, comparing = false, applicability, targets, hub, surfaceOf, documentOf, panelOf, decisionText, selectedCaseId, groupingLabel = "Document", emphasis = null, workingName, onInspectGroup, onInspectOverlap, onCaseSelect, onGroupSelect, onHoverCase }: Props) {
  const uid = useId().replace(/:/g, "");
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const plotHeight = Math.max(240, measuredHeight);
  const documentRef = useRef(documentOf);
  documentRef.current = documentOf;
  const layout = useMemo(() => consequenceLayout(items, seed, { width, height: plotHeight }, groupingLabel, (id) => documentRef.current(id)), [items, seed, width, plotHeight, groupingLabel]);
  const r = layout.radius;
  const pole = layout.radialPole;
  const diffOf = useMemo(() => new Map(diffs.map((diff) => [diff.caseId, diff])), [diffs]);
  const summary = useMemo(() => groupSummary(new Map(items.map((item) => [item.caseId, item.group])), outcomes, diffs), [items, outcomes, diffs]);
  const position = useMemo(() => new Map(layout.placed.map((item) => [item.node.case_id, item])), [layout]);
  const target = (key: string | null) => (key ? targets.get(key) : undefined) ?? NO_TARGET;
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hoverRow, setHoverRow] = useState<number | null>(null);
  const [hoveredPart, setHoveredPart] = useState<OverlapPart | null>(null);
  const [showApplies, setShowApplies] = useState(false);
  const brushRef = useRef<SVGGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const applies = applicability && "a" in applicability ? applicability : null;
  const overlapOn = Boolean(applies && showApplies);
  const allIds = useMemo(() => items.map((item) => item.caseId), [items]);
  const parts = useMemo(() => (applies ? overlapParts(allIds, applies.a, applies.b) : null), [applies, allIds]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    // Wheel zooms; Shift-drag pans (a plain drag brushes); double-click resets.
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 8])
      .filter((event) => event.type === "wheel" || (event.type === "mousedown" && event.shiftKey))
      .on("zoom", (event) => setView(event.transform));
    zoomRef.current = behaviour;
    const chosen = select(svg).call(behaviour);
    chosen.on("dblclick.zoom", null).on("dblclick.reset", () => chosen.call(behaviour.transform, zoomIdentity));
    return () => { chosen.on(".zoom", null).on("dblclick.reset", null); };
  }, [svgRef]);
  const zoomBy = (factor: number | null) => {
    const svg = svgRef.current, behaviour = zoomRef.current;
    if (!svg || !behaviour) return;
    if (factor === null) select(svg).call(behaviour.transform, zoomIdentity);
    else select(svg).call(behaviour.scaleBy, factor);
  };

  const inspectRow = (index: number) => {
    const row = layout.rows[index];
    if (row) onInspectGroup?.(row.key, row.title, row.caseIds);
  };
  // The brush sits above the petals: a plain click (no rectangle) inspects the petal under the pointer.
  const regionsRef = useRef(layout.regions);
  regionsRef.current = layout.regions;
  const inspectRef = useRef(inspectRow);
  inspectRef.current = inspectRow;
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush().extent([[0, 0], [width, plotHeight]]).filter((event) => !event.shiftKey && !event.button).on("end", (event) => {
      const area = event.selection as [[number, number], [number, number]] | null;
      if (!event.sourceEvent) return;
      if (!area) {
        const [x, y] = pointer(event.sourceEvent, node);
        const region = regionsRef.current.find((item) => item?.contains(x, y));
        if (region) inspectRef.current(region.index);
        return;
      }
      if (!onGroupSelect) return;
      const [[x0, y0], [x1, y1]] = area;
      const ids = layout.placed.filter((item) => item.x >= x0 && item.x <= x1 && item.y >= y0 && item.y <= y1).map((item) => item.node.case_id);
      select(node).call(behaviour.move, null);
      if (ids.length) onGroupSelect(`overlay-brush-${Math.round(x0)}-${Math.round(y0)}`, `Brushed · ${ids.length}`, ids);
    });
    select(node).call(behaviour);
    return () => { select(node).on(".brush", null); };
  }, [layout, width, plotHeight, onGroupSelect]);

  const differing = comparing && diffs.length > 0;
  const partSet = hoveredPart && parts ? new Set(parts[hoveredPart]) : null;
  /** How strongly a mention is drawn: a hovered overlap part, a highlight from another view, or the A/B differences. */
  const weight = (id: string) => {
    if (id === selectedCaseId) return 1;
    if (partSet) return partSet.has(id) ? 1 : 0.2;
    if (emphasis) return emphasis.has(id) ? 1 : 0.2;
    if (differing) return diffOf.has(id) ? 1 : 0.4;
    return 1;
  };

  /**
   * A petal's lean, the original diverging scale: toward blue by the share of mentions the planner
   * changes, toward green by the share a decision keeps (blocked, or retained by a deciding
   * decision), gold (no lean) when nothing applies. With no decision every petal is gold.
   */
  const leanOf = (ids: string[]) => {
    if (structure) return 0;
    let changed = 0, kept = 0;
    for (const id of ids) {
      const outcome = outcomes.get(id);
      if (outcome?.status === "changed") changed += 1;
      else if (outcome?.status === "blocked" || (outcome?.status === "retained" && outcome.decidedBy.length)) kept += 1;
    }
    return (changed - kept) / Math.max(1, ids.length);
  };
  const leans = layout.rows.map((row) => leanOf(row.caseIds));

  const ringFor = (outcome: OverlayOutcome | undefined, radius: number) => {
    if (!outcome || structure) return <circle r={radius} fill="none" stroke={NEUTRAL_RING} strokeWidth="1" />;
    const style = RING[outcome.status];
    if (outcome.status === "conflicting" && outcome.towards.length > 1) {
      // A split ring: one arc per competing target.
      const share = (2 * Math.PI) / outcome.towards.length;
      return <g data-ring="split">{outcome.towards.map((key, index) => (
        <path key={key} d={arc()({ innerRadius: radius - 0.9, outerRadius: radius + 0.9, startAngle: index * share, endAngle: (index + 1) * share - 0.25 }) ?? ""} fill={target(key).kind === "entity" ? target(key).color : MUTED} />
      ))}<circle r={radius + 2.1} fill="none" stroke={OUTCOME.conflicting.color} strokeWidth=".9" /></g>;
    }
    return <>
      <circle r={radius} fill="none" stroke={OUTCOME[outcome.status].color} strokeWidth={style.width} strokeDasharray={style.dash} />
      {/* Blocked by a planner constraint, exclusion, counterexample or more specific decision: a bar across the glyph. */}
      {outcome.status === "blocked" && <line x1={-radius * 0.72} y1={radius * 0.72} x2={radius * 0.72} y2={-radius * 0.72} stroke={OUTCOME.blocked.color} strokeWidth="1.2" />}
    </>;
  };
  const entityParts = (ids: string[]) => entityDistribution(ids, outcomes).map(([key, count]) => ({ key, count, color: target(key).kind === "entity" ? target(key).color : "#ffffff", hollow: target(key).kind !== "entity", title: target(key).text }));
  const outcomeParts = (ids: string[]) => { const { status } = petalDistribution(ids, outcomes); return OUTCOME_ORDER.map((key) => ({ key, count: status[key], color: summaryColor(key), title: OUTCOME[key].label })); };

  // Context paths (the original witness links, from context similarity): faint at rest; the
  // hovered or selected mention's path to the typical context is traced.
  const maxUses = Math.max(1, ...seed.uses.values());
  const pathOf = (id: string | null) => {
    const out: string[] = [];
    for (let at = id; at && out.length < 64; at = seed.parent.get(at) ?? null) out.push(at);
    return out;
  };
  const traced = pathOf(hovered ?? selectedCaseId);
  const cardOutcome = hovered ? outcomes.get(hovered) : undefined;
  const cardDiff = hovered ? diffOf.get(hovered) : undefined;
  const cardItem = hovered ? position.get(hovered) : undefined;
  const screen = (x: number, y: number) => ({ x: x * view.k + view.x, y: y * view.k + view.y });
  const affected = [...outcomes.values()].filter((outcome) => outcome.status !== "retained").length;

  return (
    <div data-testid="consequence-field" data-structure={structure || undefined} data-overlap={overlapOn || undefined} className="relative grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)]">
      <svg ref={svgRef} role="img" aria-label="Consequence field: context petals around the most typical context; the core of each mention is its current annotation, the ring the reference planner's outcome" className="h-full min-h-[220px] w-full">
        <defs>
          {pole && <radialGradient id={`${uid}-surface`} gradientUnits="userSpaceOnUse" cx={pole.x} cy={pole.y} r={Math.max(width, plotHeight) * 0.62}>
            <stop offset="0" stopColor="#f4f5fc" /><stop offset="1" stopColor="#ffffff" />
          </radialGradient>}
          {(["A", "B"] as const).map((name) => (
            <radialGradient key={name} id={`${uid}-applies-${name}`}>
              <stop offset="0" stopColor={APPLIES[name]} stopOpacity=".34" />
              <stop offset=".6" stopColor={APPLIES[name]} stopOpacity=".16" />
              <stop offset="1" stopColor={APPLIES[name]} stopOpacity="0" />
            </radialGradient>
          ))}
        </defs>
        {pole && <rect x="0" y={CAPTION_HEIGHT - 4} width={width} height={plotHeight - CAPTION_HEIGHT + 4} fill={`url(#${uid}-surface)`} />}
        <g data-testid="overlay-zoom" transform={view.toString()}>
          <g data-testid="overlay-guides" pointerEvents="none">
            {pole && layout.levels.map((level) => {
              const ringRadius = layout.toRadius(pathDistance(level));
              return <g key={level}>
                <circle cx={pole.x} cy={pole.y} r={ringRadius} fill="none" stroke={GRID} strokeWidth="1" vectorEffect="non-scaling-stroke" />
                <text x={pole.x} y={pole.y - ringRadius + 8} textAnchor="middle" fontSize="7" fill={MUTED}>{level}</text>
              </g>;
            })}
          </g>
          <g data-testid="overlay-petals">
            {layout.regions.map((region) => {
              if (!region) return null;
              const row = layout.rows[region.index];
              const counts = summary.get(row.key);
              const lit = !emphasis || row.caseIds.some((id) => emphasis.has(id));
              const differs = counts?.differs ?? 0;
              const { status } = petalDistribution(row.caseIds, outcomes);
              const affectedHere = structure ? 0 : status.changed + status.conflicting + status.blocked + status.unresolved;
              const lean = leans[region.index];
              return <g key={row.key} data-testid={`overlay-petal-${row.key}`} data-lean={lean.toFixed(2)} data-differs={differs} data-affected={affectedHere} data-count={row.caseIds.length}
                role="button" tabIndex={0} aria-label={`Inspect ${row.title}: ${row.caseIds.length} mentions${structure ? "" : `, ${affectedHere} affected`}${differs ? `, ${differs} differ between A and B` : ""}`}
                opacity={lit ? 1 : 0.45} className="cursor-pointer outline-none"
                onClick={() => inspectRow(region.index)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspectRow(region.index); } }}>
                <path className="field-fade-in" d={region.d} transform={region.transform} fill={leanFill(lean)} fillOpacity={overlapOn ? 0.45 : 1}
                  stroke={differing && differs ? DIFFER : leanInk(lean)} strokeWidth={differing && differs ? 1.4 : hoverRow === region.index ? 1.6 : 1}
                  strokeDasharray={differing && differs ? "5 3" : undefined} vectorEffect="non-scaling-stroke" />
              </g>;
            })}
          </g>
          <g ref={brushRef} data-testid="overlay-brush" onMouseMove={(event) => {
            if (!brushRef.current) return;
            const [x, y] = pointer(event.nativeEvent, brushRef.current);
            const region = layout.regions.find((item) => item?.contains(x, y));
            setHoverRow(region ? region.index : null);
          }} onMouseLeave={() => setHoverRow(null)} />
          <g data-testid="overlay-links" pointerEvents="none">
            {layout.placed.map((item) => {
              const id = item.node.case_id, up = seed.parent.get(id);
              const parent = up ? position.get(up) : undefined;
              if (!up || !parent) return null;
              const dim = (emphasis && !(emphasis.has(id) || emphasis.has(up))) || (differing && !diffOf.has(id));
              return <line key={id} data-testid="overlay-link" x1={item.x} y1={item.y} x2={parent.x} y2={parent.y} stroke={evidencePath}
                strokeWidth={0.5 + 1.4 * Math.sqrt((seed.uses.get(id) ?? 1) / maxUses)} strokeOpacity={dim ? 0.04 : 0.18} strokeLinecap="round" vectorEffect="non-scaling-stroke" />;
            })}
            {traced.length > 1 && <path data-testid="overlay-trace" d={line()(traced.flatMap((id) => { const at = position.get(id); return at ? [[at.x, at.y] as [number, number]] : []; })) ?? ""}
              fill="none" stroke={evidencePath} strokeWidth="1.8" strokeOpacity=".7" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
          </g>
          {/* Applicability (optional): where A's and B's own decisions apply, as the original's soft gate glows, multiplied where both apply. */}
          {overlapOn && applies && <g data-testid="overlay-applies" pointerEvents="none">
            {(["A", "B"] as const).map((name) => {
              const members = layout.placed.filter((item) => (name === "A" ? applies.a : applies.b).has(item.node.case_id));
              return <g key={name} data-testid={`overlay-applies-region-${name}`} data-count={members.length}>
                {members.map((item) => <circle key={item.node.case_id} data-testid={`overlay-applies-${name}`} data-case-id={item.node.case_id} cx={item.x} cy={item.y} r={r * 3.4}
                  fill={`url(#${uid}-applies-${name})`} style={{ mixBlendMode: "multiply" }} opacity={partSet && !partSet.has(item.node.case_id) ? 0.25 : 1} />)}
              </g>;
            })}
          </g>}
          <g data-testid="overlay-region-labels">
            {layout.labels.map((item) => {
              const row = layout.rows[item.index];
              const lean = leans[item.index];
              const textX = item.badge + BADGE_GAP;
              const rowY = item.lines.length * NAME_LINE + 1.5;
              const { status } = petalDistribution(row.caseIds, outcomes);
              const affectedHere = status.changed + status.conflicting + status.blocked + status.unresolved;
              const differs = summary.get(row.key)?.differs ?? 0;
              const lit = !emphasis || row.caseIds.some((id) => emphasis.has(id));
              const labelCount = entityDistribution(row.caseIds, outcomes).length;
              const meta = structure ? `${row.caseIds.length} · ${labelCount} ${labelCount === 1 ? "label" : "labels"}` : `${row.caseIds.length}${affectedHere ? ` · ${affectedHere} affected` : ""}`;
              return <g key={row.key} data-testid={`overlay-label-${row.key}`} transform={`translate(${item.x0} ${item.top})${view.k !== 1 ? ` scale(${1 / view.k})` : ""}`}
                role="button" tabIndex={0} aria-label={`Select ${row.title}: ${row.caseIds.length} mentions, ${meta}`} className="cursor-pointer outline-none" opacity={lit ? 1 : 0.4}
                onClick={() => inspectRow(item.index)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); inspectRow(item.index); } }}>
                <title>{row.title} · {row.caseIds.length} mentions · {meta} · click to focus it in Views 1–3</title>
                <rect x="-2" y="-1.5" width={item.width + 4} height={item.height + 2} fill="transparent" />
                <rect x="0" y="0.5" width={item.badge} height="11" rx="3" fill={leanFill(lean)} stroke={leanInk(lean)} strokeWidth="1" />
                <text x={item.badge / 2} y="8.8" textAnchor="middle" fontSize="7.5" fontWeight="800" fill={leanText(lean)}>{row.letter}</text>
                <text x={textX} y="8.5" fontSize="9" fontWeight="800" fill={leanText(lean)} stroke="#ffffff" strokeWidth="3" strokeLinejoin="round" paintOrder="stroke">
                  {item.lines.map((text, index) => <tspan key={index} x={textX} dy={index ? NAME_LINE : 0}>{text}</tspan>)}
                </text>
                {/* The original mini row: here the petal's current entity mix, and under it (with a decision) its outcome mix. */}
                <g data-testid={`overlay-entities-${row.key}`} transform={`translate(${textX} ${rowY})`}>
                  <rect x="-1.5" y="-1.5" width={item.rowWidth + 3} height={structure ? 7 : 10} rx="1.5" fill="#ffffff" fillOpacity=".9" />
                  <Segments parts={entityParts(row.caseIds)} width={item.rowWidth} />
                </g>
                <g data-testid={`overlay-band-status-${row.key}`} data-distribution={JSON.stringify(status)} transform={`translate(${textX} ${rowY + 5})`}>
                  {!structure && <Segments parts={outcomeParts(row.caseIds)} width={item.rowWidth} height={2.5} />}
                </g>
                <text x={textX + item.rowWidth + 5} y={rowY + 4.5} fontSize="7" fill={MUTED} stroke="#ffffff" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke">
                  {meta}{differing && differs > 0 && <tspan data-testid={`overlay-label-differs-${row.key}`} dx="4" fontWeight="700" fill={DIFFER}>{differs} ≠ A/B</tspan>}
                </text>
              </g>;
            })}
          </g>
          <g data-testid="overlay-points">
            {layout.placed.map((item) => {
              const id = item.node.case_id;
              const outcome = outcomes.get(id);
              const current = target(outcome?.currentKey ?? null);
              const diff = diffOf.get(id);
              const selected = id === selectedCaseId;
              const towards = !structure && outcome?.status === "changed" ? outcome.towards[0] : undefined;
              const isSeed = id === seed.seed;
              return (
                <g key={id} role="button" tabIndex={0} data-testid={`overlay-case-${id}`} data-case-id={id}
                  data-status={outcome?.status ?? "none"} data-current={outcome?.currentKey} data-towards={outcome?.towards.join("|") || undefined}
                  data-differs={diff ? diff.change : undefined} data-seed={isSeed || undefined}
                  data-applies={applies ? [applies.a.has(id) ? "A" : "", applies.b.has(id) ? "B" : ""].join("") || "none" : undefined}
                  data-emphasised={emphasis ? emphasis.has(id) : undefined} opacity={weight(id)}
                  aria-label={`${surfaceOf(id)}: ${outcome ? (structure ? target(outcome.currentKey).text : OUTCOME[outcome.status].label) : "no outcome"}`}
                  aria-pressed={selected} transform={`translate(${item.x} ${item.y})`} className="cursor-pointer outline-none"
                  onMouseEnter={() => { setHovered(id); onHoverCase?.(id); }} onMouseLeave={() => { setHovered(null); onHoverCase?.(null); }}
                  onClick={() => onCaseSelect(id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(id); } }}>
                  <circle r={isSeed ? Math.max(item.hit ?? 12, r + 2) : item.hit ?? 12} fill="transparent" />
                  {selected && <circle r={r + 4.4} fill={selection} fillOpacity=".12" stroke={selection} strokeWidth="1.5" />}
                  {hovered === id && !selected && <circle r={r + 3.6} fill={hoverFocus} fillOpacity=".1" stroke={hoverFocus} strokeWidth="1.4" />}
                  {diff && <circle data-testid={`overlay-differs-${id}`} r={r + 3.4} fill="none" stroke={DIFFER} strokeWidth="1.1" strokeDasharray="2.4 1.4" />}
                  <circle r={r + 1.8} fill={SURFACE} />
                  {ringFor(outcome, r + 0.9)}
                  <circle data-core="current" r={Math.max(1.6, r * 0.55)} fill={current.color} stroke={current.kind === "entity" ? "none" : MUTED} strokeWidth=".8" strokeDasharray={current.kind === "missing" ? "1.5 1" : undefined} />
                  {towards && <circle data-testid={`overlay-towards-${id}`} cx={r * 0.85} cy={-r * 0.85} r={Math.max(1.8, r * 0.42)}
                    fill={target(towards).kind === "entity" ? target(towards).color : "#ffffff"} stroke={target(towards).kind === "entity" ? "#ffffff" : INK_2} strokeWidth=".9" />}
                </g>
              );
            })}
          </g>
          {/* The seed marker of the original field, in its own layer so it never widens the glyph's target. */}
          {seed.seed && position.get(seed.seed) && (() => {
            const at = position.get(seed.seed!)!;
            return <g data-testid="overlay-seed-marker" pointerEvents="none" transform={`translate(${at.x} ${at.y})`}>
              <circle r={r + 3.1} fill="none" stroke={INK} strokeWidth=".9" strokeDasharray="2.2 1.6" />
              <text x={r + 4.5} y={-r - 2.5} fontSize="7.5" fontWeight="700" fill={INK} stroke="#ffffff" strokeWidth="2.5" strokeLinejoin="round" paintOrder="stroke">typical context</text>
            </g>;
          })()}
        </g>
        {/* The candidate shown is named in the header; here it is only described for assistive technology. */}
        <g data-testid="overlay-hub" role="img" aria-label={`${hub.letter}: ${hub.title}. ${structure ? `${items.length} mentions, no decision` : `${affected} mentions affected`}`} transform="translate(8 4)">
          <title>{hub.title}</title>
        </g>
        <text data-testid="overlay-caption" x="8" y="12" fontSize="7.5" fill={MUTED}>Radius: context similarity to the typical context ({seed.source === "map" ? "MiniLM map" : "shared words"}) · label-blind</text>
      </svg>
      <div className="absolute right-1.5 top-1.5 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 text-slate-600 shadow-sm" role="group" aria-label="Zoom and layers">
        <button type="button" aria-label="Zoom in" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1.4)}><Plus size={13} /></button>
        <button type="button" aria-label="Zoom out" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1 / 1.4)}><Minus size={13} /></button>
        <button type="button" aria-label="Reset zoom" title="Reset (or double-click). Wheel zooms; Shift-drag pans; drag to brush." className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(null)}><RotateCcw size={12} /></button>
        {applicability && <button type="button" data-testid="overlay-applies-toggle" aria-pressed={overlapOn} disabled={!applies}
          aria-label={applies ? (overlapOn ? "Hide where A and B apply" : "Show where A and B apply") : "Where A and B apply: not available"}
          title={applies ? "Where the candidates' own decisions apply (planner scope membership). Applying is not changing, and overlap is not conflict." : "unavailable" in applicability ? applicability.unavailable : ""}
          className={overlapOn ? "grid h-6 w-6 place-items-center bg-slate-800 text-white" : "grid h-6 w-6 place-items-center hover:bg-slate-100 disabled:opacity-35"} onClick={() => setShowApplies(!showApplies)}><Blend size={12} /></button>}
      </div>
      {overlapOn && applies && parts && (
        <div data-testid="overlay-overlap" className="absolute left-1.5 top-[18px] w-[172px] rounded border border-slate-200 bg-white/90 px-2 py-1 text-[9.5px] leading-tight text-slate-600 shadow-sm">
          <p className="m-0 font-semibold text-slate-800" title="From the planner's scope membership of each candidate's own decisions. Applying is not changing, and an overlap is not a conflict.">Where decisions apply</p>
          <svg width="156" height="48" role="group" aria-label="Applicability of A and B">
            <circle cx="38" cy="25" r="20" fill={APPLIES.A} fillOpacity=".2" stroke={APPLIES.A} strokeOpacity=".6" style={{ mixBlendMode: "multiply" }} />
            <circle cx="66" cy="25" r="20" fill={APPLIES.B} fillOpacity=".25" stroke={APPLIES.B} strokeOpacity=".7" style={{ mixBlendMode: "multiply" }} />
            <text x="20" y="9" fontSize="7.5" fontWeight="800" fill={APPLIES.A}>A</text>
            <text x="80" y="9" fontSize="7.5" fontWeight="800" fill="#8a6408">B</text>
            {OVERLAP_PARTS.map((part) => {
              const at = { aOnly: [28, 29], both: [52, 29], bOnly: [76, 29], neither: [126, 27] }[part];
              const count = parts[part].length;
              const choose = () => { if (count) onInspectOverlap?.(`applies to ${PART_WORDS[part]}`, parts[part]); };
              return <g key={part} data-testid={`overlay-overlap-${part}`} data-count={count} role="button" tabIndex={count ? 0 : -1} className={count ? "cursor-pointer" : undefined}
                aria-label={`Applies to ${PART_WORDS[part]}: ${count} mentions`} onMouseEnter={() => count && setHoveredPart(part)} onMouseLeave={() => setHoveredPart(null)}
                onClick={choose} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } }}>
                <circle cx={at[0]} cy={at[1] - 3} r="9" fill="transparent" />
                <text x={at[0]} y={at[1]} textAnchor="middle" fontSize="9.5" fontWeight="700" fill={hoveredPart === part ? INK : INK_2}>{count}</text>
                {part === "neither" && <text x={at[0]} y={at[1] + 10} textAnchor="middle" fontSize="7" fill={MUTED}>neither</text>}
                <title>Applies to {PART_WORDS[part]}: {count} mentions. Click to highlight them in Views 1–4.</title>
              </g>;
            })}
          </svg>
          <p data-testid="overlay-overlap-conflicts" className="m-0 truncate text-slate-500" title={`A: ${applies.aLabel}\nB: ${applies.bLabel}`}>
            {parts.both.length ? `of both: ${parts.both.filter((id) => outcomes.get(id)?.status === "conflicting").length} in conflict (planner)` : "no overlap"}
          </p>
        </div>
      )}
      {applicability && "unavailable" in applicability && (
        <p data-testid="overlay-applies-unavailable" className="absolute left-1.5 top-[18px] m-0 max-w-[260px] rounded bg-white/90 px-1.5 py-0.5 text-[9.5px] text-slate-500">{applicability.unavailable}</p>
      )}
      {cardOutcome && cardItem && (
        <div data-testid="overlay-card" role="status" className="pointer-events-none absolute z-30 w-[260px] rounded-md border border-slate-200 bg-white/95 p-2 text-[10.5px] leading-snug text-slate-700 shadow-md"
          style={{ left: Math.min(width - 270, Math.max(4, screen(cardItem.x, cardItem.y).x + 14)), top: Math.min(plotHeight - 130, Math.max(4, screen(cardItem.x, cardItem.y).y - 12)) }}>
          <p className="m-0 font-semibold text-slate-900">{surfaceOf(cardOutcome.caseId)} <span className="font-normal text-slate-400">{cardOutcome.occurrenceId}</span></p>
          <p className="m-0">Current{workingName ? ` (${workingName})` : ""}: <b>{target(cardOutcome.currentKey).text}</b></p>
          {!structure && <p className="m-0"><span className="font-semibold" style={{ color: OUTCOME[cardOutcome.status].color }}>{OUTCOME[cardOutcome.status].label}</span>{cardOutcome.status === "changed" ? ` → ${target(cardOutcome.proposedKey).text}` : ""}</p>}
          {!structure && <p data-testid="overlay-card-reason" className="m-0 text-slate-500">{cardOutcome.reason}</p>}
          {cardOutcome.decidedBy.length > 0 && <p className="m-0">Decided by: {cardOutcome.decidedBy.map(decisionText).join("; ")}</p>}
          {cardOutcome.blocked.map((block) => <p key={block.decision_id} data-testid="overlay-card-blocked" className="m-0">Blocked: {decisionText(block.decision_id)} would assign {target(blockKey(block)).text}; stopped by {block.by.replaceAll("_", " ")}</p>)}
          {cardOutcome.conflicting.map((item) => <p key={item.decision_id} data-testid="overlay-card-conflict" className="m-0">Conflict: {decisionText(item.decision_id)} wants {target(conflictKey(item)).text}</p>)}
          {applies && <p data-testid="overlay-card-applies" className="m-0 text-slate-500">Applies here: {[applies.a.has(cardOutcome.caseId) ? "A" : "", applies.b.has(cardOutcome.caseId) ? "B" : ""].filter(Boolean).join(" and ") || "neither A nor B"}</p>}
          {cardOutcome.disputedBy.length > 0 && <p data-testid="overlay-card-disputed" className="m-0 text-slate-500">Other sources label it differently: {cardOutcome.disputedBy.join(", ")} (evidence, not a confirmed error)</p>}
          {(() => { const panel = panelOf?.(cardOutcome.caseId); return panel && panel.marked < panel.size
            ? <p data-testid="overlay-card-panel" className="m-0 text-slate-500">Annotators: {panel.marked}/{panel.size} marked this span as a mention ({panel.size - panel.marked} did not; that is not NIL)</p> : null; })()}
          {cardDiff && <p data-testid="overlay-card-diff" className="m-0 mt-1 border-t border-slate-200 pt-1 font-semibold text-[#7c3d06]">A/B outcomes differ ({cardDiff.change}): {cardDiff.why}</p>}
          <p className="m-0 mt-0.5 text-[9.5px] text-slate-400">Context similarity to the typical context: {(seed.similarity.get(cardOutcome.caseId) ?? 0).toFixed(2)} · group: {groupingLabel.toLowerCase()} · click to read it in View 2</p>
        </div>
      )}
    </div>
  );
}
