import { useQueries, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useGovernance } from "../../governance/context";
import { labelText } from "../../governance/decisionForm";
import { caseProfile, groupingByKey, problemPatterns } from "../../governance/model";
import { referencePlanApi } from "../../services/referencePlanApi";
import { StepTag } from "../../components/StepTag";
import { cx, scrollThin } from "../../styles/boundaryUi";

const badge = "rounded border px-1 text-[8.5px] font-semibold";

/**
 * View 1 for governed regions: which populations need governance most, and which recurring
 * disagreement patterns inside the open one are risky to propagate. Ranking uses generic counts
 * only (mentions, disputed mentions, contexts, independent sources); nothing is case-specific.
 */
export function GovernanceOverview() {
  const governance = useGovernance();
  const [allPatterns, setAllPatterns] = useState(false);
  const list = useQuery({ queryKey: ["reference-plan", "cases"], queryFn: () => referencePlanApi.cases(), staleTime: Infinity, enabled: Boolean(governance) });
  const details = useQueries({
    queries: (list.data ?? []).map((summary) => ({ queryKey: ["reference-plan", summary.id, "case"], queryFn: () => referencePlanApi.case(summary.id), staleTime: Infinity })),
  });
  const caseData = governance?.caseData;
  const groupingKey = governance?.groupingKey;
  const grouping = useMemo(() => (caseData ? groupingByKey(caseData, groupingKey) : null), [caseData, groupingKey]);
  const patterns = useMemo(() => (caseData && grouping ? problemPatterns(caseData, grouping) : []), [caseData, grouping]);
  if (!governance) return null;
  const populations = details.flatMap((query) => (query.data ? [{ data: query.data, profile: caseProfile(query.data) }] : []))
    .sort((a, b) => b.profile.disputed * Math.log2(1 + b.profile.documents) - a.profile.disputed * Math.log2(1 + a.profile.documents) || a.data.id.localeCompare(b.data.id));
  const choose = (ids: string[], label: string) => {
    governance.setHighlight({ label, ids });
    if (ids[0]) governance.selectOccurrence(ids[0]);
  };
  return (
    <>
    <header className="border-b border-slate-200 px-3 py-2"><h2 className="m-0 text-[13px] font-semibold text-slate-900"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">1</span>Review Populations<StepTag>Discover</StepTag></h2>
      <p className="m-0 mt-0.5 text-[10px] text-slate-500">Pick a population, then a disagreement pattern to inspect.</p></header>
    <section data-testid="governance-overview" className={cx("min-h-0 flex-1 overflow-auto px-2.5 py-2 text-[10px]", scrollThin)}>
      <h3 className="m-0 text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500">Populations under governance</h3>
      <p className="m-0 text-[9px] text-slate-400">Ranked by disputed mentions × contexts. A disputed mention has a source disagreeing with its working annotation.</p>
      <ol className="m-0 mt-1 list-none space-y-0.5 p-0" aria-label="Populations">
        {populations.map(({ data, profile }) => (
          <li key={data.id} data-testid={`population-${data.id}`} data-disputed={profile.disputed} aria-current={data.id === governance.caseId || undefined}
            className={cx("rounded border px-1.5 py-0.5", data.id === governance.caseId ? "border-[#1f5fb0] bg-[#f0f7fc]" : "border-slate-200")}>
            <a href={`?plan=${encodeURIComponent(data.id)}`} className="font-semibold text-slate-800 no-underline hover:underline">{data.title}</a>
            <span className="block text-[9px] text-slate-500">{profile.mentions} mentions · {profile.documents} documents · {profile.disputed} disputed · {profile.interpretations} interpretations · {profile.sources} sources</span>
          </li>
        ))}
      </ol>
      {caseData && grouping && <>
        <h3 className="m-0 mt-2.5 text-[9.5px] font-bold uppercase tracking-[.06em] text-slate-500">Disagreement patterns</h3>
        <p className="m-0 text-[9px] text-slate-400">Working label → what a source proposes, by {grouping.label.toLowerCase()}. “Unsupported reach” counts mentions a blanket fix would change with no source proposing it.</p>
        {governance.highlight && <p data-testid="pattern-highlight" className="m-0 mt-1 text-[9.5px] text-[#155d8d]">Showing: {governance.highlight.label} <button type="button" className="underline" onClick={() => governance.setHighlight(null)}>clear</button></p>}
        <ol className="m-0 mt-1 list-none space-y-1 p-0" aria-label="Disagreement patterns">
          {(allPatterns ? patterns : patterns.slice(0, 5)).map((pattern) => {
            const label = `${labelText(pattern.from)} → ${labelText(pattern.to)}`;
            return (
              <li key={pattern.id} data-testid="disagreement-pattern" data-mentions={pattern.occurrenceIds.length} data-unsupported={pattern.unsupportedReach}>
                <button type="button" onClick={() => choose(pattern.occurrenceIds, label)} className="w-full rounded border border-slate-200 px-1.5 py-0.5 text-left hover:border-slate-400">
                  <span className="block font-semibold text-slate-800">{label}</span>
                  <span className="block text-[9px] text-slate-500">{pattern.occurrenceIds.length} mentions · {pattern.groups.length} {pattern.groups.length === 1 ? "context" : "contexts"} · proposed by {pattern.sources.join(", ")}</span>
                  <span className="mt-0.5 flex flex-wrap gap-1">
                    {pattern.recurring && <span className={cx(badge, "border-slate-300 text-slate-600")}>Recurring</span>}
                    {pattern.contextDependent && <span data-testid="pattern-context-dependent" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>Context-dependent</span>}
                    {pattern.unsupportedReach > 0 && <span data-testid="pattern-risky" className={cx(badge, "border-[#b45309] text-[#7c3d06]")}>Unsupported reach {pattern.unsupportedReach}</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
        {patterns.length > 5 && <button type="button" data-testid="patterns-toggle" className="mt-1 text-[9.5px] font-semibold text-[#155d8d] underline" onClick={() => setAllPatterns(!allPatterns)}>
          {allPatterns ? "Show the top 5" : `Show all ${patterns.length} patterns`}</button>}
        {patterns.length === 0 && <p className="m-0 mt-1 text-[9.5px] text-slate-500">No source disagrees with the working annotation here. Inspect mentions directly in View 2.</p>}
      </>}
    </section>
    </>
  );
}
