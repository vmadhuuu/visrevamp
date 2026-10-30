import { useState, type ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { AuthorityDecisionPanel } from "./AuthorityDecisionPanel";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 *
 * For a bridged reference-planner case a second tab holds reference-authority decisions
 * (AuthorityDecisionPanel). The entity-correction tab stays the default and is unchanged; the two
 * never write to each other's ledger.
 */
export function EvidenceWorkbench(props: ComponentProps<typeof EntityDiagnosisView>) {
  const governance = useGovernance();
  const [tab, setTab] = useState<"correction" | "authority">("correction");
  if (!governance)
    return (
      <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none min-h-0")}>
        <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
      </section>
    );
  const tabClass = (active: boolean) => cx("border-b-2 px-2 py-1 text-[11px] font-semibold", active ? "border-[#1f5fb0] text-slate-900" : "border-transparent text-slate-500 hover:text-slate-800");
  return (
    <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)]")}>
      <div role="tablist" aria-label="View 3 workflows" className="flex gap-1 border-b border-slate-200 px-2">
        <button type="button" role="tab" aria-selected={tab === "correction"} className={tabClass(tab === "correction")} onClick={() => setTab("correction")}>Entity correction</button>
        <button type="button" role="tab" aria-selected={tab === "authority"} className={tabClass(tab === "authority")} onClick={() => setTab("authority")}>Reference authority</button>
      </div>
      <div role="tabpanel" className="min-h-0">
        {tab === "correction" ? <EntityDiagnosisView key={props.item?.annotation_id} {...props} /> : <AuthorityDecisionPanel />}
      </div>
    </section>
  );
}
