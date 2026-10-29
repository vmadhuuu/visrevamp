"""Read-only graph witnesses/context for the shared result. Never changes inference decisions."""

from __future__ import annotations

import heapq
import math
import time

import numpy as np
from scipy import sparse

from app.schemas import AnnotationCase, BoundaryInference, BoundaryTeachingWitness

from .graph import ContextGraph
from .representation import CHANNELS

INSPECTION_VERSION = "clamped-graph-path-inspection-v1"


def _paths(adjacency, roots, blocked):
    count = adjacency.shape[0]
    distances = np.full(count, np.inf)
    owners = np.full(count, count, dtype=int)
    parents = np.full(count, -1, dtype=int)
    queue = []
    for root in roots:
        distances[root], owners[root] = 0, root
        heapq.heappush(queue, (0.0, root, root))
    root_set = set(roots)
    while queue:
        distance, owner, source = heapq.heappop(queue)
        if (distance, owner) != (distances[source], owners[source]):
            continue
        start, end = adjacency.indptr[source : source + 2]
        for target, weight in zip(
            adjacency.indices[start:end], adjacency.data[start:end], strict=True
        ):
            target = int(target)
            if target in blocked or target in root_set:
                continue
            candidate = distance - math.log(min(1.0, float(weight)))
            if (candidate, owner) < (distances[target], owners[target]):
                distances[target], owners[target], parents[target] = candidate, owner, source
                heapq.heappush(queue, (candidate, owner, target))
    return distances, owners, parents


def _scalar(value):
    return value if isinstance(value, (str, int, float, bool)) or value is None else None


def _values(value):
    return [_scalar(cell) for cell in value] if isinstance(value, list) else []


def inspection_case(case: AnnotationCase) -> AnnotationCase:
    """Copy explicit observable fields; never serialize arbitrary risk/evaluation dictionaries."""
    neighbors = case.row_context.get("neighboring_rows", [])
    return AnnotationCase(
        annotation_id=case.annotation_id,
        dataset_id=case.dataset_id,
        table_id=case.table_id,
        row_index=case.row_index,
        column_index=case.column_index,
        surface_value=case.surface_value,
        current_predicted_entity=case.current_predicted_entity,
        candidate_entities=[
            candidate.model_copy(update={"evidence": {}}) for candidate in case.candidate_entities
        ],
        row_context={
            "values": _values(case.row_context.get("values", [])),
            "neighboring_rows": [_values(row) for row in neighbors]
            if isinstance(neighbors, list)
            else [],
            "target_row_offset": _scalar(case.row_context.get("target_row_offset", 0)),
        },
        column_context={"header": _scalar(case.column_context.get("header", ""))},
        table_context={
            "headers": _values(case.table_context.get("headers", [])),
            "caption": _scalar(case.table_context.get("caption", "")),
            "name": _scalar(case.table_context.get("name", "")),
        },
        dataset_metadata={
            "annotation_type": _scalar(case.dataset_metadata.get("annotation_type", "CEA"))
        },
    )


def attach_inspection_evidence(
    graph: ContextGraph, result: BoundaryInference, cases: list[AnnotationCase]
) -> BoundaryInference:
    start = time.perf_counter()
    ids = [feature.case_id for feature in graph.representation.features]
    if result.graph_key != graph.key or [node.case_id for node in result.nodes] != ids:
        raise ValueError("Inspection requires the exact inference graph and population")
    by_id = {case.annotation_id: case for case in cases}
    if len(by_id) != len(cases) or set(by_id) != set(ids):
        raise ValueError("Inspection context must cover exactly the inference population")
    indexes = {identifier: i for i, identifier in enumerate(ids)}
    eligible = np.asarray([node.eligible for node in result.nodes], dtype=float)
    mask = sparse.diags(eligible)
    adjacency = (mask @ graph.adjacency @ mask).tocsr()
    positives = [indexes[identifier] for identifier in result.positive_example_ids]
    negatives = [indexes[identifier] for identifier in result.counterexample_ids]
    positive_paths = _paths(adjacency, positives, set(negatives))
    negative_paths = _paths(adjacency, negatives, set(positives))
    edges = {}

    def witness(index, paths, expected):
        distances, owners, parents = paths
        strength = float(np.exp(-distances[index]))
        if not math.isclose(strength, expected, abs_tol=1e-12):
            raise ValueError("Inspection path must agree with frozen inference connection")
        if not np.isfinite(distances[index]):
            return None
        path = [index]
        while parents[path[-1]] >= 0:
            path.append(int(parents[path[-1]]))
            if len(path) > len(ids):
                raise ValueError("Cyclic inspection path")
        channels = {}
        if len(path) > 1:
            pair = tuple(sorted(path[:2]))
            if pair not in edges:
                edges[pair] = {
                    channel: max(-1.0, min(1.0, value))
                    if graph.representation.channels[channel][pair[0]].nnz
                    and graph.representation.channels[channel][pair[1]].nnz
                    else None
                    for channel, value in graph.edge_evidence(*pair).items()
                }
            channels = edges[pair]
        return BoundaryTeachingWitness(
            teaching_case_id=ids[owners[index]],
            path_case_ids=[ids[i] for i in path],
            connection_strength=strength,
            first_hop_channels=channels,
            leading_channels=sorted(
                (name for name, value in channels.items() if value is not None),
                key=lambda name: (
                    -channels[name] * graph.config.weights[CHANNELS.index(name)],
                    name,
                ),
            )[:2],
        )

    nodes = [
        node.model_copy(
            update={
                "supporting_witness": witness(i, positive_paths, node.positive_connection),
                "counterexample_witness": witness(i, negative_paths, node.negative_connection),
            }
        )
        for i, node in enumerate(result.nodes)
    ]
    return result.model_copy(
        update={
            "nodes": nodes,
            "inspection_cases": [inspection_case(by_id[identifier]) for identifier in ids],
            "inspection_version": INSPECTION_VERSION,
            "inspection_runtime_ms": (time.perf_counter() - start) * 1000,
        }
    )
