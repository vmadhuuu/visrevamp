/** Datasets, tables, annotations, entities, candidates and provenance. */
export type Dataset = {
  id: string;
  name: string;
  version: string;
  source: string;
  metadata?: Record<string, unknown>;
};
export type TableSummary = {
  id: string;
  dataset_id: string;
  display_name: string;
  row_count: number;
  column_count: number;
  current_version: number;
};
export type Column = {
  id: string;
  source_name: string;
  display_name: string;
  position: number;
  primitive_type: string;
};
export type TableDetail = TableSummary & { columns: Column[] };
export type RecordProjectionNeighbor = { row_id: string; similarity: number };
export type RecordProjectionPoint = {
  row_id: string;
  x: number;
  y: number;
  cluster_id?: string | null;
  nearest_neighbors: RecordProjectionNeighbor[];
  is_representative: boolean;
  representative_reason?: string | null;
};
export type RecordProjection = {
  projection_type: "umap";
  layout_method: "umap" | "small-sample-deterministic" | "empty";
  projection_version: string;
  feature_source: string;
  metric: "cosine";
  random_state: number;
  row_count: number;
  source_row_count: number;
  truncated: boolean;
  parameters?: {
    n_neighbors: number;
    min_dist: number;
    cluster_method: string;
    cluster_eps: number;
  };
  points: RecordProjectionPoint[];
};
export type Annotation = {
  id: string;
  annotation_run_id?: string;
  annotation_task_id?: string;
  table_id: string;
  target_type: "cell" | "column";
  row_id?: string;
  cell_id?: string;
  column_id: string;
  task_type: "CEA" | "CTA";
  label_uri: string;
  label_text: string;
  kg_source: string;
  model_score: number;
  uncertainty_category: string;
  status: string;
  alternatives: Entity[];
  evidence: Record<string, unknown>;
  conflicting_evidence: Record<string, unknown>[];
  requires_review: boolean;
  prompt_version?: string;
  model_identifier?: string;
  annotation_version: number;
};
export type AnnotationRun = {
  id: string;
  dataset_id: string;
  table_id?: string;
  provider: string;
  requested_model: string;
  returned_model_identifier?: string;
  execution_mode: "sync" | "batch";
  batch_id?: string;
  prompt_version: string;
  reasoning_effort: string;
  status: string;
  total_tables: number;
  completed_tables: number;
  total_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  input_tokens: number;
  cached_input_tokens: number;
  output_tokens: number;
  estimated_cost?: number;
  llm_requests_avoided: number;
  created_at: string;
  started_at?: string;
  submitted_at?: string;
  completed_at?: string;
  error_summary?: string;
};
export type AnnotationTask = {
  id: string;
  annotation_run_id: string;
  table_id: string;
  task_type: "CEA" | "CTA";
  target_column_id: string;
  target_cell_ids: string[];
  target_row_ids: string[];
  status: string;
  retry_count: number;
  error?: string;
  prompt_version: string;
  completed_at?: string;
};
export type Entity = {
  uri: string;
  text: string;
  label?: string;
  description?: string;
  kg_source: string;
  types?: string[];
  model_score?: number;
};
export type AnnotationEvidenceItem = {
  kind: string;
  reference: string;
  explanation: string;
  polarity: "supporting" | "conflicting";
};
export type AnnotationEvidenceView = {
  supporting: AnnotationEvidenceItem[];
  conflicting: AnnotationEvidenceItem[];
  rationale?: string;
  source?: string;
  unavailable: string[];
};
export type Candidate = {
  id: string;
  target_annotation_id: string;
  raw_value: string;
  row_context: Record<string, unknown>;
  current_label: { uri: string; text: string };
  proposed_label: Entity;
  propagation_score: number;
  category: "recommended" | "review" | "excluded";
  supporting_evidence: Evidence[];
  conflicting_evidence: Evidence[];
  missing_evidence: string[];
  contributions: Record<string, number>;
  explanation: string;
  hard_exclusion_reason?: string | null;
  representative_group_id: string;
  user_decision: "pending" | "accept" | "reject" | "exception";
  applied: boolean;
};
export type Evidence = { type: string; label: string; strength: number };
export type PropagationRun = {
  id: string;
  correction_id: string;
  strategy_name: string;
  strategy_version: string;
  table_id: string;
  table_version: number;
  candidate_counts: Record<"recommended" | "review" | "excluded", number>;
  latency_metrics: Record<string, number>;
  truncated: boolean;
  status: string;
  candidates: Candidate[];
};
export type Provenance = {
  id: string;
  event_type: string;
  actor: string;
  timestamp: string;
  input_modality?: string;
  correction_id?: string;
  strategy_version?: string;
  latency_ms?: number;
  metadata: Record<string, unknown>;
};

export type RuntimeEntity = {
  entity_id: string;
  uri?: string | null;
  label?: string | null;
  kg_source: string;
  /** Filled from the local Wikidata label store when the link was stored as a bare ID. */
  description?: string | null;
};

export type RuntimeCandidate = RuntimeEntity & {
  aliases: string[];
  description?: string | null;
  types: string[];
  evidence: Record<string, unknown>;
};
