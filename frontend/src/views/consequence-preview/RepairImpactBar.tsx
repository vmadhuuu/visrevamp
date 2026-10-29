import { Tooltip } from "@mui/material";
import { useEffect, useRef, useState } from "react";
import type { ConsequenceProjection } from "../../types";
import { impactSegments, percent, type ImpactOutcome } from "./impactSegments";

type Props = {
  projection: ConsequenceProjection | null;
  hypothetical: boolean;
  pending: boolean;
  hasCorrection: boolean;
  active: ImpactOutcome | null;
  expanded: boolean;
  onSegment: (outcome: ImpactOutcome) => void;
  /** Identifies the correction; deltas are only shown between projections of the same one. */
  resetKey?: string;
};

type Counts = Record<ImpactOutcome, number>;

/**
 * Remembers the previous settled projection of the same correction and returns how each outcome
 * moved, so every teaching or boundary change shows its effect on the repair population.
 */
function useOutcomeDelta(projection: ConsequenceProjection | null, hypothetical: boolean, pending: boolean, resetKey: string) {
  const previous = useRef<{ key: string; counts: Counts } | null>(null);
  const [delta, setDelta] = useState<Partial<Counts> | null>(null);
  useEffect(() => {
    if (!projection || pending) return;
    const counts = Object.fromEntries(impactSegments(projection, hypothetical).segments.map((segment) => [segment.key, segment.ids.length])) as Counts;
    const before = previous.current;
    if (before && before.key === resetKey) {
      const moved = Object.fromEntries(Object.entries(counts).map(([key, value]) => [key, value - before.counts[key as ImpactOutcome]]).filter(([, value]) => value !== 0)) as Partial<Counts>;
      if (Object.keys(moved).length) setDelta(moved);
    } else setDelta(null);
    previous.current = { key: resetKey, counts };
  }, [projection, hypothetical, pending, resetKey]);
  return delta;
}

/**
 * One full-width stacked bar of the projected repair population: every cell of the mention
 * population falls in exactly one outcome. Segment length is the share of the population; counts
 * and percentages are direct labels (inside a segment when it is wide enough, always in the key).
 * Clicking a segment or key entry opens the source-backed before/after rows for those cells.
 */
export function RepairImpactBar({ projection, hypothetical, pending, hasCorrection, active, expanded, onSegment, resetKey = "" }: Props) {
  const delta = useOutcomeDelta(projection, hypothetical, pending, resetKey);
  if (!projection) {
    const message = !hasCorrection
      ? "Choose an intended entity to project its repair population."
      : pending
        ? "Projecting the repair population…"
        : "No cells proposed or decided yet. Teach or decide cells to project consequences.";
    return (
      <div data-testid="impact-bar-empty" role="status" className="grid gap-1">
        <div className={`h-[18px] rounded-[3px] bg-slate-100 ${pending ? "animate-pulse motion-reduce:animate-none" : ""}`} />
        <p className="m-0 truncate text-[10px] text-slate-500">{message}</p>
      </div>
    );
  }
  const { segments, total, overlaps } = impactSegments(projection, hypothetical);
  const present = segments.filter((segment) => segment.ids.length);
  const describe = segments.map((segment) => `${segment.label} ${segment.ids.length} (${percent(segment.ids.length, total)})`).join("; ");
  return (
    <div data-testid="impact-bar" data-total={total} className={`grid gap-1 transition-opacity ${pending ? "opacity-60" : ""}`}>
      <div role="group" aria-label={`Repair population of ${total} cells: ${describe}`} className="flex h-[18px] w-full gap-[2px]">
        {present.map((segment) => {
          const share = segment.ids.length / Math.max(1, total);
          const selected = expanded && active === segment.key;
          return (
            <Tooltip key={segment.key} arrow placement="top" disableInteractive title={<span className="text-[11px]"><b>{segment.label}</b>: {segment.ids.length} of {total} cells ({percent(segment.ids.length, total)})<br />Click to inspect source rows before/after</span>}>
              <button type="button" data-testid={`impact-segment-${segment.key}`} data-count={segment.ids.length} aria-pressed={selected}
                aria-label={`${segment.label}: ${segment.ids.length} of ${total} cells, ${percent(segment.ids.length, total)}. Inspect these cells.`}
                onClick={() => onSegment(segment.key)}
                className={`relative min-w-[6px] overflow-hidden rounded-[3px] text-left outline-none transition-[filter,box-shadow] duration-150 hover:brightness-95 focus-visible:ring-2 focus-visible:ring-[#0b0b0b] motion-reduce:transition-none ${selected ? "ring-2 ring-[#0b0b0b] ring-offset-1" : ""}`}
                style={{ flexGrow: segment.ids.length, flexBasis: 0, background: segment.color, color: segment.ink, boxShadow: segment.outline ? `inset 0 0 0 1px ${segment.outline}` : undefined }}>
                {share >= 0.09 && <span className="absolute inset-0 flex items-center truncate px-1.5 text-[9.5px] font-semibold tabular-nums">{segment.ids.length}<span className="ml-1 font-normal opacity-85">{share >= 0.2 ? segment.short : ""}</span></span>}
              </button>
            </Tooltip>
          );
        })}
      </div>
      {/* With a single outcome the bar already names it, so the key would only repeat it. */}
      {(present.length > 1 || delta || overlaps > 0) && <div className="flex min-w-0 items-center gap-x-3 overflow-hidden text-[10px] text-slate-600" role="list" aria-label="Impact key">
        {/* Only outcomes that are present (or just emptied, to show the change); percentages live in the tooltip. */}
        {segments.filter((segment) => segment.ids.length || delta?.[segment.key]).map((segment) => (
          <button key={segment.key} type="button" role="listitem" data-testid={`impact-key-${segment.key}`} disabled={!segment.ids.length} onClick={() => onSegment(segment.key)}
            title={`${segment.label}: ${segment.ids.length} of ${total} cells (${percent(segment.ids.length, total)})`}
            className={`inline-flex min-w-0 shrink items-center gap-1 rounded px-0.5 hover:bg-slate-50 disabled:text-slate-400 ${expanded && active === segment.key ? "font-semibold text-slate-900" : ""}`}>
            <i aria-hidden="true" className="h-2 w-2 shrink-0 rounded-[2px]" style={{ background: segment.color, boxShadow: segment.outline ? `inset 0 0 0 1px ${segment.outline}` : undefined }} />
            <span className="truncate">{segment.key_label}</span>
            <strong className="shrink-0 tabular-nums text-slate-800">{segment.ids.length}</strong>
            {delta?.[segment.key] ? <span data-testid={`impact-delta-${segment.key}`} title="Change since the previous proposal" className="shrink-0 rounded-sm bg-amber-50 px-0.5 font-semibold tabular-nums text-amber-800">{delta[segment.key]! > 0 ? "+" : "−"}{Math.abs(delta[segment.key]!)}</span> : null}
          </button>
        ))}
        <span className="ml-auto shrink-0 tabular-nums text-slate-400" title={projection.population?.definition}>{total} cells{overlaps ? ` · ${overlaps} overlapping ids ignored` : ""}</span>
      </div>}
    </div>
  );
}
