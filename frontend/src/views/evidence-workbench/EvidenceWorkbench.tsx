import { useEffect, useRef, useState, type ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { ui } from "../../governance/ui";
import { cx, panelSurface, scrollThin } from "../../styles/boundaryUi";
import { AuthorityDecisionPanel } from "./AuthorityDecisionPanel";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 *
 * For a governed region (a bridged planner case) it is one decision card (AuthorityDecisionPanel):
 * entity cards, scope chips, policy controls on demand, preview and save. The entity correction with
 * graph propagation (machine boundary) opens from a link at the bottom and replaces the card until
 * the reviewer goes back; the two never write to each other's ledger.
 */
export function EvidenceWorkbench(
  props: ComponentProps<typeof EntityDiagnosisView>,
) {
  const governance = useGovernance();
  const [mode, setMode] = useState<"decision" | "correction">("decision");
  // "Refine decision" from View 4: show the decision card for the requested occurrence.
  const section = useRef<HTMLElement>(null);
  const request = governance?.focusRequest;
  useEffect(() => {
    if (request?.target !== "decision") return;
    setMode("decision");
    section.current?.scrollIntoView?.({ block: "nearest" });
    section.current?.focus({ preventScroll: true });
  }, [request]);
  if (!governance)
    return (
      <section
        data-testid="entity-diagnosis-panel"
        className={cx(panelSurface, "!rounded-md !shadow-none min-h-0")}
      >
        <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
      </section>
    );
  return (
    <section
      ref={section}
      tabIndex={-1}
      data-testid="entity-diagnosis-panel"
      data-mode={mode}
      data-focus-request={request?.target === "decision" ? request.nonce : undefined}
      className={cx(
        panelSurface,
        "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)]",
      )}
    >
      <header className={ui.viewHeader}>
        <h2 className={ui.viewTitle}>
          <span className={ui.viewNumber}>3</span>Decision
        </h2>
      </header>
      {mode === "correction" ? (
        <div className="grid min-h-0 grid-rows-[auto_minmax(0,1fr)] border-t border-slate-200">
          <p className="m-0 flex items-center justify-between gap-2 px-3 py-1.5 text-[11.5px] text-slate-600">
            <span>
              Advanced correction: spreads to similar mentions. Kept separate
              from saved decisions.
            </span>
            <button
              type="button"
              data-testid="close-entity-correction"
              className="shrink-0 font-semibold text-[#155d8d] underline underline-offset-2"
              onClick={() => setMode("decision")}
            >
              Back to decision
            </button>
          </p>
          <EntityDiagnosisView
            key={props.item?.annotation_id}
            {...props}
            headerless
          />
        </div>
      ) : (
        <div className={cx("min-h-0 overflow-auto px-4 pb-3", scrollThin)}>
          <AuthorityDecisionPanel />
          <button
            type="button"
            data-testid="open-entity-correction"
            className="mt-1 text-[12px] text-[#155d8d] hover:underline"
            onClick={() => setMode("correction")}
          >
            Advanced: correct and spread to similar mentions
          </button>
        </div>
      )}
    </section>
  );
}
