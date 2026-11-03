import type { ReactNode } from "react";
import { labelKey, labelText } from "../../governance/decisionForm";
import { OUTCOME, OUTCOME_ORDER } from "../../governance/outcomeStatus";
import { ui } from "../../governance/ui";
import { entityName } from "../../governance/vocabulary";
import { cx } from "../../styles/boundaryUi";
import type { OutcomeStatus, PlanOutcome, RepairPlan } from "../../types";
import type { OverlayTarget } from "../petal-graph/consequence/consequenceModel";
import { TargetSwatch } from "../source-context/marks";

type Props = {
  saved?: RepairPlan | null;
  plan: RepairPlan;
  delta: Array<{ before?: PlanOutcome; after: PlanOutcome }>;
  legend: Map<string, OverlayTarget>;
  /** Highlight mentions in Views 2 and 4. */
  onShow: (label: string, ids: string[]) => void;
  /** The bars' legend (outcome counts), shown under them. */
  children?: ReactNode;
};

/** One plan's outcomes as a stacked bar (outcome colours as in View 4's dock); a segment highlights its mentions. */
function OutcomeBar({ plan, label, onShow, testId }: { plan: RepairPlan; label: string; onShow: Props["onShow"]; testId: string }) {
  const total = Math.max(1, plan.outcomes.length);
  const ids = (status: OutcomeStatus) => plan.outcomes.filter((outcome) => outcome.status === status).map((outcome) => outcome.occurrence_id);
  return <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-2">
    <span className="text-[12px] text-slate-500">{label}</span>
    <div data-testid={testId} className="flex h-2.5 gap-[2px] overflow-hidden rounded-sm" role="group" aria-label={`${label}: outcomes`}>
      {OUTCOME_ORDER.filter((status) => plan.counts[status] > 0).map((status) =>
        <button key={status} type="button" data-status={status} data-count={plan.counts[status]} title={`${OUTCOME[status].label} ${plan.counts[status]} · show in Views 2 and 4`}
          aria-label={`${OUTCOME[status].label} ${plan.counts[status]}: show in Views 2 and 4`} onClick={() => onShow(`${OUTCOME[status].label.toLowerCase()} (${label.toLowerCase()})`, ids(status))}
          className={cx("h-full hover:opacity-80", ui.focus)} style={{ width: `${(100 * plan.counts[status]) / total}%`, background: OUTCOME[status].color }} />)}
    </div>
  </div>;
}

/**
 * What the previewed draft would do, at a glance: the item's outcomes before (saved plan) and with
 * the draft as two aligned stacked bars, then the changes grouped by from → to entity (View 4's
 * marks), most frequent first. Every part highlights its mentions in Views 2 and 4.
 */
export function ConsequenceSummary({ saved, plan, delta, legend, onShow, children }: Props) {
  const changes = new Map<string, { from: PlanOutcome["current"]; to: PlanOutcome["proposed"]; ids: string[] }>();
  for (const { after } of delta) {
    if (after.status !== "changed" || !after.proposed) continue;
    const key = `${labelKey(after.current)}>${labelKey(after.proposed)}`;
    const entry = changes.get(key) ?? { from: after.current, to: after.proposed, ids: [] };
    entry.ids.push(after.occurrence_id);
    changes.set(key, entry);
  }
  const rows = [...changes.values()].sort((a, b) => b.ids.length - a.ids.length);
  return <div data-testid="consequence-summary" className="mt-2 space-y-1">
    {saved && <OutcomeBar plan={saved} label="Saved" onShow={onShow} testId="outcome-bar-saved" />}
    <OutcomeBar plan={plan} label="With draft" onShow={onShow} testId="outcome-bar-draft" />
    {children}
    {rows.length > 0 && <ul aria-label="Changes by entity" className="m-0 list-none space-y-0.5 p-0 pt-1">
      {rows.slice(0, 3).map((row) => <li key={`${labelKey(row.from)}>${labelKey(row.to!)}`} data-testid="consequence-transition" data-count={row.ids.length}>
        <button type="button" onClick={() => onShow(`${entityName(row.from)} → ${entityName(row.to!)}`, row.ids)} title={`${labelText(row.from)} → ${labelText(row.to!)}: show in Views 2 and 4`}
          className={cx("flex w-full items-center gap-1.5 rounded px-1 py-0.5 text-left text-[13px] text-slate-700 hover:bg-white", ui.focus)}>
          <TargetSwatch target={legend.get(labelKey(row.from))} size={13} /><span className="min-w-0 truncate">{entityName(row.from)}</span>
          <span aria-hidden="true" className="text-slate-400">→</span>
          <TargetSwatch target={legend.get(labelKey(row.to!))} size={13} /><span className="min-w-0 truncate font-semibold">{entityName(row.to!)}</span>
          <span className="ml-auto shrink-0 tabular-nums text-slate-500">×{row.ids.length}</span>
        </button>
      </li>)}
      {rows.length > 3 && <li className={ui.meta}>+{rows.length - 3} more kinds of change</li>}
    </ul>}
  </div>;
}
