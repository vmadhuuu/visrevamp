import { DOCUMENT_GROUPING, groupOf, MAX_PETALS, type Grouping } from "../../../governance/model";
import type { AnnotationCase, BoundaryInference, BoundaryInferenceNode, PlanCase } from "../../../types";
import { computeFieldLayout } from "../evidence-field/fieldLayout";
import type { ContextRow } from "../layout/evidenceField";

/**
 * Stable geometry for the consequence overlay, built with View 4's own radial layout
 * (`computeFieldLayout`: square-root radius, sized petals, collision pass, exact radius restore).
 *
 * Inputs are label-free and decision-free: each occurrence's context group (its petal: the source
 * document, or any label-free feature the dataset provides; see governance/model.ts groupingOptions),
 * its context, and the focus occurrence (the pole). No plan, reference label, prediction or evaluation
 * outcome is an input, so two candidate decisions are drawn on identical positions, and nothing is
 * regrouped by gold labels or outcomes.
 *
 * Radius = 1 − token-Jaccard similarity of the occurrence's context to the focus's, the same
 * lexical similarity the planner's `similar` scope uses. It is a context distance, not a graph path
 * distance: the HarmonyGNN field of Boundary mode is untouched and not reused here.
 */

export type OverlayItem = { caseId: string; occurrenceId: string; group: string; groupLabel: string; distance: number };

const tokens = (text: string) => new Set(text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []);

export function contextDistance(a: string, b: string) {
  const x = tokens(a), y = tokens(b);
  if (!x.size && !y.size) return 1;
  let shared = 0;
  x.forEach((token) => { if (y.has(token)) shared += 1; });
  return 1 - shared / (x.size + y.size - shared);
}

/** One item per bridged case, grouped by the chosen context grouping (default: source document). */
export function overlayItems(planCase: PlanCase, cases: AnnotationCase[], focusOccurrenceId: string | null, grouping: Grouping = DOCUMENT_GROUPING): OverlayItem[] {
  const occurrence = new Map(planCase.occurrences.map((item) => [item.id, item]));
  const context = (id: string) => {
    const item = occurrence.get(id);
    return item ? `${item.context.left ?? ""} ${item.context.right ?? ""}` : "";
  };
  const focus = focusOccurrenceId && occurrence.has(focusOccurrenceId) ? focusOccurrenceId : planCase.occurrences[0]?.id ?? null;
  const items: OverlayItem[] = cases.flatMap((item) => {
    const id = typeof item.dataset_metadata?.occurrence_id === "string" ? item.dataset_metadata.occurrence_id : null;
    const source = id ? occurrence.get(id) : undefined;
    if (!id || !source) return [];
    const group = groupOf(grouping, source);
    return [{
      caseId: item.annotation_id,
      occurrenceId: id,
      group: group.value,
      groupLabel: group.label,
      distance: id === focus ? 0 : contextDistance(context(id), context(focus ?? id)),
    }];
  });
  return foldGroups(items, grouping);
}

/** Keeps the MAX_PETALS - 1 largest groups and folds the rest into one labelled "other" petal. */
export function foldGroups(items: OverlayItem[], grouping: Grouping = DOCUMENT_GROUPING): OverlayItem[] {
  const sizes = new Map<string, number>();
  for (const item of items) sizes.set(item.group, (sizes.get(item.group) ?? 0) + 1);
  if (sizes.size <= MAX_PETALS) return items;
  const kept = new Set([...sizes.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, MAX_PETALS - 1).map(([group]) => group));
  const folded = sizes.size - kept.size;
  return items.map((item) => (kept.has(item.group) ? item : { ...item, group: "__other__", groupLabel: `${folded} other ${grouping.label.toLowerCase()}s` }));
}

/** A layout-only inference: it carries positions' inputs and no machine proposal of any kind. */
function layoutInference(items: OverlayItem[], focusCaseId: string | null): BoundaryInference {
  const nodes: BoundaryInferenceNode[] = items.map((item) => ({
    case_id: item.caseId,
    suggestion: "unresolved",
    teaching_role: item.caseId === focusCaseId ? "supporting" : "none",
    include_support: 0,
    exclude_support: 0,
    support_balance: 0,
    evidence_mass: 0,
    // The layout reads −ln(connection) as distance; a zero distance would collapse onto the pole.
    positive_connection: Math.exp(-Math.max(item.distance, 1e-3)),
    negative_connection: 0,
    eligible: true,
    reason_code: "consequence_overlay_layout",
    reason: "",
  }));
  return {
    result_key: "consequence-overlay-layout", model_version: "none", graph_key: "", representation_key: "", feature_version: "",
    encoder_version: "", graph_configuration: {}, parameters: {}, repair_action: "", proposed_correction: null,
    population_ids: items.map((item) => item.caseId), positive_example_ids: focusCaseId ? [focusCaseId] : [], counterexample_ids: [],
    conditions: [], evidence_state: focusCaseId ? "supporting_only" : "no_teaching", nodes,
    counts: { likely_include: 0, likely_exclude: 0, unresolved: nodes.length }, converged: true, iterations: 0, maximum_update: 0, runtime_ms: 0,
  };
}

/** Petals: one per context group, ordered by size then id (stable), lettered like Boundary mode. */
export function overlayRows(items: OverlayItem[], inference: BoundaryInference, groupingLabel = "Document"): ContextRow[] {
  const byCase = new Map(inference.nodes.map((node) => [node.case_id, node]));
  const groups = new Map<string, OverlayItem[]>();
  for (const item of items) groups.set(item.group, [...(groups.get(item.group) ?? []), item]);
  return [...groups.entries()]
    .sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]))
    .map(([key, members], index) => {
      const letter = String.fromCharCode(65 + (index % 26));
      return { key, label: groupingLabel === "Document" ? `Document ${letter}` : members[0].groupLabel, letter, title: members[0].groupLabel, layout: null, example: "", tables: 1,
        nodes: members.map((member) => byCase.get(member.caseId)!), keys: [key] };
    });
}

export function consequenceLayout(items: OverlayItem[], focusCaseId: string | null, size: { width: number; height: number }, radius = 5.5, groupingLabel = "Document") {
  const inference = layoutInference(items, focusCaseId);
  const rows = overlayRows(items, inference, groupingLabel);
  const layout = computeFieldLayout({
    inference,
    rows,
    width: size.width,
    plotHeight: size.height,
    captionHeight: 6,
    radius,
    mode: focusCaseId ? "supporting" : "untaught",
    gates: { change: null, keep: null },
  });
  return { ...layout, rows, inference };
}
