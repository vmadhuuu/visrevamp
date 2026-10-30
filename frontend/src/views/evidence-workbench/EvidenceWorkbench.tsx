import { useState, type ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { StepTag } from "../../components/StepTag";
import { cx, panelSurface, scrollThin } from "../../styles/boundaryUi";
import { AuthorityDecisionPanel, DecisionMenu } from "./AuthorityDecisionPanel";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 *
 * For a governed region (a bridged planner case) one decision menu sits at the top and is always
 * visible: Confirm / Correct, Choose policy / authority, Add exception, Authorize scope, Defer. The
 * form below shows only the chosen action's controls (AuthorityDecisionPanel). The entity
 * correction with graph propagation (machine boundary) opens from a link at the bottom and replaces
 * the form until the reviewer goes back; the two never write to each other's ledger.
 */
export function EvidenceWorkbench(props: ComponentProps<typeof EntityDiagnosisView>) {
  const governance = useGovernance();
  const [mode, setMode] = useState<"decision" | "correction">("decision");
  if (!governance)
    return (
      <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none min-h-0")}>
        <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
      </section>
    );
  return (
    <section data-testid="entity-diagnosis-panel" data-mode={mode} className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_auto_minmax(0,1fr)]")}>
      <header className="flex items-center gap-2 border-b border-slate-200 px-3 py-1.5">
        <h2 className="m-0 shrink-0 text-[13px] font-semibold"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">3</span>Decision<StepTag>Decide</StepTag></h2>
        <span className="truncate text-[11px] text-slate-500">What should happen to the selected mention?</span>
      </header>
      <DecisionMenu onChoose={() => setMode("decision")} />
      {mode === "correction" ? (
        <div className="grid min-h-0 grid-rows-[auto_minmax(0,1fr)] border-t border-slate-200">
          <p className="m-0 flex items-center justify-between gap-2 px-3 py-1.5 text-[11.5px] text-slate-600">
            <span>Entity correction with graph propagation · a separate ledger from saved decisions</span>
            <button type="button" data-testid="close-entity-correction" className="shrink-0 font-semibold text-[#155d8d] underline underline-offset-2" onClick={() => setMode("decision")}>Back to decision</button>
          </p>
          <EntityDiagnosisView key={props.item?.annotation_id} {...props} headerless />
        </div>
      ) : (
        <div className={cx("min-h-0 overflow-auto px-3 pb-3", scrollThin)}>
          <AuthorityDecisionPanel />
          <p className="m-0 mt-3 border-t border-slate-200 pt-2 text-[11.5px] text-slate-500">
            Need graph propagation to similar annotations?{" "}
            <button type="button" data-testid="open-entity-correction" className="font-semibold text-[#155d8d] underline underline-offset-2" onClick={() => setMode("correction")}>Entity correction (machine boundary)</button>
          </p>
        </div>
      )}
    </section>
  );
}
