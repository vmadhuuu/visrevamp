import type { ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { FilterStepper } from "./FilterStepper";
import { ui } from "../../governance/ui";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";
import { TableContextView } from "./TableContextView";

/**
 * View 2 · Source Context Explorer: the selected occurrence in its source.
 * - Tables (ordinary regions): the source table, neighbour rows and the same mention in other tables.
 * - Text (governed regions whose occurrences carry a context window): a document reader with the
 *   sentence, the highlighted mention and source metadata, then what each source says and the same
 *   text across contexts (ReferenceEvidenceStrip). Text is not forced into a synthetic table.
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
  // Text when the governed case's occurrences carry a context window; tables otherwise.
  const text = Boolean(governance?.caseData?.occurrences.some((item) => item.context?.left !== undefined || item.context?.right !== undefined));
  // A governed case still loading: wait for it rather than flash the table renderer.
  const loading = Boolean(governance && !governance.caseData);
  return (
    <section data-testid="source-diagnosis" data-source-kind={text ? "text" : "table"} data-selected-case-id={selectedCaseId ?? undefined} className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)]", governance && !text ? "grid-rows-[auto_minmax(0,11fr)_minmax(0,9fr)]" : "grid-rows-[auto_minmax(0,1fr)]")}>
      <header className={cx(ui.viewHeader, "min-w-0", !text && "border-b border-slate-200 pb-2")}><h2 className={cx(ui.viewTitle, "shrink-0")}><span className={ui.viewNumber}>2</span>{text ? "Document Context" : "Table Context"}</h2>
        {filter && <FilterStepper label={filter.label} count={filter.count} position={filter.position} onStep={onStepFilter} onClear={onClearFilter} />}
      </header>
      {governance && <ReferenceEvidenceStrip />}
      {!text && !loading && <TableContextView key={table.item?.annotation_id} {...table} />}
    </section>
  );
}
