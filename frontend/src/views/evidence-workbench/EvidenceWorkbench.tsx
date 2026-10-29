import type { ComponentProps } from "react";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { EntityDiagnosisView } from "./EntityDiagnosisView";

/**
 * View 3 · Evidence & Decision Workbench: the selected occurrence's candidate entities, the
 * Enquiry Lens evidence comparison, and the Keep / Replace / NIL decision that defines the seed
 * correction. Nothing here authorizes a repair.
 */
export function EvidenceWorkbench(props: ComponentProps<typeof EntityDiagnosisView>) {
  return (
    <section data-testid="entity-diagnosis-panel" className={cx(panelSurface, "!rounded-md !shadow-none min-h-0")}>
      <EntityDiagnosisView key={props.item?.annotation_id} {...props} />
    </section>
  );
}
