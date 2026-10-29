from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

RUNTIME_FORBIDDEN_FIELDS = {
    "accepted_uris",
    "correctness",
    "correct",
    "luna_correct",
    "initial_correct",
    "learned_risk_score",
    "label_state",
    "gold_decision",
    "boundary_error_count",
    "repairable_boundary_error_count",
    "harmful_transfer_count",
    "final_correctness",
    "gold",
    "gold_entity",
    "gold_label",
    "gold_nil",
    "gold_nil_status",
    "oracle_decision",
    "oracle_scope",
    "ground_truth",
    "official_label",
    "original_correctness",
    "repair_correctness",
    "retrospective_outcome",
}


def _assert_label_blind(value: Any, path: str = "runtime") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).casefold().replace("-", "_").replace(" ", "_")
            if normalized in RUNTIME_FORBIDDEN_FIELDS:
                raise ValueError(f"Evaluation-only field is forbidden at {path}.{key}")
            _assert_label_blind(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _assert_label_blind(child, f"{path}[{index}]")


class RuntimeOnlyModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def reject_evaluation_only_fields(cls, value: Any) -> Any:
        _assert_label_blind(value)
        return value


class Label(BaseModel):
    uri: str
    text: str
    kg_source: str = "Wikidata"


class Scope(BaseModel):
    table_ids: list[str] = Field(default_factory=list)
    column_ids: list[str] = Field(default_factory=list)
    conditions: list[dict[str, Any]] = Field(default_factory=list)
    exclude_row_ids: list[str] = Field(default_factory=list)


class CorrectionPreviewRequest(BaseModel):
    target_annotation_id: str
    proposed_label: Label
    table_version: int
    session_id: str = "demo-session"
    modality: str = "candidate_picker"
    scope: Scope = Field(default_factory=Scope)


class CandidateDecisionRequest(BaseModel):
    decision: Literal["pending", "accept", "reject", "exception"]


class ApplyRequest(BaseModel):
    table_version: int


class RepairInstruction(BaseModel):
    instruction: str
    target_annotation_id: str | None = None


class AnnotationRunCreate(BaseModel):
    dataset: str
    table_id: str | None = None
    table_limit: int | None = Field(default=None, ge=1)
    model: str | None = None
    execution_mode: Literal["sync", "batch"] = "batch"
    reasoning_effort: Literal["none", "low", "medium"] | None = None
    force_new_run: bool = False


class AnnotationBatchSubmit(BaseModel):
    confirm_submit: bool = False


class CorpusCorrectionPreviewRequest(BaseModel):
    dataset_id: str
    table_id: str
    target_id: str
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=0)
    prediction_version: int = Field(default=1, ge=1)
    previous_label: Label
    proposed_label: Label
    evidence: dict[str, Any] = Field(default_factory=dict)
    group_id: str | None = None
    propagate: bool = False
    baseline_source: Literal["luna_ranker", "adfr_grasp_published"] = "luna_ranker"


class CorpusCorrectionApplyRequest(BaseModel):
    prediction_version: int = Field(ge=1)
    confirm_propagation: bool = False


class RuntimeEntity(RuntimeOnlyModel):
    entity_id: str
    uri: str | None = None
    label: str | None = None
    kg_source: str = "Wikidata"
    # Filled from the local entity-label store when a link arrives as a bare ID.
    description: str | None = None


class RuntimeCandidate(RuntimeEntity):
    aliases: list[str] = Field(default_factory=list)
    description: str | None = None
    types: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)


class AnnotationCase(RuntimeOnlyModel):
    annotation_id: str = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    table_id: str = Field(min_length=1)
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=0)
    surface_value: str
    current_predicted_entity: RuntimeEntity | None = None
    candidate_entities: list[RuntimeCandidate] = Field(default_factory=list)
    row_context: dict[str, Any] = Field(default_factory=dict)
    column_context: dict[str, Any] = Field(default_factory=dict)
    table_context: dict[str, Any] = Field(default_factory=dict)
    risk_signals: dict[str, Any] = Field(default_factory=dict)
    related_case_ids: list[str] = Field(default_factory=list)
    region_ids: list[str] = Field(default_factory=list)
    review_status: Literal["unreviewed", "flagged", "in_review", "reviewed", "deferred"] = (
        "unreviewed"
    )
    dataset_metadata: dict[str, Any] = Field(default_factory=dict)


class ProvisionalPatternCreate(RuntimeOnlyModel):
    pattern_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    case_ids: list[str] = Field(min_length=1)
    representative_case_ids: list[str] = Field(default_factory=list)
    grouping_evidence: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProvisionalPatternResponse(ProvisionalPatternCreate):
    region_id: str
    created_at: str
    updated_at: str


class SemanticMapPoint(RuntimeOnlyModel):
    case_id: str = Field(min_length=1)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    surface_value: str
    current_entity: RuntimeEntity | None = None
    table_id: str = Field(min_length=1)
    cluster_id: str = Field(min_length=1)
    cluster_label: str = Field(min_length=1)
    cluster_center_x: float = Field(ge=0, le=1)
    cluster_center_y: float = Field(ge=0, le=1)
    context_description: str
    common_context_terms: list[str] = Field(default_factory=list)
    is_representative: bool = False
    risk_priority: float = 0


class SemanticLandscapePoint(RuntimeOnlyModel):
    """A weighted, projected corpus cell used as input to responsive D3 hexbins."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    annotation_count: int = Field(ge=1)
    table_count: int = Field(ge=1)
    dominant_cluster_id: str = Field(min_length=1)
    cluster_counts: dict[str, int]


class SemanticLandscapeCluster(RuntimeOnlyModel):
    cluster_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    center_x: float = Field(ge=0, le=1)
    center_y: float = Field(ge=0, le=1)
    annotation_count: int = Field(ge=1)
    table_count: int = Field(ge=1)
    common_context_terms: list[str] = Field(default_factory=list)


class SemanticTargetCorpus(RuntimeOnlyModel):
    """Compact parallel arrays for the one-target-per-mark corpus map."""

    target_ids: list[str] = Field(default_factory=list)
    table_ids: list[str] = Field(default_factory=list)
    surface_values: list[str] = Field(default_factory=list)
    xs: list[float] = Field(default_factory=list)
    ys: list[float] = Field(default_factory=list)
    cluster_indices: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def parallel_arrays_have_equal_length(self) -> "SemanticTargetCorpus":
        lengths = {
            len(self.target_ids),
            len(self.table_ids),
            len(self.surface_values),
            len(self.xs),
            len(self.ys),
            len(self.cluster_indices),
        }
        if len(lengths) != 1:
            raise ValueError("Semantic target corpus arrays must have equal length")
        return self


class GlobalSemanticMapResponse(RuntimeOnlyModel):
    dataset_key: Literal["mammotab25", "toughtables", "biodivtab"]
    dataset_id: str
    dataset_name: str
    available: bool
    unavailable_reason: str | None = None
    annotation_case_count: int = Field(ge=0)
    table_count: int = Field(ge=0)
    landscape_points: list[SemanticLandscapePoint] = Field(default_factory=list)
    clusters: list[SemanticLandscapeCluster] = Field(default_factory=list)
    target_corpus: SemanticTargetCorpus | None = None
    review_case_points: list[SemanticMapPoint] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RiskRegionCreate(RuntimeOnlyModel):
    region_id: str | None = None
    dataset_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    cases: list[AnnotationCase] = Field(min_length=1)
    risk_signals: dict[str, Any] = Field(default_factory=dict)
    related_region_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    patterns: list[ProvisionalPatternCreate] = Field(default_factory=list)
    semantic_map_points: list[SemanticMapPoint] = Field(default_factory=list)


class RiskRegionResponse(RuntimeOnlyModel):
    id: str
    dataset_id: str
    name: str
    description: str | None
    case_ids: list[str]
    cases: list[AnnotationCase]
    risk_signals: dict[str, Any]
    related_region_ids: list[str]
    metadata: dict[str, Any]
    patterns: list[ProvisionalPatternResponse]
    semantic_map_points: list[SemanticMapPoint]
    created_at: str
    updated_at: str


class RealDatasetSummary(RuntimeOnlyModel):
    key: Literal["mammotab25", "toughtables", "biodivtab"]
    dataset_id: str
    name: str
    scope_label: str
    available: bool
    unavailable_reason: str | None = None
    table_count: int
    annotation_case_count: int
    annotation_types: list[Literal["CEA", "CTA", "CPA"]]
    prediction_source: str
    provenance: dict[str, Any]


class RiskRegionSummary(RuntimeOnlyModel):
    id: str
    dataset_id: str
    name: str
    description: str | None
    case_count: int
    table_count: int
    annotation_types: list[str]
    review_priority: float
    secondary_detail: str | None = None
    supporting_categories: list[str] = Field(default_factory=list)
    generator: dict[str, Any]


class ReviewEvidenceEntity(RuntimeOnlyModel):
    id: str
    label: str
    description: str | None = None


class ReviewEvidenceLink(ReviewEvidenceEntity):
    count: int = Field(ge=1)


class ReviewQueueEvidence(RuntimeOnlyModel):
    candidate_limit: int | None = Field(default=None, ge=1)
    total_count: int = Field(ge=0)
    observed_count: int = Field(ge=0)
    current_links: list[ReviewEvidenceLink]
    candidates: list[ReviewEvidenceEntity]
    nil_count: int = Field(ge=0)
    missing_prediction_count: int = Field(ge=0)
    no_candidate_count: int = Field(ge=0)


class ExploreReviewTask(RuntimeOnlyModel):
    source_risk_region_id: str
    review_task_id: str
    surface_mention: str
    review_type: Literal[
        "Ambiguous Entity", "Conflicting Recurring Link", "Missing Candidate / NIL"
    ]
    occurrence_count: int
    table_count: int
    priority_score: float
    priority_components: dict[str, float]
    why_surfaced: str
    review_evidence: ReviewQueueEvidence
    readiness: Literal["not_assessed", "repair_ready", "not_repair_ready"]
    context_preview: list[dict[str, Any]] = Field(default_factory=list)


class ReviewExplorationResponse(RuntimeOnlyModel):
    scope: Literal["eligible_mentions", "available_tasks"]
    scope_description: str
    tasks: list[ExploreReviewTask]


class RepairOpportunityResponse(RuntimeOnlyModel):
    id: str
    source_risk_region_id: str
    dataset_id: str
    title: str
    problem_statement: str
    proposed_repair_action: str
    assessment_prompt: str
    readiness: Literal["repair_ready", "not_repair_ready"]
    readiness_reasons: list[str]
    evidence_summary: dict[str, Any]
    review_evidence: ReviewQueueEvidence
    metadata: dict[str, Any]
    case_count: int
    table_count: int
    annotation_types: list[str]
    pattern_count: int
    review_priority: float
    review_task_id: str
    surface_mention: str
    review_type: Literal[
        "Ambiguous Entity",
        "Conflicting Recurring Link",
        "Missing Candidate / NIL",
    ]
    case_ids: list[str]
    table_ids: list[str]
    occurrence_count: int
    context_group_count: int
    priority_score: float
    priority_components: dict[str, float]
    why_surfaced: str
    created_at: str
    updated_at: str


BoundarySuggestion = Literal["likely_include", "likely_exclude", "unresolved"]


class BoundaryCorrection(RuntimeOnlyModel):
    target_case_id: str = Field(min_length=1)
    task_type: Literal["CEA", "CTA", "CPA"]
    surface_value: str
    decision: Literal["keep", "replace", "nil"]
    current_entity: dict[str, Any] | None = None
    proposed_entity: dict[str, Any]
    selection_source: Literal["current", "candidate", "search", "nil"]


class BoundaryTeachingWitness(RuntimeOnlyModel):
    """A strongest graph connection, not an attribution of all propagated support."""

    teaching_case_id: str
    path_case_ids: list[str]
    connection_strength: float = Field(ge=0, le=1)
    first_hop_channels: dict[str, float | None] = Field(default_factory=dict)
    leading_channels: list[str] = Field(default_factory=list)


class BoundaryInferenceNode(RuntimeOnlyModel):
    case_id: str
    suggestion: BoundarySuggestion
    teaching_role: Literal["supporting", "counterexample", "none"]
    include_support: float = Field(ge=0, le=1)
    exclude_support: float = Field(ge=0, le=1)
    support_balance: float = Field(ge=-1, le=1)
    evidence_mass: float = Field(ge=0, le=1.000001)
    positive_connection: float = Field(ge=0, le=1)
    negative_connection: float = Field(ge=0, le=1)
    eligible: bool
    reason_code: str
    reason: str
    positive_local_consistency: float | None = Field(default=None, ge=0, le=1)
    negative_local_consistency: float | None = Field(default=None, ge=0, le=1)
    neighbor_count: int | None = Field(default=None, ge=0)
    legacy_positive_similarity: float | None = None
    legacy_negative_similarity: float | None = None
    legacy_margin: float | None = None
    margin_gate: Literal["not_used", "passed", "vetoed", "fixed_teaching"] = "not_used"
    supporting_witness: BoundaryTeachingWitness | None = None
    counterexample_witness: BoundaryTeachingWitness | None = None


class BoundaryInference(RuntimeOnlyModel):
    result_key: str
    model_version: str
    graph_key: str
    representation_key: str
    feature_version: str
    encoder_version: str
    graph_configuration: dict[str, Any]
    parameters: dict[str, Any]
    repair_action: str
    proposed_correction: BoundaryCorrection | None = None
    population_ids: list[str]
    positive_example_ids: list[str]
    counterexample_ids: list[str]
    conditions: list[dict[str, Any]]
    evidence_state: Literal["no_teaching", "supporting_only", "counterexample_only", "two_sided"]
    nodes: list[BoundaryInferenceNode]
    counts: dict[BoundarySuggestion, int]
    converged: bool
    iterations: int
    maximum_update: float
    runtime_ms: float
    inspection_version: str | None = None
    inspection_runtime_ms: float | None = Field(default=None, ge=0)
    inspection_cases: list[AnnotationCase] = Field(default_factory=list)


class BoundaryProposalRequest(RuntimeOnlyModel):
    region_id: str
    seed_annotation_id: str
    boundary_id: str | None = None
    boundary_version: int | None = Field(default=None, ge=1)
    repair_action: str = Field(min_length=1)
    proposed_correction: BoundaryCorrection | None = None
    positive_example_ids: list[str] = Field(default_factory=list)
    counterexample_ids: list[str] = Field(default_factory=list)
    contextual_conditions: list[dict[str, Any]] = Field(default_factory=list)


class BoundaryProposalSuggestion(RuntimeOnlyModel):
    case_id: str
    suggestion: BoundarySuggestion
    positive_similarity: float | None
    negative_similarity: float | None
    margin: float | None
    reason: str
    similarity_components: dict[str, float] = Field(default_factory=dict)


class BoundaryProposalResponse(RuntimeOnlyModel):
    id: str
    region_id: str
    boundary_id: str | None
    boundary_version: int | None
    working_state_fingerprint: str
    repair_action: str
    suggestions: list[BoundaryProposalSuggestion]
    generated_from_positive_examples: list[str]
    generated_from_counterexamples: list[str]
    conditions_used: list[dict[str, Any]]
    algorithm_version: str
    parameters: dict[str, Any]
    generated_at: str
    inference: BoundaryInference | None = None


class TeachNextRequest(RuntimeOnlyModel):
    proposal_id: str
    explicitly_included_ids: list[str] = Field(default_factory=list)
    explicitly_excluded_ids: list[str] = Field(default_factory=list)
    deferred_ids: list[str] = Field(default_factory=list)


class TeachingPreviewRequest(RuntimeOnlyModel):
    proposal_id: str
    case_id: str


class BoundaryQueryComponents(RuntimeOnlyModel):
    uncertainty: float
    weak_evidence: float
    conflict: float
    influence: float
    influence_raw: float
    representativeness: float
    diversity: float
    weighted_degree: float
    unresolved_neighbors: int
    neighbor_count: int
    state_discount: float


class BoundaryQueryCase(RuntimeOnlyModel):
    case_id: str
    suggestion: BoundarySuggestion
    score: float
    components: BoundaryQueryComponents
    reason: str
    explanations: list[str]


class TeachNextResponse(RuntimeOnlyModel):
    base_result_key: str
    graph_key: str
    query_version: str
    configuration: dict[str, Any]
    recommendation: BoundaryQueryCase | None
    rankings: list[BoundaryQueryCase]
    authorized_fallback: bool
    excluded_counts: dict[str, int]
    message: str
    runtime_ms: float


class TeachingAlternative(RuntimeOnlyModel):
    result_key: str
    counts: dict[BoundarySuggestion, int]
    transition_counts: dict[BoundarySuggestion, int]
    remaining_unresolved: int
    proposals_changed: int
    changed_case_ids: list[str]
    inference_ms: float


class TeachingPreviewResponse(RuntimeOnlyModel):
    base_result_key: str
    graph_key: str
    case_id: str
    supporting: TeachingAlternative
    counterexample: TeachingAlternative
    material_change_definition: str
    runtime_ms: float


EstimationBasis = Literal["computed", "estimated", "unavailable"]


class ConsequenceMetric(RuntimeOnlyModel):
    value: int | float | None
    basis: EstimationBasis


class ConsequenceCoverage(RuntimeOnlyModel):
    count: ConsequenceMetric
    fraction: ConsequenceMetric


class ConsequenceSimilaritySpread(RuntimeOnlyModel):
    minimum: ConsequenceMetric
    median: ConsequenceMetric
    maximum: ConsequenceMetric


class ConsequenceProjectionResponse(RuntimeOnlyModel):
    would_change: ConsequenceMetric
    exceptions: ConsequenceMetric
    explicitly_deferred: ConsequenceMetric
    unreviewed: ConsequenceMetric
    unchanged: ConsequenceMetric
    divergent_label: ConsequenceMetric
    nil_mismatch: ConsequenceMetric
    annotator_disagree: ConsequenceMetric
    similarity_spread: ConsequenceSimilaritySpread
    trusted_coverage_current: ConsequenceCoverage
    trusted_coverage_projected: ConsequenceCoverage
    trusted_coverage_corpus_current: ConsequenceCoverage
    trusted_coverage_corpus_projected: ConsequenceCoverage
    verification_calls: ConsequenceMetric
    compute_cost: ConsequenceMetric
    computation_cost_method: str
    population: dict[str, Any]
    would_change_annotation_ids: list[str]
    unchanged_annotation_ids: list[str]
    exception_annotation_ids: list[str]
    explicitly_deferred_annotation_ids: list[str]
    unreviewed_annotation_ids: list[str]
    divergent_label_annotation_ids: list[str]
    nil_mismatch_annotation_ids: list[str]
    annotator_disagree_annotation_ids: list[str]


BoundaryStatus = Literal[
    "draft",
    "previewed",
    "approved",
    "restricted",
    "rejected",
    "deferred",
    "executed",
    "undone",
]


class ConsequenceProjectionRequest(RuntimeOnlyModel):
    dataset_key: str
    region_id: str
    seed_annotation_id: str
    proposed_correction: BoundaryCorrection
    current_authorized_include_ids: list[str] = Field(default_factory=list)
    current_authorized_exclude_ids: list[str] = Field(default_factory=list)
    authorized_include_ids: list[str] = Field(default_factory=list)
    authorized_exclude_ids: list[str] = Field(default_factory=list)
    deferred_ids: list[str] = Field(default_factory=list)
    explicitly_deferred_ids: list[str] = Field(default_factory=list)
    machine_proposed_include_ids: list[str] = Field(default_factory=list)
    machine_flagged_conflict_ids: list[str] = Field(default_factory=list)
    session_started_at: datetime | None = None


class RepairBoundaryCreate(RuntimeOnlyModel):
    inference_proposal_id: str | None = None
    boundary_id: str | None = None
    source_risk_region_id: str
    natural_language_intent: str = Field(min_length=1)
    proposed_correction: BoundaryCorrection | None = None
    positive_example_ids: list[str] = Field(
        default_factory=list,
        description="Supporting teaching evidence; does not authorize inclusion.",
    )
    counterexample_ids: list[str] = Field(
        default_factory=list,
        description="Exclusion teaching evidence; does not authorize exclusion.",
    )
    explicitly_included_ids: list[str] = Field(default_factory=list)
    explicitly_excluded_ids: list[str] = Field(default_factory=list)
    deferred_ids: list[str] = Field(
        default_factory=list,
        description="Explicit human deferrals; unassigned cases are undecided.",
    )
    explicitly_deferred_ids: list[str] = Field(
        default_factory=list,
        description="Explicit human deferrals; unassigned cases are undecided.",
    )
    contextual_conditions: list[dict[str, Any]] = Field(default_factory=list)
    actor: str = "anonymous"
    reason: str | None = None


class RepairBoundaryRevision(RuntimeOnlyModel):
    inference_proposal_id: str | None = None
    expected_version: int = Field(ge=1)
    natural_language_intent: str | None = Field(default=None, min_length=1)
    proposed_correction: BoundaryCorrection | None = None
    positive_example_ids: list[str] | None = None
    counterexample_ids: list[str] | None = None
    explicitly_included_ids: list[str] | None = None
    explicitly_excluded_ids: list[str] | None = None
    deferred_ids: list[str] | None = None
    explicitly_deferred_ids: list[str] | None = None
    contextual_conditions: list[dict[str, Any]] | None = None
    actor: str = "anonymous"
    reason: str | None = None


class RepairBoundaryTransition(RuntimeOnlyModel):
    expected_version: int = Field(ge=1)
    target_status: BoundaryStatus
    actor: str = "anonymous"
    reason: str | None = None


class BoundaryMembership(RuntimeOnlyModel):
    included: list[str]
    excluded: list[str]
    ambiguous: list[str]
    deferred: list[str]
    undecided: list[str] = Field(default_factory=list)


class BoundaryProvenance(RuntimeOnlyModel):
    id: str
    boundary_id: str
    boundary_version: int
    event_type: Literal["created", "revised", "state_transition"]
    actor: str
    timestamp: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any]
    reason: str | None
    metadata: dict[str, Any]


class RepairBoundaryResponse(RuntimeOnlyModel):
    id: str
    source_risk_region_id: str
    natural_language_intent: str
    proposed_correction: BoundaryCorrection | None = None
    state_semantics_version: Literal[1, 2] = 1
    positive_example_ids: list[str]
    counterexample_ids: list[str]
    explicitly_included_ids: list[str]
    explicitly_excluded_ids: list[str]
    deferred_ids: list[str]
    explicitly_deferred_ids: list[str]
    membership: BoundaryMembership
    contextual_conditions: list[dict[str, Any]]
    boundary_version: int
    created_at: str
    updated_at: str
    status: BoundaryStatus
    provenance_events: list[BoundaryProvenance] = Field(default_factory=list)


BoundaryInteractionType = Literal[
    "contextual_scope_changed",
    "suspicious_region_opened",
    "repair_opportunity_opened",
    "repair_opportunity_selected",
    "case_inspected",
    "case_membership_changed",
    "positive_example_marked",
    "positive_example_unmarked",
    "counterexample_marked",
    "counterexample_unmarked",
    "bulk_membership_changed",
    "filter_sort_changed",
    "undo",
    "working_boundary_reverted",
    "boundary_version_saved",
    "pattern_focused",
    "pattern_unfocused",
    "representative_inspected",
    "case_selected",
    "multi_selection_created",
    "boundary_analytics_filter_selected",
    "pattern_cases_selected",
    "dataset_selected",
    "suspicious_region_selected",
    "real_pattern_focused",
    "grouping_evidence_opened",
    "repair_action_selected",
    "entity_correction_selected",
    "entity_correction_deferred",
    "entity_search_requested",
    "entity_search_results_viewed",
    "boundary_proposal_requested",
    "boundary_proposal_generated",
    "proposal_case_accepted",
    "proposal_case_rejected",
    "proposal_bulk_accepted",
    "proposal_regenerated",
]


class BoundaryInteractionEventCreate(RuntimeOnlyModel):
    event_type: BoundaryInteractionType
    region_id: str = Field(min_length=1)
    boundary_id: str | None = None
    boundary_version: int | None = Field(default=None, ge=1)
    case_id: str | None = None
    previous_state: dict[str, Any] | None = None
    new_state: dict[str, Any] | None = None
    actor: str = "anonymous"
    timestamp: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class BoundaryInteractionEventResponse(BoundaryInteractionEventCreate):
    id: str
    received_at: str
