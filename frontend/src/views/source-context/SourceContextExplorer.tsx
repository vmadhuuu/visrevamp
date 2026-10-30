import type { ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { FilterStepper } from "./FilterStepper";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";
import { TableContextView } from "./TableContextView";

/**
 * View 2 · Source Context Explorer: the selected occurrence in its source table (neighbour rows
 * and the same mention in other tables). Text sources use the same adapter (row = sentence window).
 * For a bridged reference-planner case it also shows the source sentence and every reference's
 * label above the table (ReferenceEvidenceStrip); other regions are unchanged.
 */
export function SourceContextExplorer({
  selectedCaseId,
  filter,
  onStepFilter,
  onClearFilter,
  ...table
}: {
  selectedCaseId: string | null;
  /** The active View 4 group filter, if it holds any cells. */
  filter: { label: string; count: number; position: number } | null;
  onStepFilter: (delta: number) => void;
  onClearFilter: () => void;
} & ComponentProps<typeof TableContextView>) {
  const governance = useGovernance();
  return (
    <section data-testid="source-diagnosis" data-selected-case-id={selectedCaseId ?? undefined} className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)]", governance ? "grid-rows-[auto_minmax(0,11fr)_minmax(0,9fr)]" : "grid-rows-[auto_minmax(0,1fr)]")}>
      <header className="flex min-w-0 items-center justify-between gap-2 border-b border-slate-200 px-3 py-1.5"><h2 className="m-0 shrink-0 text-[13px] font-semibold"><span className="mr-1.5 inline-grid h-5 w-5 place-items-center rounded-full bg-[#1f5fb0] text-[10px] text-white">2</span>Table Context</h2>
        {filter && <FilterStepper label={filter.label} count={filter.count} position={filter.position} onStep={onStepFilter} onClear={onClearFilter} />}
      </header>
      {governance && <ReferenceEvidenceStrip />}
      <TableContextView key={table.item?.annotation_id} {...table} />
    </section>
  );
}
