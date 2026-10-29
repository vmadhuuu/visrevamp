import type { RepairOpportunity, ReviewTaskOverview, ReviewType } from "../types";

export type ReviewEvidence = NonNullable<RepairOpportunity["review_evidence"]>;
export type QueueFilter = "All" | ReviewType;
export type QueueSort = "priority" | "cells" | "links" | "choices" | "spread";
export type BrushMetric = "cells" | "split" | "missing";
export type BrushRange = [number, number];
export type QueueBrushes = Partial<Record<BrushMetric, BrushRange>>;
export type CandidateCoverage = "all" | "present" | "absent" | "unknown";
export type QueueViewState = {
  filter: QueueFilter; sort: QueueSort; mode?: "recommended" | "explore"; brushes?: QueueBrushes;
  unknownMetrics?: BrushMetric[]; candidateCoverage?: CandidateCoverage;
};

export function queueMetricValue(task: ReviewTaskOverview, metric: BrushMetric): number | null {
  if (metric === "cells") return task.occurrence_count;
  const values = evidenceMetrics(task.review_evidence);
  if (!values || (metric === "split" && !values.linkedCount)) return null;
  if (metric === "missing") return task.review_evidence!.nil_count + task.review_evidence!.missing_prediction_count;
  return values.disagreement * 100;
}

export function candidateCoverage(task: ReviewTaskOverview): Exclude<CandidateCoverage, "all"> {
  const values = evidenceMetrics(task.review_evidence);
  return !values ? "unknown" : values.candidateCount > 0 ? "present" : "absent";
}

export function taskMatchesBrushes(task: ReviewTaskOverview, brushes: QueueBrushes = {}, unknownMetrics: BrushMetric[] = [], coverage: CandidateCoverage = "all") {
  return (coverage === "all" || candidateCoverage(task) === coverage)
    && unknownMetrics.every(metric => queueMetricValue(task, metric) === null)
    && (Object.entries(brushes) as [BrushMetric, BrushRange][]).every(([metric, [low, high]]) => {
      const value = queueMetricValue(task, metric);
      return value !== null && value >= low - 1e-8 && value <= high + 1e-8;
    });
}


export function evidenceMetrics(evidence?: ReviewEvidence) {
  if (!evidence || !evidence.observed_count) return null;
  const links = evidence.current_links.slice().sort((a, b) => b.count - a.count || a.id.localeCompare(b.id));
  const linkedCount = links.reduce((sum, link) => sum + link.count, 0);
  return {
    links, linkedCount,
    disagreement: linkedCount ? 1 - links[0].count / linkedCount : 0,
    candidateCount: evidence.candidates.length,
    nilShare: evidence.nil_count / evidence.observed_count,
    absentShare: evidence.missing_prediction_count / evidence.observed_count,
    noCandidateShare: evidence.no_candidate_count / evidence.observed_count,
    // Gaps can overlap. Never add missing candidates to missing links.
    gapShare: Math.max(evidence.nil_count + evidence.missing_prediction_count, evidence.no_candidate_count) / evidence.observed_count,
    unavailableCount: Math.max(0, evidence.total_count - evidence.observed_count),
  };
}

/**
 * Ribbon thickness carries each link's share of all observed cells; the last entity branch can
 * aggregate the tail. Cells with no link (NIL or no prediction) form their own final ribbon, so the
 * ribbons always add up to every cell and no count has to be inferred.
 */
export function assignmentRibbons(evidence: ReviewEvidence, limit = 4) {
  const metrics = evidenceMetrics(evidence);
  if (!metrics?.linkedCount) return [];
  const noLink = evidence.nil_count + evidence.missing_prediction_count;
  const total = metrics.linkedCount + noLink;
  const groups = metrics.links.length > limit
    ? [...metrics.links.slice(0, limit - 1), {
      id: "__other_links__", label: `${metrics.links.length - limit + 1} other entities`,
      count: metrics.links.slice(limit - 1).reduce((sum, link) => sum + link.count, 0), aggregate: true,
    }]
    : metrics.links;
  const all = noLink ? [...groups, { id: "__no_link__", label: "No link (NIL)", count: noLink, noLink: true }] : groups;
  let offset = 0;
  return all.map((entity, rank) => {
    const share = entity.count / total;
    const height = 20 * share;
    const ribbon = { ...entity, rank, aggregate: "aggregate" in entity, noLink: "noLink" in entity, share, height, sourceY: 14 + offset, targetY: 6 + offset + rank * 5 };
    offset += height;
    return ribbon;
  });
}

/** Labeled log1p percentage scale: a positional mark preserves small nonzero observations. */
export const gapPosition = (share: number) => Math.log1p(share * 100) / Math.log(101);

export function sortReviewTasks<T extends ReviewTaskOverview>(tasks: T[], sort: QueueSort) {
  const value = (task: ReviewTaskOverview) => {
    if (sort === "priority") return task.priority_score;
    if (sort === "cells") return task.occurrence_count;
    // Spread: the number of source tables.
    if (sort === "spread") return task.table_count;
    const metrics = evidenceMetrics(task.review_evidence);
    if (!metrics) return -1;
    if (sort === "links") return metrics.linkedCount ? metrics.disagreement : -1;
    return metrics.candidateCount;
  };
  return tasks.slice().sort((a, b) => value(b) - value(a) || b.priority_score - a.priority_score || a.review_task_id.localeCompare(b.review_task_id));
}
