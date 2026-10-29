import type { AnnotationCase } from "../../types";
import { RELATED_ROWS, rankRelatedRecords } from "../../lib/recordComparison";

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
