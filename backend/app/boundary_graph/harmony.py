"""Live HarmonyGNN + R1 repair-boundary inference -- the mechanism of the offline final evaluation.

Builds the same `BoundaryInference` contract as the clamped path, from the same shared contextual
graph, so inspection witnesses, Views 2-6 and Teach Next consume it unchanged. The network is the
evaluation's own PyTorch checkpoint (harmony_model: harmony.pt + standardiser.pt, SHA-256 checked);
the decision rule is harmony_core. reproduce/check_backend_parity.py compares both with the
reference on all 923 evaluation populations (zero Change mismatches; corpus net +2,969, 3,185
repairs). PyTorch is imported on first use, so app start-up does not pay for it.

Only the encoder input is new: HarmonyGNN embeds the whole population graph (conditions never
change the embedding), and every gate is applied on the condition-masked graph, exactly as the
clamped path and the inspection witnesses do.
"""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
from scipy import sparse

from app.schemas import BoundaryInference, BoundaryInferenceNode, BoundaryProposalRequest

from . import harmony_core as core
from .cache import digest
from .features import FEATURE_VERSION
from .graph import ContextGraph

if TYPE_CHECKING:
    import torch

    from .harmony_model import HarmonyCheckpoint

logger = logging.getLogger(__name__)

MODEL_VERSION = "harmonygnn-r1-v1"
MECHANISM = "harmonygnn_r1"
WEIGHTS_DIRECTORY = Path(__file__).with_name("harmony")
_EMBEDDINGS: OrderedDict[str, torch.Tensor] = OrderedDict()
_EMBEDDING_CACHE_SIZE = 16


@lru_cache(maxsize=1)
def harmony_checkpoint() -> HarmonyCheckpoint:
    """The frozen checkpoint, loaded once. Raises ImportError when PyTorch is missing."""
    from . import harmony_model

    return harmony_model.load_checkpoint(WEIGHTS_DIRECTORY)


def decision_parameters() -> dict[str, Any]:
    """The frozen evaluation policy (HarmonyGNN scoring, tau, R1), plus the live Keep gates."""
    return {
        "variant": "harmony_r1",
        "tau": core.TAU,
        "include_dominance": core.INCLUDE_DOMINANCE,
        "exclude_dominance": core.EXCLUDE_DOMINANCE,
        "minimum_connection": core.MINIMUM_CONNECTION,
        "one_sided_connection": core.ONE_SIDED_CONNECTION,
        "include_connection": core.INCLUDE_CONNECTION,
        "two_sided_local_consistency": core.TWO_SIDED_LOCAL_CONSISTENCY,
        "two_sided_minimum_relative_support": core.TWO_SIDED_MINIMUM_RELATIVE_SUPPORT,
        "local_evidence_dominance": core.LOCAL_EVIDENCE_DOMINANCE,
        "neighbors": core.NEIGHBORS,
        "exclude_connection": core.EXCLUDE_CONNECTION,
        "exclude_local_consistency": core.EXCLUDE_LOCAL_CONSISTENCY,
    }


def effective_gates(evidence_state: str) -> dict[str, Any]:
    """The thresholds that actually bind for this teaching state (None = not a gate)."""
    if evidence_state == "supporting_only":
        return {
            "change": {
                "connection": core.ONE_SIDED_CONNECTION,
                "learned_share": core.TAU,
                "agreement": None,
                "relative_support": None,
            },
            "keep": None,
        }
    if evidence_state == "counterexample_only":
        return {
            "change": None,
            "keep": {
                "connection": core.ONE_SIDED_CONNECTION,
                "learned_share_at_most": round(1 - core.TAU, 6),
                "agreement": core.EXCLUDE_LOCAL_CONSISTENCY,
            },
        }
    if evidence_state == "two_sided":
        return {
            "change": {
                "connection": core.INCLUDE_CONNECTION,
                "learned_share": core.INCLUDE_DOMINANCE,
                "agreement": core.TWO_SIDED_LOCAL_CONSISTENCY,
                "relative_support": core.TWO_SIDED_MINIMUM_RELATIVE_SUPPORT,
            },
            "keep": {
                "connection": core.EXCLUDE_CONNECTION,
                "learned_share_at_most": round(1 - core.EXCLUDE_DOMINANCE, 6),
                "agreement": core.EXCLUDE_LOCAL_CONSISTENCY,
            },
        }
    return {"change": None, "keep": None}


def harmony_unavailable_reason(graph: ContextGraph) -> str | None:
    """Why HarmonyGNN cannot score this graph, or None when it can."""
    try:
        checkpoint = harmony_checkpoint()
    except ImportError as error:
        return f"PyTorch is not installed in the backend environment ({error})"
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        return f"HarmonyGNN checkpoint unavailable: {error}"
    from .harmony_model import AUXILIARY_CHANNELS

    semantic = graph.representation.channels.get("semantic")
    expected = checkpoint.in_dim - 2 * len(AUXILIARY_CHANNELS)
    if semantic is None or semantic.shape[1] != expected:
        width = None if semantic is None else semantic.shape[1]
        return f"HarmonyGNN needs the {expected}-d MiniLM semantic channel; this graph has {width}"
    return None


def population_embedding(graph: ContextGraph) -> torch.Tensor:
    """Teacher embedding of the whole population graph, cached by graph and checkpoint."""
    from . import harmony_model

    checkpoint = harmony_checkpoint()
    key = f"{graph.key}:{checkpoint.sha256['harmony.pt']}:{checkpoint.sha256['standardiser.pt']}"
    if key in _EMBEDDINGS:
        _EMBEDDINGS.move_to_end(key)
        return _EMBEDDINGS[key]
    channels = graph.representation.channels
    x = harmony_model.node_features(channels["semantic"].toarray(), channels)
    embedding = harmony_model.embed(checkpoint, x, graph.adjacency.tocsr())
    _EMBEDDINGS[key] = embedding
    while len(_EMBEDDINGS) > _EMBEDDING_CACHE_SIZE:
        _EMBEDDINGS.popitem(last=False)
    return embedding


_REASONS = {
    "clamped_teaching": "Fixed human teaching evidence; authorization remains separate.",
    "outside_conditions": "Outside the structured contextual conditions.",
    "no_teaching": "No teaching evidence for this repair.",
    "disconnected": "No graph path to teaching evidence.",
    "harmony_include": "HarmonyGNN similarity to the corrected example passes the gate, the contextual connection is strong enough, and the R1 policy authorizes it.",
    "harmony_exclude": "HarmonyGNN similarity sides with the counterexample and the connection is strong enough (Keep is a live-only extension, not part of the evaluated policy).",
    "insufficient_connection": "Contextual connection to the teaching example is below the gate.",
    "insufficient_similarity": "HarmonyGNN similarity to the corrected example is below the gate (tau).",
    "conflicting_support": "HarmonyGNN similarity does not clearly side with either teaching example.",
    "mixed_neighborhood": "Nearby cases do not agree strongly enough for the R1 policy.",
    "insufficient_relative_support": "Support is below the R1 share of the strongest untaught case.",
    "no_neighbors": "The case has no graph neighbours to check agreement against.",
}


def _reason_code(
    index: int, decision: core.HarmonyDecision, positives: bool, negatives: bool
) -> str:
    """The first gate an unresolved case fails, in the order the policy applies them."""
    pc, nc = decision.positive_connection[index], decision.negative_connection[index]
    share = decision.dominance[index]
    if decision.neighbour_count[index] == 0:
        return "no_neighbors"
    if decision.one_sided:
        if positives:
            if pc < core.ONE_SIDED_CONNECTION:
                return "insufficient_connection"
            return "insufficient_similarity" if share < core.TAU else "mixed_neighborhood"
        if nc < core.ONE_SIDED_CONNECTION:
            return "insufficient_connection"
        return "insufficient_similarity" if (1 - share) < core.TAU else "mixed_neighborhood"
    if share >= core.INCLUDE_DOMINANCE:
        if pc < core.INCLUDE_CONNECTION:
            return "insufficient_connection"
        if decision.positive_local[index] < core.TWO_SIDED_LOCAL_CONSISTENCY:
            return "mixed_neighborhood"
        return "insufficient_relative_support"
    if (1 - share) >= core.EXCLUDE_DOMINANCE:
        return "insufficient_connection" if nc < core.EXCLUDE_CONNECTION else "mixed_neighborhood"
    return "conflicting_support"


def infer_harmony_boundary(
    graph: ContextGraph,
    request: BoundaryProposalRequest,
    *,
    eligible_ids: set[str] | None = None,
) -> BoundaryInference:
    start = time.perf_counter()
    ids = [feature.case_id for feature in graph.representation.features]
    indexes = {identifier: index for index, identifier in enumerate(ids)}
    positives, negatives = (
        sorted(set(request.positive_example_ids)),
        sorted(set(request.counterexample_ids)),
    )
    if set(positives) & set(negatives):
        raise ValueError("A case cannot have both teaching roles")
    if (set(positives) | set(negatives)) - set(ids):
        raise ValueError("Teaching examples must belong to the normalized-mention graph population")
    eligible_ids = set(ids) if eligible_ids is None else eligible_ids
    if eligible_ids - set(ids):
        raise ValueError("Eligible cases must belong to the graph population")
    if (set(positives) | set(negatives)) - eligible_ids:
        raise ValueError("Teaching evidence conflicts with structured contextual conditions")
    if not request.repair_action.strip():
        raise ValueError("A concrete repair action is required")
    eligible = np.asarray([identifier in eligible_ids for identifier in ids])
    positive_indexes = [indexes[identifier] for identifier in positives]
    negative_indexes = [indexes[identifier] for identifier in negatives]
    # Conditions constrain the existing graph (never add edges); the embedding sees the whole
    # population, exactly as in the evaluation.
    mask = sparse.diags(eligible.astype(float))
    adjacency = (mask @ graph.adjacency @ mask).tocsr()
    from . import harmony_model

    embedding = population_embedding(graph)
    signed = harmony_model.prototype_scores(embedding, positive_indexes, negative_indexes)
    decision = core.decide(adjacency, signed, positive_indexes, negative_indexes, tau=core.TAU)
    evidence_state = (
        "two_sided"
        if positives and negatives
        else "supporting_only"
        if positives
        else "counterexample_only"
        if negatives
        else "no_teaching"
    )
    teaching = set(positive_indexes) | set(negative_indexes)
    nodes = []
    for index, identifier in enumerate(ids):
        role = (
            "supporting"
            if index in positive_indexes
            else "counterexample"
            if index in negative_indexes
            else "none"
        )
        include = bool(decision.include[index]) and bool(eligible[index])
        exclude = bool(decision.exclude[index]) and bool(eligible[index]) and not include
        if role != "none":
            reason_code = "clamped_teaching"
        elif not eligible[index]:
            reason_code = "outside_conditions"
        elif evidence_state == "no_teaching":
            reason_code = "no_teaching"
        elif decision.positive_connection[index] <= 0 and decision.negative_connection[index] <= 0:
            reason_code = "disconnected"
        elif include:
            reason_code = "harmony_include"
        elif exclude:
            reason_code = "harmony_exclude"
        else:
            reason_code = _reason_code(index, decision, bool(positives), bool(negatives))
        include_support, exclude_support = (float(value) for value in decision.support[index])
        nodes.append(
            BoundaryInferenceNode(
                case_id=identifier,
                suggestion="likely_include"
                if include
                else "likely_exclude"
                if exclude
                else "unresolved",
                teaching_role=role,
                include_support=min(1.0, max(0.0, include_support)),
                exclude_support=min(1.0, max(0.0, exclude_support)),
                support_balance=max(-1.0, min(1.0, include_support - exclude_support)),
                evidence_mass=min(1.0, include_support + exclude_support),
                positive_connection=float(decision.positive_connection[index]),
                negative_connection=float(decision.negative_connection[index]),
                eligible=bool(eligible[index]),
                reason_code=reason_code,
                reason=_REASONS[reason_code],
                positive_local_consistency=min(1.0, float(decision.positive_local[index])),
                negative_local_consistency=min(1.0, float(decision.negative_local[index])),
                neighbor_count=int(decision.neighbour_count[index]),
                margin_gate="fixed_teaching" if index in teaching else "not_used",
            )
        )
    checkpoint = harmony_checkpoint()
    parameters = {
        "mechanism": MECHANISM,
        "backbone": {
            "model": "HarmonyGNN (teacher encoder, inference only)",
            "framework": f"PyTorch {harmony_model.TORCH_VERSION}",
            "channels": checkpoint.channels,
            "heads": checkpoint.heads,
            "checkpoint_sha256": checkpoint.sha256["harmony.pt"],
            "standardiser_sha256": checkpoint.sha256["standardiser.pt"],
        },
        "support_semantics": (
            "include_support = (1 + clip(score / spread, -1, 1)) / 2 with score = cos(cell, "
            "supporting prototype) - cos(cell, counterexample prototype) in the HarmonyGNN "
            "embedding; evidence_mass is 1"
        ),
        "decision": decision_parameters(),
        "gates": effective_gates(evidence_state),
        "keep_policy": "live-only extension of the evaluated policy",
    }
    payload = {
        "model_version": MODEL_VERSION,
        "graph_key": graph.key,
        "repair_action": request.repair_action,
        "proposed_correction": request.proposed_correction.model_dump(mode="json")
        if request.proposed_correction
        else None,
        "positive_example_ids": positives,
        "counterexample_ids": negatives,
        "eligible_ids": sorted(eligible_ids),
        "conditions": request.contextual_conditions,
        "parameters": parameters,
    }
    result = BoundaryInference(
        result_key=digest(payload),
        model_version=MODEL_VERSION,
        graph_key=graph.key,
        representation_key=graph.representation.key,
        feature_version=FEATURE_VERSION,
        encoder_version=graph.representation.encoder_version,
        graph_configuration=asdict(graph.config),
        parameters=parameters,
        repair_action=request.repair_action,
        proposed_correction=request.proposed_correction.model_dump(mode="json")
        if request.proposed_correction
        else None,
        population_ids=ids,
        positive_example_ids=positives,
        counterexample_ids=negatives,
        conditions=request.contextual_conditions,
        evidence_state=evidence_state,
        nodes=nodes,
        counts={
            label: sum(node.suggestion == label for node in nodes)
            for label in ("likely_include", "likely_exclude", "unresolved")
        },
        converged=True,
        iterations=0,
        maximum_update=0.0,
        runtime_ms=(time.perf_counter() - start) * 1000,
    )
    logger.debug("HarmonyGNN inference over %d cases in %.1f ms", len(ids), result.runtime_ms)
    return result
