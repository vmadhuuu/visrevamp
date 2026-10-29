from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.boundary_graph.inspection import attach_inspection_evidence
from app.boundary_graph.mechanism import infer_live_boundary
from app.boundary_graph.service import population_features, prepare_population
from app.db.models import AnnotationCaseRecord, BoundaryProposal, RepairBoundary, RiskRegion
from app.repair_boundaries.service import _case_payload, _validated_correction, annotation_case_dict
from app.schemas import AnnotationCase, BoundaryProposalRequest

from .discovery import full_mention_population_cases
from .source_headers import enrich_review_case


def _row_value(case: AnnotationCase, header: str) -> str:
    """The case's own row value under `header`; empty when the table has no such column (or two).
    Headers are the verified source headers the review interface shows (enrich_review_case), so a
    reviewer's condition means exactly the column they saw."""
    table_context = enrich_review_case({"table_id": case.table_id, "table_context": case.table_context,
                                        "column_context": case.column_context, "column_index": case.column_index})["table_context"]
    headers = [str(value or "").strip().casefold() for value in (table_context.get("headers") or [])]
    values = case.row_context.get("values") or []
    matches = [index for index, name in enumerate(headers) if name and name == header.strip().casefold()]
    return str(values[matches[0]] or "").strip().casefold() if len(matches) == 1 and matches[0] < len(values) else ""


def _condition_matches(case: AnnotationCase, conditions: list[dict[str, Any]]) -> bool:
    for condition in conditions:
        if condition.get("modality") == "natural_language":
            continue  # Recorded intent is never executable inference evidence.
        field = str(condition.get("field", "")).casefold().replace("_", " ")
        operator = str(condition.get("operator", "equals")).casefold()
        expected = str(condition.get("value", "")).casefold().strip()
        if field == "row value":
            # A repair-scoped constraint on a named source column of the case's own row. A table
            # without that column never matches: missing evidence is not agreement.
            if not str(condition.get("header", "")).strip():
                raise ValueError("A row value condition needs a source header")
            observed = _row_value(case, str(condition["header"]))
        elif "header" in field:
            observed = str(case.column_context.get("header", "")).casefold()
        elif "annotation" in field and "type" in field:
            observed = str(case.dataset_metadata.get("annotation_type", "")).casefold()
        elif "surface" in field or "target" in field:
            observed = case.surface_value.casefold()
        elif "table" in field:
            observed = case.table_id.casefold()
        else:
            raise ValueError(f"Unsupported structured condition field: {field}")
        if operator not in {
            "equals",
            "eq",
            "is",
            "contains",
            "includes",
            "not equals",
            "neq",
            "is not",
        }:
            raise ValueError(f"Unsupported structured condition operator: {operator}")
        if operator in {"equals", "eq", "is"} and observed != expected:
            return False
        if operator in {"contains", "includes"} and expected not in observed:
            return False
        if operator in {"not equals", "neq", "is not"} and observed == expected:
            return False
    return True


def generate_boundary_proposal(db: Session, request: BoundaryProposalRequest) -> BoundaryProposal:
    region = db.get(RiskRegion, request.region_id)
    if not region:
        raise ValueError("Suspicious region not found")
    seed = db.get(AnnotationCaseRecord, request.seed_annotation_id)
    if seed is None or seed.id not in region.case_ids:
        raise ValueError("Proposal seed is outside the suspicious region")
    if request.boundary_id:
        boundary = db.get(RepairBoundary, request.boundary_id)
        if not boundary or boundary.source_risk_region_id != region.id:
            raise ValueError("Boundary does not belong to the suspicious region")
        if request.boundary_version != boundary.current_version:
            raise ValueError("Stale boundary version; reload before generating a proposal")
    elif request.boundary_version is not None:
        raise ValueError("Boundary version requires a boundary ID")
    correction = request.proposed_correction
    _validated_correction(region, correction)
    if correction and correction.target_case_id != seed.id:
        raise ValueError("Repair correction must target the proposal seed")
    features = population_features(db, region.id, seed.id)
    # Use exactly the Phase 2 population and graph, including current saved runtime snapshots.
    population_ids = {case.case_id for case in features}
    teaching_ids = set(request.positive_example_ids) | set(request.counterexample_ids)
    if teaching_ids - population_ids:
        raise ValueError("Teaching examples must belong to the normalized-mention graph population")
    if set(request.positive_example_ids) & set(request.counterexample_ids):
        raise ValueError("A case cannot have both teaching roles")
    if correction and correction.task_type != features[0].annotation_type:
        raise ValueError("Repair correction task does not match the graph population")
    dataset_key = str(
        (region.metadata_json or {}).get("dataset_key")
        or (seed.dataset_metadata or {}).get("dataset_key")
        or ""
    )
    source = full_mention_population_cases(db, dataset_key=dataset_key, seed_record=seed)
    # Consequence preview needs the same source-backed population; no memberships are authorized.
    for case in source:
        if (
            case.annotation_id in population_ids
            and db.get(AnnotationCaseRecord, case.annotation_id) is None
        ):
            db.add(
                AnnotationCaseRecord(id=case.annotation_id, region_ids=[], **_case_payload(case))
            )
    db.flush()
    eligible = set()
    runtime_cases = []
    for identifier in sorted(population_ids):
        record = db.get(AnnotationCaseRecord, identifier)
        if record is None:
            raise ValueError("Graph population contains an unavailable runtime annotation")
        case = AnnotationCase.model_validate(annotation_case_dict(record))
        runtime_cases.append(case)
        if _condition_matches(case, request.contextual_conditions):
            eligible.add(identifier)
    graph, timings = prepare_population(features)
    inference = infer_live_boundary(graph, request, runtime_cases, eligible_ids=eligible)
    inference = attach_inspection_evidence(graph, inference, runtime_cases)
    # Compatibility projection only: every value comes from the single persisted inference result.
    suggestions = [
        {
            "case_id": node.case_id,
            "suggestion": node.suggestion,
            "positive_similarity": None,
            "negative_similarity": None,
            "margin": node.support_balance,
            "reason": node.reason,
            "similarity_components": {},
        }
        for node in inference.nodes
    ]
    proposal = BoundaryProposal(
        id=f"proposal:{uuid.uuid4().hex}",
        region_id=region.id,
        boundary_id=request.boundary_id,
        boundary_version=request.boundary_version,
        working_state_fingerprint=inference.result_key,
        repair_action=request.repair_action,
        suggestions=suggestions,
        generated_from_positive_examples=inference.positive_example_ids,
        generated_from_counterexamples=inference.counterexample_ids,
        conditions_used=request.contextual_conditions,
        algorithm_version=inference.model_version,
        parameters={
            **inference.parameters,
            "region_population_size": len(region.case_ids),
            "mention_population_size": len(population_ids),
            "population_definition": "Full normalized-mention population from the Phase 2 contextual graph.",
            "preparation_timings_ms": timings,
            "inference": inference.model_dump(mode="json"),
        },
        generated_at=datetime.now(UTC),
    )
    db.add(proposal)
    db.commit()
    return proposal


def proposal_dict(proposal: BoundaryProposal) -> dict[str, Any]:
    parameters = proposal.parameters or {}
    return {
        "id": proposal.id,
        "region_id": proposal.region_id,
        "boundary_id": proposal.boundary_id,
        "boundary_version": proposal.boundary_version,
        "working_state_fingerprint": proposal.working_state_fingerprint,
        "repair_action": proposal.repair_action,
        "suggestions": proposal.suggestions or [],
        "generated_from_positive_examples": proposal.generated_from_positive_examples or [],
        "generated_from_counterexamples": proposal.generated_from_counterexamples or [],
        "conditions_used": proposal.conditions_used or [],
        "algorithm_version": proposal.algorithm_version,
        "parameters": {key: value for key, value in parameters.items() if key != "inference"},
        "inference": parameters.get("inference"),
        "generated_at": proposal.generated_at.isoformat(),
    }
