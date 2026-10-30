import { useState, type ReactNode } from "react";
import { useGovernance } from "../../governance/context";
import { labelText } from "../../governance/decisionForm";
import { groupingByKey, groupOf } from "../../governance/model";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import type { OutcomeStatus } from "../../types";
import { cx, panelSurface, scrollThin } from "../../styles/boundaryUi";

/**
 * The planner's consequences for a governed region: exact counts of changed, retained, blocked,
 * conflicting and unresolved mentions, each with its reason, the decisions involved and the context
 * groups it falls in. It shows the draft's preview while there is one, else the saved plan. It never
 * saves: decisions are saved, undone and retracted in View 3's ledger, as versions.
 */
export function PlanConsequencePanel({ switcher = null }: { switcher?: ReactNode }) {
  const governance = useGovernance();
  const [open, setOpen] = useState<OutcomeStatus | null>(null);
  if (!governance?.caseData || !governance.plan) return <section data-testid="plan-impact" className={cx(panelSurface, "!rounded-md !shadow-none px-2.5 py-1.5 text-[10px]")}>{switcher}<span className="ml-2 text-slate-500">Loading the plan…</span></section>;
  const { caseData, plan, previewing, previewPending, selectOccurrence } = governance;
  const grouping = groupingByKey(caseData, governance.groupingKey);
  const occurrence = new Map(caseData.occurrences.map((item) => [item.id, item]));
  const total = plan.outcomes.length || 1;
  const byStatus = (status: OutcomeStatus) => plan.outcomes.filter((outcome) => outcome.status === status);
  const contextsOf = (status: OutcomeStatus) => {
    const counts = new Map<string, number>();
    for (const outcome of byStatus(status)) {
      const item = occurrence.get(outcome.occurrence_id);
      if (item) { const label = groupOf(grouping, item).label; counts.set(label, (counts.get(label) ?? 0) + 1); }
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  };
  return (
    <section data-testid="plan-impact" data-state={previewing ? "preview" : "saved"} aria-busy={previewPending || undefined} className={cx(panelSurface, "!rounded-md !shadow-none px-2.5 py-1.5 text-[10px]")}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {switcher}
        <h2 className="m-0 text-[12px] font-semibold">Planned consequences</h2>
        <span data-testid="plan-impact-state" className={cx("rounded px-1.5 text-[9.5px] font-semibold", previewing ? "bg-amber-50 text-[#7c3d06]" : "bg-slate-100 text-slate-700")}>
          {previewing ? "Preview of the draft · not saved" : "Saved decisions"}{previewPending ? " · updating…" : ""}
        </span>
        <span className="text-[9px] text-slate-400">{previewing ? "Save the draft in View 3 to keep it." : "Saved decisions define this plan; annotations are unchanged."}</span>
        <button type="button" data-testid="apply-repairs" disabled aria-disabled="true" className="ml-auto rounded border border-dashed border-slate-300 px-2 py-0.5 text-[10px] font-semibold text-slate-400"
          title="Applying saved decisions to the annotations is not implemented in this prototype. Saving a decision never changes an annotation.">Apply repairs · not available</button>
      </div>
      <div className="mt-1 flex h-3 overflow-hidden rounded" role="img" aria-label="Outcome distribution">
        {OUTCOME_ORDER.map((status) => plan.counts[status] > 0 && <span key={status} style={{ width: `${(plan.counts[status] / total) * 100}%`, background: OUTCOME[status].color }} className="border-r border-white last:border-r-0" />)}
      </div>
      <div className="mt-1 flex flex-wrap gap-1" role="group" aria-label="Outcomes">
        {OUTCOME_ORDER.map((status) => (
          <button key={status} type="button" data-testid={`plan-impact-count-${status}`} data-count={plan.counts[status]} aria-expanded={open === status} disabled={plan.counts[status] === 0}
            className={cx("inline-flex items-center gap-1 rounded border px-1 font-semibold disabled:opacity-40", open === status ? "border-slate-700" : "border-slate-200")}
            onClick={() => setOpen(open === status ? null : status)} title={OUTCOME[status].help}>
            <span className="h-1.5 w-1.5 rounded-full" style={{ background: OUTCOME[status].color }} aria-hidden="true" />{OUTCOME[status].label} {plan.counts[status]}
          </button>
        ))}
      </div>
      {open && <div data-testid={`plan-impact-list-${open}`} className={cx("mt-1 max-h-[180px] overflow-auto border-t border-slate-200 pt-1", scrollThin)}>
        <p data-testid={`plan-impact-contexts-${open}`} className="m-0 text-[9.5px] text-slate-500">In: {contextsOf(open).map(([label, count]) => `${label} ×${count}`).join(" · ")}</p>
        <ul className="m-0 list-none space-y-0.5 p-0">
          {byStatus(open).map((outcome) => {
            const item = occurrence.get(outcome.occurrence_id);
            return <li key={outcome.occurrence_id} data-testid={`plan-impact-row-${outcome.occurrence_id}`}>
              <button type="button" className="text-left font-semibold text-[#155d8d]" onClick={() => selectOccurrence(outcome.occurrence_id)}>{outcome.occurrence_id}</button>
              {item && <span className="text-slate-400"> · {groupOf(grouping, item).label}</span>}
              {" "}{labelText(outcome.current)}{outcome.status === "changed" && outcome.proposed ? ` → ${labelText(outcome.proposed)}` : ""}
              <span className="block text-slate-500">{outcome.reason}
                {outcome.decided_by.length > 0 && ` · by ${outcome.decided_by.join(", ")}`}
                {outcome.blocked.length > 0 && ` · blocked: ${outcome.blocked.map((block) => `${block.decision_id} (${block.by.replaceAll("_", " ")})`).join(", ")}`}
                {outcome.conflicting.length > 0 && ` · ${outcome.conflicting.map((item) => `${item.decision_id} wants ${labelText(item.proposed)}`).join(" vs ")}`}
              </span>
            </li>;
          })}
        </ul>
      </div>}
    </section>
  );
}
