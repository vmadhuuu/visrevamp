"""Cached exact contextual kNN. Sparse output and bounded query blocks; no NxN allocation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from scipy import sparse

from .cache import atomic_json, digest, save_matrix
from .representation import CHANNELS, WEIGHTS, CaseRepresentation


@dataclass(frozen=True)
class GraphConfig:
    k: int = 15
    seed: int = 0
    weights: tuple[float, ...] = WEIGHTS
    minimum_similarity: float = 0.35
    minimum_semantic: float = 0.45
    minimum_schema: float = 0.65
    block_size: int = 128

    def __post_init__(self) -> None:
        if self.k < 1 or self.block_size < 1:
            raise ValueError("k and block_size must be positive")
        for threshold in (self.minimum_similarity, self.minimum_semantic, self.minimum_schema):
            if not 0 < threshold <= 1:
                raise ValueError("Graph thresholds must be in (0, 1]")
        if (
            len(self.weights) != len(CHANNELS)
            or any(not np.isfinite(w) or w < 0 for w in self.weights)
            or not sum(self.weights)
        ):
            raise ValueError("Invalid graph channel weights")


class NeighborGraphBuilder(Protocol):
    version: str

    def build(
        self, representation: CaseRepresentation, config: GraphConfig
    ) -> sparse.csr_matrix: ...


class ExactContextualKnn:
    version = "exact-block-cosine-contextual-union-knn-v1"

    def build(self, representation: CaseRepresentation, config: GraphConfig) -> sparse.csr_matrix:
        features = representation.features
        count = len(features)
        if count < 2:
            return sparse.csr_matrix((count, count), dtype=np.float32)
        fused = representation.fused(config.weights)
        semantic, schema = (representation.channels[name] for name in ("semantic", "schema"))
        contextual = np.asarray([case.has_context for case in features])
        named_schema = np.asarray([bool(case.schema_text) for case in features])
        rows, columns, data = [], [], []
        # Even a small population is processed in sub-population blocks, never a full NxN array.
        block_size = min(config.block_size, max(1, count // 2))
        for start in range(0, count, block_size):
            end = min(start + block_size, count)
            similarities = (fused[start:end] @ fused.T).toarray()
            semantic_similarity = (semantic[start:end] @ semantic.T).toarray()
            schema_similarity = (schema[start:end] @ schema.T).toarray()
            for local, source in enumerate(range(start, end)):
                allowed = contextual & contextual[source]
                allowed &= (semantic_similarity[local] >= config.minimum_semantic) | (
                    (schema_similarity[local] >= config.minimum_schema)
                    & named_schema
                    & named_schema[source]
                )
                allowed &= similarities[local] >= config.minimum_similarity
                allowed[source] = False
                candidates = np.flatnonzero(allowed)
                # Canonical case-ID order supplies deterministic tie breaking. Exact search uses no RNG.
                ranked = candidates[np.lexsort((candidates, -similarities[local, candidates]))][
                    : config.k
                ]
                rows.extend([source] * len(ranked))
                columns.extend(ranked.tolist())
                data.extend(np.clip(similarities[local, ranked], 0, 1).tolist())
        directed = sparse.csr_matrix(
            (data, (rows, columns)), shape=(count, count), dtype=np.float32
        )
        graph = directed.maximum(directed.T).tocsr()
        graph.setdiag(0)
        graph.eliminate_zeros()
        graph.sort_indices()
        return graph


@dataclass(frozen=True)
class ContextGraph:
    key: str
    representation: CaseRepresentation
    adjacency: sparse.csr_matrix
    config: GraphConfig
    builder_version: str
    cache_hit: bool

    def edge_evidence(self, source: int, target: int) -> dict[str, float]:
        if not self.adjacency[source, target]:
            return {}
        return {
            name: float(matrix[source].multiply(matrix[target]).sum())
            for name, matrix in self.representation.channels.items()
        }


def prepare_graph(
    representation: CaseRepresentation,
    root: Path,
    config: GraphConfig = GraphConfig(),
    builder: NeighborGraphBuilder | None = None,
) -> ContextGraph:
    ids = [case.case_id for case in representation.features]
    scopes = {
        (case.dataset_id, case.annotation_type, case.normalized_mention)
        for case in representation.features
    }
    if len(scopes) > 1:
        raise ValueError(
            "A boundary graph must contain exactly one dataset, task, and normalized mention population"
        )
    if ids != sorted(set(ids)):
        raise ValueError("Graph cases must have unique, canonical case-ID order")
    builder = builder or ExactContextualKnn()
    key = digest(
        {"representation": representation.key, "config": asdict(config), "builder": builder.version}
    )
    directory = root / key
    try:
        metadata = json.loads((directory / "graph.json").read_text())
        adjacency = sparse.load_npz(directory / "adjacency.npz").tocsr()
        if (
            metadata["key"] != key
            or metadata["case_ids"] != ids
            or adjacency.shape != (len(ids), len(ids))
            or not np.isfinite(adjacency.data).all()
            or np.any(adjacency.diagonal())
            or np.any(adjacency.data <= 0)
            or np.any(adjacency.data > 1.00001)
            or (adjacency != adjacency.T).nnz
        ):
            raise ValueError("Invalid cached graph")
        return ContextGraph(key, representation, adjacency, config, builder.version, True)
    except (OSError, ValueError, KeyError, EOFError):
        pass
    adjacency = builder.build(representation, config)
    save_matrix(directory / "adjacency.npz", adjacency)
    atomic_json(
        directory / "graph.json",
        {
            "key": key,
            "case_ids": ids,
            "config": asdict(config),
            "builder_version": builder.version,
            "representation_key": representation.key,
        },
    )
    return ContextGraph(key, representation, adjacency, config, builder.version, False)
