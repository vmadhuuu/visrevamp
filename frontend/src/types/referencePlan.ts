/**
 * Reference-aware repair planner contracts (backend/app/reference_planner/schemas.py, API
 * /api/reference-plans). The governance UI (src/governance) reads cases through these types and
 * nothing dataset-specific: references are optional, AI predictions may be the only source.
 */

/** An annotation target. `missing` describes a target the KB lacks; it never carries an id. */
export type PlanLabel =
  | { kind: "entity"; id: string; title?: string | null; description?: string | null }
  | { kind: "nil"; id?: null; title?: string | null; description?: string | null }
  | { kind: "missing"; id?: null; title?: string | null; description?: string | null };

export type PlanPrediction = {
  source: string;
  label: PlanLabel;
  score: number | null;
  margin: number | null;
  candidates: Array<{ label: PlanLabel; score: number }>;
  provenance: Record<string, unknown>;
};

/** How many anonymous annotators marked a span with a label (who chose what is not published). */
export type AnnotatorVote = { label: PlanLabel; annotators: number; surface: string; start?: number | null; end?: number | null };

/** Anonymous multi-annotator evidence for one mention; `disagreement` describes the split, not who is right. */
export type AnnotatorPanel = {
  size: number;
  votes: AnnotatorVote[];
  marked_by: number;
  disagreement: "none" | "entity" | "boundary" | "detection" | "mixed";
};

/** Where a table occurrence sits in its real source table (backend schemas.TableCell). */
export type PlanTableCell = {
  table_id: string;
  row_index: number;
  column_index: number;
  /** The source's own headers; empty where the source does not verify one (never "colN"). */
  headers: string[];
  caption: string;
  /** A window of the table's rows; the occurrence's row is at `target_row_offset`. */
  rows: string[][];
  target_row_offset: number;
  provenance: Record<string, unknown>;
};

export type PlanOccurrence = {
  id: string;
  document_id: string;
  document_title: string;
  surface: string;
  context: { left?: string; right?: string };
  features: Record<string, string>;
  /** Labels from each human reference the dataset has (possibly none, possibly not every mention). */
  references: Record<string, PlanLabel>;
  predictions: PlanPrediction[];
  panel?: AnnotatorPanel;
  /** Table occurrences only: the cell in its real table (text occurrences carry `context` instead). */
  cell?: PlanTableCell;
};

export type ReferenceUsage = {
  reference: string;
  entity_id: string;
  title: string;
  counted_over: string;
  linked_mentions: number;
};

export type PlanCase = {
  id: string;
  title: string;
  description: string;
  /** The source container of every occurrence; absent means "text". */
  medium?: "text" | "table";
  working_reference: string;
  references: Record<string, string>;
  occurrences: PlanOccurrence[];
  reference_usage: ReferenceUsage[];
  provenance: Record<string, unknown>;
};

export type PlanCaseSummary = Pick<PlanCase, "id" | "title" | "description" | "working_reference" | "references" | "medium"> & {
  occurrence_count: number;
  document_count: number;
  /** The dataset (corpus) this repair opportunity belongs to. */
  dataset_id?: string | null;
  prediction_sources?: string[];
  /** Mentions where a reference or AI prediction disagrees with the working annotation. */
  disputed_count?: number;
  /** Mentions whose annotator panel was not unanimous (mention, span or entity). */
  annotator_split_count?: number;
  /** The same splits by kind (entity, boundary, detection, mixed). */
  annotator_splits?: Partial<Record<"entity" | "boundary" | "detection" | "mixed", number>>;
  /** Saved, active reference decisions: the item's review status (nothing is applied). */
  decision_count?: number;
};

/** One review mention on View 1's context map: placed by its text alone; evidence drawn on top. */
export type ContextMapPoint = {
  id: string;
  case_id: string;
  x: number;
  y: number;
  /** Some reference or AI prediction disagrees with the annotation under review. */
  disputed: boolean;
  /** The annotator panel's split, when the dataset has one and it was not unanimous. */
  split: "entity" | "boundary" | "detection" | "mixed" | null;
  /** Distinct targets proposed by all sources (the annotation under review included). */
  targets: number;
};

/** A text dataset's label-blind context map (MiniLM sentence embeddings, UMAP), precomputed offline. */
export type ContextMap = {
  dataset_id: string;
  available: boolean;
  reason?: string;
  encoder_version?: string;
  projection_version?: string;
  corpus_source?: string;
  corpus_count?: number;
  evaluation?: Record<string, number | null>;
  /** Every corpus mention's position (density background), in [0, 1]. */
  corpus?: { xs: number[]; ys: number[] };
  review?: ContextMapPoint[];
};

/** A corpus the planner's cases come from; references and AI sources are versions of it, not datasets. */
export type PlanDataset = {
  id: string;
  name: string;
  modality: "text" | "table";
  task: string;
  /** Sources withheld from review as evaluation gold (named only; their labels never reach the client). */
  evaluation_withheld?: string[];
  split: string;
  status: "integrated" | "prototype";
  status_note: string;
  annotation_versions: Array<{ source: string; kind: "reference" | "prediction"; label: string; description: string }>;
  /** Anonymous annotator panel the dataset publishes, if any. */
  annotator_panel?: { size: number; description: string } | null;
  cases: string[];
};

export type PlanCondition = {
  /** `feature` reads `PlanOccurrence.features[key]`: any label-free grouping a dataset provides. */
  field: "context" | "document_title" | "surface" | "ner" | "feature";
  key?: string;
  op: "contains" | "not_contains" | "equals";
  value: string;
};

/** Precedence: annotation > document > subgroup = similar > corpus. */
export type PlanScope = {
  kind: "annotation" | "document" | "subgroup" | "similar" | "corpus";
  occurrence_ids?: string[];
  document_ids?: string[];
  conditions?: PlanCondition[];
  positive_ids?: string[];
  counterexample_ids?: string[];
  threshold?: number;
  /** Required for every scope except `annotation`, unless `cross_surface`. */
  surface?: string | null;
  cross_surface?: boolean;
  /** Required for `corpus` and `cross_surface`. */
  justification?: string | null;
};

export type DecisionKind =
  | "select_reference"
  | "nil_policy"
  | "explicit_label"
  | "confirm_current"
  | "defer"
  | "forbid_label";

export type DecisionDraft = {
  kind: DecisionKind;
  scope: PlanScope;
  reference?: string | null;
  nil_policy?: "keep_nil" | "link_from_sources" | null;
  sources?: string[];
  label?: PlanLabel | null;
  exclude_ids?: string[];
  rationale: string;
  actor?: string;
};

export type ReferenceDecision = DecisionDraft & {
  id: string;
  version: number;
  status: "active" | "retracted";
  created_at: string | null;
};

export type DecisionVersion = {
  decision_id: string;
  version: number;
  action: "created" | "revised" | "reverted" | "retracted";
  status: "active" | "retracted";
  actor: string;
  reason: string;
  based_on_version: number | null;
  created_at: string;
  decision: DecisionDraft;
};

export type OutcomeStatus = "changed" | "retained" | "blocked" | "conflicting" | "unresolved";

export type PlanBlock = {
  decision_id: string;
  would_assign: PlanLabel;
  by: "exclusion" | "counterexample" | "more_specific_decision" | "constraint" | "deferral";
  detail: string;
};

export type PlanOutcome = {
  occurrence_id: string;
  status: OutcomeStatus;
  /** The working annotation under repair (the case's working reference), not an AI prediction. */
  current: PlanLabel;
  proposed: PlanLabel | null;
  reason: string;
  decided_by: string[];
  /** Decisions at the winning level that disagree, or that a constraint of equal or broader scope forbids. */
  conflicting: Array<{ decision_id: string; proposed: PlanLabel | null; reason: string; contradicted_by?: string[] }>;
  blocked: PlanBlock[];
  /** Sources (references and predictions) whose label differs from the current one. */
  dispute: Record<string, PlanLabel>;
};

export type RepairPlan = {
  case_id: string;
  /** Active decision id → version the plan was computed from. */
  decisions: Record<string, number>;
  counts: Record<OutcomeStatus, number>;
  outcomes: PlanOutcome[];
  /** Decision id → mentions its scope holds: prescribing (`in`), excluded, stopped by a counterexample. */
  reach: Record<string, { in: number; excluded: number; stopped: number }>;
  /**
   * Decision id → the exact occurrence ids behind `reach` (applicability: where the decision's scope
   * holds, not what it changed). Absent from planners that predate it; never inferred from outcomes.
   */
  scope_members?: Record<string, { in: string[]; excluded: string[]; stopped: string[] }>;
  warnings: string[];
  fingerprint: string;
  committed: false;
};

export type PlanPreviewRequest = {
  draft_decisions: DecisionDraft[];
  include_saved?: boolean;
  without_saved_ids?: string[];
};

/** EXPERIMENTAL decision-sensitive verification (POST /experimental/cases/{id}/verification-questions). */
export type VerificationAnswer = {
  id: string;
  label: string;
  /** How View 3's form would change; null keeps the draft as it is. */
  amendment: import("../governance/context").DraftAmendment | null;
  /** Occurrences whose outcome differs from the proposed plan under this answer. */
  changes: string[];
  counts: Record<OutcomeStatus, number> | null;
};
export type VerificationQuestion = {
  id: string;
  kind: "scope" | "exception" | "conflict";
  prompt: string;
  reasons: string[];
  /** A mention the answer changes, then a changed mention it leaves alone (contrast). */
  examples: string[];
  divergence: number;
  score: number;
  affected: string[];
  answers: VerificationAnswer[];
};
export type VerificationResult = { experimental: true; anchor_id: string; base_counts: Record<OutcomeStatus, number>; questions: VerificationQuestion[]; considered: number };
