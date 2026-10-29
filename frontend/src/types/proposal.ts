/** Backend boundary proposals, inference nodes and teaching (View 4). */
import type { BoundaryCorrection } from "./boundary";
import type { AnnotationCase } from "./workspace";

export type BoundaryProposalSuggestion = {
  case_id: string;
  suggestion: "likely_include" | "likely_exclude" | "unresolved";
  positive_similarity?: number | null;
  negative_similarity?: number | null;
  margin?: number | null;
  reason: string;
  similarity_components: Record<string, number>;
};

export type BoundaryTeachingWitness = {
  teaching_case_id: string;
  path_case_ids: string[];
  connection_strength: number;
  first_hop_channels: Record<string, number | null>;
  leading_channels: string[];
};

export type BoundaryInferenceNode = {
  case_id: string;
  suggestion: BoundaryProposalSuggestion["suggestion"];
  teaching_role: "supporting" | "counterexample" | "none";
  include_support: number;
  exclude_support: number;
  support_balance: number;
  evidence_mass: number;
  positive_connection: number;
  negative_connection: number;
  eligible: boolean;
  reason_code: string;
  reason: string;
  positive_local_consistency?: number | null;
  negative_local_consistency?: number | null;
  neighbor_count?: number | null;
  supporting_witness?: BoundaryTeachingWitness | null;
  counterexample_witness?: BoundaryTeachingWitness | null;
};

export type BoundaryInference = {
  result_key: string;
  model_version: string;
  graph_key: string;
  representation_key: string;
  feature_version: string;
  encoder_version: string;
  graph_configuration: Record<string, unknown>;
  parameters: Record<string, unknown>;
  repair_action: string;
  proposed_correction: BoundaryCorrection | null;
  population_ids: string[];
  positive_example_ids: string[];
  counterexample_ids: string[];
  conditions: Record<string, unknown>[];
  evidence_state: "no_teaching" | "supporting_only" | "counterexample_only" | "two_sided";
  nodes: BoundaryInferenceNode[];
  counts: Record<BoundaryProposalSuggestion["suggestion"], number>;
  converged: boolean;
  iterations: number;
  maximum_update: number;
  runtime_ms: number;
  inspection_version?: string | null;
  inspection_runtime_ms?: number | null;
  inspection_cases?: AnnotationCase[];
};

export type BoundaryProposal = {
  id: string;
  region_id: string;
  boundary_id?: string | null;
  boundary_version?: number | null;
  working_state_fingerprint: string;
  repair_action: string;
  suggestions: BoundaryProposalSuggestion[];
  inference?: BoundaryInference | null;
  generated_from_positive_examples: string[];
  generated_from_counterexamples: string[];
  conditions_used: Record<string, unknown>[];
  algorithm_version: string;
  parameters: Record<string, unknown>;
  generated_at: string;
};

export type BoundaryQueryCase = {
  case_id: string;
  suggestion: BoundaryProposalSuggestion["suggestion"];
  score: number;
  components: Record<string, number>;
  reason: string;
  explanations: string[];
};

export type TeachNextResponse = {
  base_result_key: string;
  graph_key: string;
  query_version: string;
  configuration: Record<string, number>;
  recommendation: BoundaryQueryCase | null;
  rankings: BoundaryQueryCase[];
  authorized_fallback: boolean;
  excluded_counts: Record<string, number>;
  message: string;
  runtime_ms: number;
};

export type TeachingAlternative = {
  result_key: string;
  counts: BoundaryInference["counts"];
  transition_counts: BoundaryInference["counts"];
  remaining_unresolved: number;
  proposals_changed: number;
  changed_case_ids: string[];
  inference_ms: number;
};

export type TeachingPreviewResponse = {
  base_result_key: string;
  graph_key: string;
  case_id: string;
  supporting: TeachingAlternative;
  counterexample: TeachingAlternative;
  material_change_definition: string;
  runtime_ms: number;
};
