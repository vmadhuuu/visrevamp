import { useRef } from "react";
import type { ReviewTaskOverview } from "../types";
import { candidateCoverage, queueMetricValue, type BrushMetric, type BrushRange, type CandidateCoverage, type QueueBrushes, type QueueViewState } from "./reviewEvidence";
import { distributionCounts, distributionScale, positivePosition, positiveValue } from "./queueScale";

const AXES: { key: BrushMetric; label: string; description: string; unit: string; zero: boolean }[] = [
  { key: "cells", label: "Occurrences", unit: "", zero: false, description: "Recurring cell count. Potential reach, not estimated repair benefit." },
  { key: "split", label: "Assignments differ", unit: "%", zero: true, description: "Linked cells outside the largest assigned entity group, as a percentage of linked cells. No linked cells means unavailable, not zero." },
  { key: "missing", label: "Unlinked cells", unit: "", zero: true, description: "Cell count with an explicit NIL or absent prediction. Candidate-cache absence is filtered separately." },
];
const RIGHT = 173, BINS = 12;
const format = (value: number) => Number.isInteger(value) ? String(value) : String(Number(value.toFixed(1)));

function DistributionBrush({ axis, tasks, matches, range, unknownOnly, onChange, onUnknown }: {
  axis: typeof AXES[number]; tasks: ReviewTaskOverview[]; matches: ReviewTaskOverview[];
  range?: BrushRange; unknownOnly: boolean; onChange: (range?: BrushRange) => void; onUnknown: () => void;
}) {
  const values = tasks.map(task => queueMetricValue(task, axis.key));
  const scale = distributionScale(values, axis.zero, axis.key === "split" ? 100 : undefined);
  const left = axis.zero ? 32 : 7;
  const domainMax = axis.key === "split" ? 100 : Math.round(scale.max);
  const selected: BrushRange = range ?? [scale.min, domainMax];
  const drag = useRef<{ anchor: number; pointerId: number } | null>(null);
  const valueAt = (event: React.PointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width * 180;
    if (axis.zero && x < 25) return 0;
    const value = positiveValue((x - left) / (RIGHT - left), scale);
    return axis.key === "split" ? Number(value.toFixed(1)) : Math.round(value);
  };
  const xAt = (value: number) => axis.zero && value === 0 ? 12 : left + positivePosition(value, scale) * (RIGHT - left);
  const all = distributionCounts(values, scale, BINS);
  const matched = distributionCounts(matches.map(task => queueMetricValue(task, axis.key)), scale, BINS);
  const maxCount = Math.max(1, all.zero, ...all.counts);
  const height = (count: number) => Math.sqrt(count / maxCount) * 20;
  const setRange = (anchor: number, value: number) => onChange([Math.min(anchor, value), Math.max(anchor, value)]);
  const ticks = [scale.positiveMin, positiveValue(0.5, scale), scale.max];
  const bars = (count: number, matchedCount: number, x: number, width: number, label: string) => <g>
    <title>{label}: {count} tasks in the full pool, {matchedCount} matching tasks. Height uses square-root task count.</title>
    <rect x={x} y={24 - height(count)} width={width} height={height(count)} fill="#cbd5e1" />
    <rect x={x} y={24 - height(matchedCount)} width={width} height={height(matchedCount)} fill="#0f766e" />
  </g>;
  return <div className="min-w-0" data-testid={`brush-${axis.key}`}>
    <div className="flex items-center justify-between gap-1 text-[10px] leading-4">
      <span title={axis.description} className="font-medium text-slate-700">{axis.label}</span>
      <span className="tabular-nums text-teal-800">{unknownOnly ? "Unknown" : range ? `${format(selected[0])}–${format(selected[1])}${axis.unit}` : "All"}</span>
    </div>
    <svg viewBox="0 0 180 42" className="block h-[42px] w-full touch-none select-none" role="group" aria-label={`Brush ${axis.label.toLowerCase()}`} onDoubleClick={() => onChange(undefined)}
      onPointerDown={event => {
        if (event.button !== 0 || (event.target as Element).closest("[data-zero]")) return;
        const handle = (event.target as Element).closest("[data-bound]")?.getAttribute("data-bound");
        const anchor = handle === "low" ? selected[1] : handle === "high" ? selected[0] : valueAt(event);
        drag.current = { anchor, pointerId: event.pointerId };
        event.currentTarget.setPointerCapture(event.pointerId);
        setRange(anchor, valueAt(event));
      }}
      onPointerMove={event => { if (drag.current?.pointerId === event.pointerId) setRange(drag.current.anchor, valueAt(event)); }}
      onPointerUp={event => { if (drag.current?.pointerId === event.pointerId) { setRange(drag.current.anchor, valueAt(event)); drag.current = null; event.currentTarget.releasePointerCapture(event.pointerId); } }}
      onPointerCancel={() => { drag.current = null; }}>
      <title>{axis.description} Positive values use a logarithmic horizontal axis, with original units on ticks. Zero has a separate bucket. Gray is the full pool, teal is matches. Height uses square-root task count. Drag a range, or focus a handle and use arrow keys. Double-click clears this axis.</title>
      {!unknownOnly && <rect x={xAt(selected[0])} y="1" width={Math.max(1, xAt(selected[1]) - xAt(selected[0]))} height="26" fill={range ? "#ccfbf1" : "#f8fafc"} />}
      {all.counts.map((count, i) => <g key={i}>{bars(count, matched.counts[i], left + i * (RIGHT - left) / BINS, (RIGHT - left) / BINS - 1.5, `${format(positiveValue(i / BINS, scale))}–${format(positiveValue((i + 1) / BINS, scale))}${axis.unit}`)}</g>)}
      {axis.zero && <path d="M24 26l2-4m1 4l2-4" stroke="#94a3b8" />}
      <path d={`M${left} 25H${RIGHT}`} stroke="#94a3b8" />
      {(["low", "high"] as const).map((bound, index) => <g key={bound} data-bound={bound} role="slider" tabIndex={0}
        aria-label={`${axis.label} ${bound === "low" ? "minimum" : "maximum"}`} aria-valuemin={scale.min} aria-valuemax={domainMax} aria-valuenow={selected[index]} aria-valuetext={`${format(selected[index])}${axis.unit}`} className="cursor-ew-resize outline-none focus-visible:stroke-blue-500"
        onKeyDown={event => {
          const delta = ["ArrowRight", "ArrowUp"].includes(event.key) ? 1 : ["ArrowLeft", "ArrowDown"].includes(event.key) ? -1 : event.key === "PageUp" ? 10 : event.key === "PageDown" ? -10 : 0;
          if (!delta && !["Home", "End"].includes(event.key)) return;
          event.preventDefault();
          const value = event.key === "Home" ? scale.min : event.key === "End" ? domainMax : selected[index] + delta;
          const next: BrushRange = [...selected];
          next[index] = Math.max(index === 0 ? scale.min : selected[0], Math.min(index === 0 ? selected[1] : domainMax, value));
          onChange(next);
        }}>
        <rect x={xAt(selected[index]) - 4} y="0" width="8" height="30" fill="transparent" />
        <path d={`M${xAt(selected[index])} 2v24`} stroke={range ? "#0f766e" : "#94a3b8"} strokeWidth="1.5" /><path d={`M${xAt(selected[index]) - 2} 26h4l-2 3z`} fill={range ? "#0f766e" : "#94a3b8"} />
      </g>)}
      {axis.zero && <g role="button" tabIndex={0} data-zero="true" aria-label={`${axis.label}: zero only (${all.zero} tasks)`} aria-pressed={range?.[0] === 0 && range?.[1] === 0} className="cursor-pointer outline-none focus-visible:stroke-blue-500"
        onClick={() => onChange(range?.[0] === 0 && range?.[1] === 0 ? undefined : [0, 0])}
        onKeyDown={event => { if (["Enter", " "].includes(event.key)) { event.preventDefault(); onChange(range?.[0] === 0 && range?.[1] === 0 ? undefined : [0, 0]); } }}>
        <rect x="3" y="0" width="19" height="40" fill="transparent" />
        {bars(all.zero, matched.zero, 6, 12, "Exactly zero")}
        <path d="M4 25h17" stroke="#94a3b8" /><text x="12" y="39" fontSize="8" fill="#64748b" textAnchor="middle">0</text>
      </g>}
      {ticks.map((value, i) => <text key={i} x={left + i / 2 * (RIGHT - left)} y="39" fontSize="8" fill="#64748b" textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"}>{format(value)}{axis.unit}</text>)}
    </svg>
    {all.unknown > 0 && <button type="button" aria-pressed={unknownOnly} className={`flex items-center gap-1 rounded px-0.5 text-[8px] leading-3 focus-visible:outline-2 focus-visible:outline-blue-500 ${unknownOnly ? "bg-teal-100 text-teal-900" : "text-slate-500"}`} onClick={onUnknown} aria-label={`${axis.label}: unknown only (${all.unknown} tasks)`}><span className="inline-flex h-2.5 w-2.5 items-center justify-center border border-dashed border-slate-400">?</span>{all.unknown} unknown{range ? " · outside range" : ""}</button>}
  </div>;
}

export function QueueBrushes({ tasks, matches, brushes, unknownMetrics, coverage, onChange }: {
  tasks: ReviewTaskOverview[]; matches: ReviewTaskOverview[]; brushes: QueueBrushes;
  unknownMetrics: BrushMetric[]; coverage: CandidateCoverage; onChange: (patch: Partial<QueueViewState>) => void;
}) {
  const groups = ["present", "absent", "unknown"] as const;
  const anyFilter = Object.keys(brushes).length > 0 || unknownMetrics.length > 0 || coverage !== "all";
  const setAxis = (metric: BrushMetric, range?: BrushRange, unknownOnly = false) => {
    const next = { ...brushes };
    if (range) next[metric] = range; else delete next[metric];
    onChange({ brushes: next, unknownMetrics: [...unknownMetrics.filter(key => key !== metric), ...(unknownOnly ? [metric] : [])] });
  };
  return <div className="space-y-1 border-y border-slate-100 bg-slate-50/70 px-2 py-2">
    <div className="flex items-center justify-between text-[9px] text-slate-500"><span>Drag ranges · log axes</span><button type="button" className="rounded-sm font-medium text-teal-800 focus-visible:outline-2 focus-visible:outline-blue-500 disabled:text-slate-400" disabled={!anyFilter} onClick={() => onChange({ brushes: {}, unknownMetrics: [], candidateCoverage: "all" })}>Reset ranges</button></div>
    {AXES.map(axis => <DistributionBrush key={axis.key} axis={axis} tasks={tasks} matches={matches} range={brushes[axis.key]} unknownOnly={unknownMetrics.includes(axis.key)} onChange={range => setAxis(axis.key, range)} onUnknown={() => setAxis(axis.key, undefined, !unknownMetrics.includes(axis.key))} />)}
    <div role="group" aria-label="Filter candidate cache" className="pt-1">
      <div className="flex justify-between text-[9px] text-slate-700"><span>Wikidata candidates</span><span className="text-teal-800">{coverage === "all" ? "All" : coverage === "absent" ? "None" : coverage === "present" ? "Present" : "Unknown"}</span></div>
      <div className="grid grid-cols-3 gap-1">{groups.map(group => {
        const count = tasks.filter(task => candidateCoverage(task) === group).length;
        const matching = matches.filter(task => candidateCoverage(task) === group).length;
        return <button key={group} type="button" aria-label={`Candidate cache ${group === "absent" ? "none" : group}: ${count} tasks`} aria-pressed={coverage === group} title={`${count} tasks (${matching} matching). ${group === "present" ? "At least one stored candidate; this does not imply complete coverage." : group === "absent" ? "Observed evidence has no stored candidates." : "Structured evidence unavailable."} Click again to include all cache states.`} onClick={() => onChange({ candidateCoverage: coverage === group ? "all" : group })} className={`rounded border px-1 py-0.5 text-[8px] text-slate-600 focus-visible:outline-2 focus-visible:outline-blue-500 ${coverage === group ? "border-teal-700 bg-teal-50" : "border-slate-200"}`}>
          <svg viewBox="0 0 50 8" aria-hidden="true" className="h-2 w-full"><path d="M0 4H50" stroke="#e2e8f0" strokeWidth="5" /><rect width={50 * count / Math.max(1, tasks.length)} height="5" y="1.5" fill="#cbd5e1" /><rect width={50 * matching / Math.max(1, tasks.length)} height="5" y="1.5" fill="#0f766e" /></svg>
          {group === "present" ? "Present" : group === "absent" ? "None" : "?"} <span className="tabular-nums">{count}</span>
        </button>;
      })}</div>
    </div>
    <p className="text-[8px] leading-3 text-slate-500">Gray: all · teal: matches · height: √ tasks</p>
  </div>;
}
