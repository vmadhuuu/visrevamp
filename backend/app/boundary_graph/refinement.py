"""Conservative evidence-to-state mapping. Graph propagation/representation are unchanged."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from scipy import sparse

from app.real_data.discovery import pattern_config
from app.real_data.margin_baseline import strongest_example_margin
from app.schemas import AnnotationCase, BoundaryInference, BoundaryProposalRequest

from .cache import digest
from .graph import ContextGraph
from .inference import infer_boundary

MODEL_VERSION = "conservative-context-graph-v2"


@dataclass(frozen=True)
class DecisionConfig:
    variant: Literal["support", "hybrid_veto", "hybrid_gate", "hybrid_intersection"] = "support"
    include_connection: float = 0.85
    local_consistency: float = 0.75
    one_sided_connection: float = 0.85
    local_evidence_dominance: float = 0.90
    neighbors: int = 15
    exclude_connection: float = 0.75
    exclude_local_consistency: float = 0.50
    # Support normalized by the population's own peak. Absolute support cannot gate authorization
    # because its magnitude falls as the population grows; the ratio is scale-free. 0 disables.
    minimum_relative_support: float = 0.0
    margin_positive: float = 0.52
    margin_balance: float = 0.09
    margin_one_sided_positive: float = 0.62

    def __post_init__(self):
        if self.variant not in {"support", "hybrid_veto", "hybrid_gate", "hybrid_intersection"}:
            raise ValueError("Unknown graph decision variant")
        if not isinstance(self.neighbors, int) or self.neighbors < 1:
            raise ValueError("Neighborhood size must be positive")
        for key, value in asdict(self).items():
            if key not in {"variant", "neighbors"} and (
                not np.isfinite(value) or not 0 <= value <= 1
            ):
                raise ValueError(f"Invalid refinement threshold: {key}")
        if self.one_sided_connection < self.include_connection:
            raise ValueError("One-sided gates must be at least as strict as two-sided gates")
        if self.margin_one_sided_positive < 0.62:
            raise ValueError(
                "One-sided hybrid evidence cannot be weaker than the existing margin threshold"
            )


def decision_config() -> DecisionConfig:
    return DecisionConfig(
        **yaml.safe_load(Path(__file__).with_name("decision_config.yaml").read_text())
    )


@dataclass(frozen=True)
class DecisionEvidence:
    base: BoundaryInference
    include: np.ndarray
    exclude: np.ndarray
    balance: np.ndarray
    dominance: np.ndarray
    positive_connection: np.ndarray
    negative_connection: np.ndarray
    positive_local: np.ndarray
    negative_local: np.ndarray
    neighbor_count: np.ndarray
    relative_support: np.ndarray
    base_include: np.ndarray
    base_exclude: np.ndarray
    supporting: np.ndarray
    counterexample: np.ndarray
    positive_similarity: np.ndarray
    negative_similarity: np.ndarray
    legacy_balance: np.ndarray
    margin_include: np.ndarray
    margin_exclude: np.ndarray
    has_margin: bool
    local_configuration: tuple


def prepare_decision_evidence(
    graph: ContextGraph,
    base: BoundaryInference,
    *,
    margin: list[dict[str, Any]] | None = None,
    config: DecisionConfig = DecisionConfig(),
) -> DecisionEvidence:
    ids = [node.case_id for node in base.nodes]
    if base.graph_key != graph.key or ids != [
        case.case_id for case in graph.representation.features
    ]:
        raise ValueError("Inference and graph must have the identical population and graph key")
    count = len(ids)
    include = np.asarray([node.include_support for node in base.nodes])
    exclude = np.asarray([node.exclude_support for node in base.nodes])
    mass = include + exclude
    dominance = np.divide(include, mass, out=np.zeros(count), where=mass > 0)
    balance = include - exclude
    eligible = np.asarray([node.eligible for node in base.nodes], dtype=bool)
    mask = sparse.diags(eligible.astype(float))
    adjacency = (mask @ graph.adjacency @ mask).tocsr()
    base_include = np.asarray(
        [node.suggestion == "likely_include" for node in base.nodes], dtype=bool
    )
    base_exclude = np.asarray(
        [node.suggestion == "likely_exclude" for node in base.nodes], dtype=bool
    )
    # A neighbor counts as local evidence when the scale-free signals agree: the propagation
    # layer already labelled it, and its support is one-sided. Absolute support cannot be used
    # here because its magnitude falls as the population grows.
    positive_class = base_include & (dominance >= config.local_evidence_dominance)
    negative_class = base_exclude & ((1 - dominance) >= config.local_evidence_dominance)
    positive_connection = np.asarray([node.positive_connection for node in base.nodes])
    negative_connection = np.asarray([node.negative_connection for node in base.nodes])
    # Support relative to the strongest untaught reachable case in this population. Teachers are
    # excluded from the peak because their support is clamped to 1 and would flatten the ratio.
    taught = np.asarray([node.teaching_role != "none" for node in base.nodes], dtype=bool)
    reachable = (positive_connection > 0) | (negative_connection > 0)
    free = (~taught) & reachable
    peak = float(include[free].max()) if free.any() else 0.0
    relative_support = include / peak if peak > 0 else np.zeros(count)
    relative_support[taught] = 1.0
    positive_local, negative_local = np.zeros(count), np.zeros(count)
    neighbor_count = np.zeros(count, dtype=int)
    for index in range(count):
        start, end = adjacency.indptr[index : index + 2]
        neighbors, weights = adjacency.indices[start:end], adjacency.data[start:end]
        ranked = np.lexsort((neighbors, -weights))[: config.neighbors]
        neighbors, weights = neighbors[ranked], weights[ranked]
        neighbor_count[index] = len(neighbors)
        total = float(weights.sum())
        if total:
            positive_local[index] = float(weights[positive_class[neighbors]].sum()) / total
            negative_local[index] = float(weights[negative_class[neighbors]].sum()) / total
    positive_similarity, negative_similarity, legacy_balance = (
        np.full(count, np.nan) for _ in range(3)
    )
    margin_include, margin_exclude = np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
    if margin is not None:
        by_id = {node["case_id"]: node for node in margin}
        if len(by_id) != len(margin) or set(by_id) != set(ids):
            raise ValueError("Margin evidence must cover exactly the graph population")
        for index, identifier in enumerate(ids):
            node = by_id[identifier]
            for field, array in (
                ("positive_similarity", positive_similarity),
                ("negative_similarity", negative_similarity),
                ("margin", legacy_balance),
            ):
                value = node.get(field)
                if value is not None:
                    if not np.isfinite(value):
                        raise ValueError("Margin evidence must be finite")
                    array[index] = value
            margin_include[index] = node["suggestion"] == "likely_include"
            margin_exclude[index] = node["suggestion"] == "likely_exclude"
    return DecisionEvidence(
        base,
        include,
        exclude,
        balance,
        dominance,
        positive_connection,
        negative_connection,
        positive_local,
        negative_local,
        neighbor_count,
        relative_support,
        base_include,
        base_exclude,
        np.asarray([node.teaching_role == "supporting" for node in base.nodes], dtype=bool),
        np.asarray([node.teaching_role == "counterexample" for node in base.nodes], dtype=bool),
        positive_similarity,
        negative_similarity,
        legacy_balance,
        margin_include,
        margin_exclude,
        margin is not None,
        (config.neighbors, config.local_evidence_dominance),
    )


def margin_gate_mask(evidence: DecisionEvidence, config: DecisionConfig) -> np.ndarray:
    if config.variant.startswith("hybrid") and not evidence.has_margin:
        raise ValueError("Hybrid inference requires explicit margin evidence")
    if config.variant == "hybrid_veto":
        return ~evidence.margin_exclude
    elif config.variant == "hybrid_intersection":
        return evidence.margin_include
    elif config.variant == "hybrid_gate":
        if evidence.base.evidence_state == "supporting_only":
            gate = evidence.positive_similarity >= config.margin_one_sided_positive
        else:
            gate = (
                (evidence.positive_similarity >= config.margin_positive)
                & (evidence.legacy_balance >= config.margin_balance)
                & ~evidence.margin_exclude
            )
        return gate
    return np.ones(len(evidence.include), dtype=bool)


def decision_masks(
    evidence: DecisionEvidence, config: DecisionConfig
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if evidence.local_configuration != (config.neighbors, config.local_evidence_dominance):
        raise ValueError("Local evidence must be recomputed when its configuration changes")
    if config.variant.startswith("hybrid") and not evidence.has_margin:
        raise ValueError("Hybrid inference requires explicit margin evidence")
    one_sided = evidence.base.evidence_state in {"supporting_only", "counterexample_only"}
    minimum_connection = config.one_sided_connection if one_sided else config.include_connection
    include = (
        evidence.base_include
        & (evidence.positive_connection >= minimum_connection)
        & (evidence.positive_local >= config.local_consistency)
        & (evidence.relative_support >= config.minimum_relative_support)
        & (evidence.neighbor_count > 0)
    )
    exclude = (
        evidence.base_exclude
        & (
            evidence.negative_connection
            >= (config.one_sided_connection if one_sided else config.exclude_connection)
        )
        & (evidence.negative_local >= config.exclude_local_consistency)
        & (evidence.neighbor_count > 0)
    )
    include &= margin_gate_mask(evidence, config)
    # Teaching overrides machine gates, preserving fixed evidence independently of authorization.
    include |= evidence.supporting
    exclude |= evidence.counterexample
    return include, exclude, ~(include | exclude)


def refine_boundary(evidence: DecisionEvidence, config: DecisionConfig) -> BoundaryInference:
    start = time.perf_counter()
    include, exclude, unresolved = decision_masks(evidence, config)
    margin_pass = margin_gate_mask(evidence, config)
    support_include = decision_masks(
        evidence, DecisionConfig(**{**asdict(config), "variant": "support"})
    )[0]
    nodes = []
    for index, node in enumerate(evidence.base.nodes):
        label = (
            "likely_include"
            if include[index]
            else "likely_exclude"
            if exclude[index]
            else "unresolved"
        )
        gate = "not_used"
        reason_code, reason = node.reason_code, node.reason
        if node.teaching_role != "none":
            gate = "fixed_teaching"
        elif node.suggestion == "likely_include" and label == "unresolved":
            if evidence.positive_local[index] < config.local_consistency:
                reason_code, reason = (
                    "mixed_neighborhood",
                    "Nearby graph evidence is mixed or insufficient; abstaining.",
                )
            elif evidence.positive_connection[index] < (
                config.one_sided_connection
                if evidence.base.evidence_state == "supporting_only"
                else config.include_connection
            ):
                reason_code, reason = (
                    "insufficient_connection",
                    "Connection to supporting teaching evidence is insufficient; abstaining.",
                )
            else:
                reason_code, reason = (
                    "conservative_gate",
                    "The auxiliary margin gate is not satisfied.",
                )
        elif node.suggestion == "likely_exclude" and label == "unresolved":
            reason_code, reason = (
                "conservative_exclude_gate",
                "Counterexample evidence lacks sufficient local consistency or connection.",
            )
        elif label == "likely_include" and node.teaching_role == "none":
            reason_code, reason = (
                "conservative_include",
                "Strong graph support, sufficient teaching connection, and consistent neighborhood evidence.",
            )
        if config.variant.startswith("hybrid") and node.teaching_role == "none":
            # Report the auxiliary gate independently of whether graph evidence passed.
            gate = "passed" if margin_pass[index] else "vetoed"
            if gate == "vetoed" and support_include[index]:
                reason_code, reason = (
                    "margin_veto",
                    "Graph candidate lacks the required strongest-example/margin evidence; abstaining.",
                )
            elif label == "likely_include":
                reason += " Existing-margin evidence also passes the configured gate."

        def optional(array, row=index):
            return float(array[row]) if np.isfinite(array[row]) else None

        nodes.append(
            node.model_copy(
                update={
                    "suggestion": label,
                    "reason_code": reason_code,
                    "reason": reason,
                    "positive_local_consistency": min(1.0, float(evidence.positive_local[index])),
                    "negative_local_consistency": min(1.0, float(evidence.negative_local[index])),
                    "neighbor_count": int(evidence.neighbor_count[index]),
                    "margin_gate": gate,
                    "legacy_positive_similarity": optional(evidence.positive_similarity),
                    "legacy_negative_similarity": optional(evidence.negative_similarity),
                    "legacy_margin": optional(evidence.legacy_balance),
                }
            )
        )
    legacy_config = (
        {key: pattern_config()[key] for key in ("proposal", "similarity")}
        if config.variant.startswith("hybrid")
        else None
    )
    payload = {
        "base_result_key": evidence.base.result_key,
        "model_version": MODEL_VERSION,
        "decision": asdict(config),
        "legacy_configuration": legacy_config,
        "legacy_evidence": [
            [
                n.legacy_positive_similarity,
                n.legacy_negative_similarity,
                n.legacy_margin,
                bool(evidence.margin_include[i]),
                bool(evidence.margin_exclude[i]),
            ]
            for i, n in enumerate(nodes)
        ]
        if legacy_config
        else None,
    }
    return evidence.base.model_copy(
        update={
            "result_key": digest(payload),
            "model_version": MODEL_VERSION,
            "nodes": nodes,
            "parameters": {
                **evidence.base.parameters,
                "decision": asdict(config),
                "legacy_configuration": legacy_config,
            },
            "counts": {
                "likely_include": int(include.sum()),
                "likely_exclude": int(exclude.sum()),
                "unresolved": int(unresolved.sum()),
            },
            "runtime_ms": evidence.base.runtime_ms + (time.perf_counter() - start) * 1000,
        }
    )


def infer_governed_boundary(
    graph: ContextGraph,
    request: BoundaryProposalRequest,
    cases: list[AnnotationCase],
    *,
    eligible_ids: set[str] | None = None,
    config: DecisionConfig | None = None,
) -> BoundaryInference:
    start = time.perf_counter()
    config = config or decision_config()
    base = infer_boundary(
        graph,
        request.positive_example_ids,
        request.counterexample_ids,
        repair_action=request.repair_action,
        proposed_correction=request.proposed_correction.model_dump(mode="json")
        if request.proposed_correction
        else None,
        eligible_ids=eligible_ids,
        conditions=request.contextual_conditions,
    )
    margin = (
        strongest_example_margin(
            cases, request.model_copy(update={"contextual_conditions": []}), teacher_pairs_only=True
        )
        if config.variant.startswith("hybrid")
        else None
    )
    evidence = prepare_decision_evidence(graph, base, margin=margin, config=config)
    result = refine_boundary(evidence, config)
    result.runtime_ms = (time.perf_counter() - start) * 1000
    return result
