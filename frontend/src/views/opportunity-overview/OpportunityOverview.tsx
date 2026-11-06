import { type ComponentProps, useCallback, useMemo, useState, type ReactNode, useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import { CircleCheck, ScrollText, Search, Split, Users, X, type LucideIcon, CircleSlash, Copy, Info, SquareDashedMousePointer, Maximize2, Minus, Plus } from "lucide-react";
import { brush as d3brush, forceCollide, forceSimulation, forceX, forceY, select, type BrushBehavior, zoom, zoomIdentity, type ZoomBehavior } from "d3";
import { hexbin } from "d3-hexbin";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface, viewCard, scrollThin } from "../../styles/boundaryUi";
import { governedHref, opportunityPriority as priority } from "../../app/startRoutes";
import { Summary } from "../../components/common";
import { unitOf } from "../../governance/medium";
import { labelKey } from "../../governance/decisionForm";
import { groupingByKey, problemPatterns } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import type { ContextMapPoint, PlanCaseSummary, PlanDataset, GlobalSemanticMap, RepairOpportunity, ReviewTaskOverview, ReviewType, ContextMap } from "../../types";
import { targetLegend } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "../source-context/SourceContextExplorer";

// ── OpportunityOverview.tsx ───────────────────────────────────────────────────────────────────
/**
 * View 1 · Repair Opportunity Overview: the review queue (recommended and explored tasks) with the
 * dataset's mention hexmap. Selecting a task opens it in Views 2–4.
 *
 * In a governed region (a planner case) the queue is replaced by the governance overview:
 * populations ranked by disputed mentions, and the recurring disagreement patterns of the open one.
 */
export function OpportunityOverview(props: ComponentProps<typeof OpportunityExplorer>) {
  const governance = useGovernance();
  return (
    <aside className={cx(panelSurface, viewCard, "flex min-h-0 min-w-0 flex-col")}>
      {governance ? <GovernanceOverview /> : <OpportunityExplorer {...props} />}
    </aside>
  );
}

// ── GovernanceOverview.tsx ────────────────────────────────────────────────────────────────────
type Sort = "priority" | "name" | "size";
type Filter = "all" | "disputed" | "splits";
const SPLIT = "#64748b";

/** One sentence a first-time reviewer can read: do the sources disagree here, and do the annotators? */
const issueSummary = (item: PlanCaseSummary) => {
  const disputed = item.disputed_count ?? 0;
  const splits = item.annotator_split_count ?? 0;
  const others = [...Object.keys(item.references), ...(item.prediction_sources ?? [])].filter((source) => source !== item.working_reference).length;
  const first = disputed ? `Sources disagree on ${disputed} of ${item.occurrence_count}`
    : others ? "No source disagrees" : "AI links only; nothing to compare with";
  return splits ? `${first} · annotators differ on ${splits}` : first;
};

/** The furthest state any of an item's conventions has reached, for its queue marker (none: no marker). */
const CONVENTION_MARK = [
  { state: "referenced", color: "#0f766e", text: "a convention referenced by saved decisions" },
  { state: "authorized", color: "#245d96", text: "an authorized convention, not yet cited by a decision" },
  { state: "draft", color: "#94a3b8", text: "a draft convention (text only)" },
] as const;
const conventionMark = (item: PlanCaseSummary) => CONVENTION_MARK.find((mark) => (item.convention_states?.[mark.state] ?? 0) > 0) ?? null;

/** Labels from the dataset manifest, falling back to the raw source name. */
function sourceLabel(dataset: PlanDataset | undefined, source: string) {
  return dataset?.annotation_versions.find((version) => version.source === source)?.label ?? source;
}

/** The kinds of problem a review item can raise: one icon each, as in the table queue. */
const ISSUES: Record<Exclude<Filter, "all">, { label: string; icon: LucideIcon; color: string; meaning: string }> = {
  disputed: { label: "Sources disagree", icon: Split, color: ui.disagree, meaning: "A reference or AI source links some mentions to another entity." },
  splits: { label: "Annotators differ", icon: Users, color: SPLIT, meaning: "The anonymous annotators did not all mark the same thing." },
};

/**
 * An item's size and its problem in one bar (the table queue's bar): the length is its mentions
 * against the largest item; the coloured start is how many of them have the problem in view.
 */
function ItemBar({ total, largest, part, color }: { total: number; largest: number; part: number; color: string | null }) {
  return <span aria-hidden="true" className="mt-1 block h-1 overflow-hidden rounded-full bg-slate-100">
    <span className="flex h-full overflow-hidden rounded-full bg-[#6e9bc5]" style={{ width: `${(100 * total) / Math.max(1, largest)}%` }}>
      {color && part > 0 && <span className="h-full" style={{ width: `${(100 * part) / Math.max(1, total)}%`, background: color }} />}
    </span>
  </span>;
}

/**
 * View 1 for a text dataset, laid out like the table queue: the context map, then one compact,
 * searchable list of the ACTIVE dataset's review items. Each row is an icon per kind of problem
 * (sources disagree, annotators differ), the item's name, its mentions, and one bar: its length is
 * the mentions (against the largest item), its coloured start the mentions with the problem in
 * view. The full sentence is the row's accessible description. Recurring disagreements (as View
 * 4's target marks) and the dataset's details open on demand. Nothing is case-specific.
 */
export function GovernanceOverview() {
  const governance = useGovernance();
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("priority");
  const [filter, setFilter] = useState<Filter>("all");
  const [allPatterns, setAllPatterns] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  // Review items in a hexagon or brushed area of the map; the queue narrows to them.
  const [areaPoints, setAreaPoints] = useState<ContextMapPoint[] | null>(null);
  const area = useMemo(() => (areaPoints ? new Set(areaPoints.map((point) => point.case_id)) : null), [areaPoints]);
  const areaIds = useMemo(() => (areaPoints ? new Set(areaPoints.map((point) => point.id)) : null), [areaPoints]);
  const summaries = useQuery({ queryKey: ["reference-plan", "cases"], queryFn: () => referencePlanApi.cases(), staleTime: Infinity, enabled: Boolean(governance) });
  const datasets = useQuery({ queryKey: ["reference-plan", "datasets"], queryFn: () => referencePlanApi.datasets(), staleTime: Infinity, enabled: Boolean(governance) });
  const caseData = governance?.caseData;
  const groupingKey = governance?.groupingKey;
  const grouping = useMemo(() => (caseData ? groupingByKey(caseData, groupingKey) : null), [caseData, groupingKey]);
  const patterns = useMemo(() => (caseData && grouping ? problemPatterns(caseData, grouping) : []), [caseData, grouping]);
  const legend = useMemo(() => (caseData ? targetLegend(caseData) : new Map()), [caseData]);
  const datasetId = summaries.data?.find((item) => item.id === governance?.caseId)?.dataset_id ?? null;
  const contextMap = useQuery({ queryKey: ["reference-plan", "context-map", datasetId], queryFn: () => referencePlanApi.contextMap(datasetId!), staleTime: Infinity, enabled: Boolean(datasetId) });
  const setHighlight = governance?.setHighlight;
  const openCaseId = governance?.caseId;
  const onArea = useCallback((points: ContextMapPoint[] | null) => {
    setAreaPoints(points);
    // The open item's mentions in the area light up in Views 2 and 4.
    const own = (points ?? []).filter((point) => point.case_id === openCaseId).map((point) => point.id);
    setHighlight?.(own.length ? { label: "the map area", ids: own } : null);
  }, [openCaseId, setHighlight]);
  if (!governance) return null;
  const current = summaries.data?.find((item) => item.id === governance.caseId);
  const dataset = datasets.data?.find((item) => item.id === current?.dataset_id);
  const all = (summaries.data ?? []).filter((item) => item.dataset_id === current?.dataset_id);
  const hasSplits = all.some((item) => (item.annotator_split_count ?? 0) > 0);
  const hasDisputes = all.some((item) => (item.disputed_count ?? 0) > 0);
  const listed = all
    .filter((item) => `${item.title} ${item.description}`.toLowerCase().includes(query.trim().toLowerCase()))
    .filter((item) => filter === "all" || (filter === "disputed" ? (item.disputed_count ?? 0) > 0 : (item.annotator_split_count ?? 0) > 0));
  const opportunities = listed
    .filter((item) => !area || area.has(item.id))
    .sort((a, b) => (sort === "name" ? a.title.localeCompare(b.title) : sort === "size" ? b.occurrence_count - a.occurrence_count : priority(b) - priority(a)) || a.id.localeCompare(b.id));
  const open = (id: string) => {
    if (id === governance.caseId || !dataset) return;
    if ((governance.draft || governance.formDirty) && !window.confirm("You have an unsaved draft decision. Open another review item and discard it?")) return;
    window.location.assign(governedHref(dataset.id, id));
  };
  const choosePattern = (ids: string[], label: string) => {
    governance.setHighlight({ label, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const working = caseData?.working_reference ?? current?.working_reference ?? "";
  const workingIsAi = Boolean(current?.prediction_sources?.includes(working));
  const versions = dataset?.annotation_versions ?? [];
  const references = versions.filter((version) => version.kind === "reference" && version.source !== working && caseData && version.source in caseData.references);
  const ai = versions.filter((version) => version.kind === "prediction" && version.source !== working && current?.prediction_sources?.includes(version.source));
  const map = contextMap.data?.available ? contextMap.data : null;
  const largest = Math.max(1, ...all.map((item) => item.occurrence_count));
  // The bar's coloured start shows the problem in view: the filtered one, else sources disagreeing.
  const shown: Exclude<Filter, "all"> | null = filter !== "all" ? filter : hasDisputes ? "disputed" : hasSplits ? "splits" : null;
  const partOf = (item: PlanCaseSummary) => (shown === "disputed" ? item.disputed_count ?? 0 : shown === "splits" ? item.annotator_split_count ?? 0 : 0);
  const filterChip = (id: Filter, count: number) => {
    const issue = id === "all" ? null : ISSUES[id];
    const Icon = issue?.icon;
    return <button type="button" aria-pressed={filter === id} onClick={() => setFilter(id)} title={issue ? `${issue.meaning} · ${count} items` : `All review items · ${count}`}
      className={cx("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[12px]", ui.focus, filter === id ? "bg-[#dcecf8] font-semibold text-[#145c89]" : "text-slate-600 hover:bg-slate-100")}>
      {Icon && <Icon size={12} aria-hidden="true" className="shrink-0" />}{issue?.label ?? "All"}</button>;
  };
  const closeSearch = () => { setSearchOpen(false); setQuery(""); };
  return (
    <section data-testid="governance-overview" className="flex min-h-0 flex-1 flex-col bg-white">
      <header className={ui.viewHeader}>
        <h2 className={ui.viewTitle}><span className={ui.viewNumber}>1</span>Review queue</h2>
        {searchOpen
          ? <span className="ml-2 flex min-w-0 flex-1 items-center gap-1 rounded border border-slate-300 bg-white px-1.5 focus-within:border-[#176ca6]">
            <Search size={13} className="shrink-0 text-slate-400" aria-hidden="true" />
            <input type="search" autoFocus aria-label="Search review items" value={query} onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Escape") closeSearch(); }} placeholder="Find an item" className="min-w-0 flex-1 bg-transparent py-0.5 text-[13px] outline-none" />
            <button type="button" aria-label="Close search" onClick={closeSearch} className="grid h-4 w-4 shrink-0 place-items-center rounded text-slate-400 hover:text-slate-700"><X size={12} /></button>
          </span>
          : <span className="flex items-center gap-1.5"><span className="text-[12.5px] tabular-nums text-slate-500" aria-label={`${opportunities.length} review items`}>{opportunities.length}</span>
            <button type="button" aria-label="Search review items" data-testid="queue-search" onClick={() => setSearchOpen(true)} className="grid h-6 w-6 place-items-center rounded text-slate-500 hover:bg-slate-100 hover:text-[#176ca6]"><Search size={14} /></button></span>}
      </header>
      {dataset && <DatasetStrip dataset={{
        name: dataset.name,
        scope: `${dataset.modality} · ${dataset.split} split`,
        status: dataset.status,
        working: workingIsAi ? `AI-generated links (${sourceLabel(dataset, working)})` : `the ${sourceLabel(dataset, working)} annotation`,
        references: references.map((version) => version.label),
        ai: ai.map((version) => version.label),
        panel: dataset.annotator_panel ? `${dataset.annotator_panel.size} anonymous annotators per text` : null,
        subset: `A precomputed selection of ${all.length} review items from this dataset, not the whole corpus.`,
        subsetCount: all.length,
        note: dataset.status_note,
        sources: versions.map((version) => ({
          role: version.source === working ? (workingIsAi ? "AI annotation under review" : "Annotation under review") : version.kind === "reference" ? "Human reference" : "AI model",
          name: version.label, description: version.description })),
      }} />}
      {map && <ContextHexMap map={map} visibleCaseIds={new Set(listed.map((item) => item.id))} titles={new Map(all.map((item) => [item.id, item.title]))}
        openCaseId={governance.caseId} filter={filter} selectedOccurrenceId={governance.selectedOccurrenceId} onSelectOccurrence={governance.selectOccurrence}
        onArea={onArea} areaIds={areaIds} />}
      <div className="border-b border-slate-200 px-3 py-1">
        {(hasDisputes || hasSplits) && <div role="group" aria-label="Show" className="flex flex-wrap items-center gap-px">
          {filterChip("all", all.length)}
          {hasDisputes && filterChip("disputed", all.filter((item) => (item.disputed_count ?? 0) > 0).length)}
          {hasSplits && filterChip("splits", all.filter((item) => (item.annotator_split_count ?? 0) > 0).length)}
        </div>}
        {/* How the list is ordered, and what one row's bar means. */}
        <div data-testid="queue-legend" className="flex flex-wrap items-center gap-x-1.5 text-[12px] text-slate-500">
          <select aria-label="Sort review items" value={sort} onChange={(event) => setSort(event.target.value as Sort)}
            className={cx("-ml-1 appearance-none rounded bg-transparent px-1 py-0.5 text-[12px] text-slate-600 underline decoration-dotted underline-offset-2 hover:bg-slate-100", ui.focus)}>
            <option value="priority">Priority</option>
            <option value="size">Size</option>
            <option value="name">A–Z</option>
          </select>
          <span aria-hidden="true">·</span>
          <span className="inline-flex items-center gap-1" title="Bar length: the item's mentions, against the largest item"><span aria-hidden="true" className="h-1 w-4 rounded-full bg-[#6e9bc5]" />mentions</span>
          {shown && <span className="inline-flex items-center gap-1" title={`Coloured start: mentions where ${ISSUES[shown].label.toLowerCase()}`}><span aria-hidden="true" className="h-1 w-2.5 rounded-full" style={{ background: ISSUES[shown].color }} />{shown === "disputed" ? "disagree" : "differ"}</span>}
        </div>
      </div>
      <ol aria-label="Review queue" className={cx("m-0 min-h-0 flex-1 list-none overflow-auto p-0", scrollThin)}>
        {opportunities.map((item) => {
          const selected = item.id === governance.caseId;
          const summary = issueSummary(item);
          const issues = (["disputed", "splits"] as const).filter((key) => (key === "disputed" ? item.disputed_count ?? 0 : item.annotator_split_count ?? 0) > 0);
          return (
            <li key={item.id} data-testid={`population-${item.id}`} data-disputed={item.disputed_count ?? 0} aria-current={selected || undefined}
              className={cx("border-b border-slate-100", selected ? "bg-[#edf4fc]" : "hover:bg-[#f1f7fb]")}>
              <button type="button" onClick={() => open(item.id)} aria-label={`${item.title}: ${item.occurrence_count} mentions, ${summary}`} title={summary}
                className={cx("block w-full px-3 py-1.5 text-left", ui.focus)}>
                <span className="flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-1.5">
                    {issues.map((key) => { const Icon = ISSUES[key].icon; return <Icon key={key} data-testid={`item-issue-${key}`} size={12} aria-hidden="true" className="shrink-0 text-slate-400" />; })}
                    <span className={cx("min-w-0 truncate text-[13px] leading-snug", selected ? "font-semibold text-slate-900" : "font-medium text-slate-800")}>{item.title}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5 text-[12px] tabular-nums text-slate-500">
                    {(() => { const mark = conventionMark(item); return mark && <ScrollText data-testid="item-convention" data-state={mark.state} size={12} style={{ color: mark.color }} aria-label={`Has ${mark.text}`}><title>{`Has ${mark.text}`}</title></ScrollText>; })()}
                    {(item.decision_count ?? 0) > 0 && <CircleCheck data-testid="item-reviewed" size={12} className="text-[#0f766e]" aria-label={`${item.decision_count} saved ${item.decision_count === 1 ? "decision" : "decisions"}`} />}
                    {item.occurrence_count}</span>
                </span>
                <ItemBar total={item.occurrence_count} largest={largest} part={partOf(item)} color={shown ? ISSUES[shown].color : null} />
                <span data-testid="issue-summary" className="sr-only">{summary}</span>
              </button>
              {selected && caseData && grouping && (
                <details data-testid="opportunity-details" className={cx("group px-3 pb-1.5", ui.meta)}>
                  <Summary className="py-1">Details{patterns.length ? ` · ${patterns.length} recurring ${patterns.length === 1 ? "disagreement" : "disagreements"}` : ""}</Summary>
                  <p className="m-0 leading-snug text-slate-600">{caseData.description}</p>
                  <p className="m-0 mt-1">{item.document_count} {item.document_count === 1 ? unitOf(item).one : unitOf(item).many} · grouped by {grouping.label.toLowerCase()}</p>
                  {governance.highlight && <p data-testid="pattern-highlight" className="m-0 mt-1 text-[#155d8d]">Showing: {governance.highlight.label} <button type="button" className={ui.link} onClick={() => governance.setHighlight(null)}>clear</button></p>}
                  {patterns.length === 0 && <p className="m-0 mt-1">No source disagrees with the annotation under review here.</p>}
                  <ol aria-label="Recurring disagreements" className="m-0 mt-1.5 list-none space-y-1 p-0">
                    {(allPatterns ? patterns : patterns.slice(0, 5)).map((pattern) => {
                      const label = `${entityName(pattern.from)} → ${entityName(pattern.to)}`;
                      return (
                        <li key={pattern.id} data-testid="disagreement-pattern" data-mentions={pattern.occurrenceIds.length} data-unsupported={pattern.unsupportedReach}>
                          <button type="button" onClick={() => choosePattern(pattern.occurrenceIds, label)} title={`Proposed by ${pattern.sources.map((source) => sourceLabel(dataset, source)).join(", ")}`}
                            className={cx("w-full rounded-md bg-white px-2.5 py-1.5 text-left shadow-[inset_0_0_0_1px_#e2e8f0] hover:shadow-[inset_0_0_0_1px_#94a3b8]", ui.focus)}>
                            <span className="flex items-center gap-1.5 text-[13px] leading-snug text-slate-800">
                              <TargetSwatch target={legend.get(labelKey(pattern.from))} size={14} /><span className="truncate">{entityName(pattern.from)}</span>
                              <span aria-hidden="true" className="text-slate-400">→</span>
                              <TargetSwatch target={legend.get(labelKey(pattern.to))} size={14} /><span className="truncate">{entityName(pattern.to)}</span>
                            </span>
                            <span className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[12px] text-slate-500">{pattern.occurrenceIds.length} mentions · {pattern.groups.length} {pattern.groups.length === 1 ? "context" : "contexts"}
                              {pattern.contextDependent && <span data-testid="pattern-context-dependent" title="Elsewhere the same text keeps its annotation with no source objecting" style={{ color: ui.disagree }}>varies by context</span>}
                              {pattern.unsupportedReach > 0 && <span data-testid="pattern-risky" title="Mentions a blanket fix would also change, with no source proposing it" style={{ color: ui.disagree }}>a blanket fix also changes {pattern.unsupportedReach}</span>}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                  {patterns.length > 5 && <button type="button" data-testid="patterns-toggle" className={cx(ui.link, "mt-1")} onClick={() => setAllPatterns(!allPatterns)}>
                    {allPatterns ? "Show the top 5" : `Show all ${patterns.length}`}</button>}
                </details>
              )}
            </li>
          );
        })}
        {summaries.isSuccess && opportunities.length === 0 && <li className="p-3 text-[13px] text-slate-500">No review item matches.</li>}
      </ol>
    </section>
  );
}

// ── OpportunityExplorer.tsx ───────────────────────────────────────────────────────────────────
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
    <header className={ui.viewHeader}><h2 className={ui.viewTitle}><span className={ui.viewNumber}>1</span>Review queue</h2>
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

// ── DatasetStrip.tsx ──────────────────────────────────────────────────────────────────────────
/**
 * The active dataset at the top of View 1 (table and text datasets alike), as one quiet line:
 * its name and what is reviewed against what; for a precomputed subset, that the queue is a
 * selection. Model names, source descriptions, the dataset's notes and its status open from
 * "About", so metadata never dominates the queue.
 */
export type DatasetIdentity = {
  name: string;
  /** e.g. "text · dev split" or "official SemTab 2025 evaluation subset". */
  scope: string;
  status?: "integrated" | "prototype";
  /** What is under review, e.g. "AI-generated links (ReFinED)". */
  working: string;
  /** Human references and AI models it is compared with, by display name. */
  references: string[];
  ai: string[];
  /** An anonymous annotator panel the dataset publishes, e.g. "3 anonymous annotators per text". */
  panel?: string | null;
  /** Set when the queue holds a precomputed selection, not the whole corpus. */
  subset?: string | null;
  /** The number of items in that selection, for the one-line summary. */
  subsetCount?: number;
  /** Shown under "About". */
  sources?: Array<{ role: string; name: string; description: string }>;
  note?: string | null;
};

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function DatasetStrip({ dataset }: { dataset: DatasetIdentity }) {
  const compared = [
    ...(dataset.references.length ? [`${dataset.references.length === 1 ? "human reference" : "human references"}: ${dataset.references.join(", ")}`] : []),
    ...(dataset.ai.length ? [`${dataset.ai.length === 1 ? "AI model" : "AI models"}: ${dataset.ai.join(", ")}`] : []),
    ...(dataset.panel ? [dataset.panel] : []),
  ];
  const short = [
    dataset.working.startsWith("AI") ? "AI links" : "human annotation",
    dataset.references.length ? `vs ${plural(dataset.references.length, "reference", "references")}` : dataset.panel ? "" : "no reference",
    dataset.panel ? "annotator counts" : "",
  ].filter(Boolean).join(" · ");
  return (
    <details data-testid="dataset-strip" className="group px-4 pb-2">
      <summary className={cx("flex cursor-pointer list-none items-start gap-2 rounded-md [&::-webkit-details-marker]:hidden", ui.focus)}>
        <span className="min-w-0 flex-1">
          <strong data-testid="dataset-strip-name" className="text-[13.5px] font-semibold text-slate-900">{dataset.name}</strong>
          <span className={cx("block", ui.meta)}>{short}{dataset.subset && <> · <span title={dataset.subset}>{dataset.subsetCount !== undefined ? plural(dataset.subsetCount, "item", "items") : "a selection"}</span></>}</span>
        </span>
        <span className="mt-0.5 inline-flex shrink-0 items-center gap-1 text-[12px] font-semibold text-slate-500 hover:text-[#155d8d] group-open:text-[#155d8d]"><Info size={14} aria-hidden="true" />About</span>
      </summary>
      <div className={cx("mt-2 space-y-1.5 rounded-lg bg-slate-50 px-3 py-2.5", ui.meta)}>
        <dl className="m-0 grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 gap-y-0.5">
          <dt>Reviewing</dt>
          <dd data-testid="dataset-strip-working" className="m-0 font-semibold text-slate-700">{dataset.working}</dd>
          <dt>Compared with</dt>
          <dd data-testid="dataset-strip-compared" className="m-0 text-slate-700">{compared.length ? compared.join(" · ") : "nothing else; corrections come from the AI's own candidates"}</dd>
        </dl>
        {dataset.subset && <p data-testid="dataset-strip-subset" className="m-0 text-[#6b4204]">{dataset.subset}</p>}
        <div data-testid="dataset-strip-about">
          <p className="m-0">{dataset.scope}{dataset.status === "prototype" ? " · prototype" : ""}{dataset.note ? `. ${dataset.note}` : ""}</p>
          {dataset.sources && <ul className="m-0 mt-1 list-none space-y-0.5 p-0">
            {dataset.sources.map((source) => <li key={`${source.role}:${source.name}`}><span className="font-semibold text-slate-700">{source.role}: {source.name}</span>{source.description ? ` — ${source.description}` : ""}</li>)}
          </ul>}
        </div>
      </div>
    </details>
  );
}

// ── ContextHexMap.tsx ─────────────────────────────────────────────────────────────────────────
/** Which review mentions a hexagon counts: all, or only those with the queue's chosen problem. */
export type MapFilter = "all" | "disputed" | "splits";

type ContextHexMapProps = {
  map: ContextMap;
  /** Review items currently listed (search and filter applied): only their mentions are counted. */
  visibleCaseIds: Set<string>;
  titles: Map<string, string>;
  openCaseId: string;
  filter: MapFilter;
  /** The open item's mention being read in View 2, drawn as a ringed dot. */
  selectedOccurrenceId?: string | null;
  onSelectOccurrence?: (occurrenceId: string) => void;
  /** Mentions in a clicked hexagon or a brushed area, or null to clear. */
  onArea: (points: ContextMapPoint[] | null) => void;
  /** Mentions of the current area (clicked hexagon or brush); the rest of the map recedes. */
  areaIds?: Set<string> | null;
};

// The table map's encoding (MentionHexMap): one blue for review mentions, a faint corpus, dark dots.
const W = 260, H = 196, PAD = 6, R = 6;
const BLUE = "#246ea8", FAINT = "#e7edf2", POINT = "#0d4f7a", MUTED = "#d8e1e8";
const counts = (filter: MapFilter) => (p: ContextMapPoint) => filter === "all" || (filter === "disputed" ? p.disputed : Boolean(p.split));

type Bin = { x: number; y: number; points: ContextMapPoint[]; weight: number };

/**
 * View 1's context map for a text dataset, drawn like the table map (MentionHexMap) over a
 * label-blind MiniLM + UMAP layout of every corpus mention: nearby hexagons hold mentions whose
 * sentences read alike. A faint grey hexagon is the corpus (darker = more mentions); a blue one
 * holds review mentions (darker = more of them, counting only the queue's chosen problem); dark
 * dots are the open item's own mentions (click one to read it in View 2; the ringed one is being
 * read). Click a hexagon, or brush an area, to narrow the queue and highlight its mentions.
 */
export function ContextHexMap({ map, visibleCaseIds, titles, openCaseId, filter, selectedOccurrenceId = null, onSelectOccurrence, onArea, areaIds = null }: ContextHexMapProps) {
  const [brushing, setBrushing] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const { svgRef, view, zoomBy, resetZoom } = useMapZoom(W, H, () => !brushing);
  const sx = (x: number) => PAD + x * (W - 2 * PAD);
  const sy = (y: number) => PAD + y * (H - 2 * PAD);
  const corpus = useMemo(() => {
    const xs = map.corpus?.xs ?? [], ys = map.corpus?.ys ?? [];
    const bins = hexbin<[number, number]>().radius(R).extent([[0, 0], [W, H]])(xs.map((x, i) => [sx(x), sy(ys[i])] as [number, number]));
    const max = Math.max(1, ...bins.map((bin) => bin.length));
    return bins.map((bin) => ({ x: bin.x, y: bin.y, density: bin.length / max }));
  }, [map]);
  const points = useMemo(() => (map.review ?? []).filter((point) => visibleCaseIds.has(point.case_id)), [map, visibleCaseIds]);
  const bins = useMemo<Bin[]>(() => {
    // The corpus grid's radius and extent, so review hexagons sit exactly on corpus hexagons.
    const grouped = hexbin<ContextMapPoint>().x((p) => sx(p.x)).y((p) => sy(p.y)).radius(R).extent([[0, 0], [W, H]])(points);
    return grouped.map((bin) => ({ x: bin.x, y: bin.y, points: [...bin], weight: bin.filter(counts(filter)).length }));
  }, [points, filter]);
  const maxWeight = Math.max(1, ...bins.map((bin) => bin.weight));
  // The open item's mentions, where the map places them; near-identical sentences would stack, so a
  // short collision pass keeps every dot visible and clickable close to its position.
  const dots = useMemo(() => {
    const anchored = (map.review ?? []).filter((p) => p.case_id === openCaseId).map((p) => ({ id: p.id, x: sx(p.x), y: sy(p.y), ax: sx(p.x), ay: sy(p.y) }));
    const simulation = forceSimulation(anchored).force("x", forceX<(typeof anchored)[number]>((d) => d.ax).strength(0.35))
      .force("y", forceY<(typeof anchored)[number]>((d) => d.ay).strength(0.35)).force("collide", forceCollide(2.5)).stop();
    for (let tick = 0; tick < 80; tick += 1) simulation.tick();
    return anchored.map((d) => ({ id: d.id, x: Math.max(2, Math.min(W - 2, d.x)), y: Math.max(2, Math.min(H - 2, d.y)) }));
  }, [map, openCaseId]);
  const hexPath = hexbin().radius(R).hexagon();
  const openTitle = titles.get(openCaseId) ?? "the open item";
  const what = filter === "all" ? "" : filter === "disputed" ? " where sources disagree" : " where annotators differ";
  const describe = (bin: Bin) => {
    const byItem = new Map<string, number>();
    for (const p of bin.points) byItem.set(p.case_id, (byItem.get(p.case_id) ?? 0) + 1);
    const names = [...byItem].sort((a, b) => b[1] - a[1]).map(([id]) => titles.get(id) ?? id);
    const count = filter === "all" ? `${bin.points.length} ${bin.points.length === 1 ? "mention" : "mentions"}` : `${bin.weight} of ${bin.points.length} mentions${what}`;
    return `${count} · ${names.slice(0, 3).join(", ")}${names.length > 3 ? ` +${names.length - 3}` : ""}`;
  };
  // An area brush (toggle): the drag selects instead of panning; the result narrows the queue.
  const brushLayer = useRef<SVGGElement>(null);
  const brushRef = useRef<BrushBehavior<unknown> | null>(null);
  const transform = useRef(view);
  transform.current = view;
  const pointsRef = useRef(points);
  pointsRef.current = points;
  useEffect(() => {
    if (!brushing || !brushLayer.current) return;
    const layer = select(brushLayer.current);
    const behaviour = d3brush().extent([[0, 0], [W, H]]).on("end", (event) => {
      if (!event.selection) return;
      const [[x0, y0], [x1, y1]] = event.selection as [[number, number], [number, number]];
      const { x, y, k } = transform.current;
      const inside = pointsRef.current.filter((p) => { const px = sx(p.x) * k + x, py = sy(p.y) * k + y; return px >= x0 && px <= x1 && py >= y0 && py <= y1; });
      onArea(inside.length ? inside : null);
      layer.call(behaviour.move, null);
      setBrushing(false);
    });
    brushRef.current = behaviour;
    layer.call(behaviour);
    return () => { layer.on(".brush", null); layer.selectAll("*").remove(); };
  }, [brushing, onArea]);

  return <div data-testid="context-hexmap" className="relative border-b border-slate-200 px-2 pb-1">
    <div className="relative">
    <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className={cx("block h-auto w-full touch-none", brushing ? "cursor-crosshair" : view.k > 1 ? "cursor-grab active:cursor-grabbing" : "")}
      role="img" aria-label="Context map of the review items' mentions" onMouseLeave={() => setHover(null)}>
      <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
        {corpus.map((bin, index) => <path key={index} d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={FAINT} fillOpacity={0.25 + 0.6 * Math.sqrt(bin.density)} />)}
        {bins.map((bin) => {
          const on = bin.weight > 0;
          const inArea = !areaIds || bin.points.some((p) => areaIds.has(p.id));
          return <path key={`${bin.x}:${bin.y}`} data-testid="map-hex" data-count={bin.points.length} data-weight={bin.weight}
            data-open={bin.points.some((p) => p.case_id === openCaseId) || undefined}
            d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={on ? BLUE : MUTED}
            fillOpacity={(on ? 0.12 + 0.88 * Math.sqrt(bin.weight / maxWeight) : 0.35) * (inArea ? 1 : 0.3)} stroke="#ffffff" strokeWidth={0.6 / view.k}
            className="cursor-pointer" onMouseEnter={() => setHover(describe(bin))} onClick={() => onArea(bin.points)}>
            <title>{describe(bin)}</title>
          </path>;
        })}
        {dots.map((dot) => {
          const selected = dot.id === selectedOccurrenceId;
          return <circle key={dot.id} data-testid="map-mention" data-occurrence={dot.id} data-selected={selected || undefined} cx={dot.x} cy={dot.y}
            r={(selected ? 3.2 : 2.1) / Math.sqrt(view.k)} fill={selected ? "#ffffff" : POINT} stroke={selected ? POINT : "#ffffff"} strokeWidth={(selected ? 1.6 : 0.6) / view.k}
            className="cursor-pointer" onMouseEnter={() => setHover(`${openTitle} · ${selected ? "the mention you're reading" : "click to read this mention"}`)}
            onClick={(event) => { event.stopPropagation(); onSelectOccurrence?.(dot.id); }}>
            <title>{selected ? `The ${openTitle} mention you're reading` : `Read this mention of ${openTitle}`}</title>
          </circle>;
        })}
      </g>
      <g ref={brushLayer} />
    </svg>
    </div>
    <ZoomControls zoomBy={zoomBy} resetZoom={resetZoom} zoomed={view.k > 1.01}>
      <button type="button" aria-label="Select an area" aria-pressed={brushing} title="Select an area (drag)" onClick={() => setBrushing(!brushing)}
        className={cx("grid h-5 w-5 place-items-center border-b border-slate-200", brushing ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100")}><SquareDashedMousePointer size={12} /></button>
    </ZoomControls>
    <div className="flex min-h-[18px] items-center justify-between gap-2 text-[12px] text-slate-500">
      <span data-testid="map-caption" className="min-w-0 truncate">{hover ?? (areaIds ? "Queue narrowed to the selected area"
        : dots.length ? `● ${dots.length} mentions of ${openTitle} · click a dot to read it` : "Hexagons: review mentions by context")}</span>
      {areaIds && <button type="button" data-testid="map-clear-area" onClick={() => onArea(null)} className={cx(ui.link, "shrink-0")}>Clear area</button>}
    </div>
    <MapLegend map={map} filter={filter} reviewCount={(map.review ?? []).length} />
  </div>;
}

/** Every mark on the map, with what it means; how positions are made opens from "About". */
function MapLegend({ map, filter, reviewCount }: { map: ContextMap; filter: MapFilter; reviewCount: number }) {
  const hex = (fill: string, opacity = 1) => <svg width={12} height={12} viewBox="-7 -7 14 14" aria-hidden="true" className="shrink-0"><path d={hexbin().radius(6.5).hexagon()} fill={fill} fillOpacity={opacity} /></svg>;
  const evaluation = map.evaluation ?? {};
  return <div data-testid="map-legend" className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[12px] text-slate-500">
    <span className="inline-flex items-center gap-1" title={`Darker = more review mentions in the hexagon${filter === "all" ? "" : filter === "disputed" ? " where sources disagree" : " where annotators differ"}`}>{hex(BLUE, 0.2)}{hex(BLUE, 0.6)}{hex(BLUE)}
      {filter === "all" ? "mentions" : filter === "disputed" ? "disagree" : "differ"}</span>
    <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-2 w-2 rounded-full" style={{ background: POINT }} />open item</span>
    <span className="inline-flex items-center gap-1" title={`Where the dataset's other ${(map.corpus_count ?? 0).toLocaleString()} mentions are`}>{hex(FAINT)}corpus</span>
    <details className="group relative ml-auto">
      <summary className={cx("inline-flex cursor-pointer list-none items-center gap-1 [&::-webkit-details-marker]:hidden hover:text-[#155d8d]", ui.focus)}><Info size={14} aria-label="About this map" /></summary>
      <div data-testid="map-about" className="absolute right-0 z-20 mt-1 w-64 rounded-md bg-white p-2.5 text-[12px] leading-snug text-slate-600 shadow-lg ring-1 ring-slate-200">
        <p className="m-0">Position: each mention's sentence, embedded with MiniLM and laid out with UMAP. Nearby means similar wording and context. Labels, references and outcomes are not used to place mentions.</p>
        <p className="m-0 mt-1">Blue hexagons: the {reviewCount} mentions of this dataset's review items; darker holds more (only the chosen problem, when a filter is on). Dots: the open item's mentions. Click a hexagon, or drag an area with the select tool, to narrow the queue.</p>
        <p className="m-0 mt-1">{(map.corpus_count ?? 0).toLocaleString()} corpus mentions ({map.corpus_source}).{typeof evaluation.trustworthiness_k10 === "number" ? ` Neighbourhood trustworthiness ${evaluation.trustworthiness_k10.toFixed(2)};` : ""}{typeof evaluation.shuffled_knn10_overlap === "number" ? ` ${Math.round(evaluation.shuffled_knn10_overlap * 100)}% of near neighbours stay together when the input order changes, so read regions, not exact spots.` : ""}</p>
      </div>
    </details>
  </div>;
}

// ── MentionHexMap.tsx ─────────────────────────────────────────────────────────────────────────
type MentionHexMapProps = {
  map: GlobalSemanticMap;
  /** Every mention in View 1, with its problem type. */
  tasks: ReviewTaskOverview[];
  /** The selected problem type, or "all". */
  filter: ReviewType | "all";
  selectedRegionId: string;
  /** Annotation ids of the selected mention's cells, drawn as individual points. */
  cellIds?: string[];
  selectedCaseId?: string | null;
  onCellSelect?: (caseId: string) => void;
  /** Region ids of the mentions in the clicked area, or null to clear. */
  onArea: (regionIds: string[] | null) => void;
  activeArea: boolean;
  /** A mention is being opened: the overview fades until it arrives. */
  loading?: boolean;
};

const MentionHexMapW = 260, MentionHexMapH = 300, PAD_MENTION_HEX_MAP = 6, RADIUS = 6.5;
const BLUE_MENTION_HEX_MAP = "#246ea8", FAINT_MENTION_HEX_MAP = "#e7edf2", POINT_MENTION_HEX_MAP = "#0d4f7a";
const norm = (value: string) => value.trim().toLocaleLowerCase();
const targetOf = (caseId: string) => caseId.split(":").slice(1).join(":") || caseId;

type MentionHexMapBin = { x: number; y: number; cells: number; byType: Map<ReviewType, number>; regions: Map<string, ReviewTaskOverview> };

/**
 * View 1's semantic overview. Positions come from the backend's corpus map (MiniLM context
 * embeddings where available, the representation the boundary graph uses). Every occurrence of a
 * View 1 mention is binned into hexagons over a faint corpus-density background; selecting a problem
 * type keeps only hexagons holding that type in colour; the selected mention's cells are drawn as
 * individual points; clicking a hexagon narrows the list, clicking a point opens that cell.
 */
export function MentionHexMap({ map, tasks, filter, selectedRegionId, cellIds = [], selectedCaseId = null, onCellSelect, onArea, activeArea, loading = false }: MentionHexMapProps) {
  const [hover, setHover] = useState<string | null>(null);
  // Pan and zoom (shared with the text map): drag to pan, pinch (or ctrl/⌘ + scroll) to zoom.
  const { svgRef, view, zoomBy, resetZoom } = useMapZoom(MentionHexMapW, MentionHexMapH);
  // Every projected cell: the full target corpus when the map carries it, else the review sample.
  const cells = useMemo(() => {
    const corpus = map.target_corpus;
    if (corpus && corpus.target_ids.length) return corpus.target_ids.map((id, index) => ({ id, surface: corpus.surface_values[index] ?? "", x: corpus.xs[index], y: corpus.ys[index] }));
    return map.review_case_points.map((point) => ({ id: targetOf(point.case_id), surface: point.surface_value, x: point.x, y: point.y }));
  }, [map]);
  // The map is fitted to where View 1's mentions actually occur; corpus regions beyond them (islands
  // with no mention cell) would be uninformative and unclickable, so they are not drawn.
  const bounds = useMemo(() => {
    const mentions = new Set(tasks.map((task) => norm(task.surface_mention)));
    const xs: number[] = [], ys: number[] = [];
    for (const cell of cells) if (mentions.has(norm(cell.surface))) { xs.push(cell.x); ys.push(cell.y); }
    if (!xs.length) return { x0: 0, x1: 1, y0: 0, y1: 1 };
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const padX = Math.max(0.01, (x1 - x0) * 0.04), padY = Math.max(0.01, (y1 - y0) * 0.04);
    return { x0: x0 - padX, x1: x1 + padX, y0: y0 - padY, y1: y1 + padY };
  }, [cells, tasks]);
  const scale = useMemo(() => ({
    x: (x: number) => PAD_MENTION_HEX_MAP + ((x - bounds.x0) / Math.max(1e-6, bounds.x1 - bounds.x0)) * (MentionHexMapW - PAD_MENTION_HEX_MAP * 2),
    y: (y: number) => PAD_MENTION_HEX_MAP + ((y - bounds.y0) / Math.max(1e-6, bounds.y1 - bounds.y0)) * (MentionHexMapH - PAD_MENTION_HEX_MAP * 2),
  }), [bounds]);
  const { corpus, bins } = useMemo(() => {
    const corpusLayout = hexbin<[number, number, number]>().radius(RADIUS).extent([[0, 0], [MentionHexMapW, MentionHexMapH]]);
    const inside = (point: { x: number; y: number }) => point.x >= bounds.x0 && point.x <= bounds.x1 && point.y >= bounds.y0 && point.y <= bounds.y1;
    const corpus = corpusLayout(map.landscape_points.filter(inside).map((point) => [scale.x(point.x), scale.y(point.y), point.annotation_count] as [number, number, number]))
      .map((bin) => ({ x: bin.x, y: bin.y, weight: bin.reduce((sum, point) => sum + point[2], 0) }));
    // Each View 1 mention's occurrences, tied by their text.
    const byMention = new Map(tasks.map((task) => [norm(task.surface_mention), task]));
    const placed = cells.flatMap((cell) => { const task = byMention.get(norm(cell.surface)); return task ? [{ x: scale.x(cell.x), y: scale.y(cell.y), task }] : []; });
    const cellLayout = hexbin<(typeof placed)[number]>().x((item) => item.x).y((item) => item.y).radius(RADIUS).extent([[0, 0], [MentionHexMapW, MentionHexMapH]]);
    const bins: MentionHexMapBin[] = cellLayout(placed).map((group) => {
      const byType = new Map<ReviewType, number>();
      for (const item of group) byType.set(item.task.review_type, (byType.get(item.task.review_type) ?? 0) + 1);
      return { x: group.x, y: group.y, cells: group.length, byType, regions: new Map(group.map((item) => [item.task.source_risk_region_id, item.task] as const)) };
    });
    return { corpus, bins };
  }, [map, tasks, cells, bounds, scale]);
  // The selected mention's own cells, exactly where the map places them.
  const points = useMemo(() => {
    const index = new Map(cells.map((cell) => [cell.id, cell]));
    const anchored = cellIds.flatMap((caseId) => { const cell = index.get(targetOf(caseId)); return cell ? [{ caseId, x: scale.x(cell.x), y: scale.y(cell.y), ax: scale.x(cell.x), ay: scale.y(cell.y) }] : []; });
    // Cells with near-identical context would stack; a short collision pass keeps every one visible
    // and clickable while each stays close to its projected position.
    const simulation = forceSimulation(anchored).force("x", forceX<(typeof anchored)[number]>((item) => item.ax).strength(0.35))
      .force("y", forceY<(typeof anchored)[number]>((item) => item.ay).strength(0.35)).force("collide", forceCollide(2.5)).stop();
    for (let tick = 0; tick < 80; tick += 1) simulation.tick();
    return anchored.map((item) => ({ caseId: item.caseId, x: Math.max(2, Math.min(MentionHexMapW - 2, item.x)), y: Math.max(2, Math.min(MentionHexMapH - 2, item.y)) }));
  }, [cells, cellIds, scale]);
  const maxWeight = Math.max(1, ...corpus.map((bin) => bin.weight));
  const hexPath = hexbin().radius(RADIUS).hexagon();
  // A hexagon's weight is its cells of the selected problem type (all cells for "All").
  const weightOf = (bin: MentionHexMapBin) => (filter === "all" ? bin.cells : bin.byType.get(filter) ?? 0);
  const maxWeightOfType = Math.max(1, ...bins.map(weightOf));
  const matches = (bin: MentionHexMapBin) => weightOf(bin) > 0;
  const describe = (bin: MentionHexMapBin) => {
    const mentions = [...bin.regions.values()].sort((a, b) => b.priority_score - a.priority_score);
    const types = new Map<string, number>();
    for (const task of mentions) types.set(task.review_type, (types.get(task.review_type) ?? 0) + 1);
    return `${filter === "all" ? `${bin.cells} cells` : `${bin.byType.get(filter) ?? 0} of ${bin.cells} cells ${filter}`} · ${mentions.slice(0, 3).map((task) => task.surface_mention).join(", ")}${mentions.length > 3 ? ` +${mentions.length - 3}` : ""}`
      + ` · ${[...types].map(([type, count]) => `${type} ${count}`).join(", ")}`;
  };
  const selectedTask = tasks.find((task) => task.source_risk_region_id === selectedRegionId);

  return <div className={`relative border-b border-slate-200 px-2 py-1 transition-opacity ${loading ? "opacity-45" : ""}`} data-testid="mention-hexmap" aria-busy={loading || undefined}>
    <svg ref={svgRef} viewBox={`0 0 ${MentionHexMapW} ${MentionHexMapH}`} className={`block h-auto w-full touch-none ${view.k > 1 ? "cursor-grab active:cursor-grabbing" : ""}`} role="img" aria-label="Semantic overview of review mentions" onMouseLeave={() => setHover(null)}>
      <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
      {corpus.map((bin, index) => <path key={index} d={hexPath} transform={`translate(${bin.x},${bin.y})`} fill={FAINT_MENTION_HEX_MAP} fillOpacity={0.25 + 0.6 * Math.sqrt(bin.weight / maxWeight)} />)}
      {bins.map((bin) => {
        const on = matches(bin);
        // Only the selected problem type keeps colour; other mention areas recede almost fully.
        return <path key={`${bin.x}:${bin.y}`} d={hexPath} transform={`translate(${bin.x},${bin.y})`} data-match={on}
          fill={on ? BLUE_MENTION_HEX_MAP : "#d8e1e8"} fillOpacity={on ? 0.12 + 0.88 * Math.sqrt(weightOf(bin) / maxWeightOfType) : 0.35} stroke="#ffffff" strokeWidth={0.6 / view.k}
          className="cursor-pointer" onMouseEnter={() => setHover(describe(bin))} onClick={() => onArea([...bin.regions.keys()])}>
          <title>{describe(bin)}</title>
        </path>;
      })}
      {points.map((point) => {
        const selected = point.caseId === selectedCaseId;
        return <circle key={point.caseId} data-testid="hexmap-cell" cx={point.x} cy={point.y} r={(selected ? 3.2 : 2.1) / Math.sqrt(view.k)} fill={selected ? "#ffffff" : POINT_MENTION_HEX_MAP}
          stroke={selected ? POINT_MENTION_HEX_MAP : "#ffffff"} strokeWidth={(selected ? 1.6 : 0.6) / view.k} className="cursor-pointer"
          onMouseEnter={() => setHover(`${selectedTask?.surface_mention ?? "Cell"} · ${point.caseId.split(":").pop()}`)} onClick={() => onCellSelect?.(point.caseId)}>
          <title>{`Open this cell of ${selectedTask?.surface_mention ?? "the mention"}`}</title>
        </circle>;
      })}
      </g>
    </svg>
    <ZoomControls zoomBy={zoomBy} resetZoom={resetZoom} zoomed={view.k > 1.01} />
    <div className="flex min-h-[14px] items-center justify-between gap-2 text-[9.5px] text-slate-500">
      <span className="min-w-0 truncate">{loading ? <span role="status" className="inline-flex items-center gap-1 font-semibold text-[#1f5fb0]"><i aria-hidden="true" className="h-2.5 w-2.5 animate-spin rounded-full border-[1.5px] border-[#c9dbea] border-t-[#1f5fb0] motion-reduce:animate-none" />Loading {selectedTask?.surface_mention ?? "mention"}…</span> : hover ?? (points.length ? `● ${points.length} cells of ${selectedTask?.surface_mention ?? "the selected mention"} · pinch to zoom, drag to pan` : "Hexagons: mention cells by context · pinch to zoom, drag to pan")}</span>
      {activeArea && <button type="button" onClick={() => onArea(null)} className="shrink-0 font-semibold text-[#176ca6] hover:underline">Clear area</button>}
    </div>
  </div>;
}

// ── ZoomControls.tsx ──────────────────────────────────────────────────────────────────────────
const control = "grid h-5 w-5 place-items-center text-slate-600 hover:bg-slate-100";

/** Zoom in / out / reset, the same as pinching; extra controls (e.g. a brush toggle) go first. */
export function ZoomControls({ zoomBy, resetZoom, zoomed, children }: { zoomBy: (factor: number) => void; resetZoom: () => void; zoomed: boolean; children?: ReactNode }) {
  return <div className="absolute right-3 top-2 flex flex-col overflow-hidden rounded border border-slate-200 bg-white/90 shadow-sm">
    {children}
    <button type="button" aria-label="Zoom in" onClick={() => zoomBy(1.6)} className={control}><Plus size={12} /></button>
    <button type="button" aria-label="Zoom out" onClick={() => zoomBy(1 / 1.6)} className={`${control} border-t border-slate-200`}><Minus size={12} /></button>
    {zoomed && <button type="button" aria-label="Reset zoom" onClick={resetZoom} className={`${control} border-t border-slate-200`}><Maximize2 size={11} /></button>}
  </div>;
}

// ── useMapZoom.ts ─────────────────────────────────────────────────────────────────────────────
/**
 * The hexmaps' shared pan and zoom (from the table map, MentionHexMap): drag to pan, pinch (or
 * ctrl/⌘ + scroll) to zoom; plain scrolling still scrolls View 1. `panning` lets a map hand drags
 * to another gesture (an area brush) without losing its zoom.
 */
function useMapZoom(width: number, height: number, panning: () => boolean = () => true) {
  const svgRef = useRef<SVGSVGElement>(null);
  const zoomRef = useRef<ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const panningRef = useRef(panning);
  panningRef.current = panning;
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  useEffect(() => {
    if (!svgRef.current) return;
    const behaviour = zoom<SVGSVGElement, unknown>().scaleExtent([1, 8])
      // A gentle pinch: d3's default multiplies ctrl-wheel (pinch) deltas by ten.
      .wheelDelta((event: WheelEvent) => -event.deltaY * (event.deltaMode === 1 ? 0.05 : 0.004)).extent([[0, 0], [width, height]]).translateExtent([[0, 0], [width, height]])
      .filter((event: Event) => (event.type === "wheel" ? (event as WheelEvent).ctrlKey || (event as WheelEvent).metaKey : !(event as MouseEvent).button && panningRef.current()))
      .on("zoom", (event) => setView({ x: event.transform.x, y: event.transform.y, k: event.transform.k }));
    zoomRef.current = behaviour;
    const svg = select(svgRef.current).call(behaviour);
    return () => { svg.on(".zoom", null); };
  }, [width, height]);
  const zoomBy = (factor: number) => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.scaleBy, factor); };
  const resetZoom = () => { if (svgRef.current && zoomRef.current) select(svgRef.current).transition().duration(200).call(zoomRef.current.transform, zoomIdentity); };
  return { svgRef, view, zoomBy, resetZoom };
}
