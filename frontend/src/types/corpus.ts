/** Corpus runs, evaluation reports and corpus corrections. */
import type { Entity } from "./core";

export type CorpusRun = {
  id: string;
  dataset_id: string;
  task_type: "CEA";
  provider: string;
  requested_model: string;
  returned_model_identifier?: string | null;
  prompt_version: string;
  reasoning_effort: string;
  status: string;
  total_targets: number;
  grouped_targets: number;
  total_requests: number;
  completed_targets: number;
  failed_targets: number;
  completed_requests: number;
  failed_requests: number;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  actual_cost: number;
  configuration?: Record<string, unknown>;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  error_summary?: string | null;
};

export type CorpusOverview = {
  dataset_id: string;
  name: string;
  version: string;
  ingestion_status: string;
  table_count?: number;
  row_count?: number;
  column_count?: number;
  cea_target_count?: number;
  cta_target_count?: number;
  challenge_distribution?: { challenge: string; table_count: number }[];
  annotation_run?: CorpusRun | null;
  annotation_counts?: {
    annotated_targets: number;
    resolved_targets: number;
    unique_predictions: number;
    propagated_predictions: number;
    unresolved_targets: number;
    candidate_ranker_targets: number;
    sol_targets: number;
    luna_targets: number;
    llm_targets: number;
  };
  official_benchmark?: {
    version?: string;
    source_url?: string;
    archive_sha256?: string;
    table_file_count?: number;
    target_table_count?: number;
    target_count?: number;
    ground_truth_count?: number;
    ground_truth_visible_to_model?: boolean;
    group_count?: number;
    compression_ratio?: number;
    evaluation?: Record<string, number | string | boolean>;
    offline_evaluation?: MammoTabEvaluationReport;
    external_baselines?: {
      adfr_grasp_published?: {
        manifest: Record<string, unknown> & {
          source_id: string;
          model_identifier: string;
          confidence_available: boolean;
        };
        evaluation: GraspEvaluationReport;
      };
    };
  } | null;
  ingestion_progress?: Record<string, unknown>;
  error?: string;
};

export type EvaluationMetric = {
  total: number;
  submitted: number;
  resolved: number;
  correct: number;
  unresolved: number;
  failed: number;
  precision: number;
  recall?: number;
  f1?: number;
  accuracy: number;
  coverage?: number;
  prediction_coverage?: number;
  unresolved_rate?: number;
  avg_confidence?: number | null;
  errors?: number;
};

export type EvaluationSlice = EvaluationMetric & {
  challenge?: string;
  semantic_type?: string;
  provenance?: string;
};

export type SimulationPoint = {
  corrections: number;
  accuracy: number;
  verified_coverage: number;
  human_verified_cells: number;
  remaining_errors: number;
  remaining_risk: number;
};

export type MammoTabEvaluationReport = {
  evaluation_version: string;
  run_id: string;
  evaluated_at: string;
  baseline: {
    version: string;
    frozen_at: string;
    actual_cost: number;
    input_tokens: number;
    cached_input_tokens: number;
    output_tokens: number;
  };
  overall: EvaluationMetric;
  nil_vs_non_nil: { NIL: EvaluationMetric; non_NIL: EvaluationMetric };
  by_challenge: EvaluationSlice[];
  by_semantic_type: EvaluationSlice[];
  by_provenance: EvaluationSlice[];
  group_metrics: {
    group_count: number;
    grouped_targets: number;
    mean_group_purity: number;
    weighted_group_purity: number;
    pure_groups: number;
    impure_groups: number;
    representative_accuracy: number;
    propagation_precision: number;
    propagation_recall: number;
    propagation_coverage: number;
    propagated_targets: number;
    propagated_correct: number;
  };
  error_analysis: {
    confidently_wrong: Array<Record<string, unknown>>;
    ambiguous_groups: Array<Record<string, unknown>>;
    propagation_counterexamples: Array<Record<string, unknown>>;
  };
  simulated_verification: {
    maximum_corrections: number;
    winner_by_accuracy_auc: string;
    policies: Record<string, { checkpoints: SimulationPoint[]; auc_accuracy: number; final: SimulationPoint }>;
  };
};

export type GraspPolicyResult = {
  available?: boolean;
  reason?: string;
  checkpoints?: SimulationPoint[];
  auc_accuracy?: number;
  final?: SimulationPoint;
  propagation_precision?: number;
  propagation_coverage?: number;
  harmful_propagations?: number;
  harmful_members?: number;
};

export type GraspEvaluationReport = {
  source_id: "adfr_grasp_published";
  baseline_version: string;
  published_score_reproduced: boolean;
  overall: EvaluationMetric;
  corpus_counts: {
    total_targets: number;
    annotated_targets: number;
    unique_predictions: number;
    propagated_predictions: number;
    unresolved_targets: number;
    actual_api_expenditure: number;
  };
  nil_vs_non_nil: { NIL: EvaluationMetric; non_NIL: EvaluationMetric };
  by_challenge: EvaluationSlice[];
  by_semantic_type: EvaluationSlice[];
  by_provenance: EvaluationSlice[];
  confidence: { available: false; reason: string };
  group_metrics: {
    group_count: number;
    mean_group_purity: number;
    representative_accuracy: number;
    ungated_propagation_precision: number;
    ungated_propagation_coverage: number;
    ungated_harmful_members: number;
    safe_propagation_precision: number;
    safe_propagation_coverage: number;
    safe_harmful_members: number;
  };
  comparison_with_luna: {
    total: number;
    both_correct: number;
    grasp_only_correct: number;
    luna_only_correct: number;
    both_wrong: number;
    disagreements: number;
    disagreement_errors: number;
    agreement_errors: number;
    shared_same_wrong: number;
  };
  repeated_error_patterns: Array<Record<string, unknown>>;
  simulated_verification: {
    budget: number;
    policies: Record<string, GraspPolicyResult>;
  };
};

export type EvaluationDrilldownItem = {
  target_id: string;
  table_id: string;
  row_index: number;
  column_index: number;
  column_name: string;
  raw_value: string;
  status: string;
  predicted_entity_uri?: string | null;
  predicted_entity_label?: string | null;
  official_label: string;
  label_state: string;
  correct: boolean;
  model_confidence?: number | null;
  confidence_decile: number;
  annotation_source?: string | null;
  propagation_status?: string | null;
  group_id?: string | null;
  group_size?: number | null;
  is_representative?: boolean | null;
  requires_review?: boolean | null;
  inferred_semantic_type: string;
  challenge_tags: string[];
  luna_predicted_entity_uri?: string | null;
  luna_predicted_entity_label?: string | null;
  luna_correct?: boolean | null;
  system_disagreement?: boolean | null;
  safe_to_propagate?: boolean | null;
  safe_member_count?: number | null;
  excluded_member_count?: number | null;
  safety_reasons?: string | null;
};

export type CorpusTableSummary = {
  table_id: string;
  display_name: string;
  caption: string;
  row_count: number;
  column_count: number;
  cea_target_count: number;
  cta_target_count: number;
  challenge_tags: string[];
  predicted_count: number;
  failed_count: number;
  unresolved_count?: number;
  annotation_status: "pending" | "in_progress" | "predicted" | "failed" | "needs_review";
};

export type CorpusColumn = {
  table_id: string;
  column_id: string;
  column_index: number;
  source_name: string;
  display_name: string;
  primitive_type: string;
  is_cea_target: boolean;
  is_cta_target: boolean;
};

export type CorpusTableDetail = CorpusTableSummary & {
  challenge_metadata: Record<string, unknown>;
  columns: CorpusColumn[];
};

export type CorpusRow = {
  row_id: string;
  row_index: number;
  values: string[];
};

export type CorpusCorrection = {
  id: string;
  dataset_id: string;
  table_id: string;
  target_id: string;
  row_index: number;
  column_index: number;
  action: "correction" | "undo";
  status: "preview" | "applied";
  expected_version: number;
  previous_label: Entity;
  proposed_label: Entity;
  evidence?: Record<string, unknown>;
  created_at?: string;
  requires_approval?: boolean;
  impact?: {
    scope: "selected_target" | "annotation_group";
    group_id?: string | null;
    targets: number;
    tables: number;
    propagated: number;
    sample_targets: string[];
  };
  applied_at?: string | null;
  undone_at?: string | null;
};

export type CorpusPrediction = {
  target_id: string;
  table_id: string;
  row_index: number;
  column_index: number;
  raw_value: string;
  status: "predicted" | "unresolved" | "failed";
  predicted_entity_uri?: string | null;
  predicted_entity_label?: string | null;
  effective_entity_uri?: string | null;
  effective_entity_label?: string | null;
  kg_source?: string | null;
  model_confidence?: number | null;
  uncertainty?: "low" | "medium" | "high" | null;
  explanation?: string | null;
  evidence: string;
  conflicting_evidence: string;
  alternatives: string;
  requires_review: boolean;
  model_identifier: string;
  prompt_version: string;
  prompt_hash: string;
  predicted_at: string;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  cost: number;
  response_id?: string | null;
  error?: string | null;
  annotation_source?: "candidate_ranker" | "candidate_ranker_nil" | "sol" | "luna" | "propagated" | "adfr_grasp_published";
  baseline_source?: "luna_ranker" | "adfr_grasp_published" | "disagreement";
  candidate_list?: string;
  group_id?: string | null;
  group_size?: number | null;
  representative_target_id?: string | null;
  is_representative?: boolean | null;
  propagation_status?: "representative" | "direct" | "propagated" | "propagated_exact_context" | "exception" | null;
  propagation_confidence?: number | null;
  expected_blast_radius?: number | null;
  verification_status?: string | null;
  decision_cache_key?: string | null;
  embedding_model?: string | null;
  embedding_tokens?: number | null;
  embedding_cost?: number | null;
  annotation_version: number;
  review_status: "unreviewed" | "human_verified" | "human_corrected";
  correction?: CorpusCorrection;
  safe_to_propagate?: boolean | null;
  safe_member_count?: number | null;
  excluded_member_count?: number | null;
  safety_reasons?: string | null;
  comparison_entity_uri?: string | null;
  comparison_entity_label?: string | null;
  comparison_model_identifier?: string | null;
  comparison_group_id?: string | null;
  comparison_group_size?: number | null;
  comparison_safe_to_propagate?: boolean | null;
  comparison_safe_member_count?: number | null;
  comparison_excluded_member_count?: number | null;
  comparison_safety_reasons?: string | null;
  annotator_disagreement?: boolean | null;
};
