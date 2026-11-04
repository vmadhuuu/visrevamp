import { useQuery } from "@tanstack/react-query";
import { CircleCheck, Search, Split, Users, X, type LucideIcon } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { governedHref, opportunityPriority as priority } from "../../app/startRoutes";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import { unitOf } from "../../governance/medium";
import { labelKey } from "../../governance/decisionForm";
import { groupingByKey, problemPatterns } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { ContextMapPoint, PlanCaseSummary, PlanDataset } from "../../types";
import { targetLegend } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "../source-context/marks";
import { ContextHexMap } from "./ContextHexMap";
import { DatasetStrip } from "./DatasetStrip";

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
