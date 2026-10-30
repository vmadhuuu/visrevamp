import { useEffect, useRef, useState, type ReactNode } from "react";
import { useGovernance } from "../../governance/context";
import { cx } from "../../styles/boundaryUi";
import { PlanConsequencePanel } from "./PlanConsequencePanel";

type Dock = "plan" | "machine";

/**
 * Consequences of a governed region, one kind at a time so their counts and meanings never mix:
 * - Governance plan: what the saved / drafted reference decisions would change (planner outcomes);
 * - Machine boundary: what the entity correction's propagation would change (Repair Impact).
 * It follows the reviewer's latest action: drafting a governed decision shows the plan; setting an
 * entity correction (Keep / Replace / NIL) shows the machine boundary. Either can be chosen.
 */
export function ConsequenceDock({ renderMachine, correctionKey }: {
  /** The machine-boundary Repair Impact panel, given the switch to place in its header. */
  renderMachine: (switcher: ReactNode) => ReactNode;
  /** Identity of the reviewer's entity correction (null while none, or the untouched opening preview). */
  correctionKey: string | null;
}) {
  const governance = useGovernance();
  const [dock, setDock] = useState<Dock>("plan");
  const draftKey = governance?.draft ? JSON.stringify(governance.draft) : null;
  const seenCorrection = useRef(correctionKey);
  useEffect(() => { if (draftKey) setDock("plan"); }, [draftKey]);
  useEffect(() => {
    if (correctionKey && correctionKey !== seenCorrection.current) setDock("machine");
    seenCorrection.current = correctionKey;
  }, [correctionKey]);
  const option = (id: Dock, label: string, help: string) => (
    <button type="button" role="tab" aria-selected={dock === id} data-testid={`consequence-dock-${id}`} title={help} onClick={() => setDock(id)}
      className={cx("px-1.5 py-0.5 text-[10px] font-semibold", dock === id ? "bg-slate-800 text-white" : "bg-white text-slate-600 hover:bg-slate-50")}>{label}</button>
  );
  const switcher = (
    <span role="tablist" aria-label="Which consequences" className="inline-flex shrink-0 overflow-hidden rounded border border-slate-300">
      {option("plan", "Governance plan", "Outcomes of the saved or drafted reference decisions (View 3, Governed decision)")}
      {option("machine", "Machine boundary", "What the entity correction's propagation would change (View 3, Entity correction)")}
    </span>
  );
  return (
    <div data-testid="consequence-dock" data-dock={dock} className={cx("grid min-h-0", dock === "machine" && "h-[86px]")}>
      {dock === "plan" ? <PlanConsequencePanel switcher={switcher} /> : renderMachine(switcher)}
    </div>
  );
}
