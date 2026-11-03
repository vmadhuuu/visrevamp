import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { governedHref, opportunityPriority as priority } from "../../app/startRoutes";
import { Summary } from "../../components/Disclosure";
import { useGovernance } from "../../governance/context";
import { groupingByKey, problemPatterns } from "../../governance/model";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { PlanCaseSummary, PlanDataset } from "../../types";
import { DatasetStrip } from "./DatasetStrip";

type Sort = "priority" | "name" | "size";
const badge = "rounded-sm border px-1 text-[10.5px] font-semibold";

/** One line a first-time reviewer can read: do the sources disagree here, and do the annotators? */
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

/**
 * View 1 for a text dataset: the review queue of the ACTIVE dataset only, one searchable, sortable
 * list. Each item shows its name, size and one issue summary; technical details and recurring
 * disagreements open under the selected item. Text datasets hold a precomputed selection, and the
 * queue says so. Nothing here is case-specific.
 */
export function GovernanceOverview() {
  const governance = useGovernance();
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("priority");
  const [allPatterns, setAllPatterns] = useState(false);
  const summaries = useQuery({ queryKey: ["reference-plan", "cases"], queryFn: () => referencePlanApi.cases(), staleTime: Infinity, enabled: Boolean(governance) });
  const datasets = useQuery({ queryKey: ["reference-plan", "datasets"], queryFn: () => referencePlanApi.datasets(), staleTime: Infinity, enabled: Boolean(governance) });
  const caseData = governance?.caseData;
  const groupingKey = governance?.groupingKey;
  const grouping = useMemo(() => (caseData ? groupingByKey(caseData, groupingKey) : null), [caseData, groupingKey]);
  const patterns = useMemo(() => (caseData && grouping ? problemPatterns(caseData, grouping) : []), [caseData, grouping]);
  if (!governance) return null;
  const current = summaries.data?.find((item) => item.id === governance.caseId);
  const dataset = datasets.data?.find((item) => item.id === current?.dataset_id);
  const all = (summaries.data ?? []).filter((item) => item.dataset_id === current?.dataset_id);
  const opportunities = all
    .filter((item) => `${item.title} ${item.description}`.toLowerCase().includes(query.trim().toLowerCase()))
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
  return (
    <section data-testid="governance-overview" className="flex min-h-0 flex-1 flex-col bg-white">
      <header className={ui.viewHeader}>
        <h2 className={ui.viewTitle}><span className={ui.viewNumber}>1</span>Review queue</h2>
        <span className="text-[11.5px] tabular-nums text-slate-500" aria-label={`${opportunities.length} review items`}>{opportunities.length}</span>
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
        note: dataset.status_note,
        sources: versions.map((version) => ({
          role: version.source === working ? (workingIsAi ? "AI annotation under review" : "Annotation under review") : version.kind === "reference" ? "Human reference" : "AI model",
          name: version.label, description: version.description })),
      }} />}
      <div className="flex items-center gap-1.5 px-3 py-2">
        <input type="search" aria-label="Search review items" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search"
          className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-[12px] focus:border-[#176ca6] focus:outline-none" />
        <select aria-label="Sort review items" value={sort} onChange={(event) => setSort(event.target.value as Sort)} className="rounded border border-slate-300 px-1 py-1 text-[12px] text-slate-700">
          <option value="priority">Priority</option>
          <option value="size">Size</option>
          <option value="name">Name</option>
        </select>
      </div>
      <ol aria-label="Review queue" className={cx("m-0 min-h-0 flex-1 list-none overflow-auto p-0", scrollThin)}>
        {opportunities.map((item) => {
          const selected = item.id === governance.caseId;
          return (
            <li key={item.id} data-testid={`population-${item.id}`} data-disputed={item.disputed_count ?? 0} aria-current={selected || undefined}
              className={cx("border-b border-l-[3px] border-b-slate-100", selected ? "border-l-[#1f5fb0] bg-[#f3f8fd]" : "border-l-transparent")}>
              <button type="button" onClick={() => open(item.id)} aria-label={`${item.title}: ${item.occurrence_count} mentions, ${issueSummary(item)}`}
                className={cx("block w-full px-2.5 py-2 text-left", !selected && "hover:bg-slate-50")}>
                <span className="flex items-baseline justify-between gap-2">
                  <span className={cx("min-w-0 text-[12.5px] leading-snug", selected ? "font-semibold text-slate-900" : "text-slate-800")}>{item.title}</span>
                  <span className="shrink-0 text-[11.5px] tabular-nums text-slate-500">{item.occurrence_count}</span>
                </span>
                <span data-testid="issue-summary" className={cx("mt-0.5 block", ui.meta)}>{issueSummary(item)}</span>
              </button>
              {selected && caseData && grouping && (
                <details data-testid="opportunity-details" className={cx("group px-2.5 pb-2", ui.meta)}>
                  <Summary>Details{patterns.length ? ` · ${patterns.length} recurring ${patterns.length === 1 ? "disagreement" : "disagreements"}` : ""}</Summary>
                  <p className="m-0 leading-snug text-slate-600">{caseData.description}</p>
                  <p className="m-0 mt-1">{item.document_count} documents · grouped by {grouping.label.toLowerCase()}</p>
                  {governance.highlight && <p data-testid="pattern-highlight" className="m-0 mt-1 text-[#155d8d]">Showing: {governance.highlight.label} <button type="button" className="underline" onClick={() => governance.setHighlight(null)}>clear</button></p>}
                  {patterns.length === 0 && <p className="m-0 mt-1">No source disagrees with the annotation under review here.</p>}
                  <ol aria-label="Recurring disagreements" className="m-0 mt-1.5 list-none space-y-1 p-0">
                    {(allPatterns ? patterns : patterns.slice(0, 5)).map((pattern) => {
                      const label = `${entityName(pattern.from)} → ${entityName(pattern.to)}`;
                      return (
                        <li key={pattern.id} data-testid="disagreement-pattern" data-mentions={pattern.occurrenceIds.length} data-unsupported={pattern.unsupportedReach}>
                          <button type="button" onClick={() => choosePattern(pattern.occurrenceIds, label)} title={`Proposed by ${pattern.sources.map((source) => sourceLabel(dataset, source)).join(", ")}`}
                            className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-left hover:border-slate-400">
                            <span className="block text-[12px] leading-snug text-slate-800">{label}</span>
                            <span className="mt-0.5 flex flex-wrap items-center gap-1">{pattern.occurrenceIds.length} mentions · {pattern.groups.length} {pattern.groups.length === 1 ? "context" : "contexts"}
                              {pattern.contextDependent && <span data-testid="pattern-context-dependent" title="Elsewhere the same text keeps its annotation with no source objecting" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>varies by context</span>}
                              {pattern.unsupportedReach > 0 && <span data-testid="pattern-risky" title="Mentions a blanket fix would also change, with no source proposing it" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>a blanket fix also changes {pattern.unsupportedReach}</span>}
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
        {summaries.isSuccess && opportunities.length === 0 && <li className="p-3 text-[12px] text-slate-500">No review item matches.</li>}
      </ol>
    </section>
  );
}
