/** Saved repair boundaries, versions, interaction events and coordination. */
import type { Annotation } from "./core";

export type BoundaryStatus =
  | "draft"
  | "previewed"
  | "approved"
  | "restricted"
  | "rejected"
  | "deferred"
  | "executed"
  | "undone";

export type BoundaryMembership = {
  undecided?: string[];
  included: string[];
  excluded: string[];
  ambiguous: string[];
  deferred: string[];
};

export type BoundaryProvenance = {
  id: string;
  boundary_id: string;
  boundary_version: number;
  event_type: "created" | "revised" | "state_transition";
  actor: string;
  timestamp: string;
  before_state?: Record<string, unknown> | null;
  after_state: Record<string, unknown>;
  reason?: string | null;
  metadata: Record<string, unknown>;
};

export type BoundaryCorrection = {
  target_case_id: string;
  task_type: "CEA" | "CTA" | "CPA";
  surface_value: string;
  decision: "keep" | "replace" | "nil";
  current_entity?: Record<string, unknown> | null;
  proposed_entity: Record<string, unknown>;
  selection_source: "current" | "candidate" | "search" | "nil";
};

export type RepairBoundary = {
  state_semantics_version?: 1 | 2;
  id: string;
  source_risk_region_id: string;
  natural_language_intent: string;
  proposed_correction?: BoundaryCorrection | null;
  positive_example_ids: string[];
  counterexample_ids: string[];
  explicitly_included_ids: string[];
  explicitly_excluded_ids: string[];
  deferred_ids: string[];
  explicitly_deferred_ids: string[];
  membership: BoundaryMembership;
  contextual_conditions: Record<string, unknown>[];
  boundary_version: number;
  created_at: string;
  updated_at: string;
  status: BoundaryStatus;
  provenance_events: BoundaryProvenance[];
};

export type BoundaryMembershipDecision = "included" | "excluded" | "deferred" | "undecided";

export type BoundaryTeachingLabel = "positive_example" | "counterexample" | null;

export type BoundaryInteractionType =
  | "contextual_scope_changed"
  | "suspicious_region_opened"
  | "repair_opportunity_opened"
  | "repair_opportunity_selected"
  | "case_inspected"
  | "case_membership_changed"
  | "positive_example_marked"
  | "positive_example_unmarked"
  | "counterexample_marked"
  | "counterexample_unmarked"
  | "bulk_membership_changed"
  | "filter_sort_changed"
  | "undo"
  | "working_boundary_reverted"
  | "boundary_version_saved"
  | "pattern_focused"
  | "pattern_unfocused"
  | "representative_inspected"
  | "case_selected"
  | "multi_selection_created"
  | "boundary_analytics_filter_selected"
  | "pattern_cases_selected"
  | "dataset_selected"
  | "suspicious_region_selected"
  | "real_pattern_focused"
  | "grouping_evidence_opened"
  | "repair_action_selected"
  | "entity_correction_selected"
  | "entity_correction_deferred"
  | "entity_search_requested"
  | "entity_search_results_viewed"
  | "boundary_proposal_requested"
  | "boundary_proposal_generated"
  | "proposal_case_accepted"
  | "proposal_case_rejected"
  | "proposal_bulk_accepted"
  | "proposal_regenerated";

export type BoundaryInteractionEvent = {
  id?: string;
  event_type: BoundaryInteractionType;
  region_id: string;
  boundary_id?: string | null;
  boundary_version?: number | null;
  case_id?: string | null;
  previous_state?: Record<string, unknown> | null;
  new_state?: Record<string, unknown> | null;
  actor?: string;
  timestamp: string;
  received_at?: string;
  metadata?: Record<string, unknown>;
};

export type CoordinationSource =
  | "table"
  | "cluster"
  | "representative"
  | "evidence"
  | "propagation";

export type CoordinatedFocus = {
  source: CoordinationSource;
  label: string;
  rowIds: string[];
  annotationIds?: string[];
  columnId?: string;
};

export type ReviewPrioritySignals = {
  needsReview: boolean;
  uncertainty: "high" | "medium" | "low" | "unknown";
  alternativeCount: number;
  conflictCount: number;
  exactValueMatches: number;
  isReviewed: boolean;
};

export type ReviewQueueItem = {
  annotation: Annotation;
  row?: Record<string, unknown>;
  rowLabel: string;
  columnLabel: string;
  currentLabel: string;
  reason: string;
  supportingDetail: string;
  stateLabel: "Review suggested" | "Human accepted" | "Human revised" | "AI annotation";
  signals: ReviewPrioritySignals;
  priority: number;
};
