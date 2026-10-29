import { useMemo, useState } from "react";
import type { RepairOpportunity, ReviewExploration, ReviewTaskOverview, ReviewType } from "../types";
import { cx, scrollThin } from "../styles/boundaryUi";
import { sortReviewTasks, taskMatchesBrushes, type QueueFilter, type QueueSort, type QueueViewState } from "./reviewEvidence";
import { AssignmentGlyph, CandidateGlyph, SpreadGlyph } from "./ReviewEvidenceGlyphs";
import { QueueBrushes } from "./QueueBrushes";
import { BoundaryViewHeader } from "../components/BoundaryViewHeader";

type Props = {
  opportunities: RepairOpportunity[];
  selectedRegionId: string;
  onSelect: (regionId: string) => void;
  exploration?: ReviewExploration;
  explorationLoading?: boolean;
  explorationError?: string;
  onExploreRetry?: () => void;
  activeOpportunity?: RepairOpportunity;
  openingRegionId?: string;
  openError?: string;
  viewState?: QueueViewState;
  onViewStateChange?: (state: QueueViewState) => void;
};
const CONFLICT = "Conflicting Recurring Link";
const AMBIGUOUS = "Ambiguous Entity";
const MISSING = "Missing Candidate / NIL";
const FILTERS: Array<{ value: QueueFilter; label: string; accessibleLabel: string }> = [
  { value: "All", label: "All", accessibleLabel: "All review tasks" },
  { value: CONFLICT, label: "Conflict", accessibleLabel: CONFLICT },
  { value: AMBIGUOUS, label: "Ambiguous", accessibleLabel: AMBIGUOUS },
  { value: MISSING, label: "Missing", accessibleLabel: "Missing Candidate or NIL" },
];
const TYPE_LABEL: Record<ReviewType, string> = { [CONFLICT]: "Conflict", [AMBIGUOUS]: "Ambiguous", [MISSING]: "Missing" };
const SORT_LABELS: Record<QueueSort, string> = { priority: "Review priority", cells: "Most cells", links: "Largest link split", choices: "Most candidates", spread: "Most tables" };

function VisualKey() {
  return <div className="border-t border-slate-200 bg-slate-50 px-2 py-2 text-[9px] leading-[1.5] text-slate-600">
    <div className="flex items-center gap-1.5"><svg aria-hidden="true" viewBox="0 0 18 12" className="h-3 w-4 shrink-0"><path d="M1 4C8 4 9 1 17 1v5C9 6 8 9 1 9z" fill="#b8a2d6" /><path d="M1 9C8 9 9 9 17 9v2C9 11 8 11 1 11z" fill="#ddd0ed" /><path d="M1 4v7M17 1v5m0 3v2" stroke="#6d4ab1" strokeWidth="2" /></svg><span>Linked to: ribbon width = share of cells</span></div>
    <div className="flex items-center gap-1.5"><svg aria-hidden="true" viewBox="0 0 18 12" className="h-3 w-4 shrink-0"><rect x="1" y="1" width="7" height="4" fill="#c2410c" /><rect x="1" y="7" width="15" height="4" fill="#fef3c7" stroke="#b7801d" /></svg><span>Candidates: search results · linked / unused</span></div>
    <div className="flex items-center gap-1.5"><svg aria-hidden="true" viewBox="0 0 18 12" className="h-3 w-4 shrink-0"><rect x="1" y="4" width="12" height="4" fill="#0f766e" /></svg><span>Tables: where it appears</span></div>
  </div>;
}

// One line under the mention: the Wikidata description of the entity most of its cells link to,
// when the cache stores one. Nothing is shown otherwise.
function MentionGloss({ task }: { task: ReviewTaskOverview }) {
  const description = task.review_evidence?.current_links?.[0]?.description;
  if (!description) return null;
  return <span data-testid={`mention-gloss-${task.source_risk_region_id}`} title={description} className="-mt-1 mb-1.5 block truncate pl-[18px] text-[9px] leading-tight text-slate-500">{description}</span>;
}

export function ReviewQueueView({ opportunities, selectedRegionId, onSelect, viewState, onViewStateChange, exploration, explorationLoading, explorationError, onExploreRetry, activeOpportunity, openingRegionId, openError }: Props) {
  const [localState, setLocalState] = useState<QueueViewState>({ filter: "All", sort: "priority" });
  const [visibleCount, setVisibleCount] = useState(40);
  const state = viewState ?? localState;
  const explore = state.mode === "explore";
  const changeState = (patch: Partial<QueueViewState>) => {
    const next = { ...state, ...patch };
    setVisibleCount(40);
    setLocalState(next);
    onViewStateChange?.(next);
  };
  const recommended = useMemo(() => sortReviewTasks(opportunities.filter(item => item.annotation_types.includes("CEA") && item.readiness === "repair_ready"), "priority"), [opportunities]);
  const tasks: ReviewTaskOverview[] = explore ? sortReviewTasks(exploration?.tasks ?? [], "priority") : recommended;
  const filteredTasks = sortReviewTasks(tasks.filter(task => (state.filter === "All" || task.review_type === state.filter) && (!explore || taskMatchesBrushes(task, state.brushes, state.unknownMetrics, state.candidateCoverage))), state.sort);
  const tableDomain = Math.max(8, ...[...recommended, ...(exploration?.tasks ?? []), ...(activeOpportunity ? [activeOpportunity] : [])].map(task => task.table_count));
  const candidateDomain = Math.max(8, ...[...recommended, ...(exploration?.tasks ?? []), ...(activeOpportunity ? [activeOpportunity] : [])].map(task => Math.max(task.review_evidence?.candidates.length ?? 0, task.review_evidence?.candidate_limit ?? 0)));
  const selectedTask = activeOpportunity ?? opportunities.find(task => task.source_risk_region_id === selectedRegionId) ?? tasks.find(task => task.source_risk_region_id === selectedRegionId);
  const selectedMatchIndex = filteredTasks.findIndex(task => task.source_risk_region_id === selectedRegionId);
  const pinned = selectedTask && (selectedMatchIndex < 0 || selectedMatchIndex >= visibleCount) ? selectedTask : null;
  const columns = [{ key: "links", label: "Linked to", units: "share of cells", ink: "text-violet-800" }, { key: "choices", label: "Candidates", units: "Wikidata search", ink: "text-amber-800" }, { key: "spread", label: "Tables", units: "where it appears", ink: "text-teal-800" }] as const;
  const renderTask = (task: ReviewTaskOverview) => {
        const selected = task.source_risk_region_id === selectedRegionId;
        const rank = tasks.findIndex(item => item.review_task_id === task.review_task_id) + 1;
        const partial = task.review_evidence && task.review_evidence.observed_count < task.review_evidence.total_count;
        return <article key={task.review_task_id} className={cx("border-b border-slate-200/80", selected && "bg-blue-50/70")}>
          <button type="button" data-testid={`review-task-${task.source_risk_region_id}`} data-review-type={task.review_type} aria-pressed={selected} onClick={() => onSelect(task.source_risk_region_id)} className={cx("block w-full border-l-2 px-1.5 pb-2 pt-2 text-left transition hover:bg-slate-50/70 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-500", selected ? "border-l-blue-500" : "border-l-transparent")}>
            <span className="mb-1.5 flex min-w-0 items-baseline gap-1">
              <span aria-label={rank > 0 ? `Priority rank ${rank}` : "Outside this queue"} className="shrink-0 font-mono text-[9px] tabular-nums text-slate-400">{rank > 0 ? String(rank).padStart(2, "0") : "·"}</span>
              <span title={task.surface_mention} className="min-w-0 flex-1 truncate text-[12px] font-semibold text-slate-800">{task.surface_mention}</span>
              <span className="shrink-0 rounded-full border border-slate-300 bg-slate-50 px-1.5 py-px text-[8px] font-semibold uppercase tracking-[.04em] text-slate-500">{TYPE_LABEL[task.review_type]}</span>
              <span className="shrink-0 text-[9px] tabular-nums text-slate-500">{task.occurrence_count} cells</span>
              {partial && <span title={`Evidence available for ${task.review_evidence!.observed_count} of ${task.review_evidence!.total_count} cells`} className="text-[10px] text-slate-500">†</span>}
            </span>
            <MentionGloss task={task} />
            <span className="sr-only">{task.review_type}. {task.table_count} tables.</span>
            <span className="grid grid-cols-3 gap-1">
              {columns.map(column => <span key={column.key} data-evidence-column={column.key} className="min-w-0 px-0.5 py-0.5">
                {column.key === "links" ? <AssignmentGlyph evidence={task.review_evidence} /> : column.key === "choices" ? <CandidateGlyph evidence={task.review_evidence} domain={candidateDomain} /> : <SpreadGlyph tables={task.table_count} domain={tableDomain} />}
              </span>)}
            </span>
          </button>
          {openingRegionId === task.source_risk_region_id && <p role="status" className="px-2 pb-2 text-[10px] text-teal-800">Opening source context…</p>}
        </article>;

  };

  return <section data-testid="review-queue" className="grid h-full min-h-0 grid-rows-[auto_auto_minmax(0,1fr)_auto] overflow-hidden bg-white">
    <BoundaryViewHeader index={1} title="Review Queue" right={<span aria-label={explore ? `${tasks.length} eligible CEA review tasks` : `${tasks.length} actionable CEA review tasks`} className="text-[10px] font-semibold tabular-nums text-slate-500">{tasks.length}</span>} />
    <div className="border-b border-slate-200">
      <div role="group" aria-label="Queue mode" className="mx-2 mt-2 grid grid-cols-2 rounded-md bg-slate-100 p-0.5">
        {(["recommended", "explore"] as const).map(mode => <button key={mode} type="button" aria-pressed={(state.mode ?? "recommended") === mode} onClick={() => changeState({ mode })} className={cx("rounded px-1 py-1.5 text-[10px] font-semibold focus-visible:outline-2 focus-visible:outline-blue-500", (state.mode ?? "recommended") === mode ? "bg-white text-teal-900 shadow-sm" : "text-slate-500")}>{mode === "recommended" ? "Recommended" : "Explore"}</button>)}
      </div>
      {explore && explorationLoading && <p role="status" className="px-2 py-3 text-[10px] text-slate-500">Loading discovery pool…</p>}
      {explore && explorationError && <p role="alert" className="px-2 py-2 text-[10px] text-red-700">Could not load exploration. <button type="button" className="underline" onClick={onExploreRetry}>Retry exploration</button></p>}
      {explore && exploration && <QueueBrushes tasks={tasks} matches={filteredTasks} brushes={state.brushes ?? {}} unknownMetrics={state.unknownMetrics ?? []} coverage={state.candidateCoverage ?? "all"} onChange={changeState} />}
      <div className="grid grid-cols-2 gap-1 px-2 py-2" role="group" aria-label="Filter review tasks">{FILTERS.map(item => <button key={item.value} type="button" aria-label={item.accessibleLabel} aria-pressed={state.filter === item.value} onClick={() => changeState({ filter: item.value })}
        className={cx("flex min-w-0 items-center justify-between rounded border px-1.5 py-1 text-left text-[10px] transition focus-visible:outline-2 focus-visible:outline-blue-500", state.filter === item.value ? "border-slate-700 bg-slate-700 font-semibold text-white" : "border-slate-200 text-slate-600 hover:bg-slate-50")}>
        <span>{item.label}</span><span className="ml-1 text-[9px] tabular-nums opacity-65">{tasks.filter(task => (item.value === "All" || task.review_type === item.value) && (!explore || taskMatchesBrushes(task, state.brushes, state.unknownMetrics, state.candidateCoverage))).length}</span>
      </button>)}</div>
      <div className="flex items-center justify-between gap-1 px-2 pb-1.5 text-[9px] text-slate-500">
        <label className="flex min-w-0 items-center gap-1">Sort <select aria-label="Sort review tasks" value={state.sort} onChange={event => changeState({ sort: event.target.value as QueueSort })} className="min-w-0 bg-transparent font-medium text-slate-700 outline-offset-1">{Object.entries(SORT_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label><span aria-hidden="true">↓</span>
      </div>
      {explore && <p aria-live="polite" className="px-2 pb-1.5 text-[9px] font-medium tabular-nums text-teal-800">{filteredTasks.length} of {tasks.length} tasks match</p>}
      {openError && <p role="alert" className="px-2 pb-2 text-[10px] text-red-700">{openError}</p>}
      <div className="grid grid-cols-3 divide-x divide-slate-200 bg-slate-50 px-2 py-1.5">
        {columns.map(column => <button key={column.key} type="button" aria-label={`Sort by ${SORT_LABELS[column.key].toLowerCase()}`} aria-pressed={state.sort === column.key} onClick={() => changeState({ sort: column.key })} className={cx("min-w-0 rounded-sm text-center focus-visible:outline-2 focus-visible:outline-blue-500", column.ink)}>
          <span className="block text-[10px] font-semibold">{column.label}{state.sort === column.key ? " ↓" : ""}</span><span className="block text-[8px] opacity-75">{column.units}</span>
        </button>)}
      </div>
    </div>
    <div className={cx("min-h-0 overflow-y-auto", scrollThin)} aria-label="Prioritized CEA review tasks">
      {pinned && <div className="border-b-2 border-blue-200"><p className="px-2 pt-2 text-[9px] font-medium text-blue-700">Current task · {selectedMatchIndex >= visibleCount ? "further down the list" : explore || tasks.some(task => task.source_risk_region_id === selectedRegionId) ? "outside filters" : "outside curated list"}</p>{renderTask(pinned)}</div>}
      {filteredTasks.slice(0, visibleCount).map(renderTask)}
      {filteredTasks.length > visibleCount && <button type="button" className="w-full px-2 py-3 text-[10px] font-medium text-teal-800 focus-visible:outline-2 focus-visible:outline-blue-500" onClick={() => setVisibleCount(count => count + 40)}>Show 40 more · {filteredTasks.length - visibleCount} remaining</button>}
      {!filteredTasks.length && !explorationLoading && <p className="p-4 text-center text-[11px] leading-relaxed text-slate-500">No CEA review tasks match these filters.</p>}
    </div>
    <div>{explore && <div className="border-t border-slate-200 px-2 py-1.5 text-[9px] leading-3 text-slate-500">{explore && <details><summary className="cursor-pointer">Discovery pool & measures</summary><p className="mt-1">{exploration?.scope_description ?? "Discover available review tasks."}</p><p className="mt-1">Assignments differ: linked cells outside the largest assignment. Unlinked cells: NIL plus absent predictions. Whether a Wikidata search found candidates is a separate filter. Logarithmic horizontal axes and square-root count heights expand crowded ranges; ticks show original units. Occurrences indicate reach, not expected benefit. Filters only affect this list.</p></details>}</div>}<VisualKey /></div>
  </section>;
}
