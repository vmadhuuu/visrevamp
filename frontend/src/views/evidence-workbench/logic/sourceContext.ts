import type { AnnotationCase } from "../../../types";
import { recordHeaders } from "../../../lib/recordComparison";

/** A column's display name: its header, or its position when the header was not recovered. */
export function headerOf(item: AnnotationCase, index: number) {
  const header = recordHeaders(item)[index];
  return header && !/header unavailable/.test(header) ? header : `Column ${index + 1}`;
}

/** Up to two row values beside the mention: the preferred cells first, else the nearest named cells. */
export function contextCells(item: AnnotationCase, preferred: number[]) {
  const headers = recordHeaders(item);
  const values = Array.isArray(item.row_context.values) ? item.row_context.values.map(value => String(value ?? "").trim()) : [];
  const usable = (index: number) => index !== item.column_index && index >= 0 && index < values.length && values[index] !== "";
  const named = (index: number) => !/header unavailable/.test(headers[index] ?? "");
  const nearest = values.map((_, index) => index).filter(usable).sort((a, b) => Number(named(b)) - Number(named(a)) || Math.abs(a - item.column_index) - Math.abs(b - item.column_index));
  return [...new Set([...preferred.filter(usable), ...nearest])].slice(0, 2).map(index => ({ index, header: headerOf(item, index), value: values[index] }));
}
