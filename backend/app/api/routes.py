from __future__ import annotations

import csv
import io
import json
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.annotations.pipeline import (
    create_annotation_run,
    import_batch_results,
    prepare_run,
    retry_failed_tasks,
    run_dict,
    submit_batch,
    sync_batch_status,
    task_dict,
)
from app.annotations.providers import MockAnnotationProvider
from app.boundary_graph.service import (
    graph_summary,
    inspect_case,
    population_features,
    prepare_population,
)
from app.consequences import events_since, mammotab_consequence, runtime_consequence
from app.datasets.corpus_store import CorpusStore, corpus_run_dict
from app.datasets.fixtures import read_rows
from app.db.models import (
    Annotation,
    AnnotationCaseRecord,
    AnnotationHistory,
    AnnotationRun,
    AnnotationTask,
    BoundaryInteractionEvent,
    CorpusAnnotationRun,
    CorpusCorrection,
    CorrectionEvent,
    Dataset,
    EntityCache,
    ExceptionRule,
    KGCandidateCache,
    PropagationCandidate,
    PropagationRun,
    ProvenanceEvent,
    RepairBoundary,
    RepairBoundaryVersion,
    RepairOpportunity,
    RiskRegion,
    SemanticColumn,
    SemanticTable,
)
from app.db.session import get_db
from app.evidence_questions import (
    EvidenceQuestionRequest,
    EvidenceQuestionResponse,
    evidence_questions,
)
from app.propagation.strategy import HybridEvidenceStrategy
from app.real_data.discovery import (
    boundary_for_region,
    ensure_real_regions,
)
from app.real_data.discovery import (
    dataset_summaries as real_dataset_summaries,
)
from app.real_data.discovery import (
    region_summaries as real_region_summaries,
)
from app.real_data.exploration import exploration_summaries, open_exploration_task
from app.real_data.global_semantic_map import global_semantic_map
from app.real_data.opportunities import opportunity_dict, opportunity_summaries
from app.real_data.proposals import generate_boundary_proposal, proposal_dict
from app.real_data.teaching import preview_boundary_teaching, recommend_teaching_case
from app.repair_boundaries.service import (
    BoundaryConflictError,
    BoundaryNotFoundError,
    BoundaryTransitionError,
    boundary_dict,
    boundary_provenance,
    boundary_versions,
    create_boundary,
    create_risk_region,
    revise_boundary,
    risk_region_dict,
    transition_boundary,
)
from app.repair_boundaries.service import (
    provenance_dict as boundary_provenance_dict,
)
from app.schemas import (
    AnnotationBatchSubmit,
    AnnotationRunCreate,
    ApplyRequest,
    BoundaryInteractionEventCreate,
    BoundaryInteractionEventResponse,
    BoundaryProposalRequest,
    BoundaryProposalResponse,
    BoundaryProvenance,
    CandidateDecisionRequest,
    ConsequenceProjectionRequest,
    ConsequenceProjectionResponse,
    CorpusCorrectionApplyRequest,
    CorpusCorrectionPreviewRequest,
    CorrectionPreviewRequest,
    GlobalSemanticMapResponse,
    RealDatasetSummary,
    RepairBoundaryCreate,
    RepairBoundaryResponse,
    RepairBoundaryRevision,
    RepairBoundaryTransition,
    RepairInstruction,
    RepairOpportunityResponse,
    ReviewExplorationResponse,
    RiskRegionCreate,
    RiskRegionResponse,
    RiskRegionSummary,
    TeachingPreviewRequest,
    TeachingPreviewResponse,
    TeachNextRequest,
    TeachNextResponse,
)
from app.visualization.projection import DEFAULT_MAX_ROWS, compute_record_projection

router = APIRouter(prefix="/api")


def annotation_dict(a: Annotation) -> dict[str, Any]:
    return {
        "id": a.id,
        "annotation_run_id": a.annotation_run_id,
        "annotation_task_id": a.annotation_task_id,
        "table_id": a.table_id,
        "target_type": a.target_type,
        "row_id": a.row_id,
        "cell_id": a.cell_id,
        "column_id": a.column_id,
        "task_type": a.task_type,
        "label_uri": a.label_uri,
        "label_text": a.label_text,
        "kg_source": a.kg_source,
        "model_score": a.model_score,
        "uncertainty_category": a.uncertainty_category,
        "status": a.status,
        "alternatives": a.alternatives,
        "evidence": a.evidence,
        "conflicting_evidence": a.conflicting_evidence or [],
        "requires_review": a.requires_review,
        "prompt_version": a.prompt_version,
        "model_identifier": a.model_identifier,
        "annotation_version": a.annotation_version,
    }


def candidate_dict(c: PropagationCandidate) -> dict[str, Any]:
    return {
        "id": c.id,
        "target_annotation_id": c.target_annotation_id,
        "raw_value": c.raw_value,
        "row_context": c.row_context,
        "current_label": c.current_label,
        "proposed_label": c.proposed_label,
        "propagation_score": c.propagation_score,
        "category": c.category,
        "supporting_evidence": c.supporting_evidence,
        "conflicting_evidence": c.conflicting_evidence,
        "missing_evidence": c.missing_evidence,
        "contributions": c.contributions,
        "explanation": c.explanation,
        "hard_exclusion_reason": c.hard_exclusion_reason,
        "representative_group_id": c.representative_group_id,
        "user_decision": c.user_decision,
        "applied": c.applied,
    }


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "provider": "mock", "strategy": "hybrid_evidence_v1"}


@router.get("/datasets")
def datasets(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "name": item.name,
            "version": item.version,
            "source": item.source,
            "metadata": item.metadata_json,
        }
        for item in db.scalars(select(Dataset)).all()
    ]


@router.get("/real-boundary-workspace/datasets", response_model=list[RealDatasetSummary])
def real_boundary_datasets(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return real_dataset_summaries(db)


@router.get(
    "/real-boundary-workspace/datasets/{dataset_key}/semantic-map",
    response_model=GlobalSemanticMapResponse,
)
def real_boundary_semantic_map(
    dataset_key: str, db: Session = Depends(get_db)
) -> GlobalSemanticMapResponse:
    try:
        regions = ensure_real_regions(db, dataset_key, include_explored=True)
        return global_semantic_map(db, dataset_key, regions)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get(
    "/real-boundary-workspace/datasets/{dataset_key}/regions",
    response_model=list[RiskRegionSummary],
)
def real_boundary_regions(dataset_key: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    try:
        return real_region_summaries(db, dataset_key)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get(
    "/real-boundary-workspace/datasets/{dataset_key}/opportunities",
    response_model=list[RepairOpportunityResponse],
)
def real_boundary_opportunities(
    dataset_key: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    try:
        return opportunity_summaries(db, dataset_key)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get(
    "/real-boundary-workspace/datasets/{dataset_key}/explore",
    response_model=ReviewExplorationResponse,
)
def real_boundary_explore(dataset_key: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return exploration_summaries(db, dataset_key)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post(
    "/real-boundary-workspace/datasets/{dataset_key}/explore/{region_id}/open",
    response_model=RepairOpportunityResponse,
)
def real_boundary_open_exploration_task(
    dataset_key: str, region_id: str, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        return open_exploration_task(db, dataset_key, region_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get(
    "/repair-opportunities/{opportunity_id}",
    response_model=RepairOpportunityResponse,
)
def repair_opportunity(opportunity_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    opportunity = db.get(RepairOpportunity, opportunity_id)
    if not opportunity:
        raise HTTPException(404, "Repair opportunity not found")
    return opportunity_dict(db, opportunity)


def _boundary_or_404(db: Session, boundary_id: str) -> RepairBoundary:
    boundary = db.get(RepairBoundary, boundary_id)
    if not boundary:
        raise HTTPException(404, "Repair boundary not found")
    return boundary


@router.post("/risk-regions", response_model=RiskRegionResponse, status_code=201)
def create_annotation_risk_region(
    request: RiskRegionCreate, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        region = create_risk_region(
            db,
            region_id=request.region_id,
            dataset_id=request.dataset_id,
            name=request.name,
            description=request.description,
            cases=request.cases,
            risk_signals=request.risk_signals,
            related_region_ids=request.related_region_ids,
            metadata=request.metadata,
            patterns=request.patterns,
            semantic_map_points=request.semantic_map_points,
        )
        return risk_region_dict(db, region)
    except BoundaryNotFoundError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except BoundaryConflictError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.get("/risk-regions/{region_id}", response_model=RiskRegionResponse)
def annotation_risk_region(region_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    region = db.get(RiskRegion, region_id)
    if not region:
        raise HTTPException(404, "Risk region not found")
    return risk_region_dict(db, region)


@router.get(
    "/risk-regions/{region_id}/repair-boundary",
    response_model=RepairBoundaryResponse | None,
)
def latest_region_boundary(region_id: str, db: Session = Depends(get_db)) -> dict[str, Any] | None:
    region = db.get(RiskRegion, region_id)
    if not region:
        raise HTTPException(404, "Risk region not found")
    boundary = boundary_for_region(db, region_id)
    return boundary_dict(db, boundary) if boundary else None


@router.post("/boundary-proposals", response_model=BoundaryProposalResponse, status_code=201)
def create_boundary_proposal(
    request: BoundaryProposalRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        return proposal_dict(generate_boundary_proposal(db, request))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    except FileNotFoundError as exc:
        db.rollback()
        raise HTTPException(503, str(exc)) from exc


@router.post("/boundary-teaching/next", response_model=TeachNextResponse)
def teach_next(request: TeachNextRequest, db: Session = Depends(get_db)):
    try:
        return recommend_teaching_case(db, request)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/boundary-teaching/preview", response_model=TeachingPreviewResponse)
def teaching_preview(request: TeachingPreviewRequest, db: Session = Depends(get_db)):
    try:
        return preview_boundary_teaching(db, request)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/risk-regions/{region_id}/context-graph")
def boundary_context_graph(
    region_id: str,
    seed_annotation_id: str,
    case_annotation_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicit preparation/inspection only; no teaching, authorization, proposals, or execution."""
    try:
        features = population_features(db, region_id, seed_annotation_id)
        graph, timings = prepare_population(features)
        summary = graph_summary(graph, timings)
        if case_annotation_id:
            summary["selected_case"] = inspect_case(graph, case_annotation_id)
        return summary
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post(
    "/consequence-projections",
    response_model=ConsequenceProjectionResponse,
)
def consequence_projection(
    request: ConsequenceProjectionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return gold-free facts using the simulation's metric and scope definitions."""
    region = db.get(RiskRegion, request.region_id)
    if not region:
        raise HTTPException(404, "Suspicious region not found")
    if request.seed_annotation_id not in region.case_ids:
        raise HTTPException(409, "Seed annotation is outside the suspicious region")
    if request.seed_annotation_id != request.proposed_correction.target_case_id:
        raise HTTPException(409, "Proposed correction target does not match the seed annotation")
    authoritative_states = [
        set(request.authorized_include_ids),
        set(request.authorized_exclude_ids),
        set(request.deferred_ids),
    ]
    contradictions = set()
    for index, state in enumerate(authoritative_states):
        for other in authoritative_states[index + 1 :]:
            contradictions |= state & other
    if contradictions:
        raise HTTPException(
            409,
            f"Boundary state assigns multiple authoritative statuses: {sorted(contradictions)}",
        )
    explicit_deferred_outside_unresolved = set(request.explicitly_deferred_ids) - set(
        request.deferred_ids
    )
    if explicit_deferred_outside_unresolved:
        raise HTTPException(
            409,
            "Explicitly deferred cases must also be unresolved: "
            f"{sorted(explicit_deferred_outside_unresolved)}",
        )
    authoritative_state_ids = (
        set(request.current_authorized_include_ids)
        | set(request.current_authorized_exclude_ids)
        | set(request.authorized_include_ids)
        | set(request.authorized_exclude_ids)
        | set(request.deferred_ids)
        | set(request.explicitly_deferred_ids)
    )
    outside = sorted(authoritative_state_ids - set(region.case_ids))
    if outside:
        raise HTTPException(409, f"Boundary state contains cases outside the region: {outside}")
    event_query = select(BoundaryInteractionEvent).where(
        BoundaryInteractionEvent.region_id == request.region_id
    )
    events = events_since(db.scalars(event_query).all(), request.session_started_at)
    proposed_label = str(
        request.proposed_correction.proposed_entity.get("uri")
        or request.proposed_correction.proposed_entity.get("entity_id")
        or "NIL"
    )
    other_authorized_ids: set[str] = set()
    other_boundaries = db.scalars(
        select(RepairBoundary)
        .join(RiskRegion, RepairBoundary.source_risk_region_id == RiskRegion.id)
        .where(
            RiskRegion.dataset_id == region.dataset_id,
            RiskRegion.id != region.id,
        )
    ).all()
    for boundary in other_boundaries:
        latest = db.scalar(
            select(RepairBoundaryVersion).where(
                RepairBoundaryVersion.boundary_id == boundary.id,
                RepairBoundaryVersion.version == boundary.current_version,
            )
        )
        if latest:
            membership = latest.membership or {}
            other_authorized_ids.update(membership.get("included", []))
            other_authorized_ids.update(membership.get("excluded", []))
    common = {
        "seed_annotation_id": request.seed_annotation_id,
        "proposed_label": proposed_label,
        "current_authorized_include_ids": request.current_authorized_include_ids,
        "current_authorized_exclude_ids": request.current_authorized_exclude_ids,
        "authorized_include_ids": request.authorized_include_ids,
        "authorized_exclude_ids": request.authorized_exclude_ids,
        "deferred_ids": request.deferred_ids,
        "explicitly_deferred_ids": request.explicitly_deferred_ids,
        "machine_proposed_include_ids": request.machine_proposed_include_ids,
        "machine_flagged_conflict_ids": request.machine_flagged_conflict_ids,
        "corpus_other_authorized_ids": sorted(other_authorized_ids),
        "interaction_events": events,
    }
    # The region's own cases decide the projection, not the client's dataset selector: a region
    # opened by URL (e.g. a reference-planner case) may belong to another dataset than the one
    # selected, which used to send it down the MAmmoTab path and return 404. The MAmmoTab runtime
    # answers exactly for its own loader ids ("mammotab25:<target>").
    try:
        if request.seed_annotation_id.startswith("mammotab25:"):
            return mammotab_consequence(**common)
        records = db.scalars(
            select(AnnotationCaseRecord).where(AnnotationCaseRecord.dataset_id == region.dataset_id)
        ).all()
        summary = next(
            (item for item in real_dataset_summaries(db) if item["dataset_id"] == region.dataset_id),
            None,
        )
        corpus_size = (
            int(summary["annotation_case_count"])
            if summary
            else db.scalar(
                select(func.count())
                .select_from(AnnotationCaseRecord)
                .where(AnnotationCaseRecord.dataset_id == region.dataset_id)
            )
            or 0
        )
        return runtime_consequence(records=records, corpus_size=corpus_size, **common)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/repair-boundaries", response_model=RepairBoundaryResponse, status_code=201)
def create_repair_boundary(
    request: RepairBoundaryCreate, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        boundary = create_boundary(db, request)
        return boundary_dict(db, boundary)
    except BoundaryNotFoundError as exc:
        db.rollback()
        raise HTTPException(404, str(exc)) from exc
    except BoundaryConflictError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.get("/repair-boundaries/{boundary_id}", response_model=RepairBoundaryResponse)
def repair_boundary(boundary_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return boundary_dict(db, _boundary_or_404(db, boundary_id))


@router.patch("/repair-boundaries/{boundary_id}", response_model=RepairBoundaryResponse)
def revise_repair_boundary(
    boundary_id: str,
    request: RepairBoundaryRevision,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    boundary = _boundary_or_404(db, boundary_id)
    try:
        version = revise_boundary(db, boundary, request)
        return boundary_dict(db, boundary, version)
    except (BoundaryConflictError, BoundaryTransitionError) as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.post(
    "/repair-boundaries/{boundary_id}/transitions",
    response_model=RepairBoundaryResponse,
    status_code=201,
)
def transition_repair_boundary(
    boundary_id: str,
    request: RepairBoundaryTransition,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    boundary = _boundary_or_404(db, boundary_id)
    try:
        version = transition_boundary(
            db,
            boundary,
            target_status=request.target_status,
            expected_version=request.expected_version,
            actor=request.actor,
            reason=request.reason,
        )
        return boundary_dict(db, boundary, version)
    except (BoundaryConflictError, BoundaryTransitionError) as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.get(
    "/repair-boundaries/{boundary_id}/versions",
    response_model=list[RepairBoundaryResponse],
)
def repair_boundary_versions(
    boundary_id: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    boundary = _boundary_or_404(db, boundary_id)
    return [
        boundary_dict(db, boundary, version, include_all_provenance=False)
        for version in boundary_versions(db, boundary)
    ]


@router.get(
    "/repair-boundaries/{boundary_id}/versions/{version_number}",
    response_model=RepairBoundaryResponse,
)
def repair_boundary_version(
    boundary_id: str,
    version_number: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    boundary = _boundary_or_404(db, boundary_id)
    version = db.scalar(
        select(RepairBoundaryVersion).where(
            RepairBoundaryVersion.boundary_id == boundary_id,
            RepairBoundaryVersion.version == version_number,
        )
    )
    if not version:
        raise HTTPException(404, "Repair boundary version not found")
    return boundary_dict(db, boundary, version, include_all_provenance=False)


@router.get(
    "/repair-boundaries/{boundary_id}/provenance",
    response_model=list[BoundaryProvenance],
)
def repair_boundary_provenance(
    boundary_id: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    boundary = _boundary_or_404(db, boundary_id)
    return [boundary_provenance_dict(event) for event in boundary_provenance(db, boundary)]


def _interaction_event_dict(event: BoundaryInteractionEvent) -> dict[str, Any]:
    return {
        "id": event.id,
        "event_type": event.event_type,
        "region_id": event.region_id,
        "boundary_id": event.boundary_id,
        "boundary_version": event.boundary_version,
        "case_id": event.case_id,
        "previous_state": event.previous_state,
        "new_state": event.new_state,
        "actor": event.actor,
        "timestamp": event.occurred_at.isoformat(),
        "received_at": event.received_at.isoformat(),
        "metadata": event.metadata_json or {},
    }


@router.post(
    "/boundary-interaction-events",
    response_model=BoundaryInteractionEventResponse,
    status_code=201,
)
def record_boundary_interaction_event(
    request: BoundaryInteractionEventCreate,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    region = db.get(RiskRegion, request.region_id)
    if not region:
        raise HTTPException(404, "Risk region not found")
    if request.case_id and request.case_id not in region.case_ids:
        raise HTTPException(409, "Interaction case is outside the suspicious region")
    if request.boundary_id:
        boundary = db.get(RepairBoundary, request.boundary_id)
        if not boundary or boundary.source_risk_region_id != request.region_id:
            raise HTTPException(
                409, "Interaction boundary does not belong to the suspicious region"
            )
    try:
        occurred_at = datetime.fromisoformat(request.timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(422, "Interaction timestamp must be ISO 8601") from exc
    if occurred_at.tzinfo is None:
        raise HTTPException(422, "Interaction timestamp must include a timezone")
    event = BoundaryInteractionEvent(
        id=f"boundary_interaction_{uuid.uuid4().hex}",
        event_type=request.event_type,
        region_id=request.region_id,
        boundary_id=request.boundary_id,
        boundary_version=request.boundary_version,
        case_id=request.case_id,
        previous_state=request.previous_state,
        new_state=request.new_state,
        actor=request.actor,
        occurred_at=occurred_at,
        received_at=datetime.now(UTC),
        metadata_json=request.metadata,
    )
    db.add(event)
    db.commit()
    return _interaction_event_dict(event)


@router.get(
    "/boundary-interaction-events",
    response_model=list[BoundaryInteractionEventResponse],
)
def boundary_interaction_events(
    region_id: str = Query(min_length=1),
    boundary_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    query = select(BoundaryInteractionEvent).where(BoundaryInteractionEvent.region_id == region_id)
    if boundary_id:
        query = query.where(BoundaryInteractionEvent.boundary_id == boundary_id)
    events = db.scalars(query.order_by(BoundaryInteractionEvent.received_at)).all()
    return [_interaction_event_dict(event) for event in events]


def _corpus_dataset(db: Session, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if not dataset or dataset.source != "mammotab25":
        raise HTTPException(404, "MammoTab corpus not found")
    return dataset


def _latest_corpus_run(db: Session, dataset_id: str) -> CorpusAnnotationRun | None:
    return db.scalar(
        select(CorpusAnnotationRun)
        .where(CorpusAnnotationRun.dataset_id == dataset_id)
        .order_by(CorpusAnnotationRun.created_at.desc())
    )


def _correction_dict(item: CorpusCorrection) -> dict[str, Any]:
    return {
        "id": item.id,
        "dataset_id": item.dataset_id,
        "table_id": item.table_identifier,
        "target_id": item.target_id,
        "row_index": item.row_index,
        "column_index": item.column_index,
        "parent_id": item.parent_id,
        "action": item.action,
        "status": item.status,
        "expected_version": item.expected_version,
        "previous_label": item.previous_label,
        "proposed_label": item.proposed_label,
        "evidence": item.evidence,
        "actor": item.actor,
        "created_at": item.created_at.isoformat(),
        "applied_at": item.applied_at.isoformat() if item.applied_at else None,
        "undone_at": item.undone_at.isoformat() if item.undone_at else None,
    }


def _relevant_corpus_corrections(
    events: list[CorpusCorrection], *, target_id: str, group_id: str | None
) -> list[CorpusCorrection]:
    return [
        event
        for event in events
        if event.target_id == target_id
        or (
            group_id
            and event.evidence.get("scope") == "annotation_group"
            and event.evidence.get("group_id") == group_id
        )
    ]


@router.get("/datasets/{dataset_id}/corpus/overview")
def corpus_overview(dataset_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    try:
        return CorpusStore(dataset).overview(_latest_corpus_run(db, dataset_id))
    except ValueError as exc:
        return {
            "dataset_id": dataset.id,
            "name": dataset.name,
            "version": dataset.version,
            "ingestion_status": dataset.metadata_json.get("status", "ingesting"),
            "ingestion_progress": dataset.metadata_json.get("ingestion_progress", {}),
            "annotation_run": None,
            "error": str(exc),
        }


@router.get("/datasets/{dataset_id}/corpus/runs")
def corpus_runs(dataset_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _corpus_dataset(db, dataset_id)
    runs = db.scalars(
        select(CorpusAnnotationRun)
        .where(CorpusAnnotationRun.dataset_id == dataset_id)
        .order_by(CorpusAnnotationRun.created_at.desc())
    ).all()
    return [corpus_run_dict(run) for run in runs]


@router.get("/datasets/{dataset_id}/corpus/evaluation/drilldown")
def corpus_evaluation_drilldown(
    dataset_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=250),
    dimension: str | None = None,
    value: str | None = None,
    group_id: str | None = None,
    table_id: str | None = None,
    column_index: int | None = Query(None, ge=0),
    outcome: str | None = Query(None, pattern="^(all|correct|disagreement|unresolved|failed)?$"),
    run_id: str | None = None,
    source: str = Query(
        "luna_ranker",
        pattern="^(luna_ranker|adfr_grasp_published|disagreement)$",
    ),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    run = db.get(CorpusAnnotationRun, run_id) if run_id else _latest_corpus_run(db, dataset_id)
    if not run or run.dataset_id != dataset_id:
        raise HTTPException(404, "Evaluated annotation run not found")
    try:
        return CorpusStore(dataset).evaluation_drilldown(
            run,
            offset=offset,
            limit=limit,
            dimension=dimension,
            value=value,
            group_id=group_id,
            table_id=table_id,
            column_index=column_index,
            outcome=outcome,
            source=source,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/datasets/{dataset_id}/corpus/tables")
def corpus_tables(
    dataset_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=250),
    search: str | None = None,
    challenge: str | None = None,
    annotation_status: str | None = Query(None, alias="status"),
    scope: str | None = Query(None, pattern="^(official_benchmark)?$"),
    run_id: str | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    run = db.get(CorpusAnnotationRun, run_id) if run_id else _latest_corpus_run(db, dataset_id)
    if run and run.dataset_id != dataset_id:
        raise HTTPException(400, "Annotation run belongs to another dataset")
    try:
        return CorpusStore(dataset).list_tables(
            offset=offset,
            limit=limit,
            search=search,
            challenge=challenge,
            annotation_status=annotation_status,
            scope=scope,
            run=run,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/datasets/{dataset_id}/corpus/tables/{table_id}")
def corpus_table(dataset_id: str, table_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    try:
        item = CorpusStore(dataset).table(table_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not item:
        raise HTTPException(404, "Table not found")
    return item


@router.get("/datasets/{dataset_id}/corpus/tables/{table_id}/rows")
def corpus_rows(
    dataset_id: str,
    table_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=250),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    try:
        return CorpusStore(dataset).rows(table_id, offset=offset, limit=limit)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/datasets/{dataset_id}/corpus/tables/{table_id}/projection")
def corpus_table_projection(
    dataset_id: str,
    table_id: str,
    max_rows: int = Query(DEFAULT_MAX_ROWS, ge=10, le=10_000),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    dataset = _corpus_dataset(db, dataset_id)
    try:
        return CorpusStore(dataset).projection(table_id, max_rows=max_rows)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/datasets/{dataset_id}/corpus/tables/{table_id}/predictions")
def corpus_predictions(
    dataset_id: str,
    table_id: str,
    run_id: str | None = None,
    source: str = Query(
        "luna_ranker",
        pattern="^(luna_ranker|adfr_grasp_published|disagreement)$",
    ),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    dataset = _corpus_dataset(db, dataset_id)
    run = db.get(CorpusAnnotationRun, run_id) if run_id else _latest_corpus_run(db, dataset_id)
    if run and run.dataset_id != dataset_id:
        raise HTTPException(400, "Annotation run belongs to another dataset")
    try:
        predictions = CorpusStore(dataset).predictions(table_id, run, source=source)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    history = list(
        db.scalars(
            select(CorpusCorrection)
            .where(
                CorpusCorrection.dataset_id == dataset_id,
                CorpusCorrection.status == "applied",
            )
            .order_by(CorpusCorrection.created_at)
        ).all()
    )
    correction_source = "luna_ranker" if source == "disagreement" else source
    history = [
        event
        for event in history
        if (event.evidence or {}).get("baseline_source", "luna_ranker") == correction_source
    ]
    for prediction in predictions:
        target_id = prediction["target_id"]
        relevant = _relevant_corpus_corrections(
            history, target_id=target_id, group_id=prediction.get("group_id")
        )
        prediction["annotation_version"] = 1 + len(relevant)
        active = [
            event for event in relevant if event.action == "correction" and not event.undone_at
        ]
        correction = active[-1] if active else None
        if correction:
            prediction["effective_entity_uri"] = correction.proposed_label["uri"]
            prediction["effective_entity_label"] = correction.proposed_label["text"]
            verified = correction.proposed_label["uri"] == prediction.get("predicted_entity_uri")
            prediction["review_status"] = "human_verified" if verified else "human_corrected"
            prediction["verification_status"] = prediction["review_status"]
            prediction["correction"] = _correction_dict(correction)
        else:
            prediction["effective_entity_uri"] = prediction.get("predicted_entity_uri")
            prediction["effective_entity_label"] = prediction.get("predicted_entity_label")
            prediction["review_status"] = "unreviewed"
    return predictions


@router.get("/datasets/{dataset_id}/corpus/tables/{table_id}/corrections")
def corpus_corrections(
    dataset_id: str, table_id: str, db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    _corpus_dataset(db, dataset_id)
    events = db.scalars(
        select(CorpusCorrection)
        .where(
            CorpusCorrection.dataset_id == dataset_id,
            CorpusCorrection.table_identifier == table_id,
        )
        .order_by(CorpusCorrection.created_at.desc())
    ).all()
    return [_correction_dict(event) for event in events]


@router.post("/corpus-corrections/preview")
def preview_corpus_correction(
    request: CorpusCorrectionPreviewRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    dataset = _corpus_dataset(db, request.dataset_id)
    run = _latest_corpus_run(db, request.dataset_id)
    if not run:
        raise HTTPException(409, "No active corpus annotation run")
    try:
        impact = CorpusStore(dataset).correction_impact(
            run,
            target_id=request.target_id,
            requested_group_id=request.group_id,
            propagate=request.propagate,
            baseline_source=request.baseline_source,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    history = list(
        db.scalars(
            select(CorpusCorrection)
            .where(
                CorpusCorrection.dataset_id == request.dataset_id,
                CorpusCorrection.status == "applied",
            )
            .order_by(CorpusCorrection.created_at)
        ).all()
    )
    history = [
        event
        for event in history
        if (event.evidence or {}).get("baseline_source", "luna_ranker") == request.baseline_source
    ]
    current_version = 1 + len(
        _relevant_corpus_corrections(
            history,
            target_id=request.target_id,
            group_id=impact.get("group_id"),
        )
    )
    if request.prediction_version != current_version:
        raise HTTPException(409, "Prediction changed; refresh before previewing a correction")
    preview = CorpusCorrection(
        id=f"mcc-{uuid.uuid4()}",
        dataset_id=request.dataset_id,
        table_identifier=request.table_id,
        row_index=request.row_index,
        column_index=request.column_index,
        target_id=request.target_id,
        action="correction",
        status="preview",
        expected_version=current_version,
        previous_label=request.previous_label.model_dump(),
        proposed_label=request.proposed_label.model_dump(),
        evidence={
            **request.evidence,
            "scope": impact["scope"],
            "group_id": impact["group_id"],
            "impact": impact,
            "requires_propagation_approval": request.propagate,
            "baseline_source": request.baseline_source,
        },
        actor="human",
    )
    db.add(preview)
    db.commit()
    return {
        **_correction_dict(preview),
        "requires_approval": True,
        "impact": impact,
    }


@router.post("/corpus-corrections/{correction_id}/apply")
def apply_corpus_correction(
    correction_id: str,
    request: CorpusCorrectionApplyRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    preview = db.get(CorpusCorrection, correction_id)
    if not preview or preview.status != "preview":
        raise HTTPException(404, "Pending correction preview not found")
    history = list(
        db.scalars(
            select(CorpusCorrection)
            .where(
                CorpusCorrection.dataset_id == preview.dataset_id,
                CorpusCorrection.status == "applied",
            )
            .order_by(CorpusCorrection.created_at)
        ).all()
    )
    baseline_source = preview.evidence.get("baseline_source", "luna_ranker")
    history = [
        event
        for event in history
        if (event.evidence or {}).get("baseline_source", "luna_ranker") == baseline_source
    ]
    current_version = 1 + len(
        _relevant_corpus_corrections(
            history,
            target_id=preview.target_id,
            group_id=preview.evidence.get("group_id"),
        )
    )
    if (
        request.prediction_version != preview.expected_version
        or current_version != preview.expected_version
    ):
        raise HTTPException(409, "Prediction changed after preview; create a new preview")
    if preview.evidence.get("requires_propagation_approval") and not request.confirm_propagation:
        raise HTTPException(409, "Explicit propagation approval is required")
    preview.status = "applied"
    preview.applied_at = datetime.now(UTC)
    db.add(preview)
    db.commit()
    return {**_correction_dict(preview), "annotation_version": current_version + 1}


@router.post("/corpus-corrections/{correction_id}/undo")
def undo_corpus_correction(correction_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    original = db.get(CorpusCorrection, correction_id)
    if (
        not original
        or original.status != "applied"
        or original.action != "correction"
        or original.undone_at
    ):
        raise HTTPException(404, "Applied correction not found or already undone")
    history = list(
        db.scalars(
            select(CorpusCorrection)
            .where(
                CorpusCorrection.dataset_id == original.dataset_id,
                CorpusCorrection.status == "applied",
            )
            .order_by(CorpusCorrection.created_at)
        ).all()
    )
    baseline_source = original.evidence.get("baseline_source", "luna_ranker")
    history = [
        event
        for event in history
        if (event.evidence or {}).get("baseline_source", "luna_ranker") == baseline_source
    ]
    applied_count = len(
        _relevant_corpus_corrections(
            history,
            target_id=original.target_id,
            group_id=original.evidence.get("group_id"),
        )
    )
    timestamp = datetime.now(UTC)
    undo_event = CorpusCorrection(
        id=f"mcc-{uuid.uuid4()}",
        dataset_id=original.dataset_id,
        table_identifier=original.table_identifier,
        row_index=original.row_index,
        column_index=original.column_index,
        target_id=original.target_id,
        parent_id=original.id,
        action="undo",
        status="applied",
        expected_version=1 + applied_count,
        previous_label=original.proposed_label,
        proposed_label=original.previous_label,
        evidence={**original.evidence, "undoes": original.id},
        actor="human",
        applied_at=timestamp,
    )
    original.undone_at = timestamp
    db.add_all([original, undo_event])
    db.commit()
    return {**_correction_dict(undo_event), "annotation_version": 2 + applied_count}


@router.get("/datasets/{dataset_id}/tables")
def tables(dataset_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "dataset_id": item.dataset_id,
            "display_name": item.display_name,
            "row_count": item.row_count,
            "column_count": item.column_count,
            "current_version": item.current_version,
        }
        for item in db.scalars(
            select(SemanticTable).where(SemanticTable.dataset_id == dataset_id)
        ).all()
    ]


@router.get("/tables/{table_id}")
def table_detail(table_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    table = db.get(SemanticTable, table_id)
    if not table:
        raise HTTPException(404, "Table not found")
    columns = db.scalars(
        select(SemanticColumn)
        .where(SemanticColumn.table_id == table_id)
        .order_by(SemanticColumn.position)
    ).all()
    return {
        "id": table.id,
        "dataset_id": table.dataset_id,
        "display_name": table.display_name,
        "row_count": table.row_count,
        "column_count": table.column_count,
        "current_version": table.current_version,
        "columns": [
            {
                "id": column.id,
                "source_name": column.source_name,
                "display_name": column.display_name,
                "position": column.position,
                "primitive_type": column.primitive_type,
            }
            for column in columns
        ],
    }


@router.get("/tables/{table_id}/rows")
def rows(
    table_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=250),
    search: str | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    table = db.get(SemanticTable, table_id)
    if not table:
        raise HTTPException(404, "Table not found")
    items = read_rows(table, offset, limit)
    if search:
        q = search.casefold()
        items = [
            item for item in items if any(q in str(value).casefold() for value in item.values())
        ]
    return {"items": items, "offset": offset, "limit": limit, "total": table.row_count}


@router.get("/tables/{table_id}/projection")
def table_projection(
    table_id: str,
    max_rows: int = Query(DEFAULT_MAX_ROWS, ge=10, le=10_000),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    table = db.get(SemanticTable, table_id)
    if not table:
        raise HTTPException(404, "Table not found")
    columns = db.scalars(
        select(SemanticColumn)
        .where(SemanticColumn.table_id == table_id)
        .order_by(SemanticColumn.position)
    ).all()
    column_specs = tuple(
        (column.source_name, column.display_name, column.primitive_type) for column in columns
    )
    return compute_record_projection(
        table.id,
        table.parquet_path,
        table.current_version,
        column_specs,
        max_rows,
    )


@router.get("/tables/{table_id}/annotations")
def annotations(
    table_id: str,
    run_id: str | None = None,
    task: str | None = None,
    status: str | None = None,
    uncertainty: str | None = None,
    column_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    query = select(Annotation).where(
        Annotation.table_id == table_id,
        Annotation.status != "reference",
    )
    if run_id:
        query = query.where(Annotation.annotation_run_id == run_id)
    if task:
        query = query.where(Annotation.task_type == task)
    if status:
        query = query.where(Annotation.status == status)
    if uncertainty:
        query = query.where(Annotation.uncertainty_category == uncertainty)
    if column_id:
        query = query.where(Annotation.column_id == column_id)
    query = query.order_by(Annotation.created_at, Annotation.id)
    return [annotation_dict(a) for a in db.scalars(query).all()]


@router.get("/annotation-runs")
def annotation_runs(
    dataset_id: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    query = select(AnnotationRun).order_by(AnnotationRun.created_at.desc())
    if dataset_id:
        query = query.where(AnnotationRun.dataset_id == dataset_id)
    if status:
        query = query.where(AnnotationRun.status == status)
    return [run_dict(run) for run in db.scalars(query).all()]


@router.get("/annotation-runs/{run_id}")
def annotation_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise HTTPException(404, "Annotation run not found")
    return run_dict(run)


@router.get("/tables/{table_id}/annotation-runs")
def table_annotation_runs(table_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    table = db.get(SemanticTable, table_id)
    if not table:
        raise HTTPException(404, "Table not found")
    direct = select(AnnotationRun).where(AnnotationRun.table_id == table_id)
    via_tasks = (
        select(AnnotationRun)
        .join(AnnotationTask, AnnotationTask.annotation_run_id == AnnotationRun.id)
        .where(AnnotationTask.table_id == table_id)
    )
    run_ids = {run.id for run in [*db.scalars(direct).all(), *db.scalars(via_tasks).all()]}
    runs = [db.get(AnnotationRun, run_id) for run_id in run_ids]
    return [
        run_dict(run) for run in sorted(runs, key=lambda item: item.created_at, reverse=True) if run
    ]


@router.get("/annotation-runs/{run_id}/tasks")
def annotation_run_tasks(
    run_id: str,
    table_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    if not db.get(AnnotationRun, run_id):
        raise HTTPException(404, "Annotation run not found")
    query = (
        select(AnnotationTask)
        .where(AnnotationTask.annotation_run_id == run_id)
        .order_by(AnnotationTask.task_type, AnnotationTask.id)
    )
    if table_id:
        query = query.where(AnnotationTask.table_id == table_id)
    return [task_dict(task) for task in db.scalars(query).all()]


@router.post("/annotation-runs")
def create_run(request: AnnotationRunCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        run = create_annotation_run(
            db,
            request.dataset,
            model=request.model,
            execution_mode=request.execution_mode,
            reasoning_effort=request.reasoning_effort,
            table_id=request.table_id,
            table_limit=request.table_limit,
            force_new_run=request.force_new_run,
        )
        return run_dict(run)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/annotation-runs/{run_id}/prepare")
def prepare_annotation_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return prepare_run(db, run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/annotation-runs/{run_id}/submit")
def submit_annotation_run(
    run_id: str,
    request: AnnotationBatchSubmit,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return submit_batch(db, run_id, confirm_submit=request.confirm_submit)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/annotation-runs/{run_id}/sync-results")
def sync_annotation_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return sync_batch_status(db, run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/annotation-runs/{run_id}/import-results")
def import_annotation_run_results(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return import_batch_results(db, run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/annotation-runs/{run_id}/retry-failed")
def retry_annotation_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return retry_failed_tasks(db, run_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/annotations/{annotation_id}")
def annotation(annotation_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    item = db.get(Annotation, annotation_id)
    if not item or item.status == "reference":
        raise HTTPException(404, "Annotation not found")
    return annotation_dict(item)


@router.get("/entities/search")
def entity_search(q: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    entities = db.scalars(
        select(EntityCache).where(
            or_(EntityCache.label.ilike(f"%{q}%"), EntityCache.uri.ilike(f"%{q}%"))
        )
    ).all()
    results = [
        {**item.payload, "kg_source": item.kg_source, "text": item.label} for item in entities[:20]
    ]
    seen = {str(item.get("uri") or "") for item in results}
    cached = db.scalars(
        select(KGCandidateCache)
        .where(
            KGCandidateCache.normalized_query == normalize_surface(q),
            KGCandidateCache.status != "failed",
        )
        .order_by(KGCandidateCache.cache_key)
    ).all()
    for cache_row in cached:
        for candidate in cache_row.candidates or []:
            uri = str(candidate.get("uri") or candidate.get("entity_id") or "")
            if not uri or uri in seen:
                continue
            label = str(candidate.get("label") or uri)
            results.append(
                {
                    "uri": uri,
                    "text": re.sub(r"<[^>]+>", "", label),
                    "label": re.sub(r"<[^>]+>", "", label),
                    "description": re.sub(r"<[^>]+>", "", str(candidate.get("description") or ""))
                    or None,
                    "kg_source": str(candidate.get("kg_source") or "wikidata"),
                    "types": candidate.get("types") or [],
                }
            )
            seen.add(uri)
            if len(results) >= 20:
                return results
    return results


@router.post("/corrections/preview")
def correction_preview(
    request: CorrectionPreviewRequest, db: Session = Depends(get_db)
) -> dict[str, Any]:
    try:
        run = HybridEvidenceStrategy().preview(db, request)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, "Table version changed; refresh and preview again") from exc
    return propagation_run(run.id, db)


@router.get("/propagation-runs/{run_id}")
def propagation_run(run_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = db.get(PropagationRun, run_id)
    if not run:
        raise HTTPException(404, "Propagation run not found")
    candidates = db.scalars(
        select(PropagationCandidate)
        .where(PropagationCandidate.run_id == run_id)
        .order_by(PropagationCandidate.propagation_score.desc())
    ).all()
    return {
        "id": run.id,
        "correction_id": run.correction_id,
        "strategy_name": run.strategy_name,
        "strategy_version": run.strategy_version,
        "table_id": run.table_id,
        "table_version": run.table_version,
        "candidate_counts": run.candidate_counts,
        "latency_metrics": run.latency_metrics,
        "truncated": run.truncated,
        "status": run.status,
        "candidates": [candidate_dict(c) for c in candidates],
    }


@router.patch("/propagation-runs/{run_id}/candidates/{candidate_id}")
def update_decision(
    run_id: str,
    candidate_id: str,
    request: CandidateDecisionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    candidate = db.get(PropagationCandidate, candidate_id)
    if not candidate or candidate.run_id != run_id:
        raise HTTPException(404, "Candidate not found")
    candidate.user_decision = request.decision
    db.commit()
    return candidate_dict(candidate)


@router.post("/propagation-runs/{run_id}/apply")
def apply_run(run_id: str, request: ApplyRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    start = time.perf_counter()
    run = db.get(PropagationRun, run_id)
    if not run:
        raise HTTPException(404, "Propagation run not found")
    table = db.get(SemanticTable, run.table_id)
    if (
        not table
        or table.current_version != request.table_version
        or run.table_version != request.table_version
    ):
        raise HTTPException(409, "Stale table version; refresh and create a new preview")
    if run.status != "preview":
        raise HTTPException(409, "Propagation run has already been applied or cancelled")
    correction = db.get(CorrectionEvent, run.correction_id)
    candidates = db.scalars(
        select(PropagationCandidate).where(PropagationCandidate.run_id == run_id)
    ).all()
    changed = []
    try:
        for candidate in candidates:
            if candidate.user_decision == "exception":
                db.add(
                    ExceptionRule(
                        id=f"exc_{uuid.uuid4().hex}",
                        table_id=run.table_id,
                        target_annotation_id=candidate.target_annotation_id,
                        description="Marked as exception during propagation review",
                        created_by_correction_id=run.correction_id,
                    )
                )
            if candidate.user_decision != "accept":
                continue
            annotation = db.get(Annotation, candidate.target_annotation_id)
            if (
                not annotation
                or annotation.task_type
                != db.get(Annotation, correction.target_annotation_id).task_type
            ):
                continue
            before = annotation_dict(annotation)
            annotation.label_uri = candidate.proposed_label["uri"]
            annotation.label_text = candidate.proposed_label["text"]
            annotation.kg_source = candidate.proposed_label.get("kg_source", "Wikidata")
            annotation.status = "corrected"
            annotation.annotation_version += 1
            after = annotation_dict(annotation)
            db.add(
                AnnotationHistory(
                    id=f"hist_{uuid.uuid4().hex}",
                    correction_id=run.correction_id,
                    annotation_id=annotation.id,
                    before_state=before,
                    after_state=after,
                )
            )
            candidate.applied = True
            changed.append(after)
        table.current_version += 1
        run.status = "applied"
        correction.status = "applied"
        db.add(
            ProvenanceEvent(
                id=f"prov_{uuid.uuid4().hex}",
                table_id=run.table_id,
                event_type="repair_applied",
                actor=correction.session_id,
                input_modality=correction.modality,
                before_state=correction.previous_annotation,
                after_state={"changed_annotations": changed},
                correction_id=correction.id,
                propagation_id=run.id,
                strategy_version=run.strategy_version,
                latency_ms=round((time.perf_counter() - start) * 1000, 3),
                metadata_json={
                    "decisions": {
                        "accepted": sum(c.user_decision == "accept" for c in candidates),
                        "rejected": sum(c.user_decision == "reject" for c in candidates),
                        "exceptions": sum(c.user_decision == "exception" for c in candidates),
                    }
                },
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {
        "correction_id": correction.id,
        "table_version": table.current_version,
        "changed": changed,
    }


@router.post("/corrections/{correction_id}/undo")
def undo(correction_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    correction = db.get(CorrectionEvent, correction_id)
    if not correction:
        raise HTTPException(404, "Correction not found")
    if correction.status != "applied":
        raise HTTPException(409, "Only an applied correction can be undone")
    table = db.get(SemanticTable, correction.table_id)
    histories = db.scalars(
        select(AnnotationHistory).where(AnnotationHistory.correction_id == correction_id)
    ).all()
    # Validate the entire affected set before restoring anything. An older undo must not
    # erase a later repair; reverse-order undo remains valid because it restores this state.
    restored_fields = ("label_uri", "label_text", "kg_source", "status", "annotation_version")
    for history in histories:
        annotation = db.get(Annotation, history.annotation_id)
        if annotation is None or any(
            getattr(annotation, field) != history.after_state[field] for field in restored_fields
        ):
            raise HTTPException(
                409, "Affected annotation changed after this repair; undo later repairs first"
            )
    restored = []
    for history in histories:
        annotation = db.get(Annotation, history.annotation_id)
        before = history.before_state
        if not annotation:
            continue
        annotation.label_uri = before["label_uri"]
        annotation.label_text = before["label_text"]
        annotation.kg_source = before["kg_source"]
        annotation.status = before["status"]
        annotation.annotation_version = before["annotation_version"]
        restored.append(annotation_dict(annotation))
    created_exceptions = db.scalars(
        select(ExceptionRule).where(
            ExceptionRule.created_by_correction_id == correction_id,
            ExceptionRule.active.is_(True),
        )
    ).all()
    for rule in created_exceptions:
        rule.active = False
    table.current_version += 1
    correction.status = "undone"
    db.add(
        ProvenanceEvent(
            id=f"prov_{uuid.uuid4().hex}",
            table_id=table.id,
            event_type="repair_undone",
            actor=correction.session_id,
            input_modality=correction.modality,
            before_state={"correction_id": correction_id},
            after_state={"restored_annotations": restored},
            correction_id=correction_id,
            propagation_id=None,
            strategy_version=None,
            latency_ms=0,
            metadata_json={
                "deactivated_exception_ids": sorted(rule.id for rule in created_exceptions)
            },
        )
    )
    db.commit()
    return {"table_version": table.current_version, "restored": restored}


@router.get("/tables/{table_id}/provenance")
def provenance(table_id: str, format: str = "json", db: Session = Depends(get_db)) -> Any:
    events = db.scalars(
        select(ProvenanceEvent)
        .where(ProvenanceEvent.table_id == table_id)
        .order_by(ProvenanceEvent.timestamp.desc())
    ).all()
    payload = [
        {
            "id": e.id,
            "event_type": e.event_type,
            "actor": e.actor,
            "timestamp": e.timestamp.isoformat(),
            "input_modality": e.input_modality,
            "before_state": e.before_state,
            "after_state": e.after_state,
            "correction_id": e.correction_id,
            "propagation_id": e.propagation_id,
            "strategy_version": e.strategy_version,
            "latency_ms": e.latency_ms,
            "metadata": e.metadata_json,
        }
        for e in events
    ]
    if format == "jsonl":
        return Response(
            "\n".join(json.dumps(item) for item in payload), media_type="application/x-ndjson"
        )
    if format == "csv":
        output = io.StringIO()
        writer = csv.DictWriter(
            output,
            fieldnames=[
                "id",
                "event_type",
                "actor",
                "timestamp",
                "input_modality",
                "correction_id",
                "propagation_id",
                "strategy_version",
                "latency_ms",
            ],
        )
        writer.writeheader()
        writer.writerows([{key: item.get(key) for key in writer.fieldnames} for item in payload])
        return Response(output.getvalue(), media_type="text/csv")
    return payload


@router.post("/repair-intents/parse")
async def parse_intent(request: RepairInstruction) -> dict[str, Any]:
    return (
        await MockAnnotationProvider().parse_repair_intent(
            request.instruction, request.target_annotation_id
        )
    ).model_dump()


@router.post("/evidence-questions", response_model=EvidenceQuestionResponse)
def inspect_evidence_questions(request: EvidenceQuestionRequest) -> EvidenceQuestionResponse:
    """Explicit View 3 investigation request; never changes an annotation or boundary."""
    return evidence_questions(request)
