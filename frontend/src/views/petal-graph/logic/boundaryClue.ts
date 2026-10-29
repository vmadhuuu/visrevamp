import type { AnnotationCase, BoundaryHypothesis } from "../../../types";
import { normalizedRecordValue, recordHeaders } from "../../../lib/recordComparison";

/** How one source field from the Enquiry Lens applies across a repair population. */
export type BoundaryClue = {
  header: string;
  value: string;
  /** Cells whose own row has the field with the seed's value. */
  same: string[];
  /** Cells whose own row has the field with another value, and the most common other values. */
  differ: string[];
  otherValues: { value: string; count: number }[];
  /** Cells whose table has no such field (or no value in it): no comparable evidence. */
  missing: string[];
  /** False when the field name carries no meaning across tables (no header, or a generic col0). */
  comparable: boolean;
};

const GENERIC = /^(?:col(?:umn)?\s*\d+|column \d+ · header unavailable)$/i;

/** The case's own value under `header`, or null when its table has no single column of that name. */
export function rowValueUnder(item: AnnotationCase, header: string): string | null {
  const headers = recordHeaders(item);
  const values = Array.isArray(item.row_context.values) ? item.row_context.values : [];
  const target = normalizedRecordValue(header);
  const matches = headers.flatMap((name, index) => (normalizedRecordValue(name) === target ? [index] : []));
  if (matches.length !== 1) return null;
  const value = String(values[matches[0]] ?? "").trim();
  return value || null;
}

/**
 * Tests the hypothesis against every cell of the repair population by the cells' own source rows:
 * same value, another value, or no comparable field. It counts; it never decides which cells are
 * correct, and a field the seed's row has is never assumed to exist elsewhere.
 */
export function evaluateBoundaryClue(hypothesis: BoundaryHypothesis, seed: AnnotationCase, cases: AnnotationCase[]): BoundaryClue {
  const header = (hypothesis.header || recordHeaders(seed)[hypothesis.column] || "").trim();
  const value = hypothesis.value.trim();
  const comparable = Boolean(header) && !GENERIC.test(header);
  const same: string[] = [], differ: string[] = [], missing: string[] = [];
  const others = new Map<string, number>();
  for (const item of cases) {
    const observed = comparable ? rowValueUnder(item, header) : null;
    if (observed === null) missing.push(item.annotation_id);
    else if (normalizedRecordValue(observed) === normalizedRecordValue(value)) same.push(item.annotation_id);
    else {
      differ.push(item.annotation_id);
      others.set(observed, (others.get(observed) ?? 0) + 1);
    }
  }
  const otherValues = [...others].map(([other, count]) => ({ value: other, count })).sort((a, b) => b.count - a.count || a.value.localeCompare(b.value)).slice(0, 4);
  return { header, value, same, differ, otherValues, missing, comparable };
}

/** The explicit, repair-scoped condition the reviewer may choose: the field must hold the seed's value. */
export const clueCondition = (clue: BoundaryClue) => ({ field: "row_value", header: clue.header, operator: "equals", value: clue.value, source: "enquiry_lens_clue" });

export const isClueCondition = (condition: Record<string, unknown>, clue?: BoundaryClue | null) =>
  condition.field === "row_value" && (!clue || (condition.header === clue.header && condition.value === clue.value));
