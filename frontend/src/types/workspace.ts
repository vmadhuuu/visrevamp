/** Repair workspace: cases, patterns, semantic maps, risk regions and review tasks (Views 1-2). */
import type { RuntimeCandidate, RuntimeEntity } from "./core";

export type AnnotationCase = {
  annotation_id: string;
  dataset_id: string;
  table_id: string;
  row_index: number;
  column_index: number;
  surface_value: string;
  current_predicted_entity?: RuntimeEntity | null;
  candidate_entities: RuntimeCandidate[];
  row_context: Record<string, unknown>;
  column_context: Record<string, unknown>;
  table_context: Record<string, unknown>;
  risk_signals: Record<string, unknown>;
  related_case_ids: string[];
  region_ids: string[];
  review_status: "unreviewed" | "flagged" | "in_review" | "reviewed" | "deferred";
  dataset_metadata: Record<string, unknown>;
};

export type ProvisionalPattern = {
  pattern_id: string;
  region_id: string;
  label: string;
  case_ids: string[];
  representative_case_ids: string[];
  grouping_evidence: Record<string, unknown>;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type SemanticMapPoint = {
  case_id: string;
  x: number;
  y: number;
  surface_value: string;
  current_entity?: RuntimeEntity | null;
  table_id: string;
  cluster_id: string;
  cluster_label: string;
  cluster_center_x: number;
  cluster_center_y: number;
  context_description: string;
  common_context_terms: string[];
  is_representative: boolean;
  risk_priority: number;
};

export type SemanticLandscapePoint = {
  x: number;
  y: number;
  annotation_count: number;
  table_count: number;
  dominant_cluster_id: string;
  cluster_counts: Record<string, number>;
};

export type SemanticLandscapeCluster = {
  cluster_id: string;
  label: string;
  center_x: number;
  center_y: number;
  annotation_count: number;
  table_count: number;
  common_context_terms: string[];
};

export type SemanticTargetCorpus = {
  target_ids: string[];
  table_ids: string[];
  surface_values: string[];
  xs: number[];
  ys: number[];
  cluster_indices: number[];
};

export type GlobalSemanticMap = {
  dataset_key: RealDatasetKey;
  dataset_id: string;
  dataset_name: string;
  available: boolean;
  unavailable_reason?: string | null;
  annotation_case_count: number;
  table_count: number;
  landscape_points: SemanticLandscapePoint[];
  clusters: SemanticLandscapeCluster[];
  target_corpus?: SemanticTargetCorpus | null;
  review_case_points: SemanticMapPoint[];
  metadata: Record<string, unknown>;
};

export type RiskRegion = {
  id: string;
  dataset_id: string;
  name: string;
  description?: string | null;
  case_ids: string[];
  cases: AnnotationCase[];
  risk_signals: Record<string, unknown>;
  related_region_ids: string[];
  metadata: Record<string, unknown>;
  patterns: ProvisionalPattern[];
  semantic_map_points: SemanticMapPoint[];
  created_at: string;
  updated_at: string;
};

export type RealDatasetKey = "mammotab25" | "toughtables" | "biodivtab";

export type RealDatasetSummary = {
  key: RealDatasetKey;
  dataset_id: string;
  name: "MAmmoTab25" | "Tough Tables" | "BioDivTab";
  scope_label: string;
  available: boolean;
  unavailable_reason?: string | null;
  table_count: number;
  annotation_case_count: number;
  annotation_types: ("CEA" | "CTA" | "CPA")[];
  prediction_source: string;
  provenance: Record<string, unknown>;
};

export type RiskRegionSummary = {
  id: string;
  dataset_id: string;
  name: string;
  description?: string | null;
  case_count: number;
  table_count: number;
  annotation_types: string[];
  review_priority: number;
  secondary_detail?: string | null;
  supporting_categories?: string[];
  generator: Record<string, unknown>;
};

export type BoundaryHypothesis = { column: number; header: string; value: string; distinguishes: string; candidate_ids: string[]; why: string };

export type ReviewType =
  | "Ambiguous Entity"
  | "Conflicting Recurring Link"
  | "Missing Candidate / NIL";

export type ReviewTask = {
  id: string;
  source_risk_region_id: string;
  dataset_id: string;
  title: string;
  problem_statement: string;
  proposed_repair_action: string;
  assessment_prompt: string;
  readiness: "repair_ready" | "not_repair_ready";
  readiness_reasons: string[];
  evidence_summary: Record<string, unknown>;
  review_evidence?: {
    candidate_limit?: number | null;
    total_count: number;
    observed_count: number;
    current_links: Array<{ id: string; label: string; description?: string | null; count: number }>;
    candidates: Array<{ id: string; label: string; description?: string | null }>;
    nil_count: number;
    missing_prediction_count: number;
    no_candidate_count: number;
  };
  metadata: Record<string, unknown>;
  case_count: number;
  table_count: number;
  annotation_types: string[];
  pattern_count: number;
  review_priority: number;
  review_task_id: string;
  surface_mention: string;
  review_type: ReviewType;
  case_ids: string[];
  table_ids: string[];
  occurrence_count: number;
  context_group_count: number;
  priority_score: number;
  priority_components: Record<string, number>;
  why_surfaced: string;
  created_at: string;
  updated_at: string;
};

export type ReviewTaskOverview = Pick<ReviewTask,
  "source_risk_region_id" | "review_task_id" | "surface_mention" | "review_type" |
  "occurrence_count" | "table_count" | "priority_score" | "priority_components" |
  "why_surfaced" | "review_evidence"
> & { context_group_count?: number; readiness?: "not_assessed" | ReviewTask["readiness"]; context_preview?: Array<{ label: string; count: number; link_count: number }> };

export type ReviewExploration = {
  scope: "eligible_mentions" | "available_tasks";
  scope_description: string;
  tasks: ReviewTaskOverview[];
};

// RepairOpportunity is retained as an API compatibility name; the queue unit is ReviewTask.
export type RepairOpportunity = ReviewTask;
