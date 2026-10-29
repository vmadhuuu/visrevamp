from __future__ import annotations

import hashlib
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
from scipy import sparse
from sklearn.cluster import DBSCAN
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler, normalize

from app.core.parallel_runtime import run_numba_parallel

PROJECTION_VERSION = "record-context-umap-v1"
FEATURE_SOURCE = "local-tfidf+categorical+numeric-row-context-v1"
RANDOM_STATE = 42
DEFAULT_MAX_ROWS = 5_000

ColumnSpec = tuple[str, str, str]


def _normalized(value: Any) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _is_numeric(primitive_type: str) -> bool:
    kind = primitive_type.casefold()
    return any(token in kind for token in ("int", "float", "double", "decimal", "number"))


def _stable_sample(rows: list[dict[str, Any]], max_rows: int) -> tuple[list[dict[str, Any]], bool]:
    if len(rows) <= max_rows:
        return rows, False
    anchor_count = min(250, max_rows)
    anchors = rows[:anchor_count]
    remainder = sorted(
        rows[anchor_count:],
        key=lambda row: hashlib.sha256(str(row["__row_id"]).encode()).digest(),
    )[: max_rows - anchor_count]
    return anchors + remainder, True


def _documents(rows: list[dict[str, Any]], columns: tuple[ColumnSpec, ...]) -> list[str]:
    documents: list[str] = []
    for row in rows:
        fields = []
        for source_name, display_name, _ in columns:
            value = _normalized(row.get(source_name))
            if value:
                fields.append(f"{display_name} {value}")
        documents.append(" | ".join(fields) or "empty record")
    return documents


def _categorical_features(
    rows: list[dict[str, Any]], columns: tuple[ColumnSpec, ...]
) -> sparse.csr_matrix:
    row_tokens: list[list[str]] = []
    counts: Counter[str] = Counter()
    for row in rows:
        tokens = []
        for source_name, _, primitive_type in columns:
            if _is_numeric(primitive_type):
                continue
            value = _normalized(row.get(source_name))
            if value:
                token = f"{source_name}={value}"
                tokens.append(token)
                counts[token] += 1
        row_tokens.append(tokens)
    repeated = {token for token, count in counts.items() if count >= 2}
    if not repeated:
        return sparse.csr_matrix((len(rows), 0), dtype=np.float32)
    encoded = [{token: 1.0 for token in tokens if token in repeated} for tokens in row_tokens]
    return DictVectorizer(sparse=True, dtype=np.float32).fit_transform(encoded).tocsr()


def _numeric_features(
    rows: list[dict[str, Any]], columns: tuple[ColumnSpec, ...]
) -> sparse.csr_matrix:
    numeric_columns = [source_name for source_name, _, kind in columns if _is_numeric(kind)]
    if not numeric_columns:
        return sparse.csr_matrix((len(rows), 0), dtype=np.float32)
    matrix = np.full((len(rows), len(numeric_columns)), np.nan, dtype=np.float32)
    for row_index, row in enumerate(rows):
        for column_index, source_name in enumerate(numeric_columns):
            try:
                matrix[row_index, column_index] = float(row.get(source_name))
            except (TypeError, ValueError):
                continue
    for column_index in range(matrix.shape[1]):
        values = matrix[:, column_index]
        finite = values[np.isfinite(values)]
        fill = float(np.median(finite)) if finite.size else 0.0
        values[~np.isfinite(values)] = fill
    scaled = StandardScaler().fit_transform(matrix).astype(np.float32) * 0.35
    return sparse.csr_matrix(scaled)


def _feature_matrix(
    rows: list[dict[str, Any]], columns: tuple[ColumnSpec, ...]
) -> sparse.csr_matrix:
    documents = _documents(rows, columns)
    text = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=1,
        max_features=2_048,
        sublinear_tf=True,
        dtype=np.float32,
    ).fit_transform(documents)
    categorical = _categorical_features(rows, columns) * 0.75
    numeric = _numeric_features(rows, columns)
    features = sparse.hstack([text, categorical, numeric], format="csr", dtype=np.float32)
    return normalize(features, norm="l2", copy=False).tocsr()


def _small_sample_layout(row_count: int) -> np.ndarray:
    if row_count == 1:
        return np.array([[0.0, 0.0]], dtype=np.float32)
    angles = np.linspace(0, 2 * np.pi, row_count, endpoint=False)
    return np.column_stack([np.cos(angles), np.sin(angles)]).astype(np.float32)


def _cluster_labels(features: sparse.csr_matrix) -> np.ndarray:
    if features.shape[0] < 4:
        return np.full(features.shape[0], -1, dtype=np.int32)
    min_samples = min(5, max(2, round(math.log2(features.shape[0]))))
    return DBSCAN(eps=0.38, min_samples=min_samples, metric="cosine").fit_predict(features)


def _representatives(features: sparse.csr_matrix, cluster_labels: np.ndarray) -> dict[int, int]:
    representatives: dict[int, int] = {}
    for label in sorted(set(int(value) for value in cluster_labels if value >= 0)):
        indices = np.flatnonzero(cluster_labels == label)
        if len(indices) < 2:
            continue
        centroid = sparse.csr_matrix(features[indices].mean(axis=0))
        similarities = cosine_similarity(features[indices], centroid).ravel()
        representatives[label] = int(indices[int(np.argmax(similarities))])
    return representatives


@lru_cache(maxsize=32)
def compute_record_projection(
    table_id: str,
    parquet_path: str,
    table_version: int,
    columns: tuple[ColumnSpec, ...],
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    del table_id, table_version  # Included in the cache key to invalidate stable results.
    raw_rows = pq.read_table(Path(parquet_path)).to_pylist()
    return compute_rows_projection(raw_rows, columns, max_rows=max_rows)


def compute_rows_projection(
    raw_rows: list[dict[str, Any]],
    columns: tuple[ColumnSpec, ...],
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
    source_row_count: int | None = None,
) -> dict[str, Any]:
    """Project an already bounded row slice using the same local feature pipeline."""
    stable_rows = [
        row for row in raw_rows if row.get("__row_id") is not None and str(row["__row_id"]).strip()
    ]
    rows, truncated = _stable_sample(stable_rows, max_rows)
    source_count = source_row_count if source_row_count is not None else len(raw_rows)
    truncated = truncated or source_count > len(rows)
    if not rows:
        return {
            "projection_type": "umap",
            "layout_method": "empty",
            "projection_version": PROJECTION_VERSION,
            "feature_source": FEATURE_SOURCE,
            "metric": "cosine",
            "random_state": RANDOM_STATE,
            "row_count": 0,
            "source_row_count": source_count,
            "truncated": truncated,
            "points": [],
        }

    features = _feature_matrix(rows, columns)
    row_count = len(rows)
    if row_count < 4:
        coordinates = _small_sample_layout(row_count)
        layout_method = "small-sample-deterministic"
        neighbors_requested = max(0, row_count - 1)
    else:
        from umap import UMAP

        neighbors_requested = min(15, row_count - 1)
        coordinates = run_numba_parallel(
            lambda: UMAP(
                n_components=2,
                n_neighbors=neighbors_requested,
                min_dist=0.18,
                spread=1.0,
                metric="cosine",
                init="random",
                random_state=RANDOM_STATE,
                n_jobs=1,
            ).fit_transform(features)
        )
        layout_method = "umap"

    neighbor_count = min(6, row_count)
    nearest = NearestNeighbors(n_neighbors=neighbor_count, metric="cosine", algorithm="brute")
    nearest.fit(features)
    distances, neighbor_indices = nearest.kneighbors(features)
    clusters = _cluster_labels(features)
    representatives = _representatives(features, clusters)
    row_ids = [str(row["__row_id"]) for row in rows]

    points = []
    for index, row_id in enumerate(row_ids):
        related = []
        for neighbor_index, distance in zip(neighbor_indices[index], distances[index], strict=True):
            if int(neighbor_index) == index:
                continue
            related.append(
                {
                    "row_id": row_ids[int(neighbor_index)],
                    "similarity": round(max(0.0, 1.0 - float(distance)), 6),
                }
            )
            if len(related) == 5:
                break
        cluster_number = int(clusters[index])
        is_representative = cluster_number >= 0 and representatives.get(cluster_number) == index
        points.append(
            {
                "row_id": row_id,
                "x": round(float(coordinates[index, 0]), 6),
                "y": round(float(coordinates[index, 1]), 6),
                "cluster_id": f"similarity-{cluster_number + 1}" if cluster_number >= 0 else None,
                "nearest_neighbors": related,
                "is_representative": is_representative,
                "representative_reason": (
                    "Nearest record to the cluster centroid in record-context feature space"
                    if is_representative
                    else None
                ),
            }
        )

    return {
        "projection_type": "umap",
        "layout_method": layout_method,
        "projection_version": PROJECTION_VERSION,
        "feature_source": FEATURE_SOURCE,
        "metric": "cosine",
        "random_state": RANDOM_STATE,
        "row_count": row_count,
        "source_row_count": source_count,
        "truncated": truncated,
        "parameters": {
            "n_neighbors": neighbors_requested,
            "min_dist": 0.18,
            "cluster_method": "dbscan-cosine",
            "cluster_eps": 0.38,
        },
        "points": points,
    }
