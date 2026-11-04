import type { PlanCase, PlanLabel, PlanOccurrence } from "../types";
import { labelKey } from "./decisionForm";
import { currentLabel, evidenceRows, groupOf, sourceRoles, type Grouping, type SourceRole } from "./model";

/**
 * Cross-mention model for View 2's Sources tab. It reads only what a case carries: context groups come from `groupOf` (documents or label-free occurrence features),
 * labels from the working annotation, references and AI predictions, and annotator panels only as
 * published aggregate counts. Nothing is inferred, scored or clustered here.
 */

/** A mention's label from one source; null when that source gives none for it. */
export function sourceLabel(caseData: PlanCase, occurrence: PlanOccurrence, source: string): PlanLabel | null {
  if (source === caseData.working_reference) return currentLabel(caseData, occurrence);
  return evidenceRows(caseData, occurrence).find((row) => row.source === source)?.label ?? null;
}

/** How one source's label for a mention compares with the annotation under review. */
export type MatrixState = "current" | "agree" | "differs" | "nil" | "missing";
export type MatrixCell = { state: MatrixState; label: PlanLabel | null };
export type MatrixRow = { role: SourceRole; cells: Map<string, MatrixCell>; differs: string[]; missing: number };
export type MatrixBlock = { value: string; label: string; occurrences: PlanOccurrence[] };
/** A published panel's aggregate count for one mention: how many chose the label under review. */
export type PanelCell = { chose: number; marked: number; size: number };
export type SourceMatrix = { blocks: MatrixBlock[]; rows: MatrixRow[]; panel: Map<string, PanelCell> | null };

/** A mention's index within its document (ids end in it), for in-text order. */
const indexOf = (item: PlanOccurrence) => Number(item.id.split(":").pop()) || 0;

/**
 * Source × mention: the annotation under review first, then each reference and AI source, one
 * column per mention (grouped by context, in text order). A source either agrees, proposes another
 * entity, says NIL, or has no label for the mention. An annotator panel adds one row of aggregate
 * counts (how many of its anonymous annotators chose the label under review); no identities.
 */
export function sourceMatrix(caseData: PlanCase, grouping: Grouping): SourceMatrix {
  const groups = new Map<string, MatrixBlock>();
  for (const occurrence of caseData.occurrences) {
    const group = groupOf(grouping, occurrence);
    const block = groups.get(group.value) ?? { value: group.value, label: group.label, occurrences: [] };
    block.occurrences.push(occurrence);
    groups.set(group.value, block);
  }
  const blocks = [...groups.values()].sort((a, b) => b.occurrences.length - a.occurrences.length || a.label.localeCompare(b.label));
  for (const block of blocks) block.occurrences.sort((a, b) => a.document_id.localeCompare(b.document_id) || indexOf(a) - indexOf(b));
  const rows = sourceRoles(caseData).map((role) => {
    const cells = new Map<string, MatrixCell>();
    const differs: string[] = [];
    let missing = 0;
    for (const occurrence of caseData.occurrences) {
      const cell = compareSource(caseData, occurrence, role);
      if (cell.state === "missing") missing += 1;
      if (cell.state === "differs" || cell.state === "nil") differs.push(occurrence.id);
      cells.set(occurrence.id, cell);
    }
    return { role, cells, differs, missing };
  });
  const withPanel = caseData.occurrences.filter((item) => item.panel);
  const panel = withPanel.length ? new Map(withPanel.map((item) => {
    const support = panelSupport(caseData, item)!;
    return [item.id, { chose: support.labels.find((entry) => entry.current)?.annotators ?? 0, marked: item.panel!.marked_by, size: support.size }];
  })) : null;
  return { blocks, rows, panel };
}

/** One source's label for a mention against the annotation under review (the working source is "current"). */
export function compareSource(caseData: PlanCase, occurrence: PlanOccurrence, role: SourceRole): MatrixCell {
  const label = sourceLabel(caseData, occurrence, role.name);
  const current = currentLabel(caseData, occurrence);
  const state: MatrixState = role.kind === "working" ? "current" : !label ? "missing"
    : labelKey(label) === labelKey(current) ? "agree" : label.kind === "nil" ? "nil" : "differs";
  return { state, label };
}

/**
 * A panel's published counts for one mention: how many annotators chose each label (votes for the
 * same label summed, capped at the panel size, since a span vote can overlap another) and how many
 * marked no mention here. Counts only: which annotator chose what is not recorded, so not shown.
 */
export type PanelSupport = { size: number; unmarked: number; labels: Array<{ key: string; label: PlanLabel; annotators: number; current: boolean }> };

export function panelSupport(caseData: PlanCase, occurrence: PlanOccurrence): PanelSupport | null {
  const panel = occurrence.panel;
  if (!panel) return null;
  const current = labelKey(currentLabel(caseData, occurrence));
  const byKey = new Map<string, { key: string; label: PlanLabel; annotators: number; current: boolean }>();
  for (const vote of panel.votes) {
    const key = labelKey(vote.label);
    const entry = byKey.get(key) ?? { key, label: vote.label, annotators: 0, current: key === current };
    entry.annotators += vote.annotators;
    byKey.set(key, entry);
  }
  const labels = [...byKey.values()].map((entry) => ({ ...entry, annotators: Math.min(entry.annotators, panel.size) }))
    .sort((a, b) => Number(b.current) - Number(a.current) || b.annotators - a.annotators || a.key.localeCompare(b.key));
  return { size: panel.size, unmarked: Math.max(0, panel.size - panel.marked_by), labels };
}

/** True when the matrix shows more than the interpretation cards: several mentions, several sources or a panel. */
export const matrixUseful = (caseData: PlanCase) =>
  caseData.occurrences.length >= 2 && (new Set(caseData.occurrences.flatMap((item) => [...Object.keys(item.references), ...item.predictions.map((p) => p.source)])).size >= 2
    || caseData.occurrences.some((item) => item.panel));
