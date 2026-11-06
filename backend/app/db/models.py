from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str]
    version: Mapped[str]
    source: Mapped[str]
    manifest_path: Mapped[str | None]
    raw_parquet_location: Mapped[str | None]
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SemanticTable(Base):
    __tablename__ = "semantic_tables"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    display_name: Mapped[str]
    source_table_identifier: Mapped[str]
    row_count: Mapped[int]
    column_count: Mapped[int]
    current_version: Mapped[int] = mapped_column(default=1)
    parquet_path: Mapped[str]
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class SemanticColumn(Base):
    __tablename__ = "semantic_columns"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    table_id: Mapped[str] = mapped_column(ForeignKey("semantic_tables.id"), index=True)
    source_name: Mapped[str]
    display_name: Mapped[str]
    position: Mapped[int]
    primitive_type: Mapped[str] = mapped_column(default="string")
    profile: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Annotation(Base):
    __tablename__ = "annotations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    annotation_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("annotation_runs.id"), index=True
    )
    annotation_task_id: Mapped[str | None] = mapped_column(
        ForeignKey("annotation_tasks.id"), index=True
    )
    table_id: Mapped[str] = mapped_column(ForeignKey("semantic_tables.id"), index=True)
    target_type: Mapped[str] = mapped_column(index=True)
    row_id: Mapped[str | None] = mapped_column(index=True)
    cell_id: Mapped[str | None] = mapped_column(index=True)
    column_id: Mapped[str] = mapped_column(ForeignKey("semantic_columns.id"), index=True)
    task_type: Mapped[str] = mapped_column(index=True)
    label_uri: Mapped[str]
    label_text: Mapped[str]
    kg_source: Mapped[str] = mapped_column(default="Wikidata")
    model_score: Mapped[float] = mapped_column(Float, default=0.0)
    uncertainty_category: Mapped[str] = mapped_column(default="medium", index=True)
    status: Mapped[str] = mapped_column(default="proposed", index=True)
    alternatives: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    conflicting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    prompt_version: Mapped[str | None]
    model_identifier: Mapped[str | None]
    annotation_version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index("ix_annotation_lookup", "table_id", "task_type", "column_id", "row_id"),
    )


class AnnotationCaseRecord(Base):
    """Dataset-agnostic, label-blind runtime snapshot for one suspicious annotation."""

    __tablename__ = "annotation_cases"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    table_identifier: Mapped[str] = mapped_column(index=True)
    row_index: Mapped[int]
    column_index: Mapped[int]
    surface_value: Mapped[str]
    current_prediction: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    candidate_entities: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    row_context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    column_context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    table_context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    risk_signals: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    related_case_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    region_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(default="unreviewed", index=True)
    dataset_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index(
            "ix_annotation_case_coordinate",
            "dataset_id",
            "table_identifier",
            "row_index",
            "column_index",
        ),
    )


class RiskRegion(Base):
    """A label-blind suspicious region whose cases may be governed by a repair boundary."""

    __tablename__ = "risk_regions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    name: Mapped[str]
    description: Mapped[str | None]
    case_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    risk_signals: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    related_region_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    semantic_map_points: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ProvisionalPattern(Base):
    """Inspectable, non-authorizing grouping evidence inside a suspicious region."""

    __tablename__ = "provisional_patterns"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    region_id: Mapped[str] = mapped_column(ForeignKey("risk_regions.id"), index=True)
    label: Mapped[str]
    case_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    representative_case_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    grouping_evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RepairOpportunity(Base):
    """Action-specific, non-authorizing hypothesis derived from a suspicious region."""

    __tablename__ = "repair_opportunities"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_risk_region_id: Mapped[str] = mapped_column(ForeignKey("risk_regions.id"), index=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    title: Mapped[str]
    problem_statement: Mapped[str]
    proposed_repair_action: Mapped[str]
    assessment_prompt: Mapped[str]
    readiness: Mapped[str] = mapped_column(index=True)
    readiness_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RepairBoundary(Base):
    """Stable identity and latest-version pointer for an immutable boundary history."""

    __tablename__ = "repair_boundaries"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_risk_region_id: Mapped[str] = mapped_column(ForeignKey("risk_regions.id"), index=True)
    current_version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RepairBoundaryVersion(Base):
    """Immutable snapshot of human feedback, membership, conditions, and state."""

    __tablename__ = "repair_boundary_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    boundary_id: Mapped[str] = mapped_column(ForeignKey("repair_boundaries.id"), index=True)
    version: Mapped[int]
    natural_language_intent: Mapped[str]
    proposed_correction: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    state_semantics_version: Mapped[int] = mapped_column(default=2, server_default="1")
    positive_example_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    counterexample_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    explicitly_included_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    explicitly_excluded_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    deferred_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    explicitly_deferred_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    membership: Mapped[dict[str, list[str]]] = mapped_column(JSON)
    contextual_conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        Index(
            "uq_repair_boundary_version",
            "boundary_id",
            "version",
            unique=True,
        ),
    )


class RepairBoundaryProvenance(Base):
    """Append-only event describing creation, revision, or state transition."""

    __tablename__ = "repair_boundary_provenance"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    boundary_id: Mapped[str] = mapped_column(ForeignKey("repair_boundaries.id"), index=True)
    boundary_version: Mapped[int] = mapped_column(index=True)
    event_type: Mapped[str]
    actor: Mapped[str] = mapped_column(default="anonymous")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    before_state: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after_state: Mapped[dict[str, Any]] = mapped_column(JSON)
    reason: Mapped[str | None]
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class BoundaryInteractionEvent(Base):
    """Dataset-agnostic UI event for studying boundary-teaching interactions."""

    __tablename__ = "boundary_interaction_events"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    event_type: Mapped[str] = mapped_column(index=True)
    region_id: Mapped[str] = mapped_column(index=True)
    boundary_id: Mapped[str | None] = mapped_column(index=True)
    boundary_version: Mapped[int | None]
    case_id: Mapped[str | None] = mapped_column(index=True)
    previous_state: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    new_state: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    actor: Mapped[str] = mapped_column(default="anonymous")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class BoundaryProposal(Base):
    """Immutable machine suggestion; never authoritative repair membership."""

    __tablename__ = "boundary_proposals"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    region_id: Mapped[str] = mapped_column(ForeignKey("risk_regions.id"), index=True)
    boundary_id: Mapped[str | None] = mapped_column(ForeignKey("repair_boundaries.id"), index=True)
    boundary_version: Mapped[int | None]
    working_state_fingerprint: Mapped[str] = mapped_column(index=True)
    repair_action: Mapped[str]
    suggestions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    generated_from_positive_examples: Mapped[list[str]] = mapped_column(JSON, default=list)
    generated_from_counterexamples: Mapped[list[str]] = mapped_column(JSON, default=list)
    conditions_used: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    algorithm_version: Mapped[str]
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BenchmarkReference(Base):
    """Evaluation-only labels. This model is intentionally absent from API routes."""

    __tablename__ = "benchmark_references"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    table_id: Mapped[str] = mapped_column(ForeignKey("semantic_tables.id"), index=True)
    target_type: Mapped[str] = mapped_column(index=True)
    row_id: Mapped[str | None] = mapped_column(index=True)
    cell_id: Mapped[str | None] = mapped_column(index=True)
    column_id: Mapped[str] = mapped_column(ForeignKey("semantic_columns.id"), index=True)
    task_type: Mapped[str] = mapped_column(index=True)
    accepted_uris: Mapped[list[str]] = mapped_column(JSON)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    __table_args__ = (
        Index("ix_benchmark_reference_lookup", "table_id", "task_type", "column_id", "row_id"),
    )


class ModelRun(Base):
    __tablename__ = "model_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str]
    requested_model: Mapped[str]
    returned_model: Mapped[str | None]
    prompt_version: Mapped[str]
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    input_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="complete")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None]
    error: Mapped[str | None]


class AnnotationRun(Base):
    __tablename__ = "annotation_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    table_id: Mapped[str | None] = mapped_column(ForeignKey("semantic_tables.id"), index=True)
    provider: Mapped[str] = mapped_column(default="openai")
    requested_model: Mapped[str]
    returned_model_identifier: Mapped[str | None]
    execution_mode: Mapped[str] = mapped_column(index=True)
    batch_id: Mapped[str | None] = mapped_column(index=True)
    batch_input_file_id: Mapped[str | None]
    batch_output_file_id: Mapped[str | None]
    batch_error_file_id: Mapped[str | None]
    prompt_version: Mapped[str]
    reasoning_effort: Mapped[str]
    status: Mapped[str] = mapped_column(default="created", index=True)
    total_tables: Mapped[int] = mapped_column(default=0)
    completed_tables: Mapped[int] = mapped_column(default=0)
    total_tasks: Mapped[int] = mapped_column(default=0)
    completed_tasks: Mapped[int] = mapped_column(default=0)
    failed_tasks: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    estimated_cost: Mapped[float | None] = mapped_column(Float)
    llm_requests_avoided: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None]
    submitted_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    error_summary: Mapped[str | None]
    configuration_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AnnotationTask(Base):
    __tablename__ = "annotation_tasks"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    annotation_run_id: Mapped[str] = mapped_column(ForeignKey("annotation_runs.id"), index=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    table_id: Mapped[str] = mapped_column(ForeignKey("semantic_tables.id"), index=True)
    task_type: Mapped[str] = mapped_column(index=True)
    target_column_id: Mapped[str] = mapped_column(ForeignKey("semantic_columns.id"), index=True)
    target_cell_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_row_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    context_signature_hash: Mapped[str | None] = mapped_column(index=True)
    input_payload_hash: Mapped[str] = mapped_column(index=True)
    input_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    batch_custom_id: Mapped[str] = mapped_column(unique=True, index=True)
    prompt_version: Mapped[str]
    status: Mapped[str] = mapped_column(default="created", index=True)
    retry_count: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]
    raw_response_location: Mapped[str | None]
    raw_response_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    latency_ms: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None]
    __table_args__ = (
        Index(
            "ix_annotation_task_lookup",
            "annotation_run_id",
            "table_id",
            "task_type",
            "status",
        ),
    )


class CorpusAnnotationRun(Base):
    """Checkpointed run metadata for Parquet-backed, full-corpus annotation."""

    __tablename__ = "corpus_annotation_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    task_type: Mapped[str] = mapped_column(default="CEA", index=True)
    provider: Mapped[str] = mapped_column(default="openai")
    requested_model: Mapped[str]
    returned_model_identifier: Mapped[str | None]
    prompt_version: Mapped[str]
    reasoning_effort: Mapped[str]
    status: Mapped[str] = mapped_column(default="created", index=True)
    total_targets: Mapped[int] = mapped_column(default=0)
    grouped_targets: Mapped[int] = mapped_column(default=0)
    total_requests: Mapped[int] = mapped_column(default=0)
    completed_targets: Mapped[int] = mapped_column(default=0)
    failed_targets: Mapped[int] = mapped_column(default=0)
    completed_requests: Mapped[int] = mapped_column(default=0)
    failed_requests: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    actual_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cursor_table_id: Mapped[str | None] = mapped_column(index=True)
    cursor_group_offset: Mapped[int] = mapped_column(default=0)
    next_shard_index: Mapped[int] = mapped_column(default=0)
    prediction_path: Mapped[str]
    configuration_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    error_summary: Mapped[str | None]


class CorpusBatchShard(Base):
    __tablename__ = "corpus_batch_shards"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    corpus_run_id: Mapped[str] = mapped_column(ForeignKey("corpus_annotation_runs.id"), index=True)
    shard_index: Mapped[int]
    status: Mapped[str] = mapped_column(default="prepared", index=True)
    input_path: Mapped[str]
    target_map_path: Mapped[str]
    output_path: Mapped[str | None]
    error_path: Mapped[str | None]
    prediction_path: Mapped[str | None]
    summary_path: Mapped[str | None]
    input_file_id: Mapped[str | None]
    batch_id: Mapped[str | None] = mapped_column(index=True)
    output_file_id: Mapped[str | None]
    error_file_id: Mapped[str | None]
    request_count: Mapped[int] = mapped_column(default=0)
    target_count: Mapped[int] = mapped_column(default=0)
    completed_requests: Mapped[int] = mapped_column(default=0)
    failed_requests: Mapped[int] = mapped_column(default=0)
    completed_targets: Mapped[int] = mapped_column(default=0)
    failed_targets: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    actual_cost: Mapped[float] = mapped_column(Float, default=0.0)
    cursor_start: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cursor_end: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    submitted_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    error_summary: Mapped[str | None]
    __table_args__ = (
        Index(
            "uq_corpus_batch_shard_run_index",
            "corpus_run_id",
            "shard_index",
            unique=True,
        ),
    )


class CorpusCorrection(Base):
    """Append-preserving preview/apply/undo events for corpus predictions."""

    __tablename__ = "corpus_corrections"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), index=True)
    table_identifier: Mapped[str] = mapped_column(index=True)
    row_index: Mapped[int]
    column_index: Mapped[int]
    target_id: Mapped[str] = mapped_column(index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("corpus_corrections.id"))
    action: Mapped[str] = mapped_column(default="correction")
    status: Mapped[str] = mapped_column(default="preview", index=True)
    expected_version: Mapped[int] = mapped_column(default=1)
    previous_label: Mapped[dict[str, Any]] = mapped_column(JSON)
    proposed_label: Mapped[dict[str, Any]] = mapped_column(JSON)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    actor: Mapped[str] = mapped_column(default="human")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    applied_at: Mapped[datetime | None]
    undone_at: Mapped[datetime | None]
    __table_args__ = (
        Index(
            "ix_corpus_correction_target",
            "dataset_id",
            "table_identifier",
            "target_id",
            "created_at",
        ),
    )


class KGCandidateCache(Base):
    __tablename__ = "kg_candidate_cache"
    cache_key: Mapped[str] = mapped_column(String, primary_key=True)
    normalized_query: Mapped[str] = mapped_column(index=True)
    context_hash: Mapped[str] = mapped_column(index=True)
    provider: Mapped[str] = mapped_column(index=True)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(default="complete")
    error: Mapped[str | None]
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ModelRequestCache(Base):
    __tablename__ = "model_request_cache"
    cache_key: Mapped[str] = mapped_column(String, primary_key=True)
    requested_model: Mapped[str] = mapped_column(index=True)
    returned_model_identifier: Mapped[str | None]
    prompt_version: Mapped[str] = mapped_column(index=True)
    input_payload_hash: Mapped[str] = mapped_column(index=True)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    input_tokens: Mapped[int] = mapped_column(default=0)
    cached_input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EntityCache(Base):
    __tablename__ = "entity_cache"
    uri: Mapped[str] = mapped_column(String, primary_key=True)
    kg_source: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DependencyEdge(Base):
    __tablename__ = "dependency_edges"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    table_id: Mapped[str] = mapped_column(index=True)
    source_id: Mapped[str] = mapped_column(index=True)
    target_id: Mapped[str] = mapped_column(index=True)
    edge_type: Mapped[str] = mapped_column(index=True)
    weight: Mapped[float]
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    index_version: Mapped[str] = mapped_column(default="dependency_v1")


class CorrectionEvent(Base):
    __tablename__ = "correction_events"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    session_id: Mapped[str]
    user_id: Mapped[str] = mapped_column(default="anonymous")
    table_id: Mapped[str] = mapped_column(index=True)
    table_version_before: Mapped[int]
    target_annotation_id: Mapped[str]
    previous_annotation: Mapped[dict[str, Any]] = mapped_column(JSON)
    corrected_annotation: Mapped[dict[str, Any]] = mapped_column(JSON)
    modality: Mapped[str]
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="previewed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PropagationRun(Base):
    __tablename__ = "propagation_runs"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    correction_id: Mapped[str] = mapped_column(ForeignKey("correction_events.id"), index=True)
    strategy_name: Mapped[str]
    strategy_version: Mapped[str]
    table_id: Mapped[str]
    table_version: Mapped[int]
    candidate_counts: Mapped[dict[str, int]] = mapped_column(JSON)
    latency_metrics: Mapped[dict[str, float]] = mapped_column(JSON)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(default="preview")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PropagationCandidate(Base):
    __tablename__ = "propagation_candidates"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("propagation_runs.id"), index=True)
    target_annotation_id: Mapped[str] = mapped_column(index=True)
    raw_value: Mapped[str]
    row_context: Mapped[dict[str, Any]] = mapped_column(JSON)
    current_label: Mapped[dict[str, Any]] = mapped_column(JSON)
    proposed_label: Mapped[dict[str, Any]] = mapped_column(JSON)
    propagation_score: Mapped[float]
    category: Mapped[str] = mapped_column(index=True)
    supporting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    conflicting_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    missing_evidence: Mapped[list[str]] = mapped_column(JSON)
    contributions: Mapped[dict[str, float]] = mapped_column(JSON)
    explanation: Mapped[str]
    hard_exclusion_reason: Mapped[str | None]
    representative_group_id: Mapped[str]
    user_decision: Mapped[str] = mapped_column(default="pending")
    applied: Mapped[bool] = mapped_column(Boolean, default=False)


class ExceptionRule(Base):
    __tablename__ = "exception_rules"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    table_id: Mapped[str]
    target_annotation_id: Mapped[str] = mapped_column(index=True)
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    description: Mapped[str]
    created_by_correction_id: Mapped[str]
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProvenanceEvent(Base):
    __tablename__ = "provenance_events"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    table_id: Mapped[str] = mapped_column(index=True)
    event_type: Mapped[str]
    actor: Mapped[str] = mapped_column(default="anonymous")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    input_modality: Mapped[str | None]
    before_state: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after_state: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    correction_id: Mapped[str | None]
    propagation_id: Mapped[str | None]
    strategy_version: Mapped[str | None]
    latency_ms: Mapped[float | None]
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AnnotationHistory(Base):
    __tablename__ = "annotation_history"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    correction_id: Mapped[str] = mapped_column(index=True)
    annotation_id: Mapped[str] = mapped_column(index=True)
    before_state: Mapped[dict[str, Any]] = mapped_column(JSON)
    after_state: Mapped[dict[str, Any]] = mapped_column(JSON)


class ReferenceDecision(Base):
    """A human authority decision of the reference-aware repair planner (see reference_planner)."""

    __tablename__ = "reference_decisions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReferenceDecisionVersion(Base):
    """Immutable snapshot of one decision version; the version list is its provenance."""

    __tablename__ = "reference_decision_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    decision_id: Mapped[str] = mapped_column(ForeignKey("reference_decisions.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str]
    action: Mapped[str]
    actor: Mapped[str]
    reason: Mapped[str]
    based_on_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index("uq_reference_decision_version", "decision_id", "version", unique=True),)


class ReferenceConvention(Base):
    """A human-written annotation convention for a planner case (see reference_planner.conventions).

    Text only: the planner never reads it. A decision that cites it is what executes."""

    __tablename__ = "reference_conventions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(default="draft", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReferenceConventionVersion(Base):
    """Immutable snapshot of one convention version; the version list is its provenance."""

    __tablename__ = "reference_convention_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    convention_id: Mapped[str] = mapped_column(ForeignKey("reference_conventions.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str]
    action: Mapped[str]
    actor: Mapped[str]
    reason: Mapped[str]
    based_on_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index("uq_reference_convention_version", "convention_id", "version", unique=True),)


class ReferenceInterpretation(Base):
    """A structured interpretation of one authorized convention version (reference_planner.interpretations)."""

    __tablename__ = "reference_interpretations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(index=True)
    convention_id: Mapped[str] = mapped_column(ForeignKey("reference_conventions.id"), index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(default="proposed", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReferenceInterpretationVersion(Base):
    """Immutable snapshot of one interpretation version; the version list is its provenance."""

    __tablename__ = "reference_interpretation_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    interpretation_id: Mapped[str] = mapped_column(ForeignKey("reference_interpretations.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str]
    action: Mapped[str]
    actor: Mapped[str]
    reason: Mapped[str]
    based_on_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index("uq_reference_interpretation_version", "interpretation_id", "version", unique=True),)


class ReferenceCompilation(Base):
    """One compile of a pinned interpretation version: what the knowledge graph answered (immutable).

    The proposal and its verification are recomputed from this snapshot on read; nothing here is a
    decision, and nothing is applied to annotations."""

    __tablename__ = "reference_compilations"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(index=True)
    interpretation_id: Mapped[str] = mapped_column(ForeignKey("reference_interpretations.id"), index=True)
    interpretation_version: Mapped[int] = mapped_column(Integer)
    convention_id: Mapped[str] = mapped_column(index=True)
    convention_version: Mapped[int] = mapped_column(Integer)
    kg_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON)
    actor: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReferenceChallenge(Base):
    """A reviewer's challenge of a compiled outcome (View 4), with its proposed refinement
    (reference_planner.refinement). Versioned: every change appends a ReferenceChallengeVersion."""

    __tablename__ = "reference_challenges"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    case_id: Mapped[str] = mapped_column(index=True)
    convention_id: Mapped[str] = mapped_column(index=True)
    interpretation_id: Mapped[str] = mapped_column(ForeignKey("reference_interpretations.id"), index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(default="open", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReferenceChallengeVersion(Base):
    """Immutable snapshot of one challenge version; the version list is its provenance."""

    __tablename__ = "reference_challenge_versions"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    challenge_id: Mapped[str] = mapped_column(ForeignKey("reference_challenges.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str]
    action: Mapped[str]
    actor: Mapped[str]
    reason: Mapped[str]
    based_on_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (Index("uq_reference_challenge_version", "challenge_id", "version", unique=True),)
