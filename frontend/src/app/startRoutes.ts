import type { PlanCaseSummary, RealDatasetKey } from "../types";

/** URLs of the dataset-first workflow: a dataset, and optionally one repair opportunity in it. */
export const datasetHref = (key: string) => `?dataset=${encodeURIComponent(key)}`;
export const governedHref = (datasetId: string, caseId: string) => `?dataset=${encodeURIComponent(datasetId)}&plan=${encodeURIComponent(caseId)}`;

export const TABLE_DATASET_KEYS: RealDatasetKey[] = ["mammotab25", "toughtables", "biodivtab"];
export const isTableDatasetKey = (key: string | null | undefined): key is RealDatasetKey => TABLE_DATASET_KEYS.includes(key as RealDatasetKey);

/** Review priority of an opportunity: disputed mentions, weighted by the documents they span. */
/**
 * Rank: mentions a source disputes plus mentions whose annotators split on the entity or the span,
 * weighted by spread. Detection-only splits (some annotators marked nothing) are shown, not ranked:
 * they are not assumed to be a policy difference. Mirrors scripts/build_text_dataset_fixtures.py.
 */
export const opportunityPriority = (item: PlanCaseSummary) => {
  const splits = item.annotator_splits ?? {};
  const identity = (splits.entity ?? 0) + (splits.boundary ?? 0) + (splits.mixed ?? 0);
  return ((item.disputed_count ?? 0) + identity) * Math.log2(1 + item.document_count);
};

/** The opportunity a dataset opens on: its highest-priority one. */
export function topOpportunity(summaries: PlanCaseSummary[], datasetId: string) {
  return summaries.filter((item) => item.dataset_id === datasetId)
    .sort((a, b) => opportunityPriority(b) - opportunityPriority(a) || a.id.localeCompare(b.id))[0] ?? null;
}
