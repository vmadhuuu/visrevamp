import { ArrowLeftRight } from "lucide-react";
import { Button, CircularProgress, Popover, Tooltip } from "@mui/material";
import { useEffect, useMemo, useState } from "react";
import type { AnnotationCase, BoundaryCorrection, BoundaryInference, ConsequenceProjection } from "../types";
import type { WorkingBoundary } from "../state/boundaryState";
import type { ContextRow } from "../views/petal-graph/layout/evidenceField";
import { cx } from "../styles/boundaryUi";
import { BoundaryViewHeader } from "../components/BoundaryViewHeader";
import { DecisionThreads } from "./DecisionThreads";
import { outcomeMeta, type ThreadOutcome } from "./threadOutcome";

type SegmentKey = "would-change" | "unchanged" | "exceptions" | "explicitly-deferred" | "unreviewed" | "unresolved";
type Props = {
  working?: WorkingBoundary;
  selectedIds?: Set<string>;
  projection: ConsequenceProjection | null;
  inference?: BoundaryInference | null;
  loading: boolean;
  error: Error | null;
  taught: boolean;
  onInspectSegment?: (key: SegmentKey, label: string, caseIds: string[]) => void;
  onSave?: () => void;
  saveDisabled?: boolean;
  saving?: boolean;
  /** Decision threads: the layout groups shared with View 5 and the linked hover in both views. */
  rows?: ContextRow[];
  focusId?: string | null;
  onHighlight?: (ids: Set<string> | null) => void;
  onCaseSelect?: (id: string) => void;
  onGroupSelect?: (key: string, label: string, ids: string[]) => void;
  /** The mention's occurrences (current links) and the correction, for the annotation diff. */
  cases?: AnnotationCase[];
  correction?: BoundaryCorrection | null;
  /** The threads show the previous result while a new one is computed (dimmed, inert). */
  stale?: boolean;
  /** Releases a group selection when empty space in the threads is clicked. */
  onClearSelection?: () => void;
};

const entityName = (entity?: { label?: string | null; entity_id?: string | null; uri?: string | null } | null) => entity ? String(entity.label || entity.entity_id || entity.uri || "NIL") : "NIL";
const linkKey = (entity?: { entity_id?: string | null; uri?: string | null } | null) => entity?.entity_id || entity?.uri || "NIL";

/**
 * View 6, Repair Flow: what applying this boundary does. A strip states the gold-free consequence
 * facts — how many links change (and from what to what), how many already-correct links become
 * human-verified, what stays unauthorized, and verified coverage of the mention and the corpus —
 * and the decision threads trace every occurrence from its context through the evidence, the
 * machine proposal and the human decision to that outcome. Counts come from the backend projection
 * of explicit human authorization, never from raw machine proposals.
 */
export function ConsequenceProgressView({ projection: liveProjection, selectedIds, inference, loading, error, taught, onInspectSegment, onSave, saveDisabled = true, saving, working, rows = [], focusId = null, onHighlight, onCaseSelect, onGroupSelect, cases = [], correction = null, stale = false, onClearSelection }: Props) {
  // While the projection reloads, keep the last one on screen (dimmed): the strip, the outcome
  // stage and the details keep their size, so nothing in the frame moves but the threads.
  const [heldProjection, setHeldProjection] = useState<ConsequenceProjection | null>(null);
  useEffect(() => {
    if (!taught || error) setHeldProjection(null);
    else if (liveProjection && !loading) setHeldProjection(liveProjection);
  }, [taught, error, loading, liveProjection]);
  const projection = taught && !error ? (loading ? heldProjection : liveProjection) : null;
  const refreshing = Boolean(taught && loading && projection);
  const [changesAnchor, setChangesAnchor] = useState<HTMLElement | null>(null);
  const outcome = useMemo(() => projection ? new Map<string, ThreadOutcome>([
    ...projection.unreviewed_annotation_ids.map(id => [id, "unauthorized"] as const),
    ...projection.explicitly_deferred_annotation_ids.map(id => [id, "deferred"] as const),
    ...projection.exception_annotation_ids.map(id => [id, "excluded"] as const),
    ...projection.unchanged_annotation_ids.map(id => [id, "verified"] as const),
    ...projection.would_change_annotation_ids.map(id => [id, "changes"] as const),
  ]) : null, [projection]);

  // The annotation diff: each changing link, grouped by where it comes from.
  const caseById = new Map(cases.map(item => [item.annotation_id, item]));
  const target = correction ? (correction.decision === "nil" ? null : correction.proposed_entity) : null;
  const targetName = correction ? (correction.decision === "nil" ? "NIL" : entityName(target)) : "the target";
  const diff = new Map<string, { from: string; count: number }>();
  for (const id of projection?.would_change_annotation_ids ?? []) {
    const current = caseById.get(id)?.current_predicted_entity ?? null;
    const key = linkKey(current), entry = diff.get(key) ?? { from: current ? entityName(current) : "NIL", count: 0 };
    entry.count += 1; diff.set(key, entry);
  }
  // The distinct links this mention ends on, after the changes.
  const changing = new Set(projection?.would_change_annotation_ids ?? []);
  const after = new Set(cases.map(item => changing.has(item.annotation_id) ? (target ? linkKey(target) : "NIL") : linkKey(item.current_predicted_entity)));
  // The headline names the single link every cell ends on, when there is one.
  const afterKey = after.size === 1 ? [...after][0] : null;
  const afterName = afterKey === null ? null : target && afterKey === linkKey(target) ? targetName
    : entityName(cases.find(item => linkKey(item.current_predicted_entity) === afterKey)?.current_predicted_entity);
  const changeCount = projection?.would_change.value ?? 0;
  const outcomeText = !projection ? "" : afterName !== null && cases.length
    ? afterName === "NIL" ? `If applied: all ${cases.length} cells have no link (NIL)` : `If applied: all ${cases.length} cells link to ${afterName}`
    : changeCount ? `If applied: ${changeCount} ${changeCount === 1 ? "cell changes" : "cells change"} to ${targetName}` : "If applied: no links change";

  // Only the outcomes that occur are listed; an empty category is not shown.
  const metrics: Array<{ key: SegmentKey; outcome: ThreadOutcome; label: string; help: string; count: number | null; ids: string[] }> = (projection ? [
    { key: "would-change" as const, outcome: "changes" as const, label: "Will change", help: `Relinked to ${targetName} when applied.`, count: projection.would_change.value, ids: projection.would_change_annotation_ids },
    { key: "unchanged" as const, outcome: "verified" as const, label: "Already correct", help: `Already linked to ${targetName}; confirmed by you, nothing changes.`, count: projection.unchanged.value, ids: projection.unchanged_annotation_ids },
    { key: "exceptions" as const, outcome: "excluded" as const, label: "Excluded", help: "You kept their current link; nothing changes.", count: projection.exceptions.value, ids: projection.exception_annotation_ids },
    { key: "explicitly-deferred" as const, outcome: "deferred" as const, label: "Deferred", help: "You postponed them; nothing changes.", count: projection.explicitly_deferred.value, ids: projection.explicitly_deferred_annotation_ids },
    { key: "unreviewed" as const, outcome: "unauthorized" as const, label: "Not decided yet", help: "No decision from you yet; nothing changes. Use Next to review in View 5.", count: projection.unreviewed.value, ids: projection.unreviewed_annotation_ids },
  ] : []).filter(metric => metric.count !== 0);

  return <>
    <BoundaryViewHeader compact index={6} title="Repair Flow" hint="What will change if I apply this? Each thread follows one occurrence from its context through the evidence, the machine proposal and your decision to its outcome. Counts use explicit human authorization, never raw machine proposals; saving never executes a repair."
      right={<div className="flex items-center gap-1">
        {onSave && <Button size="small" aria-label="Save boundary version" variant="outlined" disabled={saveDisabled} onClick={onSave} sx={{ minHeight: 0, py: 0.1, fontSize: 11 }}>{saving ? "Saving…" : "Save Boundary"}</Button>}
        <Tooltip title="Saved-boundary execution is not connected yet. Saving never executes a repair."><span><Button size="small" variant="contained" disabled sx={{ minHeight: 0, py: 0.1, fontSize: 11 }}>Apply Repair</Button></span></Tooltip>
      </div>} />
    <div className={cx("grid min-h-0", taught ? "grid-rows-[auto_minmax(0,1fr)]" : "grid-rows-[minmax(0,1fr)]")}>
      {/* Impact strip: a fixed two-line band (final outcome, then counts and link changes) in every
          state, so a reload never changes its height. Each count is selectable. */}
      {taught && <div data-testid="impact-strip" aria-busy={refreshing} className="relative grid h-[38px] min-w-0 grid-rows-2 items-center border-b border-slate-100 px-2 text-[10px] text-slate-600">
        {error ? <span role="alert" className="row-span-2 truncate text-rose-700">Consequence facts unavailable: {error.message}</span>
          : !projection ? <span role="status" className="row-span-2 flex items-center gap-1.5"><CircularProgress size={11} />Updating this scope…</span>
          : <>
            <div className={cx("flex min-w-0 items-center gap-2 whitespace-nowrap transition-opacity duration-200", refreshing && "opacity-50")}>
              <span data-testid="impact-outcome" className="min-w-0 truncate text-[11px] font-semibold text-slate-900">{outcomeText}</span>
              <Tooltip title="Cells of this mention you have decided on, after applying."><span data-testid="impact-coverage" className="ml-auto shrink-0 text-slate-500">Checked by you <strong className="text-slate-800">{projection.trusted_coverage_projected.count.value ?? "—"} of {projection.population.count.value ?? "—"}</strong></span></Tooltip>
            </div>
            <div className={cx("flex min-w-0 items-center gap-2 overflow-hidden whitespace-nowrap transition-opacity duration-200", refreshing && "opacity-50")}>
              <div data-testid="scope-composition-bar" aria-label="Computed scope composition" className="flex shrink-0 items-center gap-1.5">
                {metrics.map(metric => <Tooltip key={metric.key} disableInteractive title={metric.help}><span><button type="button" aria-label={`${metric.label}: ${metric.count ?? "unavailable"} computed annotations. Highlight cases.`}
                  disabled={!metric.ids.length || refreshing} onClick={() => onInspectSegment?.(metric.key, metric.label, metric.ids)}
                  className="flex shrink-0 items-center gap-1 rounded px-0.5 hover:bg-slate-50 disabled:cursor-default disabled:opacity-60">
                  <span aria-hidden="true" className="inline-block h-2.5 w-1 rounded-sm" style={{ background: outcomeMeta[metric.outcome].color }} />
                  {metric.label} <strong className="tabular-nums text-slate-900">{metric.count ?? "—"}</strong>
                </button></span></Tooltip>)}
              </div>
              {/* The link changes sit behind one button; the popup lists each old → new link. */}
              {diff.size > 0 && <button type="button" data-testid="impact-changes-button" aria-haspopup="dialog" aria-expanded={Boolean(changesAnchor)} onClick={event => setChangesAnchor(event.currentTarget)}
                className="flex shrink-0 items-center gap-0.5 rounded border border-slate-200 px-1 text-slate-700 hover:bg-slate-50">
                <ArrowLeftRight size={12} aria-hidden="true" />See changes
              </button>}
            </div>
            <Popover open={Boolean(changesAnchor) && diff.size > 0} anchorEl={changesAnchor} onClose={() => setChangesAnchor(null)}
              anchorOrigin={{ vertical: "bottom", horizontal: "left" }} transformOrigin={{ vertical: "top", horizontal: "left" }}
              slotProps={{ paper: { sx: { mt: 0.5, px: 1.25, py: 1, maxWidth: 360, fontSize: 11 } } }}>
              <div role="dialog" aria-label="Link changes if applied">
                <p className="m-0 mb-1 text-[10px] font-semibold uppercase tracking-[.04em] text-slate-500">Link changes if applied</p>
                <ul data-testid="impact-diff" className="m-0 list-disc space-y-0.5 pl-4 text-[11px] text-slate-700">
                  {[...diff.values()].map(entry => <li key={entry.from}><span className="text-slate-500 line-through decoration-slate-300">{entry.from}</span> → <strong className="text-slate-900">{targetName}</strong> ×{entry.count}</li>)}
                </ul>
              </div>
            </Popover>
            {refreshing && <span role="status" aria-label="Updating this scope" className="absolute right-1.5 top-1"><CircularProgress size={9} /></span>}
          </>}
      </div>}

      <div data-stale={stale} {...(stale ? { inert: "" } : {})} className={stale ? "relative min-h-0 opacity-[.55] transition-opacity duration-300" : "relative min-h-0 transition-opacity duration-300"}>
        {stale && <div role="status" className="pointer-events-none absolute left-1/2 top-1 z-20 -translate-x-1/2 rounded-full border border-slate-200 bg-white/95 px-2.5 py-0.5 text-[10px] font-semibold text-slate-500 shadow-sm">Updating threads…</div>}
        {inference && working
          ? <DecisionThreads inference={inference} rows={rows} working={working} focusId={focusId} onHighlight={ids => onHighlight?.(ids)} onCaseSelect={id => onCaseSelect?.(id)} onGroupSelect={onGroupSelect} outcome={outcome} selectedIds={selectedIds} onClearSelection={onClearSelection} />
          : <p className="m-0 grid h-full place-items-center text-[11px] text-slate-500">Choose an intended entity in View 4 to see each occurrence's path.</p>}
      </div>

    </div>
  </>;
}
