"""Read-only access to an immutable shared proposal for boundary-local teaching queries."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.boundary_graph.service import population_features, prepare_population
from app.boundary_graph.teaching import preview_teaching, rank_queries, validate_shared_graph
from app.db.models import BoundaryProposal, RepairBoundary, RiskRegion
from app.schemas import BoundaryInference, TeachingPreviewRequest, TeachNextRequest


def _context(db: Session, proposal_id: str):
    proposal = db.get(BoundaryProposal, proposal_id)
    if proposal is None:
        raise ValueError("Shared boundary proposal not found; refresh the boundary evidence")
    region = db.get(RiskRegion, proposal.region_id)
    if region is None:
        raise ValueError("Boundary review region is unavailable")
    if proposal.boundary_id:
        boundary = db.get(RepairBoundary, proposal.boundary_id)
        if boundary is None or boundary.current_version != proposal.boundary_version:
            raise ValueError("Stale boundary version; reload before teaching queries")
    result = BoundaryInference.model_validate((proposal.parameters or {}).get("inference"))
    if result.proposed_correction is None:
        raise ValueError("Choose an intended entity in View 4 before Teach Next")
    seed = result.proposed_correction.target_case_id
    graph, _ = prepare_population(population_features(db, region.id, seed))
    validate_shared_graph(graph, result)
    cases = result.inspection_cases
    if {case.annotation_id for case in cases} != set(result.population_ids):
        raise ValueError("Refresh the boundary evidence to obtain inspectable source context")
    return region, graph, result, cases


def recommend_teaching_case(db: Session, request: TeachNextRequest):
    # No flush/commit/add and no call to generate_boundary_proposal (which persists suggestions).
    with db.no_autoflush:
        region, graph, result, cases = _context(db, request.proposal_id)
        groups = [
            set(request.explicitly_included_ids),
            set(request.explicitly_excluded_ids),
            set(request.deferred_ids),
        ]
        if set().union(*groups) - set(region.case_ids):
            raise ValueError("Authorization state is outside the current boundary region")
        if any(groups[i] & groups[j] for i in range(3) for j in range(i)):
            raise ValueError("Authorization state contains contradictory assignments")
        return rank_queries(
            graph,
            result,
            cases,
            authorized_ids=set().union(*groups),
            actionable_ids=set(region.case_ids),
        )


def preview_boundary_teaching(db: Session, request: TeachingPreviewRequest):
    with db.no_autoflush:
        region, graph, result, cases = _context(db, request.proposal_id)
        if request.case_id not in region.case_ids:
            raise ValueError("Teaching preview case is outside the current boundary region")
        return preview_teaching(graph, result, cases, request.case_id)
