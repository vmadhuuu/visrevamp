import type { ComponentProps } from "react";
import { useGovernance } from "../../governance/context";
import { mediumOf } from "../../governance/medium";
import { cx, panelSurface } from "../../styles/boundaryUi";
import { FilterStepper } from "./FilterStepper";
import { ui } from "../../governance/ui";
import { ReferenceEvidenceStrip } from "./ReferenceEvidenceStrip";
import { TableContextView } from "./TableContextView";

/**
 * View 2 · Source Context Explorer: the selected occurrence in its source.
 * - Tables (ordinary regions): the source table, neighbour rows and the same mention in other tables.
 * - Text (governed text cases): a document reader with the sentence, the highlighted mention and
 *   source metadata, then what each source says and the same text across contexts
 *   (ReferenceEvidenceStrip). Text is not forced into a synthetic table.
 * - Governed table cases: the same annotation evidence and provenance (ReferenceEvidenceStrip, its
 *   cell tab), above the real source table with its verified headers (TableContextView).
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
  // Text for a governed text case; the table renderer for table cases and ordinary (table) regions.
  const text = Boolean(governance?.caseData) && mediumOf(governance!.caseData) === "text";
  // A governed case still loading: wait for it rather than flash the table renderer.
  const loading = Boolean(governance && !governance.caseData);
  // The shared highlight (a heatmap cell, phrase, pattern or petal) is stepped through from the header,
  // which stays in view while the reader scrolls to each mention.
  const highlight = governance?.highlight;
  const highlightPosition = highlight && governance?.selectedOccurrenceId ? highlight.ids.indexOf(governance.selectedOccurrenceId) : -1;
  const stepHighlight = (delta: number) => {
    if (!highlight?.ids.length) return;
    const from = highlightPosition < 0 ? (delta > 0 ? -1 : 0) : highlightPosition;
    governance!.selectOccurrence(highlight.ids[(from + delta + highlight.ids.length) % highlight.ids.length]);
  };
  return (
    <section data-testid="source-diagnosis" data-source-kind={text ? "text" : "table"} data-selected-case-id={selectedCaseId ?? undefined} className={cx(panelSurface, "!rounded-md !shadow-none grid min-h-0 grid-cols-[minmax(0,1fr)]", governance && !text ? "grid-rows-[auto_minmax(0,1fr)_minmax(0,1fr)]" : "grid-rows-[auto_minmax(0,1fr)]")}>
      <header className={cx(ui.viewHeader, "min-w-0", !text && "border-b border-slate-200 pb-2")}><h2 className={cx(ui.viewTitle, "shrink-0")}><span className={ui.viewNumber}>2</span>{text ? "Document Context" : "Table Context"}</h2>
        {filter ? <FilterStepper label={filter.label} count={filter.count} position={filter.position} onStep={onStepFilter} onClear={onClearFilter} />
          : text && highlight && highlight.ids.length > 1 && <FilterStepper label={highlight.label} count={highlight.ids.length} position={highlightPosition}
            onStep={stepHighlight} onClear={() => governance!.setHighlight(null)} noun="highlighted mention" testId="highlight-stepper" />}
      </header>
      {governance && <ReferenceEvidenceStrip />}
      {!text && !loading && <TableContextView key={table.item?.annotation_id} {...table} />}
    </section>
  );
}
