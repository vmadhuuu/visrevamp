import { useMemo, useState, type ReactNode } from "react";
import { CircleSlash, Copy, Search, Split, X, type LucideIcon } from "lucide-react";
import type { GlobalSemanticMap, RepairOpportunity, ReviewTaskOverview, ReviewType } from "../../types";
import { MentionHexMap } from "./MentionHexMap";

type Props = {
  recommended: RepairOpportunity[];
  discovered: ReviewTaskOverview[];
  selectedRegionId: string;
  selectedTask?: ReviewTaskOverview;
  onSelect: (regionId: string) => void;
  /** A discovered task the backend is still building after a click (takes several seconds). */
  openingRegionId?: string | null;
  /** The dataset's semantic map, for the compact overview; absent while loading or unavailable. */
  semanticMap?: GlobalSemanticMap | null;
  /** The selected mention's cells (annotation ids), drawn as points on the overview. */
  selectedCellIds?: string[];
  selectedCaseId?: string | null;
  onCellSelect?: (caseId: string) => void;
  /** A mention is being opened: the overview fades until it arrives. */
  mapLoading?: boolean;
  loading?: boolean;
  error?: string;
  /** The active dataset's identity line (DatasetStrip), under the header. */
  datasetStrip?: ReactNode;
};

/** The review problem each mention raises: a short name, one icon, and a plain definition. */
const TYPES: Record<ReviewType, { label: string; icon: LucideIcon; meaning: string }> = {
  "Conflicting Recurring Link": { label: "Conflicts", icon: Split, meaning: "The same mention is linked to different entities in different cells." },
  "Ambiguous Entity": { label: "Ambiguous", icon: Copy, meaning: "Several stored candidates fit the name, so the current link may be the wrong one." },
  "Missing Candidate / NIL": { label: "No candidate", icon: CircleSlash, meaning: "No suitable entity is stored for these cells: no candidate, or linked to NIL." },
};
function TypeIcon({ type, size = 11 }: { type: ReviewType; size?: number }) {
  const Icon = TYPES[type]?.icon;
  return Icon ? <Icon size={size} aria-hidden="true" className="shrink-0" /> : null;
}

/** Mention index: what to review, by priority, filterable by the kind of problem. */
export function OpportunityExplorer({ datasetStrip = null, recommended, discovered, selectedRegionId, selectedTask, onSelect, openingRegionId = null, semanticMap = null, selectedCellIds = [], selectedCaseId = null, onCellSelect, mapLoading = false, loading, error }: Props) {
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [filter, setFilter] = useState<ReviewType | "all">("all");
  // Mentions in a hexagon the reviewer clicked on the overview.
  const [area, setArea] = useState<Set<string> | null>(null);
  const all = useMemo(() => {
    const byId = new Map<string, ReviewTaskOverview>();
    for (const task of [...recommended, ...discovered]) byId.set(task.source_risk_region_id, { ...byId.get(task.source_risk_region_id), ...task });
    if (selectedTask) byId.set(selectedTask.source_risk_region_id, { ...byId.get(selectedTask.source_risk_region_id), ...selectedTask });
    return [...byId.values()];
  }, [discovered, recommended, selectedTask]);
  // Filters by the kind of problem, shown only when the dataset has more than one.
  const types = useMemo(() => {
    const counts = new Map<ReviewType, number>();
    for (const task of all) counts.set(task.review_type, (counts.get(task.review_type) ?? 0) + 1);
    return [...counts].sort((a, b) => b[1] - a[1]);
  }, [all]);
  const tasks = useMemo(() => {
    return all.filter(task =>
      (filter === "all" || task.review_type === filter)
      && (!area || area.has(task.source_risk_region_id))
      && `${task.surface_mention} ${task.review_type}`.toLowerCase().includes(query.toLowerCase())
    ).sort((a, b) =>
      b.priority_score - a.priority_score
      || b.occurrence_count - a.occurrence_count
      || a.surface_mention.localeCompare(b.surface_mention)
      || a.source_risk_region_id.localeCompare(b.source_risk_region_id)
    );
  }, [all, filter, query, area]);
  const closeSearch = () => { setSearchOpen(false); setQuery(""); };
  const largestCount = Math.max(1, ...recommended.map(task => task.occurrence_count), ...discovered.map(task => task.occurrence_count), selectedTask?.occurrence_count ?? 0);
  return <section data-testid="opportunity-explorer" className="flex min-h-[155px] min-w-0 flex-1 flex-col bg-white">
    <header className="flex items-center justify-between border-b border-slate-200 px-3 py-2"><h2 className="m-0 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">1</span>Repair Opportunities</h2>
      {searchOpen
        ? <span className="ml-2 flex min-w-0 flex-1 items-center gap-1 rounded border border-slate-300 bg-white px-1.5 focus-within:border-[#176ca6]">
          <Search size={12} className="shrink-0 text-slate-400" aria-hidden="true" />
          <input autoFocus aria-label="Search opportunities" value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === "Escape") closeSearch(); }} placeholder="Find a mention" className="min-w-0 flex-1 bg-transparent py-0.5 text-[11px] outline-none" />
          <button type="button" aria-label="Close search" onClick={closeSearch} className="grid h-4 w-4 shrink-0 place-items-center rounded text-slate-400 hover:text-slate-700"><X size={12} /></button>
        </span>
        : <span className="flex items-center gap-1.5"><span className="text-[10px] tabular-nums text-slate-500">{tasks.length}</span>
          <button type="button" aria-label="Search mentions" onClick={() => setSearchOpen(true)} className="grid h-6 w-6 place-items-center rounded text-slate-500 hover:bg-slate-100 hover:text-[#176ca6]"><Search size={14} /></button></span>}
    </header>
    {datasetStrip}
    <div className="border-b border-slate-200 px-2 py-1">
      {types.length > 1 && <div role="group" aria-label="Problem type" className="mb-0.5 flex flex-wrap gap-px">
        {([["all", "All", all.length], ...types.map(([type, count]) => [type, TYPES[type]?.label ?? type, count])] as [ReviewType | "all", string, number][]).map(([key, label, count]) =>
          <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)} title={key === "all" ? `All mentions · ${count}` : `${TYPES[key]?.meaning ?? key} · ${count} mentions`}
            className={`inline-flex items-center gap-0.5 rounded px-1 py-0.5 text-[10px] ${filter === key ? "bg-[#dcecf8] font-semibold text-[#145c89]" : "text-slate-600 hover:bg-slate-100"}`}>{key !== "all" && <TypeIcon type={key} />}{label}</button>)}
      </div>}
      {/* The selected problem type says what it means; otherwise, how the list is ordered. */}
      {filter !== "all"
        ? <p className="m-0 text-[10px] leading-snug text-slate-600">{TYPES[filter]?.meaning}</p>
        : <div className="text-[10px] text-slate-500" title="Priority is a review heuristic, not a correctness estimate">Priority order · bars show affected cells</div>}
    </div>
    {semanticMap?.available && semanticMap.review_case_points.length > 0 && <MentionHexMap map={semanticMap} tasks={all} filter={filter} selectedRegionId={selectedRegionId} cellIds={selectedCellIds} selectedCaseId={selectedCaseId} onCellSelect={onCellSelect} loading={mapLoading}
      activeArea={Boolean(area)} onArea={(ids) => setArea(ids ? new Set(ids) : null)} />}
    {error && <p role="alert" className="m-2 text-[11px] text-red-700">Discovery unavailable: {error}</p>}
    {loading && !tasks.length && <p role="status" className="p-3 text-xs text-slate-500">Finding opportunities…</p>}
    <div className="flex min-h-0 flex-1 flex-col overflow-auto">{tasks.map(task => {
      const selected = selectedRegionId === task.source_risk_region_id;
      const opening = openingRegionId === task.source_risk_region_id;
      return <button key={task.source_risk_region_id} type="button" onClick={() => onSelect(task.source_risk_region_id)} aria-current={selected ? 'true' : undefined} aria-busy={opening || undefined} title={`${task.occurrence_count} cells in ${task.table_count} tables`} className={`flex max-h-[52px] min-h-[38px] w-full flex-[1_0_38px] flex-col items-stretch justify-center border-b border-slate-100 px-2.5 py-1.5 text-left hover:bg-[#f1f7fb] ${selected ? 'bg-[#edf4fc] shadow-[inset_0_0_0_1px_#a9c6dd]' : ''} ${opening ? 'bg-[#f4f8fb]' : ''}`}>
        <span className="flex items-center justify-between gap-1">
          <span className="flex min-w-0 items-center gap-1.5"><span className="text-slate-400" title={`${TYPES[task.review_type]?.label ?? task.review_type}: ${TYPES[task.review_type]?.meaning ?? ""}`} aria-label={TYPES[task.review_type]?.label ?? task.review_type}><TypeIcon type={task.review_type} /></span><strong className="min-w-0 truncate text-[11px] text-slate-900">{task.surface_mention || 'Unnamed mention'}</strong></span>
          {/* Discovered tasks are built on first open; say so instead of looking unresponsive. */}
          {opening ? <span role="status" className="flex shrink-0 items-center gap-1 text-[10px] font-semibold text-[#1f5fb0]"><i aria-hidden="true" className="h-2.5 w-2.5 animate-spin rounded-full border-[1.5px] border-[#c9dbea] border-t-[#1f5fb0] motion-reduce:animate-none" />Opening…</span>
            : <span className="shrink-0 tabular-nums text-[10px] text-slate-500" aria-label={`${task.occurrence_count} affected cells`}>{task.occurrence_count}</span>}
        </span>
        <span aria-hidden="true" className="mt-1 block h-1 overflow-hidden rounded-full bg-slate-100">
          <span className="block h-full rounded-full bg-[#6e9bc5]" style={{ width: `${Math.max(0, task.occurrence_count) / largestCount * 100}%` }} />
        </span>
      </button>;
    })}{!tasks.length && !loading && <p className="p-3 text-xs text-slate-500">No matching opportunities.</p>}</div>
  </section>;
}
