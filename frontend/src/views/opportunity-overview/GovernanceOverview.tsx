import { useQuery } from "@tanstack/react-query";
import { ArrowUpDown, CircleCheck, Search } from "lucide-react";
import { useCallback, useMemo, useState } from "react";
import { governedHref, opportunityPriority as priority } from "../../app/startRoutes";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import { labelKey } from "../../governance/decisionForm";
import { groupingByKey, problemPatterns } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { ContextMapPoint, PlanCaseSummary, PlanDataset } from "../../types";
import { targetLegend } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "../source-context/marks";
import { ContextHexMap, type MapMetric } from "./ContextHexMap";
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

/** The share of an item's mentions with a disagreement signal, as a thin bar: nothing to read, just compare. */
function Share({ count, total, color, label }: { count: number; total: number; color: string; label: string }) {
  return <span className="flex items-center gap-2" title={label}>
    <span className="relative h-[5px] flex-1 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
      <span className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${Math.max(count ? 4 : 0, (100 * count) / Math.max(1, total))}%`, background: color }} />
    </span>
    <span className="w-7 shrink-0 text-right text-[11.5px] tabular-nums" style={{ color: count ? color : "#94a3b8" }}>{count}</span>
  </span>;
}

/**
 * View 1 for a text dataset: what needs attention, as one quiet, searchable queue of the ACTIVE
 * dataset's review items. Each row is its name and size, with a thin bar for the share of mentions
 * where sources disagree (amber) and, when the dataset has an annotator panel, where annotators
 * differ (slate); the full sentence is the row's accessible description. Recurring disagreements
 * (as View 4's target marks) and the dataset's details open on demand. Nothing is case-specific.
 */
export function GovernanceOverview() {
  const governance = useGovernance();
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("priority");
  const [filter, setFilter] = useState<Filter>("all");
  const [allPatterns, setAllPatterns] = useState(false);
  const [metric, setMetric] = useState<MapMetric | null>(null);
  // Review items in a hexagon or brushed area of the map; the queue narrows to them.
  const [areaPoints, setAreaPoints] = useState<ContextMapPoint[] | null>(null);
  const area = useMemo(() => (areaPoints ? new Set(areaPoints.map((point) => point.case_id)) : null), [areaPoints]);
  const areaIds = useMemo(() => (areaPoints ? new Set(areaPoints.map((point) => point.id)) : null), [areaPoints]);
  const [hoverCaseId, setHoverCaseId] = useState<string | null>(null);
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
  const metrics: MapMetric[] = [...(hasDisputes ? ["disputed" as const] : []), ...(hasSplits ? ["split" as const] : []), "targets", "reviewed"];
  const reviewed = new Set(all.filter((item) => (item.decision_count ?? 0) > 0).map((item) => item.id));
  const filterChip = (id: Filter, label: string, color?: string) => <button type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}
    className={cx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12.5px]", ui.focus, filter === id ? "bg-slate-800 font-semibold text-white" : "text-slate-600 hover:bg-slate-100")}>
    {color && <span className="h-[5px] w-3 rounded-full" style={{ background: color }} aria-hidden="true" />}{label}</button>;
  return (
    <section data-testid="governance-overview" className="flex min-h-0 flex-1 flex-col bg-white">
      <header className={ui.viewHeader}>
        <h2 className={ui.viewTitle}><span className={ui.viewNumber}>1</span>Review queue</h2>
        <span className="text-[12.5px] tabular-nums text-slate-500" aria-label={`${opportunities.length} review items`}>{opportunities.length}</span>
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
        openCaseId={governance.caseId} hoverCaseId={hoverCaseId} reviewed={reviewed} metric={metric ?? metrics[0]} metrics={metrics} onMetric={setMetric}
        selectedOccurrenceId={governance.selectedOccurrenceId} highlightIds={governance.highlight?.ids} onSelectOccurrence={governance.selectOccurrence}
        onArea={onArea} areaIds={areaIds} />}
      <div className="px-4 pb-2">
        <div className="flex items-center gap-1.5">
          <label className="flex min-w-0 flex-1 items-center gap-2 rounded-md bg-slate-50 px-2.5 py-1.5 focus-within:shadow-[inset_0_0_0_1px_#176ca6]">
            <Search size={14} className="shrink-0 text-slate-400" aria-hidden="true" />
            <input type="search" aria-label="Search review items" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search"
              className="min-w-0 flex-1 bg-transparent text-[13.5px] outline-none" />
          </label>
          <label className="relative flex items-center rounded-md text-slate-500 hover:bg-slate-50" title="Sort">
            <ArrowUpDown size={14} className="pointer-events-none absolute left-2" aria-hidden="true" />
            <select aria-label="Sort review items" value={sort} onChange={(event) => setSort(event.target.value as Sort)}
              className={cx("appearance-none bg-transparent py-1.5 pl-7 pr-2 text-[12.5px] text-slate-600", ui.focus)}>
              <option value="priority">Priority</option>
              <option value="size">Size</option>
              <option value="name">Name</option>
            </select>
          </label>
        </div>
        {(hasDisputes || hasSplits) && <div role="group" aria-label="Show" className="mt-1.5 flex flex-wrap items-center gap-0.5">
          {filterChip("all", "All")}
          {hasDisputes && filterChip("disputed", "Sources disagree", ui.disagree)}
          {hasSplits && filterChip("splits", "Annotators differ", SPLIT)}
        </div>}
      </div>
      <ol aria-label="Review queue" className={cx("m-0 min-h-0 flex-1 list-none overflow-auto px-2 pb-2", scrollThin)}>
        {opportunities.map((item) => {
          const selected = item.id === governance.caseId;
          const summary = issueSummary(item);
          return (
            <li key={item.id} data-testid={`population-${item.id}`} data-disputed={item.disputed_count ?? 0} aria-current={selected || undefined}
              onMouseEnter={() => setHoverCaseId(item.id)} onMouseLeave={() => setHoverCaseId(null)}
              className={cx("rounded-lg", selected ? "bg-[#eef5fc] shadow-[inset_3px_0_0_#1f5fb0]" : "hover:bg-slate-50")}>
              <button type="button" onClick={() => open(item.id)} aria-label={`${item.title}: ${item.occurrence_count} mentions, ${summary}`}
                className={cx("block w-full rounded-lg px-3 py-2 text-left", ui.focus)}>
                <span className="flex items-baseline justify-between gap-2">
                  <span className={cx("min-w-0 text-[14px] leading-snug", selected ? "font-semibold text-slate-900" : "text-slate-800")}>{item.title}</span>
                  <span className="flex shrink-0 items-center gap-1.5 text-[12.5px] tabular-nums text-slate-500">
                    {(item.decision_count ?? 0) > 0 && <CircleCheck data-testid="item-reviewed" size={13} className="text-[#0f766e]" aria-label={`${item.decision_count} saved ${item.decision_count === 1 ? "decision" : "decisions"}`} />}
                    {item.occurrence_count}</span>
                </span>
                <span className={cx("mt-1", hasDisputes && hasSplits ? "grid grid-cols-2 gap-x-3" : "block")}>
                  {hasDisputes && <Share count={item.disputed_count ?? 0} total={item.occurrence_count} color={ui.disagree} label={`Sources disagree on ${item.disputed_count ?? 0} of ${item.occurrence_count}`} />}
                  {hasSplits && <Share count={item.annotator_split_count ?? 0} total={item.occurrence_count} color={SPLIT} label={`Annotators differ on ${item.annotator_split_count ?? 0} of ${item.occurrence_count}`} />}
                  {!hasDisputes && !hasSplits && <span className={cx("block", ui.meta)}>{summary}</span>}
                </span>
                <span data-testid="issue-summary" className="sr-only">{summary}</span>
              </button>
              {selected && caseData && grouping && (
                <details data-testid="opportunity-details" className={cx("group px-3 pb-2", ui.meta)}>
                  <Summary className="py-1">Details{patterns.length ? ` · ${patterns.length} recurring ${patterns.length === 1 ? "disagreement" : "disagreements"}` : ""}</Summary>
                  <p className="m-0 leading-snug text-slate-600">{caseData.description}</p>
                  <p className="m-0 mt-1">{item.document_count} documents · grouped by {grouping.label.toLowerCase()}</p>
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
