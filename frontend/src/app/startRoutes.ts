import type { PlanCaseSummary, RealDatasetKey } from "../types";

/** URLs of the dataset-first workflow: a dataset, and optionally one repair opportunity in it. */
export const datasetHref = (key: string) => `?dataset=${encodeURIComponent(key)}`;
export const governedHref = (datasetId: string, caseId: string) => `?dataset=${encodeURIComponent(datasetId)}&plan=${encodeURIComponent(caseId)}`;

export const TABLE_DATASET_KEYS: RealDatasetKey[] = ["mammotab25", "toughtables", "biodivtab"];
export const isTableDatasetKey = (key: string | null | undefined): key is RealDatasetKey => TABLE_DATASET_KEYS.includes(key as RealDatasetKey);

/** Review priority of an opportunity: disputed mentions, weighted by the documents they span. */
export const opportunityPriority = (item: PlanCaseSummary) => (item.disputed_count ?? 0) * Math.log2(1 + item.document_count);

/** The opportunity a dataset opens on: its highest-priority one. */
export function topOpportunity(summaries: PlanCaseSummary[], datasetId: string) {
  return summaries.filter((item) => item.dataset_id === datasetId)
    .sort((a, b) => opportunityPriority(b) - opportunityPriority(a) || a.id.localeCompare(b.id))[0] ?? null;
}
