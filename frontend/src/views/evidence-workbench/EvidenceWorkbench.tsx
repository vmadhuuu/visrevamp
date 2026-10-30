import { useState, type ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { StepTag } from "../../components/StepTag";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { AuthorityDecisionPanel, DecisionMenu } from "./AuthorityDecisionPanel";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 *
 * For a governed region (a bridged planner case) a compact decision menu sits above the tabs and
 * is always available: Confirm / Correct, Policy / Authority, Exception, Authorize scope, Defer.
 * Choosing an action opens the "Governed decision" tab (the default here) with that action's
 * controls (AuthorityDecisionPanel). The entity-correction tab (machine boundary) is unchanged; the
 * two never write to each other's ledger.
 */
export function EvidenceWorkbench(props: ComponentProps<typeof EntityDiagnosisView>) {
  const governance = useGovernance();
  // In a governed region the governed decision is the primary workflow, so it opens first.
  const [tab, setTab] = useState<"correction" | "authority">("authority");
  if (!governance)
    return (
      <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none min-h-0")}>
        <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
      </section>
    );
  const tabClass = (active: boolean) => cx("border-b-2 px-2 py-1 text-[11px] font-semibold", active ? "border-[#1f5fb0] text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800");
  return (
    <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_auto_auto_minmax(0,1fr)]")}>
      <header className="flex items-center gap-2 border-b border-slate-200 px-3 py-1.5">
        <h2 className="m-0 text-[13px] font-semibold"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">3</span>Decision<StepTag>Decide</StepTag></h2>
        <span className="truncate text-[10px] text-slate-500">What should happen to the selected mention?</span>
      </header>
      <DecisionMenu onChoose={() => setTab("authority")} />
      <div role="tablist" aria-label="View 3 workflows" className="flex gap-1 border-b border-slate-200 px-2">
        <button type="button" role="tab" aria-selected={tab === "authority"} className={tabClass(tab === "authority")} onClick={() => setTab("authority")}>Governed decision</button>
        <button type="button" role="tab" aria-selected={tab === "correction"} className={tabClass(tab === "correction")} onClick={() => setTab("correction")} title="The machine-boundary workflow: Keep / Replace / NIL with graph propagation (separate ledger)">Entity correction</button>
      </div>
      <div role="tabpanel" className="min-h-0">
        {tab === "correction" ? <EntityDiagnosisView key={props.item?.annotation_id} {...props} headerless /> : <AuthorityDecisionPanel />}
      </div>
    </section>
  );
}
