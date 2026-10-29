"""Selects the live repair-boundary mechanism and keeps every caller on the same one."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import yaml

from app.schemas import AnnotationCase, BoundaryInference, BoundaryProposalRequest

from . import harmony
from .graph import ContextGraph
from .refinement import MODEL_VERSION as CONSERVATIVE_MODEL_VERSION
from .refinement import decision_config, infer_governed_boundary

logger = logging.getLogger(__name__)

Mechanism = Literal["harmonygnn_r1", "conservative_clamped"]


@dataclass(frozen=True)
class LiveMechanismConfig:
    mechanism: Mechanism = "harmonygnn_r1"

    def __post_init__(self):
        if self.mechanism not in ("harmonygnn_r1", "conservative_clamped"):
            raise ValueError(f"Unknown live mechanism: {self.mechanism}")


def live_mechanism_config() -> LiveMechanismConfig:
    return LiveMechanismConfig(
        **yaml.safe_load(Path(__file__).with_name("live_mechanism.yaml").read_text())
    )


def _conservative(graph, request, cases, eligible_ids, fallback: str | None = None):
    result = infer_governed_boundary(graph, request, cases, eligible_ids=eligible_ids)
    extra = {
        "mechanism": "conservative_clamped",
        **({"mechanism_fallback": fallback} if fallback else {}),
    }
    return result.model_copy(update={"parameters": {**result.parameters, **extra}})


def infer_live_boundary(
    graph: ContextGraph,
    request: BoundaryProposalRequest,
    cases: list[AnnotationCase],
    *,
    eligible_ids: set[str] | None = None,
    mechanism: Mechanism | None = None,
) -> BoundaryInference:
    """The one entry point for live proposals (proposal route and Teach Next previews)."""
    chosen = mechanism or live_mechanism_config().mechanism
    if chosen == "conservative_clamped":
        return _conservative(graph, request, cases, eligible_ids)
    reason = harmony.harmony_unavailable_reason(graph)
    if reason is None:
        return harmony.infer_harmony_boundary(graph, request, eligible_ids=eligible_ids)
    # Visible, recorded fallback: the result names the model that actually ran.
    logger.warning("HarmonyGNN unavailable, using the conservative clamped path: %s", reason)
    return _conservative(graph, request, cases, eligible_ids, fallback=reason)


def mechanism_of(result: BoundaryInference) -> Mechanism:
    """Which mechanism produced a result, from its own metadata."""
    if result.model_version == harmony.MODEL_VERSION:
        if result.parameters.get("decision") != harmony.decision_parameters():
            raise ValueError("HarmonyGNN result was produced with a different frozen policy")
        return "harmonygnn_r1"
    if result.model_version == CONSERVATIVE_MODEL_VERSION and result.parameters.get(
        "decision"
    ) == asdict(decision_config()):
        return "conservative_clamped"
    raise ValueError("Result was not produced by a frozen live mechanism")
