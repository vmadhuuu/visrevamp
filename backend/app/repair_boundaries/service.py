from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.db.models import (
    AnnotationCaseRecord,
    BoundaryProposal,
    Dataset,
    ProvisionalPattern,
    RepairBoundary,
    RepairBoundaryProvenance,
    RepairBoundaryVersion,
    RiskRegion,
)
from app.real_data.entity_labels import display_entity
from app.real_data.source_headers import enrich_review_case, warm_review_headers
from app.schemas import (
    AnnotationCase,
    ProvisionalPatternCreate,
    RepairBoundaryCreate,
    RepairBoundaryRevision,
    SemanticMapPoint,
)


class BoundaryNotFoundError(ValueError):
    pass


class BoundaryConflictError(ValueError):
    pass


class BoundaryTransitionError(ValueError):
    pass


VALID_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"previewed", "deferred", "rejected"},
    "previewed": {"draft", "approved", "restricted", "deferred", "rejected"},
    "approved": {"restricted", "executed", "deferred", "rejected"},
    "restricted": {"approved", "executed", "deferred", "rejected"},
    "deferred": {"draft", "previewed", "rejected"},
    "rejected": {"draft"},
    "executed": {"undone"},
    "undone": {"draft"},
}

REVISION_ALLOWED_STATUSES = {"draft", "previewed", "approved", "restricted", "deferred"}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _advance_version(db: Session, boundary: RepairBoundary, expected: int, timestamp: datetime) -> int:
    # The loaded ORM object may predate another writer's commit. Claim the next version
    # conditionally in the same transaction that writes its snapshot and provenance.
    result = db.execute(
        update(RepairBoundary)
        .where(RepairBoundary.id == boundary.id, RepairBoundary.current_version == expected)
        .values(current_version=expected + 1, updated_at=timestamp)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise BoundaryConflictError(f"Stale boundary version {expected}; another reviewer saved first")
    set_committed_value(boundary, "current_version", expected + 1)
    set_committed_value(boundary, "updated_at", timestamp)
    return expected + 1


def _case_payload(case: AnnotationCase) -> dict[str, Any]:
    return {
        "dataset_id": case.dataset_id,
        "table_identifier": case.table_id,
        "row_index": case.row_index,
        "column_index": case.column_index,
        "surface_value": case.surface_value,
        "current_prediction": case.current_predicted_entity.model_dump(exclude_none=True)
        if case.current_predicted_entity
        else None,
        "candidate_entities": [
            candidate.model_dump() for candidate in case.candidate_entities
        ],
        "row_context": case.row_context,
        "column_context": case.column_context,
        "table_context": case.table_context,
        "risk_signals": case.risk_signals,
        "related_case_ids": sorted(set(case.related_case_ids)),
        "review_status": case.review_status,
        "dataset_metadata": case.dataset_metadata,
    }


def row_context_window_only_differs(stored: dict[str, Any], fresh: dict[str, Any]) -> bool:
    """True when two case payloads differ only in the neighbouring-row window of `row_context`."""
    if {key: value for key, value in stored.items() if key != "row_context"} != {
        key: value for key, value in fresh.items() if key != "row_context"
    }:
        return False
    window = ("neighboring_rows", "target_row_offset")
    left, right = stored.get("row_context") or {}, fresh.get("row_context") or {}
    return left != right and {k: v for k, v in left.items() if k not in window} == {
        k: v for k, v in right.items() if k not in window
    }


def annotation_case_dict(item: AnnotationCaseRecord) -> dict[str, Any]:
    return {
        "annotation_id": item.id,
        "dataset_id": item.dataset_id,
        "table_id": item.table_identifier,
        "row_index": item.row_index,
        "column_index": item.column_index,
        "surface_value": item.surface_value,
        "current_predicted_entity": display_entity(item.current_prediction),
        "candidate_entities": item.candidate_entities or [],
        "row_context": item.row_context or {},
        "column_context": item.column_context or {},
        "table_context": item.table_context or {},
        "risk_signals": item.risk_signals or {},
        "related_case_ids": item.related_case_ids or [],
        "region_ids": item.region_ids or [],
        "review_status": item.review_status,
        "dataset_metadata": item.dataset_metadata or {},
    }


def create_risk_region(
    db: Session,
    *,
    region_id: str | None,
    dataset_id: str,
    name: str,
    description: str | None,
    cases: list[AnnotationCase],
    risk_signals: dict[str, Any],
    related_region_ids: list[str],
    metadata: dict[str, Any],
    patterns: list[ProvisionalPatternCreate] | None = None,
    semantic_map_points: list[SemanticMapPoint] | None = None,
) -> RiskRegion:
    if not db.get(Dataset, dataset_id):
        raise BoundaryNotFoundError(f"Dataset not found: {dataset_id}")
    resolved_id = region_id or _new_id("region")
    if db.get(RiskRegion, resolved_id):
        raise BoundaryConflictError(f"Risk region already exists: {resolved_id}")
    case_ids = [case.annotation_id for case in cases]
    if len(case_ids) != len(set(case_ids)):
        raise BoundaryConflictError("A risk region cannot contain duplicate annotation IDs")
    resolved_patterns = patterns or []
    resolved_map_points = semantic_map_points or []
    pattern_ids = [pattern.pattern_id for pattern in resolved_patterns]
    if len(pattern_ids) != len(set(pattern_ids)):
        raise BoundaryConflictError("A risk region cannot contain duplicate pattern IDs")
    if resolved_patterns:
        grouped_ids = [case_id for pattern in resolved_patterns for case_id in pattern.case_ids]
        if len(grouped_ids) != len(set(grouped_ids)):
            raise BoundaryConflictError("A case cannot belong to multiple provisional patterns")
        if set(grouped_ids) != set(case_ids):
            raise BoundaryConflictError(
                "Provisional patterns must partition every case in the risk region"
            )
        for pattern in resolved_patterns:
            if not set(pattern.representative_case_ids).issubset(pattern.case_ids):
                raise BoundaryConflictError(
                    f"Representatives must belong to provisional pattern {pattern.pattern_id}"
                )
    if resolved_map_points:
        mapped_ids = [point.case_id for point in resolved_map_points]
        if len(mapped_ids) != len(set(mapped_ids)) or set(mapped_ids) != set(case_ids):
            raise BoundaryConflictError(
                "Semantic map points must identify every region case exactly once"
            )
        pattern_by_case = {
            case_id: pattern.pattern_id
            for pattern in resolved_patterns
            for case_id in pattern.case_ids
        }
        for point in resolved_map_points:
            if pattern_by_case and pattern_by_case.get(point.case_id) != point.cluster_id:
                raise BoundaryConflictError(
                    f"Semantic map cluster for {point.case_id} must match its provisional pattern"
                )
    for case in cases:
        if case.dataset_id != dataset_id:
            raise BoundaryConflictError(
                f"Annotation {case.annotation_id} belongs to {case.dataset_id}, not {dataset_id}"
            )
        existing = db.get(AnnotationCaseRecord, case.annotation_id)
        payload = _case_payload(case)
        if existing:
            existing_payload = {key: getattr(existing, key) for key in payload}
            # The neighbouring-row window is display context re-read from the immutable source
            # table, so a stored case built with a narrower window is widened in place. Any other
            # difference, including the case's own row values, is still a conflict.
            if row_context_window_only_differs(existing_payload, payload):
                existing.row_context = payload["row_context"]
                existing_payload["row_context"] = payload["row_context"]
            if existing_payload != payload:
                raise BoundaryConflictError(
                    f"Stable annotation ID {case.annotation_id} has conflicting runtime content"
                )
            existing.region_ids = sorted({*(existing.region_ids or []), resolved_id})
            existing.updated_at = _utcnow()
            continue
        db.add(
            AnnotationCaseRecord(
                id=case.annotation_id,
                region_ids=sorted({*case.region_ids, resolved_id}),
                **payload,
            )
        )
    timestamp = _utcnow()
    region = RiskRegion(
        id=resolved_id,
        dataset_id=dataset_id,
        name=name,
        description=description,
        case_ids=case_ids,
        risk_signals=risk_signals,
        related_region_ids=sorted(set(related_region_ids)),
        metadata_json=metadata,
        semantic_map_points=[point.model_dump() for point in resolved_map_points],
        created_at=timestamp,
        updated_at=timestamp,
    )
    db.add(region)
    for pattern in resolved_patterns:
        db.add(
            ProvisionalPattern(
                id=pattern.pattern_id,
                region_id=resolved_id,
                label=pattern.label,
                case_ids=pattern.case_ids,
                representative_case_ids=sorted(set(pattern.representative_case_ids)),
                grouping_evidence=pattern.grouping_evidence,
                metadata_json=pattern.metadata,
                created_at=timestamp,
                updated_at=timestamp,
            )
        )
    db.commit()
    return region


def risk_region_dict(db: Session, region: RiskRegion) -> dict[str, Any]:
    cases = [db.get(AnnotationCaseRecord, case_id) for case_id in region.case_ids]
    if any(case is None for case in cases):
        raise RuntimeError(f"Risk region {region.id} has missing annotation cases")
    warm_review_headers([case.table_identifier for case in cases if case])
    patterns = db.scalars(
        select(ProvisionalPattern)
        .where(ProvisionalPattern.region_id == region.id)
        .order_by(ProvisionalPattern.id)
    ).all()
    return {
        "id": region.id,
        "dataset_id": region.dataset_id,
        "name": region.name,
        "description": region.description,
        "case_ids": region.case_ids,
        "cases": [enrich_review_case(annotation_case_dict(case)) for case in cases if case],
        "risk_signals": region.risk_signals or {},
        "related_region_ids": region.related_region_ids or [],
        "metadata": region.metadata_json or {},
        "patterns": [
            {
                "pattern_id": pattern.id,
                "region_id": pattern.region_id,
                "label": pattern.label,
                "case_ids": pattern.case_ids or [],
                "representative_case_ids": pattern.representative_case_ids or [],
                "grouping_evidence": pattern.grouping_evidence or {},
                "metadata": pattern.metadata_json or {},
                "created_at": pattern.created_at.isoformat(),
                "updated_at": pattern.updated_at.isoformat(),
            }
            for pattern in patterns
        ],
        "semantic_map_points": region.semantic_map_points or [],
        "created_at": region.created_at.isoformat(),
        "updated_at": region.updated_at.isoformat(),
    }


def _membership(
    region_case_ids: list[str],
    *,
    positive_example_ids: list[str],
    counterexample_ids: list[str],
    explicitly_included_ids: list[str],
    explicitly_excluded_ids: list[str],
    deferred_ids: list[str],
) -> dict[str, list[str]]:
    region_ids = set(region_case_ids)
    teaching = set(positive_example_ids) | set(counterexample_ids)
    assignments = {
        "included": set(explicitly_included_ids),
        "excluded": set(explicitly_excluded_ids),
        "deferred": set(deferred_ids),
    }
    unknown = sorted((teaching | set().union(*assignments.values())) - region_ids)
    if unknown:
        raise BoundaryConflictError(
            f"Boundary assignments are outside the source risk region: {unknown}"
        )
    if set(positive_example_ids) & set(counterexample_ids):
        raise BoundaryConflictError("Contradictory teaching roles for the same case")
    categories_by_id: dict[str, list[str]] = {}
    for category, ids in assignments.items():
        for annotation_id in ids:
            categories_by_id.setdefault(annotation_id, []).append(category)
    contradictions = {
        annotation_id: categories
        for annotation_id, categories in categories_by_id.items()
        if len(categories) > 1
    }
    if contradictions:
        raise BoundaryConflictError(f"Contradictory boundary assignments: {contradictions}")
    return {
        **{category: sorted(ids) for category, ids in assignments.items()},
        "ambiguous": [],  # Retained for old API consumers; never a machine class.
        "undecided": sorted(region_ids - set().union(*assignments.values())),
    }


def _snapshot_dict(version: RepairBoundaryVersion) -> dict[str, Any]:
    return {
        "natural_language_intent": version.natural_language_intent,
        "proposed_correction": version.proposed_correction,
        "state_semantics_version": version.state_semantics_version,
        "positive_example_ids": version.positive_example_ids,
        "counterexample_ids": version.counterexample_ids,
        "explicitly_included_ids": version.explicitly_included_ids,
        "explicitly_excluded_ids": version.explicitly_excluded_ids,
        "deferred_ids": version.deferred_ids,
        "explicitly_deferred_ids": version.explicitly_deferred_ids,
        "membership": version.membership,
        "contextual_conditions": version.contextual_conditions,
        "status": version.status,
    }


def _validated_explicit_deferrals(
    explicit_ids: list[str], membership: dict[str, list[str]]
) -> list[str]:
    explicit = set(explicit_ids)
    invalid = sorted(explicit - set(membership["deferred"]))
    if invalid:
        raise BoundaryConflictError(
            f"Explicit deferrals must be unresolved members of the boundary: {invalid}"
        )
    return sorted(explicit)


def _validated_correction(region: RiskRegion, correction: Any | None) -> dict[str, Any] | None:
    if correction is None:
        return None
    payload = correction.model_dump(mode="json")
    if payload["target_case_id"] not in region.case_ids:
        raise BoundaryConflictError("The correction target must belong to the source risk region")
    proposed = payload["proposed_entity"]
    proposed_id = str(proposed.get("uri") or proposed.get("entity_id") or "")
    current = payload.get("current_entity") or {}
    current_id = str(current.get("uri") or current.get("entity_id") or "")
    if payload["decision"] == "keep" and (not current_id or proposed_id != current_id):
        raise BoundaryConflictError("Keep requires the proposed entity to match the current entity")
    if payload["decision"] == "nil" and proposed_id != "NIL":
        raise BoundaryConflictError("A NIL correction must use the NIL entity identifier")
    if payload["decision"] == "replace" and proposed_id in {"", "NIL", current_id}:
        raise BoundaryConflictError("Replacement requires a different, non-NIL entity")
    return payload


def _version_id(boundary_id: str, version: int) -> str:
    return f"{boundary_id}:v{version}"


def _latest_version(db: Session, boundary: RepairBoundary) -> RepairBoundaryVersion:
    version = db.scalar(
        select(RepairBoundaryVersion).where(
            RepairBoundaryVersion.boundary_id == boundary.id,
            RepairBoundaryVersion.version == boundary.current_version,
        )
    )
    if not version:
        raise RuntimeError(f"Boundary {boundary.id} is missing version {boundary.current_version}")
    return version


def _record_event(
    db: Session,
    *,
    boundary: RepairBoundary,
    version: RepairBoundaryVersion,
    event_type: str,
    actor: str,
    reason: str | None,
    before_state: dict[str, Any] | None,
    inference_proposal_id: str | None = None,
) -> None:
    inference_metadata = {}
    if inference_proposal_id:
        proposal = db.get(BoundaryProposal, inference_proposal_id)
        inference = (proposal.parameters or {}).get("inference") if proposal else None
        if (
            not proposal
            or not inference
            or proposal.region_id != boundary.source_risk_region_id
            or (proposal.boundary_id is not None and proposal.boundary_id != boundary.id)
            or (
                proposal.boundary_version is not None
                and proposal.boundary_version != version.version - 1
            )
            or proposal.repair_action != version.natural_language_intent
            or proposal.generated_from_positive_examples != version.positive_example_ids
            or proposal.generated_from_counterexamples != version.counterexample_ids
            or proposal.conditions_used != version.contextual_conditions
            or inference.get("proposed_correction") != version.proposed_correction
        ):
            raise BoundaryConflictError(
                "Inference proposal does not match the boundary being saved"
            )
        inference_metadata = {
            "inference_proposal_id": proposal.id,
            "inference_result_key": inference["result_key"],
            "inference_model_version": inference["model_version"],
            "feature_version": inference["feature_version"],
            "encoder_version": inference["encoder_version"],
            "graph_key": inference["graph_key"],
            "representation_key": inference["representation_key"],
            "graph_configuration": inference["graph_configuration"],
            "inference_parameters": inference["parameters"],
            "mention_population_ids": inference["population_ids"],
        }
    else:
        previous_event = db.scalar(
            select(RepairBoundaryProvenance)
            .where(
                RepairBoundaryProvenance.boundary_id == boundary.id,
                RepairBoundaryProvenance.boundary_version < version.version,
            )
            .order_by(RepairBoundaryProvenance.boundary_version.desc())
            .limit(1)
        )
        evidence_fields = (
            "natural_language_intent",
            "proposed_correction",
            "positive_example_ids",
            "counterexample_ids",
            "contextual_conditions",
        )
        snapshot = _snapshot_dict(version)
        if previous_event and all(
            previous_event.after_state.get(field) == snapshot[field] for field in evidence_fields
        ):
            # Authorization/status edits preserve the exact evidence record; teaching edits do not.
            inference_metadata = {
                key: value
                for key, value in (previous_event.metadata_json or {}).items()
                if key
                in {
                    "inference_proposal_id",
                    "inference_result_key",
                    "inference_model_version",
                    "feature_version",
                    "encoder_version",
                    "graph_key",
                    "representation_key",
                    "graph_configuration",
                    "inference_parameters",
                    "mention_population_ids",
                }
            }
    db.add(
        RepairBoundaryProvenance(
            id=_new_id("boundary_event"),
            boundary_id=boundary.id,
            boundary_version=version.version,
            event_type=event_type,
            actor=actor,
            before_state=before_state,
            after_state=_snapshot_dict(version),
            reason=reason,
            metadata_json={
                "membership_method": "independent_authorization_v2"
                if version.state_semantics_version == 2
                else "deterministic_explicit_v1",
                "state_semantics_version": version.state_semantics_version,
                "natural_language_intent_execution": "stored_only",
                **inference_metadata,
            },
        )
    )


def create_boundary(db: Session, request: RepairBoundaryCreate) -> RepairBoundary:
    region = db.get(RiskRegion, request.source_risk_region_id)
    if not region:
        raise BoundaryNotFoundError(f"Risk region not found: {request.source_risk_region_id}")
    boundary_id = request.boundary_id or _new_id("boundary")
    if db.get(RepairBoundary, boundary_id):
        raise BoundaryConflictError(f"Repair boundary already exists: {boundary_id}")
    membership = _membership(
        region.case_ids,
        positive_example_ids=request.positive_example_ids,
        counterexample_ids=request.counterexample_ids,
        explicitly_included_ids=request.explicitly_included_ids,
        explicitly_excluded_ids=request.explicitly_excluded_ids,
        deferred_ids=sorted(set(request.deferred_ids) | set(request.explicitly_deferred_ids)),
    )
    explicitly_deferred_ids = _validated_explicit_deferrals(membership["deferred"], membership)
    proposed_correction = _validated_correction(region, request.proposed_correction)
    timestamp = _utcnow()
    boundary = RepairBoundary(
        id=boundary_id,
        source_risk_region_id=region.id,
        current_version=1,
        created_at=timestamp,
        updated_at=timestamp,
    )
    version = RepairBoundaryVersion(
        id=_version_id(boundary_id, 1),
        boundary_id=boundary_id,
        version=1,
        state_semantics_version=2,
        natural_language_intent=request.natural_language_intent,
        proposed_correction=proposed_correction,
        positive_example_ids=sorted(set(request.positive_example_ids)),
        counterexample_ids=sorted(set(request.counterexample_ids)),
        explicitly_included_ids=sorted(set(request.explicitly_included_ids)),
        explicitly_excluded_ids=sorted(set(request.explicitly_excluded_ids)),
        deferred_ids=membership["deferred"],
        explicitly_deferred_ids=explicitly_deferred_ids,
        membership=membership,
        contextual_conditions=request.contextual_conditions,
        status="draft",
        created_at=timestamp,
        updated_at=timestamp,
    )
    db.add_all([boundary, version])
    _record_event(
        db,
        boundary=boundary,
        version=version,
        event_type="created",
        actor=request.actor,
        reason=request.reason,
        before_state=None,
        inference_proposal_id=request.inference_proposal_id,
    )
    db.commit()
    return boundary


def revise_boundary(
    db: Session, boundary: RepairBoundary, request: RepairBoundaryRevision
) -> RepairBoundaryVersion:
    if boundary.current_version != request.expected_version:
        raise BoundaryConflictError(
            f"Stale boundary version {request.expected_version}; current version is "
            f"{boundary.current_version}"
        )
    current = _latest_version(db, boundary)
    if current.status not in REVISION_ALLOWED_STATUSES:
        raise BoundaryTransitionError(
            f"Boundary content cannot be revised while status is {current.status}"
        )
    region = db.get(RiskRegion, boundary.source_risk_region_id)
    if not region:
        raise RuntimeError(f"Boundary {boundary.id} references a missing risk region")
    natural_language_intent = (
        request.natural_language_intent
        if request.natural_language_intent is not None
        else current.natural_language_intent
    )
    proposed_correction = (
        _validated_correction(region, request.proposed_correction)
        if request.proposed_correction is not None
        else current.proposed_correction
    )
    positive_example_ids = (
        request.positive_example_ids
        if request.positive_example_ids is not None
        else current.positive_example_ids
    )
    counterexample_ids = (
        request.counterexample_ids
        if request.counterexample_ids is not None
        else current.counterexample_ids
    )
    explicitly_included_ids = (
        request.explicitly_included_ids
        if request.explicitly_included_ids is not None
        else (
            current.membership["included"]
            if current.state_semantics_version == 1
            else current.explicitly_included_ids
        )
    )
    explicitly_excluded_ids = (
        request.explicitly_excluded_ids
        if request.explicitly_excluded_ids is not None
        else (
            current.membership["excluded"]
            if current.state_semantics_version == 1
            else current.explicitly_excluded_ids
        )
    )
    deferred_ids = (
        request.deferred_ids
        if request.deferred_ids is not None
        else (
            current.explicitly_deferred_ids
            if current.state_semantics_version == 1
            else current.deferred_ids
        )
    )
    explicitly_deferred_ids = (
        request.explicitly_deferred_ids
        if request.explicitly_deferred_ids is not None
        else current.explicitly_deferred_ids
    )
    contextual_conditions = (
        request.contextual_conditions
        if request.contextual_conditions is not None
        else current.contextual_conditions
    )
    if request.deferred_ids is not None and request.explicitly_deferred_ids is None:
        explicitly_deferred_ids = request.deferred_ids
    elif request.deferred_ids is None and request.explicitly_deferred_ids is not None:
        deferred_ids = request.explicitly_deferred_ids
    deferred_ids = sorted(set(deferred_ids) | set(explicitly_deferred_ids))
    membership = _membership(
        region.case_ids,
        positive_example_ids=positive_example_ids,
        counterexample_ids=counterexample_ids,
        explicitly_included_ids=explicitly_included_ids,
        explicitly_excluded_ids=explicitly_excluded_ids,
        deferred_ids=deferred_ids,
    )
    explicitly_deferred_ids = _validated_explicit_deferrals(membership["deferred"], membership)
    candidate_snapshot = {
        "natural_language_intent": natural_language_intent,
        "proposed_correction": proposed_correction,
        "state_semantics_version": 2,
        "positive_example_ids": sorted(set(positive_example_ids)),
        "counterexample_ids": sorted(set(counterexample_ids)),
        "explicitly_included_ids": sorted(set(explicitly_included_ids)),
        "explicitly_excluded_ids": sorted(set(explicitly_excluded_ids)),
        "deferred_ids": sorted(set(deferred_ids)),
        "explicitly_deferred_ids": explicitly_deferred_ids,
        "membership": membership,
        "contextual_conditions": contextual_conditions,
        "status": current.status,
    }
    if candidate_snapshot == _snapshot_dict(current):
        raise BoundaryConflictError("No boundary changes to save")
    timestamp = _utcnow()
    version_number = _advance_version(db, boundary, request.expected_version, timestamp)
    version = RepairBoundaryVersion(
        id=_version_id(boundary.id, version_number),
        boundary_id=boundary.id,
        version=version_number,
        state_semantics_version=2,
        natural_language_intent=natural_language_intent,
        proposed_correction=proposed_correction,
        positive_example_ids=sorted(set(positive_example_ids)),
        counterexample_ids=sorted(set(counterexample_ids)),
        explicitly_included_ids=sorted(set(explicitly_included_ids)),
        explicitly_excluded_ids=sorted(set(explicitly_excluded_ids)),
        deferred_ids=sorted(set(deferred_ids)),
        explicitly_deferred_ids=explicitly_deferred_ids,
        membership=membership,
        contextual_conditions=contextual_conditions,
        status=current.status,
        created_at=timestamp,
        updated_at=timestamp,
    )
    db.add(version)
    _record_event(
        db,
        boundary=boundary,
        version=version,
        event_type="revised",
        actor=request.actor,
        reason=request.reason,
        before_state=_snapshot_dict(current),
        inference_proposal_id=request.inference_proposal_id,
    )
    db.commit()
    return version


def transition_boundary(
    db: Session,
    boundary: RepairBoundary,
    *,
    target_status: str,
    expected_version: int,
    actor: str,
    reason: str | None,
) -> RepairBoundaryVersion:
    if boundary.current_version != expected_version:
        raise BoundaryConflictError(
            f"Stale boundary version {expected_version}; current version is "
            f"{boundary.current_version}"
        )
    current = _latest_version(db, boundary)
    if target_status not in VALID_TRANSITIONS[current.status]:
        raise BoundaryTransitionError(
            f"Invalid boundary transition: {current.status} -> {target_status}"
        )
    timestamp = _utcnow()
    version_number = _advance_version(db, boundary, expected_version, timestamp)
    version = RepairBoundaryVersion(
        id=_version_id(boundary.id, version_number),
        boundary_id=boundary.id,
        version=version_number,
        state_semantics_version=current.state_semantics_version,
        natural_language_intent=current.natural_language_intent,
        proposed_correction=current.proposed_correction,
        positive_example_ids=current.positive_example_ids,
        counterexample_ids=current.counterexample_ids,
        explicitly_included_ids=current.explicitly_included_ids,
        explicitly_excluded_ids=current.explicitly_excluded_ids,
        deferred_ids=current.deferred_ids,
        explicitly_deferred_ids=current.explicitly_deferred_ids,
        membership=current.membership,
        contextual_conditions=current.contextual_conditions,
        status=target_status,
        created_at=timestamp,
        updated_at=timestamp,
    )
    db.add(version)
    _record_event(
        db,
        boundary=boundary,
        version=version,
        event_type="state_transition",
        actor=actor,
        reason=reason,
        before_state=_snapshot_dict(current),
    )
    db.commit()
    return version


def provenance_dict(event: RepairBoundaryProvenance) -> dict[str, Any]:
    return {
        "id": event.id,
        "boundary_id": event.boundary_id,
        "boundary_version": event.boundary_version,
        "event_type": event.event_type,
        "actor": event.actor,
        "timestamp": event.timestamp.isoformat(),
        "before_state": event.before_state,
        "after_state": event.after_state,
        "reason": event.reason,
        "metadata": event.metadata_json or {},
    }


def boundary_dict(
    db: Session,
    boundary: RepairBoundary,
    version: RepairBoundaryVersion | None = None,
    *,
    include_all_provenance: bool = True,
) -> dict[str, Any]:
    selected = version or _latest_version(db, boundary)
    query = select(RepairBoundaryProvenance).where(
        RepairBoundaryProvenance.boundary_id == boundary.id
    )
    if not include_all_provenance:
        query = query.where(RepairBoundaryProvenance.boundary_version == selected.version)
    events = db.scalars(
        query.order_by(
            RepairBoundaryProvenance.boundary_version,
            RepairBoundaryProvenance.timestamp,
        )
    ).all()
    return {
        "id": boundary.id,
        "source_risk_region_id": boundary.source_risk_region_id,
        "natural_language_intent": selected.natural_language_intent,
        "proposed_correction": selected.proposed_correction,
        "state_semantics_version": selected.state_semantics_version,
        "positive_example_ids": selected.positive_example_ids,
        "counterexample_ids": selected.counterexample_ids,
        "explicitly_included_ids": selected.explicitly_included_ids,
        "explicitly_excluded_ids": selected.explicitly_excluded_ids,
        "deferred_ids": selected.deferred_ids,
        "explicitly_deferred_ids": selected.explicitly_deferred_ids,
        "membership": selected.membership,
        "contextual_conditions": selected.contextual_conditions,
        "boundary_version": selected.version,
        "created_at": selected.created_at.isoformat(),
        "updated_at": selected.updated_at.isoformat(),
        "status": selected.status,
        "provenance_events": [provenance_dict(event) for event in events],
    }


def boundary_versions(db: Session, boundary: RepairBoundary) -> list[RepairBoundaryVersion]:
    return list(
        db.scalars(
            select(RepairBoundaryVersion)
            .where(RepairBoundaryVersion.boundary_id == boundary.id)
            .order_by(RepairBoundaryVersion.version)
        ).all()
    )


def boundary_provenance(db: Session, boundary: RepairBoundary) -> list[RepairBoundaryProvenance]:
    return list(
        db.scalars(
            select(RepairBoundaryProvenance)
            .where(RepairBoundaryProvenance.boundary_id == boundary.id)
            .order_by(
                RepairBoundaryProvenance.boundary_version,
                RepairBoundaryProvenance.timestamp,
            )
        ).all()
    )
