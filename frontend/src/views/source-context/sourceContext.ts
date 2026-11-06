import type { AnnotationCase } from "../../types";
import { RELATED_ROWS, rankRelatedRecords } from "../../lib/recordComparison";
import { ui } from "../../governance/ui";
import { cx } from "../../styles/boundaryUi";

// ── relatedRecords.ts ─────────────────────────────────────────────────────────────────────────
/**
 * View 2 always offers up to 8 rows of the same mention from other tables: the precomputed related
 * cells (or the selected pattern) first, then the most similar rows of the whole mention
 * population. Fewer appear only when the dataset has fewer occurrences in other tables.
 */
export function relatedTableCases(
  selectedCase: AnnotationCase | null,
  selectedCaseId: string | null,
  cases: AnnotationCase[],
  relatedRecordIds: Set<string>,
): AnnotationCase[] {
  return selectedCase
    ? rankRelatedRecords(selectedCase, cases.filter((item) => item.annotation_id !== selectedCaseId && item.table_id !== selectedCase.table_id))
      .sort((left, right) => Number(relatedRecordIds.has(right.candidate.annotation_id)) - Number(relatedRecordIds.has(left.candidate.annotation_id)))
      .slice(0, RELATED_ROWS)
      .map(({ candidate }) => candidate)
    : [];
}

// ── segment.ts ────────────────────────────────────────────────────────────────────────────────
/** One button of a segmented switch (View 2's inspection and concordance controls). */
export const segment = (active: boolean) => cx("rounded-md px-2.5 py-1 text-[12.5px] font-semibold", ui.focus, active ? "bg-white text-slate-900 shadow-sm" : "text-slate-500 hover:text-slate-800");
