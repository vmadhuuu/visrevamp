import { arc, brush, pointer, select, zoom, zoomIdentity, type ZoomBehavior, type ZoomTransform } from "d3";
import { Minus, Plus, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { labelKey } from "../../../governance/decisionForm";
import { OUTCOME, OUTCOME_ORDER } from "../../../governance/outcomeStatus";
import { useSvgSize } from "../../../hooks/useSvgSize";
import { cx } from "../../../styles/boundaryUi";
import { attention, ink } from "../../../styles/semanticColors";
import type { OutcomeStatus, PlanBlock, PlanOutcome } from "../../../types";
import { contextRegions } from "../evidence-field/petalRegions";
import { consequenceLayout, type OverlayItem } from "./consequenceLayout";
import { type OutcomeDiff, type OverlayOutcome, type OverlayTarget, groupSummary, petalDistribution } from "./consequenceModel";

const RADIUS = 5.5;
const blockKey = (block: PlanBlock) => labelKey(block.would_assign);
const conflictKey = (item: PlanOutcome["conflicting"][number]) => labelKey(item.proposed);
const NO_TARGET: OverlayTarget = { key: "unresolved", letter: "?", text: "no label", color: "#ffffff", kind: "missing" };
/** Mentions of the hovered one's own document linked on hover (shared source text), at most this many. */
const SAME_DOCUMENT_LINKS = 12;

/** Ring stroke per status: colour from the outcome grammar plus a pattern, so status is never colour alone. */
const RING: Record<OutcomeStatus, { width: number; dash?: string }> = {
  changed: { width: 2.2 },
  retained: { width: 0.9 },
  blocked: { width: 1.4 },
  conflicting: { width: 2.2 },
  unresolved: { width: 1.3, dash: "2 1.6" },
};

/** What the hub at the centre stands for: the candidate shown and the decisions that govern it. */
export type Hub = { letter: string; title: string; detail: string; influence: Set<string> };

type Props = {
  items: OverlayItem[];
  /** Outcomes of the candidate shown on the glyphs. */
  outcomes: Map<string, OverlayOutcome>;
  /** A/B differences; empty when only one candidate is shown. */
  diffs: OutcomeDiff[];
  targets: Map<string, OverlayTarget>;
  hub: Hub;
  surfaceOf: (caseId: string) => string;
  documentOf: (caseId: string) => string;
  /** A published annotator panel's counts for a mention (who marked it as a mention at all), if any. */
  panelOf?: (caseId: string) => { marked: number; size: number } | null;
  decisionText: (decisionId: string) => string;
  selectedCaseId: string | null;
  /** Name of the context grouping the petals show (e.g. "Document"). */
  groupingLabel?: string;
  /** Mentions whose outcome departs from their petal's clear majority. */
  exceptional?: Set<string>;
  /** When set, only these mentions are emphasised (e.g. a petal or a pattern chosen in View 1). */
  emphasis?: Set<string> | null;
  /** Outcome counts of the candidate shown, for the legend (one place for statuses and counts). */
  statusCounts?: Record<OutcomeStatus, number>;
  /** Plain words for the working annotation (the cores), e.g. "ReFinED (AI)". */
  workingName?: string;
  /** A petal was clicked: inspect its mentions (linked to Views 1–3). */
  onInspectGroup?: (key: string, label: string, caseIds: string[]) => void;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

/** Whether a mention's planned outcome involves any of the given decisions. */
const governedBy = (outcome: OverlayOutcome | undefined, ids: Set<string>) =>
  Boolean(outcome && [...outcome.decidedBy, ...outcome.blocked.map((block) => block.decision_id), ...outcome.conflicting.map((item) => item.decision_id)].some((id) => ids.has(id)));

/**
 * View 4's Consequences field: the petal field (petals = context groups around the decision hub)
 * with the reference planner's outcome on every mention. Core = the working annotation's entity,
 * ring = the planned outcome, chip = the target it would get. Around the hub, each petal's reach
 * arc shows the share of its mentions the shown decisions govern; links from the hub to mentions
 * (decision influence) and between mentions of one document (shared source) appear on demand.
 * Read-only: it selects, brushes, zooms and inspects; it never decides, saves or applies.
 */
export function ConsequenceField({ items, outcomes, diffs, targets, hub, surfaceOf, documentOf, panelOf, decisionText, selectedCaseId, groupingLabel = "Document", exceptional, emphasis = null, statusCounts, workingName, onInspectGroup, onCaseSelect, onGroupSelect, onHoverCase }: Props) {
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const plotHeight = Math.max(240, measuredHeight);
  const layout = useMemo(() => consequenceLayout(items, { width, height: plotHeight }, RADIUS, groupingLabel), [items, width, plotHeight, groupingLabel]);
  const r = layout.glyph;
  const regions = useMemo(
    () => contextRegions({ rows: layout.rows, placed: layout.placed, radialPole: layout.radialPole, sectors: layout.sectors, radius: r, axisY: plotHeight / 2 }),
    [layout, plotHeight, r],
  );
  const diffOf = useMemo(() => new Map(diffs.map((diff) => [diff.caseId, diff])), [diffs]);
  const summary = useMemo(() => groupSummary(new Map(items.map((item) => [item.caseId, item.group])), outcomes, diffs), [items, outcomes, diffs]);
  const position = useMemo(() => new Map(layout.placed.map((item) => [item.node.case_id, item])), [layout]);
  const target = (key: string | null) => (key ? targets.get(key) : undefined) ?? NO_TARGET;
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const [hovered, setHovered] = useState<string | null>(null);
  const [hubLinks, setHubLinks] = useState<string | null>(null);
  const brushRef = useRef<SVGGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const pole = layout.radialPole;

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    // Wheel zooms; Shift-drag pans (a plain drag brushes); double-click resets.
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 6])
      .filter((event) => event.type === "wheel" || (event.type === "mousedown" && event.shiftKey))
      .on("zoom", (event) => setView(event.transform));
    zoomRef.current = behaviour;
    const selection = select(svg).call(behaviour);
    selection.on("dblclick.zoom", null).on("dblclick.reset", () => selection.call(behaviour.transform, zoomIdentity));
    return () => { selection.on(".zoom", null).on("dblclick.reset", null); };
  }, [svgRef]);
  const zoomBy = (factor: number | null) => {
    const svg = svgRef.current, behaviour = zoomRef.current;
    if (!svg || !behaviour) return;
    if (factor === null) select(svg).call(behaviour.transform, zoomIdentity);
    else select(svg).call(behaviour.scaleBy, factor);
  };

  // The brush overlay sits above the petals, so a plain click (no rectangle) is resolved here:
  // the petal under the pointer is inspected, as in Boundary mode's field.
  const regionsRef = useRef(regions);
  regionsRef.current = regions;
  const inspectRef = useRef(onInspectGroup);
  inspectRef.current = onInspectGroup;
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush().extent([[0, 0], [width, plotHeight]]).filter((event) => !event.shiftKey && !event.button).on("end", (event) => {
      const area = event.selection as [[number, number], [number, number]] | null;
      if (!event.sourceEvent) return;
      if (!area) {
        const [x, y] = pointer(event.sourceEvent, node);
        const index = regionsRef.current.findIndex((region) => region?.contains(x, y));
        const row = index >= 0 ? layout.rows[index] : null;
        if (row) inspectRef.current?.(row.key, row.title, row.nodes.map((item) => item.case_id));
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

  const ringFor = (outcome: OverlayOutcome | undefined, radius: number) => {
    if (!outcome) return <circle r={radius} fill="none" stroke={ink.grid} strokeWidth=".8" />;
    const style = RING[outcome.status];
    if (outcome.status === "conflicting" && outcome.towards.length > 1) {
      // A split ring: one arc per competing target, so the competing proposals are visible at a glance.
      const share = (2 * Math.PI) / outcome.towards.length;
      return <g data-ring="split">{outcome.towards.map((key, index) => (
        <path key={key} d={arc()({ innerRadius: radius - 1.1, outerRadius: radius + 1.1, startAngle: index * share, endAngle: (index + 1) * share - 0.25 }) ?? ""} fill={target(key).kind === "entity" ? target(key).color : ink.muted} />
      ))}<circle r={radius + 2.6} fill="none" stroke={OUTCOME.conflicting.color} strokeWidth="1" /></g>;
    }
    return <>
      <circle r={radius} fill="none" stroke={OUTCOME[outcome.status].color} strokeWidth={style.width} strokeDasharray={style.dash} />
      {outcome.status === "blocked" && <line x1={radius - 1.5} x2={radius + 2.5} y1={0} y2={0} stroke={OUTCOME.blocked.color} strokeWidth="1.6" />}
    </>;
  };

  // Influence: per petal, how many mentions the hub's decisions govern.
  const influenced = useMemo(() => new Set(items.filter((item) => governedBy(outcomes.get(item.caseId), hub.influence)).map((item) => item.caseId)), [items, outcomes, hub.influence]);
  const hubInner = layout.hub + 3, hubOuter = layout.hub + 7.5;
  // Links from the hub to the mentions it governs: for the selected or hovered mention, a hovered
  // petal's reach arc, or every governed mention while the hub is hovered.
  const linked = new Set<string>();
  if (hubLinks === "*") influenced.forEach((id) => linked.add(id));
  else if (hubLinks) layout.rows.find((row) => row.key === hubLinks)?.nodes.forEach((node) => { if (influenced.has(node.case_id)) linked.add(node.case_id); });
  for (const id of [selectedCaseId, hovered]) if (id && influenced.has(id)) linked.add(id);
  const sameDocument = hovered ? items.filter((item) => item.caseId !== hovered && documentOf(item.caseId) === documentOf(hovered)).slice(0, SAME_DOCUMENT_LINKS) : [];
  const spoke = (x: number, y: number) => {
    const angle = Math.atan2(y - pole.y, x - pole.x);
    const sx = pole.x + Math.cos(angle) * layout.hub, sy = pole.y + Math.sin(angle) * layout.hub;
    const mx = (sx + x) / 2 + Math.sin(angle) * 6, my = (sy + y) / 2 - Math.cos(angle) * 6;
    return `M${sx},${sy} Q${mx},${my} ${x},${y}`;
  };

  const shownCard = hovered;
  const cardOutcome = shownCard ? outcomes.get(shownCard) : undefined;
  const cardDiff = shownCard ? diffOf.get(shownCard) : undefined;
  const cardItem = shownCard ? position.get(shownCard) : undefined;
  const reachTotal = influenced.size;

  return (
    <div data-testid="consequence-field" className="relative grid min-h-0 min-w-0 grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)_auto]">
      <svg ref={svgRef} role="img" aria-label="Consequence field: mentions in their context petals around the decision; the core is the current annotation, the ring the planned outcome" className="h-full min-h-[220px] w-full">
        <g data-testid="overlay-zoom" transform={view.toString()}>
          <g data-testid="overlay-petals">
            {regions.map((region, index) => {
              const row = layout.rows[index];
              if (!region) return null;
              const counts = summary.get(row.key);
              const caseIds = row.nodes.map((node) => node.case_id);
              const total = counts?.total ?? caseIds.length;
              const lit = !emphasis || caseIds.some((id) => emphasis.has(id));
              const affected = (counts?.changed ?? 0) + (counts?.conflicting ?? 0) + (counts?.blocked ?? 0) + (counts?.unresolved ?? 0);
              const marks = [
                counts?.changed ? `${counts.changed} change` : "", counts?.conflicting ? `${counts.conflicting} conflict` : "",
                counts?.blocked ? `${counts.blocked} blocked` : "", counts?.unresolved ? `${counts.unresolved} unresolved` : "", counts?.differs ? `${counts.differs} A≠B` : "",
              ].filter(Boolean);
              const summaryText = [`${total}`, ...marks].join(" · ");
              const barWidth = 40, anchorShift = region.label.anchor === "end" ? -barWidth : region.label.anchor === "middle" ? -barWidth / 2 : 0;
              let cursor = 0;
              return <g key={row.key} data-testid={`overlay-petal-${row.key}`} data-differs={counts?.differs ?? 0} data-affected={affected} role="button" tabIndex={0}
                aria-label={`Inspect ${row.title}: ${summaryText}`} opacity={lit ? 1 : 0.45}
                className="cursor-pointer outline-none" onClick={() => onInspectGroup?.(row.key, row.title, caseIds)}
                onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onInspectGroup?.(row.key, row.title, caseIds); } }}>
                <path d={region.d} transform={region.transform} fill={counts?.differs ? "#fff7ed" : affected ? "#f1f5fb" : "#f7f8fa"}
                  stroke={counts?.differs ? attention : emphasis && lit ? ink.secondary : ink.grid} strokeWidth={counts?.differs || (emphasis && lit) ? 1.3 : 1} className="hover:fill-[#eaf1fa]" />
                <g transform={`translate(${region.label.x} ${region.label.y + (region.label.side === "above" ? -8 : region.label.side === "below" ? 2 : -4)})`}>
                  <text textAnchor={region.label.anchor} fontSize="8.5" fill={ink.secondary}>
                    <tspan fontWeight="700">{row.label.length > 26 ? `${row.label.slice(0, 25)}…` : row.label}</tspan><tspan dx="3" fill={ink.muted}>{total}</tspan>
                    <title>{row.title} · {summaryText} · click to inspect</title>
                  </text>
                  {/* The petal's outcome mix as a small bar, and its non-retained counts as marks. */}
                  {(affected > 0 || (counts?.differs ?? 0) > 0) && <g data-testid={`overlay-mix-${row.key}`} transform={`translate(${anchorShift} 4)`}>
                    <rect width={barWidth} height="3.5" rx="1" fill="#eef1f5" />
                    {OUTCOME_ORDER.map((status) => {
                      const n = counts?.[status] ?? 0;
                      const w = (n / Math.max(1, total)) * barWidth;
                      const x = cursor; cursor += w;
                      return n ? <rect key={status} x={x} width={w} height="3.5" fill={OUTCOME[status].color}><title>{OUTCOME[status].label} {n}</title></rect> : null;
                    })}
                    {marks.length > 0 && <text x={region.label.anchor === "end" ? -4 : barWidth + 4} y="4" textAnchor={region.label.anchor === "end" ? "end" : "start"} fontSize="7.2" fill={ink.secondary}>
                      {(counts?.changed ?? 0) > 0 && <tspan fill={OUTCOME.changed.color} fontWeight="700">Δ{counts!.changed} </tspan>}
                      {(counts?.conflicting ?? 0) > 0 && <tspan fill={OUTCOME.conflicting.color} fontWeight="700">!{counts!.conflicting} </tspan>}
                      {(counts?.blocked ?? 0) > 0 && <tspan fill={ink.secondary} fontWeight="700">⊘{counts!.blocked} </tspan>}
                      {(counts?.unresolved ?? 0) > 0 && <tspan fill={ink.secondary} fontWeight="700">?{counts!.unresolved} </tspan>}
                      {(counts?.differs ?? 0) > 0 && <tspan fill="#7c3d06" fontWeight="700">≠{counts!.differs}</tspan>}
                    </text>}
                  </g>}
                </g>
              </g>;
            })}
          </g>
          <g data-testid="overlay-bands" pointerEvents="none">
            {layout.rows.map((row, index) => {
              const members = layout.placed.filter((item) => item.row === index);
              if (!members.length) return null;
              const outer = Math.max(...members.map((item) => Math.hypot(item.x - pole.x, item.y - pole.y))) + r + 7;
              const sector = layout.sectors.get(row.key)!;
              const ids = row.nodes.map((node) => node.case_id);
              const { status, targets: after } = petalDistribution(ids, outcomes);
              const total = Math.max(1, Object.values(status).reduce((sum, value) => sum + value, 0));
              const span = sector.end - sector.start;
              const ring = (segments: Array<{ key: string; count: number; color: string }>, inner: number, thickness: number, testId: string, data: string) => {
                let cursor = sector.start;
                return <g data-testid={testId} data-distribution={data} transform={`translate(${pole.x} ${pole.y})`}>{segments.filter((segment) => segment.count > 0).map((segment) => {
                  const start = cursor; cursor += (segment.count / total) * span;
                  return <path key={segment.key} d={arc()({ innerRadius: inner, outerRadius: inner + thickness, startAngle: start, endAngle: cursor }) ?? ""} fill={segment.color} stroke="#ffffff" strokeWidth=".6"><title>{segment.key}: {segment.count}</title></path>;
                })}</g>;
              };
              return <g key={row.key}>
                {ring(OUTCOME_ORDER.map((key) => ({ key: OUTCOME[key].label, count: status[key], color: OUTCOME[key].color })), outer - 4.5, 3, `overlay-band-status-${row.key}`, JSON.stringify(status))}
                {ring(after.map(([key, count]) => ({ key: target(key === "undecided" ? null : key).text, count, color: key === "undecided" ? "#e7e6e1" : target(key).kind === "entity" ? target(key).color : "#ffffff" })), outer - 0.5, 2, `overlay-band-target-${row.key}`, JSON.stringify(Object.fromEntries(after)))}
              </g>;
            })}
          </g>
          <g data-testid="overlay-links" pointerEvents="none" fill="none">
            {[...linked].map((id) => {
              const item = position.get(id);
              const outcome = outcomes.get(id);
              if (!item || !outcome) return null;
              return <path key={id} data-testid={`overlay-link-${id}`} d={spoke(item.x, item.y)} stroke={OUTCOME[outcome.status].color} strokeOpacity={id === selectedCaseId || id === hovered ? 0.9 : 0.4} strokeWidth={id === selectedCaseId || id === hovered ? 1.4 : 0.8} />;
            })}
            {hovered && position.get(hovered) && sameDocument.map((item) => {
              const a = position.get(hovered)!, b = position.get(item.caseId);
              return b ? <line key={item.caseId} data-testid="overlay-same-document" x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={ink.muted} strokeWidth=".9" strokeDasharray="2 2" /> : null;
            })}
          </g>
          <g ref={brushRef} data-testid="overlay-brush" />
          {/* Reach arcs around the hub: the share of each petal's mentions the shown decisions govern. */}
          <g data-testid="overlay-reach" transform={`translate(${pole.x} ${pole.y})`}>
            {layout.rows.map((row) => {
              const sector = layout.sectors.get(row.key)!;
              const ids = row.nodes.map((node) => node.case_id);
              const governed = ids.filter((id) => influenced.has(id)).length;
              const end = sector.start + (governed / Math.max(1, ids.length)) * (sector.end - sector.start);
              return <g key={row.key} data-testid={`overlay-reach-${row.key}`} data-governed={governed} className={governed ? "cursor-pointer" : undefined}
                onMouseEnter={() => governed && setHubLinks(row.key)} onMouseLeave={() => setHubLinks(null)}>
                <path d={arc()({ innerRadius: hubInner, outerRadius: hubOuter, startAngle: sector.start, endAngle: sector.end }) ?? ""} fill="#eef1f5" />
                {governed > 0 && <path d={arc()({ innerRadius: hubInner, outerRadius: hubOuter, startAngle: sector.start, endAngle: end }) ?? ""} fill={ink.secondary}>
                  <title>{governed} of {ids.length} in {row.title} governed by {hub.title}</title></path>}
              </g>;
            })}
          </g>
          <g data-testid="overlay-hub" role="button" tabIndex={0} aria-label={`${hub.letter}: ${hub.title}. ${reachTotal} mentions governed; hover to show its links`}
            transform={`translate(${pole.x} ${pole.y})`} className="cursor-pointer outline-none"
            onMouseEnter={() => setHubLinks("*")} onMouseLeave={() => setHubLinks(null)} onFocus={() => setHubLinks("*")} onBlur={() => setHubLinks(null)}>
            <circle r={layout.hub} fill="#ffffff" stroke={ink.secondary} strokeWidth="1.2" />
            <text y={reachTotal ? -layout.hub * 0.22 : -layout.hub * 0.05} textAnchor="middle" fontSize={hub.letter.length > 1 ? layout.hub * 0.34 : layout.hub * 0.48} fontWeight="800" fill={ink.primary}>{hub.letter}</text>
            <text y={reachTotal ? layout.hub * 0.24 : layout.hub * 0.42} textAnchor="middle" fontSize="6.4" fontWeight="600" fill={ink.secondary}>{hub.detail.length > 13 ? `${hub.detail.slice(0, 12)}…` : hub.detail}</text>
            {reachTotal > 0 && <text y={layout.hub * 0.56} textAnchor="middle" fontSize="6.2" fill={ink.muted}>{reachTotal} governed</text>}
            <title>{hub.title}</title>
          </g>
          <g data-testid="overlay-points">
            {layout.placed.map((item) => {
              const id = item.node.case_id;
              const outcome = outcomes.get(id);
              const current = target(outcome?.currentKey ?? null);
              const diff = diffOf.get(id);
              const selected = id === selectedCaseId;
              return (
                <g key={id} role="button" tabIndex={0} data-testid={`overlay-case-${id}`} data-case-id={id}
                  data-status={outcome?.status ?? "none"} data-current={outcome?.currentKey} data-towards={outcome?.towards.join("|") || undefined}
                  data-differs={diff ? diff.change : undefined} data-governed={influenced.has(id) || undefined}
                  data-exceptional={exceptional?.has(id) || undefined} data-emphasised={emphasis ? emphasis.has(id) : undefined}
                  opacity={emphasis && !emphasis.has(id) && !selected ? 0.25 : 1}
                  aria-label={`${surfaceOf(id)}: ${outcome ? OUTCOME[outcome.status].label : "no outcome"}`}
                  aria-pressed={selected}
                  transform={`translate(${item.x} ${item.y})`} className="cursor-pointer outline-none"
                  onMouseEnter={() => { setHovered(id); onHoverCase?.(id); }} onMouseLeave={() => { setHovered(null); onHoverCase?.(null); }}
                  onClick={() => onCaseSelect(id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(id); } }}>
                  <circle r={item.hit ?? 12} fill="transparent" />
                  {diff && <circle data-testid={`overlay-differs-${id}`} r={r + 5} fill={attention} fillOpacity=".1" stroke={attention} strokeWidth="1.2" strokeDasharray="3 1.5" />}
                  {selected && <circle r={r + 3.8} fill="none" stroke={ink.primary} strokeWidth="1.4" />}
                  <circle r={r + 1.6} fill="#ffffff" />
                  {ringFor(outcome, r + 0.7)}
                  <circle data-core="current" r={r * 0.6} fill={current.color} stroke={current.kind === "entity" ? "none" : ink.muted} strokeWidth=".9" strokeDasharray={current.kind === "missing" ? "1.5 1" : undefined} />
                  {view.k * r >= 13 && <text y="1.8" textAnchor="middle" fontSize={r * 0.75} fontWeight="700" fill={current.kind === "entity" ? "#ffffff" : ink.secondary}>{current.letter}</text>}
                  {outcome?.towards.map((key, index) => (
                    <circle key={key} data-testid={`overlay-towards-${id}`} cx={r + 2.8} cy={-r + index * 3.8} r="1.7" fill={target(key).kind === "entity" ? target(key).color : "#ffffff"} stroke={ink.secondary} strokeWidth=".6" />
                  ))}
                  {outcome?.status === "conflicting" && <text x={-r - 3.4} y={-r + 1} fontSize="6.8" fontWeight="800" fill={OUTCOME.conflicting.color}>!</text>}
                  {outcome?.status === "unresolved" && <text x={-r - 3.4} y={-r + 1} fontSize="6.4" fontWeight="800" fill={ink.secondary}>?</text>}
                  {outcome && outcome.disputedBy.length > 0 && <circle data-testid={`overlay-disputed-${id}`} cx={-r * 0.75} cy={r * 0.95} r="1.25" fill={ink.secondary}><title>A source disagrees with the current label (evidence, not a confirmed error)</title></circle>}
                  {exceptional?.has(id) && <path data-testid={`overlay-exception-${id}`} d={`M ${r + 0.6} ${r - 0.6} l 2.2 2.2 l -2.2 2.2 l -2.2 -2.2 z`} fill="#ffffff" stroke={ink.primary} strokeWidth=".9" />}
                </g>
              );
            })}
          </g>
        </g>
      </svg>
      <div className="absolute right-1.5 top-1.5 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 text-slate-600 shadow-sm" role="group" aria-label="Zoom">
        <button type="button" aria-label="Zoom in" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1.4)}><Plus size={13} /></button>
        <button type="button" aria-label="Zoom out" className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(1 / 1.4)}><Minus size={13} /></button>
        <button type="button" aria-label="Reset zoom" title="Reset (or double-click). Wheel zooms; Shift-drag pans; drag to brush." className="grid h-6 w-6 place-items-center hover:bg-slate-100" onClick={() => zoomBy(null)}><RotateCcw size={12} /></button>
      </div>
      {cardOutcome && cardItem && (
        <div data-testid="overlay-card" role="status" className="pointer-events-none absolute z-30 w-[260px] rounded-md border border-slate-200 bg-white/95 p-2 text-[10.5px] leading-snug text-slate-700 shadow-md"
          style={{ left: Math.min(width - 270, Math.max(4, cardItem.x * view.k + view.x + 14)), top: Math.min(plotHeight - 110, Math.max(4, cardItem.y * view.k + view.y - 12)) }}>
          <p className="m-0 font-semibold text-slate-900">{surfaceOf(cardOutcome.caseId)} <span className="font-normal text-slate-400">{cardOutcome.occurrenceId}</span></p>
          <p className="m-0"><span className="font-semibold" style={{ color: OUTCOME[cardOutcome.status].color }}>{OUTCOME[cardOutcome.status].label}</span>: {target(cardOutcome.currentKey).text}{cardOutcome.status === "changed" ? ` → ${target(cardOutcome.proposedKey).text}` : ""}</p>
          <p data-testid="overlay-card-reason" className="m-0 text-slate-500">{cardOutcome.reason}</p>
          {cardOutcome.decidedBy.length > 0 && <p className="m-0">Decided by: {cardOutcome.decidedBy.map(decisionText).join("; ")}</p>}
          {cardOutcome.blocked.map((block) => <p key={block.decision_id} data-testid="overlay-card-blocked" className="m-0">Blocked: {decisionText(block.decision_id)} would assign {target(blockKey(block)).text}; stopped by {block.by.replaceAll("_", " ")}</p>)}
          {cardOutcome.conflicting.map((item) => <p key={item.decision_id} data-testid="overlay-card-conflict" className="m-0">Conflict: {decisionText(item.decision_id)} wants {target(conflictKey(item)).text}</p>)}
          {cardOutcome.disputedBy.length > 0 && <p className="m-0 text-slate-500">Disagrees with current: {cardOutcome.disputedBy.join(", ")}</p>}
          {(() => { const panel = panelOf?.(cardOutcome.caseId); return panel && panel.marked < panel.size
            ? <p data-testid="overlay-card-panel" className="m-0 text-slate-500">Annotators: {panel.marked}/{panel.size} marked this span as a mention ({panel.size - panel.marked} did not; that is not NIL)</p> : null; })()}
          {exceptional?.has(cardOutcome.caseId) && <p className="m-0 text-slate-500">◇ Its outcome differs from most of its {groupingLabel.toLowerCase()} group: a possible exception.</p>}
          {cardDiff && <p data-testid="overlay-card-diff" className="m-0 mt-1 border-t border-slate-200 pt-1 font-semibold text-[#7c3d06]">A/B differ ({cardDiff.change}): {cardDiff.why}</p>}
        </div>
      )}
      <div data-testid="overlay-legend" className="flex h-[52px] flex-wrap content-start items-center gap-x-2.5 gap-y-0.5 overflow-hidden border-t border-slate-200 px-2.5 py-1 text-[10px] text-slate-600">
        {OUTCOME_ORDER.map((status) => (
          <span key={status} data-testid={`overlay-count-${status}`} data-count={statusCounts?.[status] ?? 0} className={cx("inline-flex items-center gap-1", !statusCounts?.[status] && "opacity-50")} title={OUTCOME[status].help}>
            <svg width="12" height="12" aria-hidden="true"><g transform="translate(6 6)"><circle r="4.2" fill="none" stroke={OUTCOME[status].color} strokeWidth={RING[status].width} strokeDasharray={RING[status].dash} /></g></svg>
            {OUTCOME[status].label} <b className="tabular-nums">{statusCounts?.[status] ?? 0}</b>
          </span>
        ))}
        <span className="text-slate-400" title="Each mention: the core is its current (working) annotation's entity, the ring the planned outcome, the small chip the target it would get. A dot marks a source that disagrees with the current label; ◇ an outcome unlike most of its petal; a dashed halo an outcome that differs between A and B. The arcs around the hub show how much of each petal the shown decisions govern; inside a petal, the most typical contexts sit nearest the hub.">
          core = {workingName ? `current (${workingName})` : "current"} · ring = planned outcome · • source disagrees · ◇ exception · arcs at hub = governed share
        </span>
        <span className="ml-auto flex max-w-full flex-wrap items-center gap-x-2" data-testid="overlay-targets">
          {[...targets.values()].filter((item) => item.kind === "entity").slice(0, 5).map((item) => (
            <span key={item.key} className="inline-flex max-w-[11rem] items-center gap-1 truncate" title={item.text}><span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: item.color }} /><b>{item.letter}</b> <span className="truncate">{item.text.replace(/ \(Q\d+\)$/, "")}</span></span>
          ))}
        </span>
      </div>
    </div>
  );
}
