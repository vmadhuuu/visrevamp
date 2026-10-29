import { useEffect, useId, useMemo, useRef } from "react";
import { X } from "lucide-react";
import { easeCubicOut, scaleBand, scaleLinear, select } from "d3";
import type { AnnotationCase, BoundaryInference, BoundaryInferenceNode } from "../types";
import { contextNeighborhoods } from "../views/petal-graph/layout/boundaryFlowGeometry";
import { caseBoundaryState, type WorkingBoundary } from "../state/boundaryState";
import { OccurrenceHex } from "../views/petal-graph/OccurrenceHex";

const states = ["likely_include", "unresolved", "likely_exclude"] as const;
type ProposalState = (typeof states)[number];
const lane = {
  likely_include: { title: "CHANGE", subtitle: "to target entity", color: "#1683ad", fill: "#e9f7fb" },
  unresolved: { title: "REVIEW", subtitle: "needs a person", color: "#9a7228", fill: "#fff8e8" },
  likely_exclude: { title: "KEEP", subtitle: "current entity", color: "#a54c59", fill: "#fff1f2" },
} satisfies Record<ProposalState, { title: string; subtitle: string; color: string; fill: string }>;

function rowValues(item?: AnnotationCase) {
  const raw = item?.row_context?.values;
  return Array.isArray(raw) ? raw.map(String).filter(value => value.trim() && value !== item?.surface_value).slice(0, 3) : [];
}

function contextSummary(nodes: BoundaryInferenceNode[], cases: Map<string, AnnotationCase>) {
  const tables = new Set(nodes.map(node => cases.get(node.case_id)?.table_id).filter(Boolean));
  const frequency = new Map<string, number>();
  for (const cue of nodes.flatMap(node => rowValues(cases.get(node.case_id)))) frequency.set(cue, (frequency.get(cue) ?? 0) + 1);
  const cues = [...frequency].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 3).map(([value]) => value);
  return { tableCount: tables.size, cues };
}

export function RepairBoundaryFlow({ inference, cases, working, selectedCaseId, selectedIds, expanded, onExpand, onCaseSelect, onGroupSelect, previewChangedIds }: {
  inference: BoundaryInference; cases: Map<string, AnnotationCase>; working: WorkingBoundary; selectedCaseId: string | null; selectedIds: Set<string>; expanded: Set<string>;
  geometryMemory: Map<string, string>; onExpand: (key: string, openOnly?: boolean) => void; onCaseSelect: (id: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void; previewChangedIds?: Set<string>;
}) {
  const hatch = useId().replace(/:/g, "");
  const svg = useRef<SVGSVGElement>(null);
  const lensViewport = useRef<HTMLDivElement>(null);
  const groups = useMemo(() => contextNeighborhoods(inference.nodes, cases), [inference, cases]);
  const width = 620, labelWidth = 166, right = 12;
  const laneScale = scaleBand<ProposalState>().domain(states).range([labelWidth, width - right]).paddingInner(0.055);
  const countScale = scaleLinear().domain([0, Math.max(1, ...groups.map(group => group.nodes.length))]).range([0, 108]);
  const dense = inference.nodes.length > 90;
  const columns = Math.max(4, Math.floor((laneScale.bandwidth() - 18) / 15));
  let rowCursor = 94;
  const rows = groups.map((group, groupIndex) => {
    const byState = Object.fromEntries(states.map(state => [state, group.nodes.filter(node => node.suggestion === state)])) as Record<ProposalState, BoundaryInferenceNode[]>;
    const maximum = Math.max(...states.map(state => byState[state].length));
    const rowHeight = dense ? 68 : Math.max(68, 48 + Math.ceil(maximum / columns) * 15);
    const result = { group, groupIndex, byState, y: rowCursor, height: rowHeight, summary: contextSummary(group.nodes, cases) };
    rowCursor += rowHeight + 8;
    return result;
  });
  const height = Math.max(410, rowCursor + 14);
  const active = rows.find(row => expanded.has(row.group.key));

  useEffect(() => {
    if (!svg.current) return;
    select(svg.current).selectAll<SVGGElement, unknown>("g[data-matrix-row]").interrupt().attr("opacity", 0)
      .transition().duration(260).ease(easeCubicOut).attr("opacity", 1);
  }, [inference.result_key]);

  useEffect(() => {
    const viewport = lensViewport.current;
    const mark = viewport ? Array.from(viewport.querySelectorAll<HTMLElement>("[data-case-id]")).find(element => element.dataset.caseId === selectedCaseId) : null;
    if (mark && typeof mark.scrollIntoView === "function") mark.scrollIntoView({ block: "nearest" });
  }, [selectedCaseId, expanded]);

  function occurrence(node: BoundaryInferenceNode, x: number, y: number, visible: boolean, index: number, groupKey: string) {
    const state = caseBoundaryState(working, node.case_id), item = cases.get(node.case_id);
    const teaching = state.teachingLabel === "positive_example" ? "supporting example" : state.teachingLabel === "counterexample" ? "counterexample" : "no teaching role";
    return <g key={node.case_id} role="button" data-testid={`spectrum-case-${node.case_id}`} data-case-id={node.case_id} data-suggestion={node.suggestion}
      data-authorization={state.membership} data-teaching={state.teachingLabel ?? "none"} data-preview-changed={previewChangedIds?.has(node.case_id) ?? false}
      aria-label={`Inspect ${item?.surface_value ?? node.case_id}; human ${state.membership === "included" ? "include" : state.membership === "excluded" ? "exclude" : state.membership === "deferred" ? "defer" : "undecided"}; ${teaching}; machine ${node.suggestion.replaceAll("_", " ")}`}
      aria-pressed={selectedIds.has(node.case_id)} tabIndex={visible ? 0 : -1} style={{ display: visible ? undefined : "none" }} transform={`translate(${x} ${y})`}
      onClick={() => { onExpand(groupKey, true); onCaseSelect(node.case_id); }} onKeyDown={event => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onCaseSelect(node.case_id); }
        if (event.key === "ArrowRight" || event.key === "ArrowDown") { const next = inference.nodes[index + 1]; if (next) onCaseSelect(next.case_id); }
      }} className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500">
      <title>{item?.table_id ?? node.case_id} · row {item?.row_index} · {rowValues(item).join(" · ") || "No row context"}</title>
      <OccurrenceHex radius={5.5} state={state} selected={selectedIds.has(node.case_id)} />
      {state.teachingLabel && <text data-testid={`mini-teaching-${node.case_id}`} x="5" y="-5" fontSize="7">{state.teachingLabel === "positive_example" ? "□" : "◇"}</text>}
      {previewChangedIds?.has(node.case_id) && <circle r="8.5" fill="none" stroke="#b7791f" strokeDasharray="2 2" />}
    </g>;
  }

  const total = Math.max(1, inference.nodes.length);
  let summaryX = labelWidth;
  return <div data-testid="boundary-spectrum" data-spectrum-viewport className="min-h-0 overflow-y-auto bg-[#fbfcfd]" aria-label="CEA repair evidence matrix; position shows machine recommendation, not confidence">
    <svg ref={svg} viewBox={`0 0 ${width} ${height}`} className="block h-auto min-h-full w-full" aria-label="Context by machine recommendation matrix">
      <defs><pattern id={hatch} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)"><line y2="6" stroke="#9a7228" strokeWidth="1" /></pattern></defs>
      <text x="12" y="18" fill="#385163" fontSize="10" fontWeight="800" letterSpacing="1.2">CEA REPAIR OVERVIEW</text>
      <text x="12" y="35" fill="#738392" fontSize="9">Every mark is one entity annotation · click a lane or context to inspect</text>
      {states.map(state => {
        const segmentWidth = (width - labelWidth - right) * inference.counts[state] / total, x = summaryX;
        summaryX += segmentWidth;
        return <g key={state} role="button" tabIndex={0} className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500" aria-label={`Inspect ${lane[state].title.toLowerCase()} proposals`} onClick={() => onGroupSelect?.(`proposal-${state}`, lane[state].title, inference.nodes.filter(node => node.suggestion === state).map(node => node.case_id))}>
          <rect x={x} y="12" width={segmentWidth} height="25" rx="2" fill={lane[state].color} opacity=".82" />
          {segmentWidth > 34 && <text x={x + segmentWidth / 2} y="29" fill="white" fontSize="10" fontWeight="800" textAnchor="middle">{inference.counts[state]}</text>}
        </g>;
      })}
      <text x="12" y="70" fill="#617485" fontSize="9" fontWeight="800" letterSpacing=".8">ROW CONTEXT</text>
      {states.map(state => { const x = laneScale(state)!; return <g key={state}>
        <rect x={x} y="48" width={laneScale.bandwidth()} height="38" rx="7" fill={lane[state].fill} stroke={lane[state].color} strokeOpacity=".25" />
        <text x={x + 10} y="64" fill={lane[state].color} fontSize="10" fontWeight="900" letterSpacing=".7">{lane[state].title}</text>
        <text x={x + 10} y="77" fill="#6b7b88" fontSize="8.5">{lane[state].subtitle}</text>
        <text x={x + laneScale.bandwidth() - 10} y="70" textAnchor="end" fill={lane[state].color} fontSize="17" fontWeight="800">{inference.counts[state]}</text>
      </g>; })}

      {rows.map(({ group, groupIndex, byState, y, height: rowHeight, summary }) => {
        const displayLabel = `Context ${String.fromCharCode(65 + (groupIndex % 26))}`, transform = `translate(0,${y})`;
        return <g key={group.key} data-matrix-row data-row-transform={transform} transform={transform} data-testid="boundary-context-tile" data-neighborhood-id={group.key} data-case-ids={group.nodes.map(node => node.case_id).join(",")}>
          <rect x="8" width={width - 16} height={rowHeight} rx="8" fill="white" stroke="#dbe3e8" /><rect x="8" width="4" height={rowHeight} rx="2" fill="#678498" />
          <text x="22" y="18" fill="#294454" fontSize="10.5" fontWeight="800">{displayLabel}</text>
          <text x="22" y="33" fill="#657988" fontSize="8.5">{group.nodes.length} {group.nodes.length === 1 ? "occurrence" : "occurrences"} · {summary.tableCount || "?"} {summary.tableCount === 1 ? "table" : "tables"}</text>
          <text x="22" y="47" fill="#82909b" fontSize="8.5">{summary.cues.length ? summary.cues.join(" · ").slice(0, 24) : "Select to read row context"}</text>
          <rect x="22" y={rowHeight - 13} width={countScale(group.nodes.length)} height="3" rx="1.5" fill="#9fb2bd" />
          <foreignObject x="8" width={labelWidth - 8} height={rowHeight}><button type="button" aria-expanded={expanded.has(group.key)} aria-label={`Inspect context group: ${displayLabel}, ${group.nodes.length} cases`} className="h-full w-full cursor-pointer border-0 bg-transparent p-0" onClick={() => { onExpand(group.key); onGroupSelect?.(group.key, `${displayLabel} · ${group.nodes.length} occurrences`, group.nodes.map(node => node.case_id)); }} /></foreignObject>
          {states.map(state => { const x = laneScale(state)!, nodes = byState[state]; return <g key={state} role="button" tabIndex={0} className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500" aria-label={`${displayLabel}: ${nodes.length} ${lane[state].title.toLowerCase()}`} onClick={() => { if (nodes.length) { onExpand(group.key, true); onGroupSelect?.(`${group.key}-${state}`, `${displayLabel} · ${lane[state].title}`, nodes.map(node => node.case_id)); } }}>
            <rect x={x} y="7" width={laneScale.bandwidth()} height={rowHeight - 14} rx="6" fill={lane[state].fill} opacity={nodes.length ? ".72" : ".25"} />
            {state === "unresolved" && nodes.length > 0 && <rect x={x} y="7" width={laneScale.bandwidth()} height={rowHeight - 14} rx="6" fill={`url(#${hatch})`} opacity=".1" />}
            {nodes.length === 0 && <text x={x + laneScale.bandwidth() / 2} y={rowHeight / 2 + 3} textAnchor="middle" fill="#b5c0c7" fontSize="13">—</text>}
            {dense && nodes.length > 0 && <><rect x={x + 12} y={rowHeight / 2 - 4} width={Math.max(3, (laneScale.bandwidth() - 48) * nodes.length / Math.max(1, group.nodes.length))} height="8" rx="4" fill={lane[state].color} opacity=".75" /><text x={x + laneScale.bandwidth() - 12} y={rowHeight / 2 + 4} textAnchor="end" fill={lane[state].color} fontSize="11" fontWeight="800">{nodes.length}</text></>}
          </g>; })}
          {states.flatMap(state => byState[state].map((node, i) => occurrence(node, laneScale(state)! + 16 + (i % columns) * 15, 20 + Math.floor(i / columns) * 15, !dense, inference.nodes.indexOf(node), group.key)))}
        </g>;
      })}

      {inference.nodes.filter(node => caseBoundaryState(working, node.case_id).teachingLabel).slice(0, 12).map((node, i) => {
        const supporting = caseBoundaryState(working, node.case_id).teachingLabel === "positive_example";
        return <g key={`anchor-${node.case_id}`} role="button" tabIndex={0} aria-label={`Inspect ${supporting ? "supporting" : "counterexample"} boundary anchor ${node.case_id}`} onClick={() => onCaseSelect(node.case_id)} transform={`translate(${145 + i * 14} 58)`} className="cursor-pointer outline-none focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-sky-500"><title>{supporting ? "Supporting example" : "Counterexample"} · teaching is not authorization</title><OccurrenceHex radius={5} state={caseBoundaryState(working, node.case_id)} selected={node.case_id === selectedCaseId} /></g>;
      })}
    </svg>

    {active && <div className="sticky bottom-0 border-t border-[#8aa7b3] bg-white/95 px-2 py-1 shadow-[0_-4px_12px_rgba(15,23,42,.08)]" data-testid="flow-occurrence-lens">
      <div className="flex items-center justify-between text-[9px] text-slate-600"><span className="font-semibold">Context {String.fromCharCode(65 + (active.groupIndex % 26))} · inspect row evidence</span><button aria-label="Close occurrence lens" onClick={() => onExpand(active.group.key)}><X size={13} /></button></div>
      <div ref={lensViewport} className="grid max-h-[154px] grid-cols-2 gap-1 overflow-y-auto py-1">{active.group.nodes.map(node => {
        const item = cases.get(node.case_id), state = caseBoundaryState(working, node.case_id);
        return <button key={node.case_id} data-case-id={node.case_id} type="button" aria-label={`Inspect occurrence ${node.case_id}`} onClick={() => onCaseSelect(node.case_id)} className={`flex min-w-0 items-center gap-2 rounded border px-2 py-1 text-left ${selectedIds.has(node.case_id) ? "border-sky-500 bg-sky-50" : "border-slate-200 bg-white"}`}>
          <svg viewBox="0 0 18 18" className="h-[18px] w-[18px] shrink-0"><OccurrenceHex x={9} y={9} radius={6.5} state={state} selected={selectedIds.has(node.case_id)} /></svg>
          <span className="min-w-0"><span className="block truncate text-[9px] font-semibold text-slate-800">{item?.surface_value ?? node.case_id} · row {item?.row_index ?? "?"}</span><span className="block truncate text-[8px] text-slate-500">{rowValues(item).join(" · ") || item?.table_id || "Context unavailable"}</span></span>
          <span className="ml-auto shrink-0 text-[7px] font-black" style={{ color: lane[node.suggestion].color }}>{lane[node.suggestion].title}</span>
        </button>;
      })}</div>
    </div>}
  </div>;
}
