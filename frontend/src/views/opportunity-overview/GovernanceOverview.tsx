import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { governedHref, opportunityPriority as priority } from "../../app/startRoutes";
import { useGovernance } from "../../governance/context";
import { labelText } from "../../governance/decisionForm";
import { groupingByKey, problemPatterns } from "../../governance/model";
import { referencePlanApi } from "../../services/referencePlanApi";
import { cx, scrollThin } from "../../styles/boundaryUi";
import type { PlanCaseSummary, PlanDataset } from "../../types";
import { DatasetStrip } from "./DatasetStrip";

type Sort = "priority" | "name" | "size";
const badge = "rounded-sm border px-1 text-[10px] font-semibold";

const issueSummary = (item: PlanCaseSummary) => {
  const disputed = item.disputed_count ?? 0;
  const splits = item.annotator_split_count ?? 0;
  const ai = Boolean(item.prediction_sources?.includes(item.working_reference));
  const others = [...Object.keys(item.references), ...(item.prediction_sources ?? [])].filter((source) => source !== item.working_reference).length;
  const split = splits ? `${splits} annotator ${splits === 1 ? "split" : "splits"}` : "";
  if (!disputed) return [others || !ai ? "No source disagrees" : "AI links; no other source to compare", split].filter(Boolean).join(" · ");
  return [`${disputed} of ${item.occurrence_count} disputed by another source`, split].filter(Boolean).join(" · ");
};

/** Labels from the dataset manifest, falling back to the raw source name. */
function sourceLabel(dataset: PlanDataset | undefined, source: string) {
  return dataset?.annotation_versions.find((version) => version.source === source)?.label ?? source;
}

/**
 * View 1 for a text dataset with reference governance: the repair opportunities of the ACTIVE
 * dataset only, as one searchable, sortable list. Each shows its name, size and one issue summary;
 * details and disagreement patterns open under the selected one. Nothing here is case-specific.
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
  const opportunities = (summaries.data ?? [])
    .filter((item) => item.dataset_id === current?.dataset_id)
    .filter((item) => `${item.title} ${item.description}`.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a, b) => (sort === "name" ? a.title.localeCompare(b.title) : sort === "size" ? b.occurrence_count - a.occurrence_count : priority(b) - priority(a)) || a.id.localeCompare(b.id));
  const open = (id: string) => {
    if (id === governance.caseId || !dataset) return;
    if ((governance.draft || governance.formDirty) && !window.confirm("You have an unsaved draft decision. Open another opportunity and discard it?")) return;
    window.location.assign(governedHref(dataset.id, id));
  };
  const choosePattern = (ids: string[], label: string) => {
    governance.setHighlight({ label, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  const working = caseData?.working_reference ?? current?.working_reference ?? "";
  const workingIsAi = Boolean(current?.prediction_sources?.includes(working));
  const versions = dataset?.annotation_versions ?? [];
  return (
    <section data-testid="governance-overview" className="flex min-h-0 flex-1 flex-col bg-white">
      <header className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <h2 className="m-0 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">1</span>Repair Opportunities</h2>
        <span className="text-[11px] tabular-nums text-slate-500" aria-label={`${opportunities.length} opportunities`}>{opportunities.length}</span>
      </header>
      {dataset && <DatasetStrip dataset={{
        name: dataset.name,
        scope: `${dataset.modality} · ${dataset.split} split`,
        status: dataset.status,
        working: `${sourceLabel(dataset, working)}${workingIsAi ? " (AI links)" : ""}`,
        references: versions.filter((version) => version.kind === "reference" && version.source !== working && caseData && version.source in caseData.references).map((version) => version.label),
        ai: versions.filter((version) => version.kind === "prediction" && version.source !== working && current?.prediction_sources?.includes(version.source)).map((version) => version.label),
        panel: dataset.annotator_panel ? `${dataset.annotator_panel.size} anonymous annotators per text` : null,
      }} />}
      <div className="flex items-center gap-1.5 px-3 py-1.5">
        <input type="search" aria-label="Search opportunities" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search"
          className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1 text-[12px] focus:border-[#176ca6] focus:outline-none" />
        <select aria-label="Sort opportunities" value={sort} onChange={(event) => setSort(event.target.value as Sort)} className="rounded border border-slate-300 px-1 py-1 text-[11.5px] text-slate-700">
          <option value="priority">Priority</option>
          <option value="size">Size</option>
          <option value="name">Name</option>
        </select>
      </div>
      <ol aria-label="Repair opportunities" className={cx("m-0 min-h-0 flex-1 list-none overflow-auto p-0", scrollThin)}>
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
                <span className="mt-0.5 block text-[11.5px] text-slate-500">{issueSummary(item)}</span>
              </button>
              {selected && caseData && grouping && (
                <details data-testid="opportunity-details" className="px-2.5 pb-2 text-[11.5px] text-slate-600">
                  <summary className="cursor-pointer select-none text-[11.5px] font-semibold text-[#155d8d]">Details and disagreement patterns ({patterns.length})</summary>
                  <p className="m-0 mt-1 leading-snug">{caseData.description}</p>
                  <p className="m-0 mt-1 text-slate-500">{item.document_count} documents · grouped by {grouping.label.toLowerCase()}</p>
                  {governance.highlight && <p data-testid="pattern-highlight" className="m-0 mt-1 text-[#155d8d]">Showing: {governance.highlight.label} <button type="button" className="underline" onClick={() => governance.setHighlight(null)}>clear</button></p>}
                  {patterns.length === 0 && <p className="m-0 mt-1 text-slate-500">No source disagrees with the working annotation here.</p>}
                  <ol aria-label="Disagreement patterns" className="m-0 mt-1 list-none space-y-1 p-0">
                    {(allPatterns ? patterns : patterns.slice(0, 5)).map((pattern) => {
                      const label = `${labelText(pattern.from)} → ${labelText(pattern.to)}`;
                      return (
                        <li key={pattern.id} data-testid="disagreement-pattern" data-mentions={pattern.occurrenceIds.length} data-unsupported={pattern.unsupportedReach}>
                          <button type="button" onClick={() => choosePattern(pattern.occurrenceIds, label)} title={`Proposed by ${pattern.sources.join(", ")}`}
                            className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-left hover:border-slate-400">
                            <span className="block leading-snug text-slate-800">{label}</span>
                            <span className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-slate-500">{pattern.occurrenceIds.length} mentions · {pattern.groups.length} {pattern.groups.length === 1 ? "context" : "contexts"}
                              {pattern.contextDependent && <span data-testid="pattern-context-dependent" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>context-dependent</span>}
                              {pattern.unsupportedReach > 0 && <span data-testid="pattern-risky" title="Mentions a blanket fix would change with no source proposing it" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>unsupported reach {pattern.unsupportedReach}</span>}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                  {patterns.length > 5 && <button type="button" data-testid="patterns-toggle" className="mt-1 font-semibold text-[#155d8d] underline" onClick={() => setAllPatterns(!allPatterns)}>
                    {allPatterns ? "Show the top 5" : `Show all ${patterns.length} patterns`}</button>}
                </details>
              )}
            </li>
          );
        })}
        {summaries.isSuccess && opportunities.length === 0 && <li className="p-3 text-[12px] text-slate-500">No opportunity matches.</li>}
      </ol>
    </section>
  );
}
