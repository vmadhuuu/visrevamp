import { arc, brush, pointer, pointRadial, select, zoom, zoomIdentity, type ZoomTransform } from "d3";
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

/** Ring stroke per status: colour from the outcome grammar plus a pattern, so status is never colour alone. */
const RING: Record<OutcomeStatus, { width: number; dash?: string }> = {
  changed: { width: 2.2 },
  retained: { width: 0.9 },
  blocked: { width: 1.4 },
  conflicting: { width: 2.2 },
  unresolved: { width: 1.3, dash: "2 1.6" },
};

type Props = {
  items: OverlayItem[];
  focusCaseId: string | null;
  /** Outcomes of the candidate shown on the glyphs. */
  outcomes: Map<string, OverlayOutcome>;
  /** A/B differences; empty when only one candidate is shown. */
  diffs: OutcomeDiff[];
  targets: Map<string, OverlayTarget>;
  surfaceOf: (caseId: string) => string;
  decisionText: (decisionId: string) => string;
  selectedCaseId: string | null;
  /** Name of the context grouping the petals show (e.g. "Document"). */
  groupingLabel?: string;
  /** Mentions whose outcome departs from their petal's clear majority. */
  exceptional?: Set<string>;
  /** When set, only these mentions are emphasised (e.g. a pattern chosen in View 1). */
  emphasis?: Set<string> | null;
  /** Outcome counts of the candidate shown, for the legend (one place for statuses and counts). */
  statusCounts?: Record<OutcomeStatus, number>;
  /** A petal was clicked: inspect its mentions (linked to View 2). */
  onInspectGroup?: (key: string, label: string, caseIds: string[]) => void;
  onCaseSelect: (caseId: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  onHoverCase?: (caseId: string | null) => void;
};

/**
 * The consequence overlay of View 4: the radial field's geometry with the reference planner's
 * planned outcome on every occurrence. Read-only: it selects, brushes, zooms and inspects; it never
 * decides, saves or changes the working boundary.
 */
export function ConsequenceField({ items, focusCaseId, outcomes, diffs, targets, surfaceOf, decisionText, selectedCaseId, groupingLabel = "Document", exceptional, emphasis = null, statusCounts, onInspectGroup, onCaseSelect, onGroupSelect, onHoverCase }: Props) {
  const { svgRef, width: measuredWidth, height: measuredHeight } = useSvgSize();
  const width = Math.max(320, measuredWidth);
  const height = Math.max(240, measuredHeight);
  const plotHeight = height - 46;
  const layout = useMemo(() => consequenceLayout(items, focusCaseId, { width, height: plotHeight }, RADIUS, groupingLabel), [items, focusCaseId, width, plotHeight, groupingLabel]);
  const regions = useMemo(
    () => contextRegions({ rows: layout.rows, placed: layout.placed, radialPole: layout.radialPole, sectors: layout.sectors, radius: RADIUS, axisY: plotHeight / 2 }),
    [layout, plotHeight],
  );
  const diffOf = useMemo(() => new Map(diffs.map((diff) => [diff.caseId, diff])), [diffs]);
  const summary = useMemo(() => groupSummary(new Map(items.map((item) => [item.caseId, item.group])), outcomes, diffs), [items, outcomes, diffs]);
  const target = (key: string | null) => (key ? targets.get(key) : undefined) ?? NO_TARGET;
  const [view, setView] = useState<ZoomTransform>(zoomIdentity);
  const [hovered, setHovered] = useState<string | null>(null);
  const brushRef = useRef<SVGGElement>(null);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 6]).filter((event) => event.type === "wheel").on("zoom", (event) => setView(event.transform));
    const selection = select(svg).call(behaviour);
    selection.on("dblclick.zoom", null).on("dblclick.reset", () => selection.call(behaviour.transform, zoomIdentity));
    return () => { selection.on(".zoom", null).on("dblclick.reset", null); };
  }, [svgRef]);

  // The brush overlay sits above the petals, so a plain click (no rectangle) is resolved here:
  // the petal under the pointer is inspected, as in Boundary mode's field.
  const regionsRef = useRef(regions);
  regionsRef.current = regions;
  const inspectRef = useRef(onInspectGroup);
  inspectRef.current = onInspectGroup;
  useEffect(() => {
    const node = brushRef.current;
    if (!node) return;
    const behaviour = brush().extent([[0, 0], [width, plotHeight]]).on("end", (event) => {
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

  const ringFor = (outcome: OverlayOutcome | undefined, r: number) => {
    if (!outcome) return <circle r={r} fill="none" stroke={ink.grid} strokeWidth=".8" />;
    const style = RING[outcome.status];
    if (outcome.status === "conflicting" && outcome.towards.length > 1) {
      // A split ring: one arc per competing target, so the competing proposals are visible at a glance.
      const share = (2 * Math.PI) / outcome.towards.length;
      return <g data-ring="split">{outcome.towards.map((key, index) => (
        <path key={key} d={arc()({ innerRadius: r - 1.1, outerRadius: r + 1.1, startAngle: index * share, endAngle: (index + 1) * share - 0.25 }) ?? ""} fill={target(key).kind === "entity" ? target(key).color : ink.muted} />
      ))}<circle r={r + 2.6} fill="none" stroke={OUTCOME.conflicting.color} strokeWidth="1" /></g>;
    }
    return <>
      <circle r={r} fill="none" stroke={OUTCOME[outcome.status].color} strokeWidth={style.width} strokeDasharray={style.dash} />
      {outcome.status === "blocked" && <line x1={r - 1.5} x2={r + 2.5} y1={0} y2={0} stroke={OUTCOME.blocked.color} strokeWidth="1.6" />}
    </>;
  };

  const shownCard = hovered ?? selectedCaseId;
  const cardOutcome = shownCard ? outcomes.get(shownCard) : undefined;
  const cardDiff = shownCard ? diffOf.get(shownCard) : undefined;
  const cardItem = shownCard ? layout.placed.find((item) => item.node.case_id === shownCard) : undefined;

  return (
    <div data-testid="consequence-field" className="relative grid min-h-0 grid-rows-[minmax(0,1fr)_auto]">
      <svg ref={svgRef} role="img" aria-label="Consequence overlay: occurrences in their context petals; the core is the current annotation, the ring the planned outcome" className="h-full min-h-[220px] w-full">
        <g data-testid="overlay-zoom" transform={view.toString()}>
          <g data-testid="overlay-petals">
            {regions.map((region, index) => (() => {
              const row = layout.rows[index];
              const counts = summary.get(row.key);
              if (!region) {
                // A group whose only member is the focus (drawn on the pole): no outline, but still a labelled petal.
                const pole = layout.radialPole, sector = layout.sectors.get(row.key);
                if (!pole || !sector) return null;
                const [lx, ly] = pointRadial(sector.mid, RADIUS * 4 + 18);
                return <g key={row.key} data-testid={`overlay-petal-${row.key}`} data-differs={counts?.differs ?? 0} data-focus-only="true">
                  <text x={pole.x + lx} y={pole.y + ly} textAnchor="middle" fontSize="8" fontWeight="700" fill={ink.muted}>{row.label} (focus only)<title>{row.title}</title></text>
                </g>;
              }
              const caseIds = row.nodes.map((node) => node.case_id);
              const summaryText = [`${counts?.total ?? caseIds.length}`, counts?.changed ? `${counts.changed} change` : "", counts?.conflicting ? `${counts.conflicting} conflict` : "",
                counts?.differs ? `${counts.differs} differ` : ""].filter(Boolean).join(" · ");
              return <g key={row.key} data-testid={`overlay-petal-${row.key}`} data-differs={counts?.differs ?? 0} role="button" tabIndex={0} aria-label={`Inspect ${row.title}: ${summaryText}`}
                className="cursor-pointer outline-none" onClick={() => onInspectGroup?.(row.key, row.title, caseIds)}
                onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onInspectGroup?.(row.key, row.title, caseIds); } }}>
                <path d={region.d} transform={region.transform} fill={counts?.differs ? "#fff7ed" : "#f6f7fb"} stroke={counts?.differs ? attention : ink.grid} strokeWidth={counts?.differs ? 1.2 : 1} className="hover:fill-[#eef4fb]" />
                <text x={region.label.x} y={region.label.y} textAnchor={region.label.anchor} fontSize="8.5" fill={ink.secondary}>
                  <tspan fontWeight="700">{row.label}</tspan><tspan dx="3" fontSize="7.5" fill={ink.muted}>{summaryText}</tspan>
                  <title>{row.title} · click to inspect in View 2</title>
                </text>
              </g>;
            })())}
          </g>
          <g data-testid="overlay-bands" pointerEvents="none">
            {layout.radialPole && layout.rows.map((row, index) => {
              const pole = layout.radialPole!;
              // A petal whose only member is the focus (drawn on the pole) still gets its bands.
              const members = layout.placed.filter((item) => item.row === index && !item.teacher);
              const outer = members.length ? Math.max(...members.map((item) => Math.hypot(item.x - pole.x, item.y - pole.y))) + RADIUS + 7 : RADIUS * 4 + 10;
              const sector = layout.sectors.get(row.key)!;
              const ids = row.nodes.map((node) => node.case_id);
              const { status, targets: after } = petalDistribution(ids, outcomes);
              const total = Math.max(1, Object.values(status).reduce((sum, value) => sum + value, 0));
              const span = sector.end - sector.start;
              const ring = (segments: Array<{ key: string; count: number; color: string }>, inner: number, testId: string, data: string) => {
                let cursor = sector.start;
                return <g data-testid={testId} data-distribution={data} transform={`translate(${pole.x} ${pole.y})`}>{segments.filter((segment) => segment.count > 0).map((segment) => {
                  const start = cursor; cursor += (segment.count / total) * span;
                  return <path key={segment.key} d={arc()({ innerRadius: inner, outerRadius: inner + 3, startAngle: start, endAngle: cursor }) ?? ""} fill={segment.color} stroke="#ffffff" strokeWidth=".6"><title>{segment.key}: {segment.count}</title></path>;
                })}</g>;
              };
              return <g key={row.key}>
                {ring(OUTCOME_ORDER.map((key) => ({ key: OUTCOME[key].label, count: status[key], color: OUTCOME[key].color })), outer - 4.5, `overlay-band-status-${row.key}`, JSON.stringify(status))}
                {ring(after.map(([key, count]) => ({ key: target(key === "undecided" ? null : key).text, count, color: key === "undecided" ? "#e7e6e1" : target(key).kind === "entity" ? target(key).color : "#ffffff" })), outer + 0.5, `overlay-band-target-${row.key}`, JSON.stringify(Object.fromEntries(after)))}
              </g>;
            })}
          </g>
          <g ref={brushRef} data-testid="overlay-brush" />
          <g data-testid="overlay-points">
            {layout.placed.map((item) => {
              const id = item.node.case_id;
              const outcome = outcomes.get(id);
              const current = target(outcome?.currentKey ?? null);
              const diff = diffOf.get(id);
              const focus = id === focusCaseId;
              const r = focus ? RADIUS + 1.5 : RADIUS;
              return (
                <g key={id} role="button" tabIndex={0} data-testid={`overlay-case-${id}`} data-case-id={id}
                  data-status={outcome?.status ?? "none"} data-current={outcome?.currentKey} data-towards={outcome?.towards.join("|") || undefined}
                  data-differs={diff ? diff.change : undefined} data-focus={focus || undefined}
                  data-exceptional={exceptional?.has(id) || undefined} data-emphasised={emphasis ? emphasis.has(id) : undefined}
                  opacity={emphasis && !emphasis.has(id) && id !== selectedCaseId ? 0.25 : 1}
                  aria-label={`${surfaceOf(id)}: ${outcome ? OUTCOME[outcome.status].label : "no outcome"}`}
                  aria-pressed={id === selectedCaseId}
                  transform={`translate(${item.x} ${item.y})`} className="cursor-pointer outline-none"
                  onMouseEnter={() => { setHovered(id); onHoverCase?.(id); }} onMouseLeave={() => { setHovered(null); onHoverCase?.(null); }}
                  onClick={() => onCaseSelect(id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(id); } }}>
                  <circle r={item.hit ?? 12} fill="transparent" />
                  {diff && <circle data-testid={`overlay-differs-${id}`} r={r + 5.2} fill={attention} fillOpacity=".1" stroke={attention} strokeWidth="1.3" strokeDasharray="3 1.5" />}
                  {id === selectedCaseId && <circle r={r + 4} fill="none" stroke={ink.primary} strokeWidth="1.3" />}
                  <circle r={r + 2} fill="#ffffff" />
                  {ringFor(outcome, r + 0.9)}
                  <circle data-core="current" r={r * 0.6} fill={current.color} stroke={current.kind === "entity" ? "none" : ink.muted} strokeWidth=".9" strokeDasharray={current.kind === "missing" ? "1.5 1" : undefined} />
                  {view.k >= 2 && <text y="2" textAnchor="middle" fontSize="4.6" fontWeight="700" fill={current.kind === "entity" ? "#ffffff" : ink.secondary}>{current.letter}</text>}
                  {outcome?.towards.map((key, index) => (
                    <circle key={key} data-testid={`overlay-towards-${id}`} cx={r + 3.4} cy={-r + index * 4.2} r="1.9" fill={target(key).kind === "entity" ? target(key).color : "#ffffff"} stroke={ink.secondary} strokeWidth=".6" />
                  ))}
                  {outcome?.status === "conflicting" && <text x={-r - 3.6} y={-r + 1} fontSize="7" fontWeight="800" fill={OUTCOME.conflicting.color}>!</text>}
                  {outcome?.status === "unresolved" && <text x={-r - 3.6} y={-r + 1} fontSize="6.5" fontWeight="800" fill={ink.secondary}>?</text>}
                  {exceptional?.has(id) && <path data-testid={`overlay-exception-${id}`} d={`M ${-r - 3.4} ${r + 0.4} l 2.4 2.4 l -2.4 2.4 l -2.4 -2.4 z`} fill="#ffffff" stroke={ink.primary} strokeWidth=".9" />}
                  {focus && <text x={0} y={r + 9} textAnchor="middle" fontSize="6.5" fontWeight="700" fill={ink.primary}>focus</text>}
                </g>
              );
            })}
          </g>
        </g>
      </svg>
      {cardOutcome && cardItem && (
        <div data-testid="overlay-card" role="status" className="pointer-events-none absolute z-30 w-[250px] rounded border border-slate-200 bg-white/95 p-2 text-[9.5px] leading-snug text-slate-700 shadow"
          style={{ left: Math.min(width - 260, Math.max(4, cardItem.x * view.k + view.x + 12)), top: Math.max(4, cardItem.y * view.k + view.y - 10) }}>
          <p className="m-0 font-semibold text-slate-900">{surfaceOf(cardOutcome.caseId)} · {cardOutcome.occurrenceId}</p>
          <p className="m-0"><span className="font-semibold">{OUTCOME[cardOutcome.status].label}</span>: {target(cardOutcome.currentKey).text}{cardOutcome.status === "changed" ? ` → ${target(cardOutcome.proposedKey).text}` : ""}</p>
          <p data-testid="overlay-card-reason" className="m-0 text-slate-500">{cardOutcome.reason}</p>
          {cardOutcome.decidedBy.length > 0 && <p className="m-0">Decided by: {cardOutcome.decidedBy.map(decisionText).join("; ")}</p>}
          {cardOutcome.blocked.map((block) => <p key={block.decision_id} data-testid="overlay-card-blocked" className="m-0">Blocked: {decisionText(block.decision_id)} would assign {target(blockKey(block)).text}; stopped by {block.by.replaceAll("_", " ")}</p>)}
          {cardOutcome.conflicting.map((item) => <p key={item.decision_id} data-testid="overlay-card-conflict" className="m-0">Conflict: {decisionText(item.decision_id)} wants {target(conflictKey(item)).text}</p>)}
          {cardOutcome.disputedBy.length > 0 && <p className="m-0 text-slate-500">Disagrees with current: {cardOutcome.disputedBy.join(", ")}</p>}
          {cardDiff && <p data-testid="overlay-card-diff" className="m-0 mt-1 border-t border-slate-200 pt-1 font-semibold text-[#7c3d06]">A/B differ ({cardDiff.change}): {cardDiff.why}</p>}
        </div>
      )}
      <div data-testid="overlay-legend" className="flex flex-wrap items-center gap-x-2.5 gap-y-1 border-t border-slate-200 px-2.5 py-1 text-[9.5px] text-slate-600">
        {OUTCOME_ORDER.map((status) => (
          <span key={status} data-testid={`overlay-count-${status}`} data-count={statusCounts?.[status] ?? 0} className={cx("inline-flex items-center gap-1", !statusCounts?.[status] && "opacity-50")} title={OUTCOME[status].help}>
            <svg width="12" height="12" aria-hidden="true"><g transform="translate(6 6)"><circle r="4.2" fill="none" stroke={OUTCOME[status].color} strokeWidth={RING[status].width} strokeDasharray={RING[status].dash} /></g></svg>
            {OUTCOME[status].label} <b className="tabular-nums">{statusCounts?.[status] ?? 0}</b>
          </span>
        ))}
        <span className="text-slate-400" title="Each mention: the core is its current target, the ring its planned outcome, the small chip the target it would get; ◇ marks an exception to its group; the two outer bands of a petal summarise its statuses and resulting targets.">core = current · ring = outcome · chip = new target · ◇ exception</span>
        {diffs.length > 0 && <span className="inline-flex items-center gap-1 text-[#7c3d06]"><span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full border border-dashed" style={{ borderColor: attention }} />A ≠ B</span>}
        <details className="ml-auto text-slate-500" data-testid="overlay-targets"><summary className="cursor-pointer">Targets ({targets.size})</summary>
          <span className="flex max-w-[420px] flex-wrap gap-x-2">{[...targets.values()].map((item) => (
            <span key={item.key} className="inline-flex items-center gap-1"><span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full border border-slate-400" style={{ background: item.color }} /><b>{item.letter}</b> {item.text}</span>
          ))}</span>
        </details>
      </div>
    </div>
  );
}
