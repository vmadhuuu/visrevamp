"""Runtime-only boundary query ranking and disposable teaching alternatives. No DB writes."""

from __future__ import annotations

import time
from copy import deepcopy
from dataclasses import asdict, dataclass

import numpy as np
from scipy import sparse

from app.schemas import (
    AnnotationCase,
    BoundaryInference,
    BoundaryProposalRequest,
    BoundaryQueryCase,
    BoundaryQueryComponents,
    TeachingAlternative,
    TeachingPreviewResponse,
    TeachNextResponse,
)

from .graph import ContextGraph
from .mechanism import infer_live_boundary, mechanism_of

QUERY_VERSION = "boundary-query-v1"
NO_QUERY = "No high-impact teaching case identified. Review the current boundary or proceed to authorization."


@dataclass(frozen=True)
class QueryConfig:
    uncertainty_weight: float = 0.35
    influence_weight: float = 0.35
    representativeness_weight: float = 0.20
    diversity_weight: float = 0.10
    resolved_discount: float = 0.90
    min_neighbor_impact: float = 0.10
    resolved_uncertainty: float = 0.25

    def __post_init__(self):
        values = asdict(self)
        if any(not np.isfinite(v) or not 0 <= v <= 1 for v in values.values()):
            raise ValueError("Invalid query component configuration")
        if not np.isclose(sum(v for k, v in values.items() if k.endswith("_weight")), 1):
            raise ValueError("Query weights must sum to one")


def validate_shared_graph(graph: ContextGraph, result: BoundaryInference):
    ids = [feature.case_id for feature in graph.representation.features]
    if result.graph_key != graph.key or [node.case_id for node in result.nodes] != ids:
        raise ValueError("Teach Next requires the exact shared inference graph and population")
    try:
        mechanism_of(result)
    except ValueError as error:
        raise ValueError("Teach Next requires a frozen live inference") from error


def _explanations(components: BoundaryQueryComponents, unresolved: bool, has_teachers: bool):
    reasons = []
    if components.conflict >= 0.25:
        reasons.append("Conflicting supporting and counterexample evidence")
    if components.unresolved_neighbors >= 2:
        reasons.append(f"Representative of {components.unresolved_neighbors} unresolved neighbors")
    if unresolved and components.influence >= 0.60:
        reasons.append("High-impact unresolved case")
    if components.weak_evidence >= 0.50:
        reasons.append("Weak teaching evidence in a connected neighborhood")
    if has_teachers and components.diversity >= 0.50:
        reasons.append("Adds context beyond existing teaching examples")
    return reasons or ["Clarifies evidence in a connected neighborhood"]


def rank_queries(
    graph: ContextGraph,
    result: BoundaryInference,
    cases: list[AnnotationCase],
    *,
    authorized_ids: set[str] | None = None,
    actionable_ids: set[str] | None = None,
    config: QueryConfig = QueryConfig(),
    require_impact: bool = True,
) -> TeachNextResponse:
    start = time.perf_counter()
    validate_shared_graph(graph, result)
    nodes = result.nodes
    ids = [node.case_id for node in nodes]
    by_id = {case.annotation_id: case for case in cases}
    authorized_ids = authorized_ids or set()
    actionable_ids = set(ids) if actionable_ids is None else actionable_ids
    teachers = set(result.positive_example_ids) | set(result.counterexample_ids)
    eligible = np.asarray([node.eligible for node in nodes], dtype=float)
    mask = sparse.diags(eligible)
    adjacency = (mask @ graph.adjacency @ mask).tocsr()
    # Weakness + conflict = 1 - abs(include - exclude). These are evidence, not probabilities.
    weak = np.maximum(0, 1 - np.asarray([node.evidence_mass for node in nodes]))
    conflict = np.maximum(
        0, np.asarray([node.evidence_mass - abs(node.support_balance) for node in nodes])
    )
    uncertainty = np.clip(weak + conflict, 0, 1)
    untaught = np.asarray([identifier not in teachers for identifier in ids], dtype=float)
    impact = np.asarray(adjacency @ (uncertainty * untaught)).ravel()
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    influence = impact / impact.max() if len(impact) and impact.max() > 0 else impact
    representation = degree / degree.max() if len(degree) and degree.max() > 0 else degree
    unresolved = np.asarray([node.suggestion == "unresolved" for node in nodes])
    excluded = dict.fromkeys(
        ("teaching", "outside_boundary", "context", "ineligible", "low_impact", "authorized"), 0
    )
    ranked = []
    for i, (node, feature) in enumerate(zip(nodes, graph.representation.features, strict=True)):
        identifier = node.case_id
        if identifier in teachers:
            excluded["teaching"] += 1
            continue
        if identifier not in actionable_ids:
            excluded["outside_boundary"] += 1
            continue
        if not node.eligible:
            excluded["ineligible"] += 1
            continue
        case = by_id.get(identifier)
        if (
            not feature.has_context
            or case is None
            or not case.table_id
            or not isinstance(case.row_context.get("values"), list)
            or not case.row_context["values"]
        ):
            excluded["context"] += 1
            continue
        neighbors = adjacency.indices[adjacency.indptr[i] : adjacency.indptr[i + 1]]
        unresolved_count = int(unresolved[neighbors].sum())
        if require_impact and (
            impact[i] < config.min_neighbor_impact
            or not (
                unresolved[i] or unresolved_count or uncertainty[i] >= config.resolved_uncertainty
            )
        ):
            excluded["low_impact"] += 1
            continue
        components = BoundaryQueryComponents(
            uncertainty=float(uncertainty[i]),
            weak_evidence=float(weak[i]),
            conflict=float(conflict[i]),
            influence=float(influence[i]),
            influence_raw=float(impact[i]),
            representativeness=float(representation[i]),
            diversity=max(0, 1 - max(node.positive_connection, node.negative_connection)),
            weighted_degree=float(degree[i]),
            unresolved_neighbors=unresolved_count,
            neighbor_count=len(neighbors),
            state_discount=1 if unresolved[i] else config.resolved_discount,
        )
        score = components.state_discount * (
            config.uncertainty_weight * components.uncertainty
            + config.influence_weight * components.influence
            + config.representativeness_weight * components.representativeness
            + config.diversity_weight * components.diversity
        )
        explanations = _explanations(components, bool(unresolved[i]), bool(teachers))
        ranked.append(
            BoundaryQueryCase(
                case_id=identifier,
                suggestion=node.suggestion,
                score=score,
                components=components,
                reason="; ".join(explanations[:2]),
                explanations=explanations,
            )
        )
    # Explicit defer counts as authorization too. Preserve it, and prefer informative undecided cases.
    undecided = [item for item in ranked if item.case_id not in authorized_ids]
    fallback = bool(ranked and not undecided)
    if undecided:
        excluded["authorized"] = len(ranked) - len(undecided)
        ranked = undecided
    ranked.sort(key=lambda item: (-item.score, item.case_id))
    return TeachNextResponse(
        base_result_key=result.result_key,
        graph_key=graph.key,
        query_version=QUERY_VERSION,
        configuration=asdict(config),
        recommendation=ranked[0] if ranked else None,
        rankings=ranked,
        authorized_fallback=fallback,
        excluded_counts=excluded,
        message=ranked[0].reason if ranked else NO_QUERY,
        runtime_ms=(time.perf_counter() - start) * 1000,
    )


def preview_teaching(
    graph: ContextGraph, result: BoundaryInference, cases: list[AnnotationCase], case_id: str
) -> TeachingPreviewResponse:
    start = time.perf_counter()
    validate_shared_graph(graph, result)
    node = next((item for item in result.nodes if item.case_id == case_id), None)
    teachers = set(result.positive_example_ids) | set(result.counterexample_ids)
    if node is None or not node.eligible or case_id in teachers:
        raise ValueError("Preview case must be an eligible, unused member of the repair population")
    eligible = {item.case_id for item in result.nodes if item.eligible}

    def alternative(supporting):
        # Disposable state, frozen pipeline, same graph. No proposal/history/provenance is created.
        request = BoundaryProposalRequest(
            region_id="temporary-teaching-preview",
            seed_annotation_id=case_id,
            repair_action=result.repair_action,
            proposed_correction=result.proposed_correction,
            positive_example_ids=sorted(
                set(result.positive_example_ids) | ({case_id} if supporting else set())
            ),
            counterexample_ids=sorted(
                set(result.counterexample_ids) | (set() if supporting else {case_id})
            ),
            contextual_conditions=deepcopy(result.conditions),
        )
        # Same mechanism as the result being previewed, so the comparison is like for like.
        changed = infer_live_boundary(graph, request, cases, eligible_ids=eligible, mechanism=mechanism_of(result))
        transitions = dict.fromkeys(("likely_include", "likely_exclude", "unresolved"), 0)
        identifiers = []
        remaining = 0
        for before, after in zip(result.nodes, changed.nodes, strict=True):
            if before.suggestion != after.suggestion:
                transitions[after.suggestion] += 1
                identifiers.append(after.case_id)
            elif after.suggestion == "unresolved":
                remaining += 1
        return TeachingAlternative(
            result_key=changed.result_key,
            counts=changed.counts,
            transition_counts=transitions,
            remaining_unresolved=remaining,
            proposals_changed=len(identifiers),
            changed_case_ids=identifiers,
            inference_ms=changed.runtime_ms,
        )

    supporting, counterexample = alternative(True), alternative(False)
    return TeachingPreviewResponse(
        base_result_key=result.result_key,
        graph_key=graph.key,
        case_id=case_id,
        supporting=supporting,
        counterexample=counterexample,
        material_change_definition="A backend machine suggestion changes category; includes the hypothetical teaching clamp. Numeric-only support shifts are not counted.",
        runtime_ms=(time.perf_counter() - start) * 1000,
    )
