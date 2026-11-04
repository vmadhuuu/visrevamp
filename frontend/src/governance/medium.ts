import type { PlanCase, PlanOccurrence } from "../types";

/**
 * The source medium of a governed case (backend reference_planner/sources.py): text documents or
 * real tables. Views use this module, never `context.left/right` or a cell directly, for what
 * differs by medium: the name of a source container, and an occurrence's context.
 */
export type Medium = "text" | "table";

export const mediumOf = (caseData: Pick<PlanCase, "medium"> | null | undefined): Medium => (caseData?.medium === "table" ? "table" : "text");

/** What one source container is called. */
export function unitOf(caseData: Pick<PlanCase, "medium"> | null | undefined) {
  return mediumOf(caseData) === "table"
    ? { one: "table", many: "tables", One: "Table" }
    : { one: "document", many: "documents", One: "Document" };
}

/** The grouping labels that mean "one petal per source container" (lettered A, B, C in View 4). */
export const CONTAINER_LABELS = new Set(["Document", "Table"]);

/** A table cell's row, without the cell itself, as "header: value" (an unverified header is omitted). */
function rowText(occurrence: PlanOccurrence) {
  const cell = occurrence.cell!;
  return cell.rows[cell.target_row_offset]
    .map((value, index) => (index === cell.column_index || !value.trim() ? "" : cell.headers[index] ? `${cell.headers[index]}: ${value}` : value))
    .filter(Boolean).join("; ");
}

/** The context either side of an occurrence, for one-line snippets: text before and after a
 * mention; for a cell, its column header before and the rest of its row after. */
export function contextParts(occurrence: PlanOccurrence): { before: string; after: string } {
  if (occurrence.cell) return { before: `${occurrence.cell.headers[occurrence.cell.column_index]}:`, after: rowText(occurrence) };
  return { before: occurrence.context.left ?? "", after: occurrence.context.right ?? "" };
}

/** An occurrence's context without its own surface (mirrors the backend's sources.context_text). */
export function contextText(occurrence: PlanOccurrence) {
  if (occurrence.cell) return [occurrence.cell.caption, occurrence.cell.headers[occurrence.cell.column_index], rowText(occurrence)].join(" ");
  return `${occurrence.context.left ?? ""} ${occurrence.context.right ?? ""}`;
}

/** The occurrence in its context, as a "context contains" condition reads it (backend sources.condition_text). */
export function conditionText(occurrence: PlanOccurrence) {
  if (occurrence.cell) return `${contextText(occurrence)} ${occurrence.surface}`;
  return `${occurrence.context.left ?? ""} ${occurrence.surface} ${occurrence.context.right ?? ""}`;
}
