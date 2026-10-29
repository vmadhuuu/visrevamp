"""Discounted, hard-clamped propagation on the Phase 2 graph. No authorization inputs."""

from __future__ import annotations

import heapq
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from scipy import sparse
from scipy.sparse.linalg import lsqr

from app.schemas import BoundaryInference, BoundaryInferenceNode

from .cache import digest
from .features import FEATURE_VERSION
from .graph import ContextGraph

MODEL_VERSION = "discounted-clamped-context-graph-v1"
OPERATORS = ("clamped", "poisson_hybrid")


@dataclass(frozen=True)
class InferenceConfig:
    discount: float = 0.98
    tolerance: float = 1e-8
    max_iterations: int = 1000
    include_dominance: float = 0.90
    exclude_dominance: float = 0.85
    minimum_connection: float = 0.60
    one_sided_connection: float = 0.75
    # "clamped" is the released operator. "poisson_hybrid" swaps hard clamping for mean-zero
    # sources once both teaching classes exist, which removes the harmonic tie that clamping
    # produces on near-uniform graphs at low label rates.
    operator: Literal["clamped", "poisson_hybrid"] = "clamped"

    def __post_init__(self):
        if not 0 < self.discount < 1 or self.max_iterations < 1 or self.tolerance <= 0:
            raise ValueError("Invalid propagation convergence configuration")
        if self.operator not in OPERATORS:
            raise ValueError(f"Unknown propagation operator: {self.operator}")
        for name, value in asdict(self).items():
            if name not in {"discount", "tolerance", "max_iterations", "operator"}:
                if not np.isfinite(value) or not 0 < value <= 1:
                    raise ValueError(f"Invalid decision threshold: {name}")
        if not np.isfinite(self.tolerance):
            raise ValueError("Invalid convergence tolerance")


def _poisson_support(adjacency, positive_indexes: list[int], negative_indexes: list[int]):
    """Mean-zero source propagation: solve L u = sum_j (y_j - ybar) delta_j.

    Clamping pins the seeds and lets the rest of a near-uniform graph relax to their average,
    which is why two-sided teaching collapses to an exact tie. Centering the sources instead
    yields a signed solution whose scale comes from the sources, not the population size.
    """
    count = adjacency.shape[0]
    degrees = np.asarray(adjacency.sum(axis=1)).ravel()
    laplacian = sparse.diags(degrees) - adjacency
    labelled = positive_indexes + negative_indexes
    onehot = np.zeros((len(labelled), 2))
    onehot[: len(positive_indexes), 0] = 1
    onehot[len(positive_indexes) :, 1] = 1
    centred = onehot - onehot.mean(axis=0)
    source = np.zeros((count, 2))
    for row, node in enumerate(labelled):
        source[node] += centred[row]
    solution = np.column_stack(
        [lsqr(laplacian, source[:, channel], atol=1e-10, btol=1e-10, iter_lim=5000)[0] for channel in range(2)]
    )
    solution -= solution.mean(axis=0)
    # Poisson potentials carry an arbitrary scale, so normalize the signed margin by its own
    # spread over the untaught nodes to get a population-size-independent dominance.
    signed = solution[:, 0] - solution[:, 1]
    untaught = np.ones(count, dtype=bool)
    untaught[labelled] = False
    spread = float(np.abs(signed[untaught]).max()) if untaught.any() else 0.0
    normalized = np.clip(signed / spread, -1.0, 1.0) if spread > 0 else np.zeros(count)
    support = np.column_stack([(1 + normalized) / 2, (1 - normalized) / 2])
    support[positive_indexes] = (1.0, 0.0)
    support[negative_indexes] = (0.0, 1.0)
    return support


def inference_config() -> InferenceConfig:
    return InferenceConfig(
        **yaml.safe_load(Path(__file__).with_name("inference_config.yaml").read_text())
    )


def _connections(adjacency, roots: list[int], blocked: set[int]) -> np.ndarray:
    """Strongest product-weight path to each teaching class; cannot cross the opposite clamp."""
    distances = np.full(adjacency.shape[0], np.inf)
    queue = []
    for root in roots:
        distances[root] = 0.0
        heapq.heappush(queue, (0.0, root))
    while queue:
        distance, source = heapq.heappop(queue)
        if distance > distances[source]:
            continue
        start, end = adjacency.indptr[source : source + 2]
        for target, weight in zip(
            adjacency.indices[start:end], adjacency.data[start:end], strict=True
        ):
            if int(target) in blocked:
                continue
            candidate = distance - math.log(min(1.0, float(weight)))
            if candidate < distances[target]:
                distances[target] = candidate
                heapq.heappush(queue, (candidate, int(target)))
    return np.exp(-distances)


def infer_boundary(
    graph: ContextGraph,
    positive_ids: list[str],
    counterexample_ids: list[str],
    *,
    repair_action: str,
    proposed_correction: dict[str, Any] | None = None,
    eligible_ids: set[str] | None = None,
    conditions: list[dict[str, Any]] | None = None,
    config: InferenceConfig | None = None,
) -> BoundaryInference:
    start = time.perf_counter()
    config = config or inference_config()
    ids = [case.case_id for case in graph.representation.features]
    indexes = {identifier: index for index, identifier in enumerate(ids)}
    positives, negatives = sorted(set(positive_ids)), sorted(set(counterexample_ids))
    if set(positives) & set(negatives):
        raise ValueError("A case cannot have both teaching roles")
    if (set(positives) | set(negatives)) - set(ids):
        raise ValueError("Teaching examples must belong to the normalized-mention graph population")
    eligible_ids = set(ids) if eligible_ids is None else eligible_ids
    if eligible_ids - set(ids):
        raise ValueError("Eligible cases must belong to the graph population")
    if (set(positives) | set(negatives)) - eligible_ids:
        raise ValueError("Teaching evidence conflicts with structured contextual conditions")
    if not repair_action.strip():
        raise ValueError("A concrete repair action is required")
    eligible = np.asarray([identifier in eligible_ids for identifier in ids])
    positive_indexes = [indexes[identifier] for identifier in positives]
    negative_indexes = [indexes[identifier] for identifier in negatives]
    clamped = positive_indexes + negative_indexes
    # Conditions constrain the existing graph; they never introduce new edges.
    mask = sparse.diags(eligible.astype(float))
    adjacency = (mask @ graph.adjacency @ mask).tocsr()
    degrees = np.asarray(adjacency.sum(axis=1)).ravel()
    inverse = np.divide(1.0, degrees, out=np.zeros_like(degrees), where=degrees > 0)
    transition = sparse.diags(inverse) @ adjacency
    fixed = np.zeros((len(ids), 2), dtype=np.float64)
    fixed[positive_indexes, 0] = 1
    fixed[negative_indexes, 1] = 1
    support = fixed.copy()
    iterations, maximum_update, converged = 0, 0.0, not clamped
    if clamped:
        for iteration in range(1, config.max_iterations + 1):
            iterations = iteration
            updated = config.discount * (transition @ support)
            updated[clamped] = fixed[clamped]
            maximum_update = float(np.max(np.abs(updated - support), initial=0))
            support = updated
            if maximum_update <= config.tolerance:
                converged = True
                break
    positive_connection = _connections(adjacency, positive_indexes, set(negative_indexes))
    negative_connection = _connections(adjacency, negative_indexes, set(positive_indexes))
    # Poisson needs both classes to form a mean-zero source, so one-sided teaching keeps clamping.
    poisson_active = (
        config.operator == "poisson_hybrid" and bool(positive_indexes) and bool(negative_indexes)
    )
    if poisson_active:
        support = _poisson_support(adjacency, positive_indexes, negative_indexes)
        iterations, maximum_update, converged = 0, 0.0, True
    # Poisson support sums to 1 everywhere, so reachability comes from the path measure instead.
    reachable = (
        (positive_connection > 0) | (negative_connection > 0)
        if poisson_active
        else support.sum(axis=1) > config.tolerance
    )
    evidence_state = (
        "two_sided"
        if positives and negatives
        else "supporting_only"
        if positives
        else "counterexample_only"
        if negatives
        else "no_teaching"
    )
    nodes = []
    for index, identifier in enumerate(ids):
        include, exclude = support[index].tolist()
        mass, balance = include + exclude, include - exclude
        role = (
            "supporting"
            if identifier in positives
            else "counterexample"
            if identifier in negatives
            else "none"
        )
        suggestion, reason_code = "unresolved", "weak_connection"
        if role != "none":
            suggestion = "likely_include" if role == "supporting" else "likely_exclude"
            reason_code = "clamped_teaching"
        elif not eligible[index]:
            reason_code = "outside_conditions"
        elif not clamped:
            reason_code = "no_teaching"
        elif not converged:
            reason_code = "not_converged"
        elif not reachable[index]:
            reason_code = "disconnected"
        elif evidence_state in {"supporting_only", "counterexample_only"}:
            # Propagated support dilutes as the population grows (~0.94 on a 4-case graph,
            # ~0.26 on a 100-case one), so an absolute support gate silently stops firing on
            # real populations. Only the scale-free path-product connection can decide here.
            connection = positive_connection[index] if positives else negative_connection[index]
            if connection >= config.one_sided_connection:
                suggestion = "likely_include" if positives else "likely_exclude"
                reason_code = "one_sided_support"
        else:
            include_dominant = include / mass >= config.include_dominance
            exclude_dominant = exclude / mass >= config.exclude_dominance
            if include_dominant and positive_connection[index] >= config.minimum_connection:
                suggestion, reason_code = "likely_include", "dominant_include"
            elif exclude_dominant and negative_connection[index] >= config.minimum_connection:
                suggestion, reason_code = "likely_exclude", "dominant_exclude"
            elif not (include_dominant or exclude_dominant):
                reason_code = "conflicting_support"

        reasons = {
            "clamped_teaching": "Fixed human teaching evidence; authorization remains separate.",
            "outside_conditions": "Outside the structured contextual conditions.",
            "no_teaching": "No teaching evidence for this repair.",
            "not_converged": "Propagation did not converge; abstaining.",
            "disconnected": "No graph path to teaching evidence.",
            "weak_connection": "Contextual connection to teaching evidence is too weak.",
            "conflicting_support": "Supporting and counterexample evidence conflict or lack clear dominance.",
            "one_sided_support": "Strong contextual connection to one teaching class.",
            "dominant_include": "Supporting evidence dominates counterexample evidence on the contextual graph.",
            "dominant_exclude": "Counterexample evidence dominates supporting evidence on the contextual graph.",
        }
        nodes.append(
            BoundaryInferenceNode(
                case_id=identifier,
                suggestion=suggestion,
                teaching_role=role,
                include_support=include,
                exclude_support=exclude,
                support_balance=balance,
                evidence_mass=mass,
                positive_connection=float(positive_connection[index]),
                negative_connection=float(negative_connection[index]),
                eligible=bool(eligible[index]),
                reason_code=reason_code,
                reason=reasons[reason_code],
            )
        )
    payload = {
        "model_version": MODEL_VERSION,
        "graph_key": graph.key,
        "repair_action": repair_action,
        "proposed_correction": proposed_correction,
        "positive_example_ids": positives,
        "counterexample_ids": negatives,
        "eligible_ids": sorted(eligible_ids),
        "conditions": conditions or [],
        "parameters": asdict(config),
    }
    return BoundaryInference(
        result_key=digest(payload),
        model_version=MODEL_VERSION,
        graph_key=graph.key,
        representation_key=graph.representation.key,
        feature_version=FEATURE_VERSION,
        encoder_version=graph.representation.encoder_version,
        graph_configuration=asdict(graph.config),
        parameters=asdict(config),
        repair_action=repair_action,
        proposed_correction=proposed_correction,
        population_ids=ids,
        positive_example_ids=positives,
        counterexample_ids=negatives,
        conditions=conditions or [],
        evidence_state=evidence_state,
        nodes=nodes,
        counts={
            label: sum(node.suggestion == label for node in nodes)
            for label in ("likely_include", "likely_exclude", "unresolved")
        },
        converged=converged,
        iterations=iterations,
        maximum_update=maximum_update,
        runtime_ms=(time.perf_counter() - start) * 1000,
    )
