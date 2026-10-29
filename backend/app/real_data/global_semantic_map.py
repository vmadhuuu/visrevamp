from __future__ import annotations

import csv
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
from sklearn.cluster import AgglomerativeClustering, MiniBatchKMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import select
from sqlalchemy.orm import Session
from umap import UMAP

from app.core.parallel_runtime import run_numba_parallel
from app.db.models import AnnotationCaseRecord, Dataset, ProvisionalPattern, RiskRegion
from app.real_data.discovery import (
    DATASET_IDS,
    TOUGH_ROOT,
    _biodiv_case_pool,
    _tough_tables,
)
from app.schemas import GlobalSemanticMapResponse, SemanticMapPoint, SemanticTargetCorpus

logger = logging.getLogger(__name__)
GLOBAL_SEMANTIC_MAP_VERSION = "cross-dataset-context-tfidf-svd-landmark-umap-kmeans-v8"
REPRESENTATION_VERSION = "deterministic-context-tfidf-v2"
MINILM_REPRESENTATION_VERSION = "minilm-context-embeddings-v1"
PROJECTION_VERSION = "global-context-cosine-landmark-umap-barycentric-v6"
CLUSTERING_VERSION = "landmark-umap-agglomerative-context-v2"
TOUGH_PROJECTION_SAMPLE_STRIDE = 10


@dataclass(frozen=True)
class GlobalProjection:
    target_ids: tuple[str, ...]
    table_ids: tuple[str, ...]
    surface_values: tuple[str, ...]
    xs: np.ndarray
    ys: np.ndarray
    cluster_ids: np.ndarray
    landscape_points: tuple[dict[str, Any], ...]
    clusters: tuple[dict[str, Any], ...]


def _context_text(row: dict[str, Any]) -> str:
    # Benchmark headers are frequently positional (col0, col1, ...), so they are
    # removed rather than allowed to dominate the semantic representation.
    value = " | ".join(
        str(row.get(field) or "")
        for field in ("raw_value", "normalized_header", "row_context", "schema_context")
    )
    return re.sub(r"\bcol\d+\b", " ", value, flags=re.IGNORECASE)


def minilm_context_text(row: dict[str, Any]) -> str:
    """The text MiniLM embeds for the View 2 preview map: the cell's value, then its row and table
    context. Positional headers (col0, col1, ...) are removed, as for the TF-IDF map."""
    parts = [
        f"Mention: {row.get('raw_value') or ''}",
        f"Row: {row.get('row_context') or ''}",
        f"Table: {row.get('schema_context') or ''}",
    ]
    return re.sub(r"\bcol\d+\b", " ", "\n".join(parts), flags=re.IGNORECASE)


def _scale_axis(values: np.ndarray) -> np.ndarray:
    if len(values) <= 1:
        return np.full(len(values), 0.5)
    lower, upper = np.quantile(values, [0.01, 0.99])
    if float(upper - lower) < 1e-9:
        lower, upper = float(values.min()), float(values.max())
    if float(upper - lower) < 1e-9:
        return np.linspace(0.15, 0.85, len(values))
    return 0.04 + 0.92 * np.clip((values - lower) / (upper - lower), 0, 1)


_LABEL_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Airports / transport", ("airport", "airline", "flight", "station", "railway", "transport")),
    (
        "Sports / leagues",
        ("league", "football", "rugby", "athletics", "team", "season", "division"),
    ),
    (
        "Government / politics",
        ("party", "election", "minister", "parliament", "liberal", "conservative", "labour"),
    ),
    ("Legal / legislation", ("act", "amendment", "law", "court", "legal")),
    (
        "Publication / media",
        ("film", "album", "song", "book", "publication", "newspaper", "television", "radio"),
    ),
    (
        "Geographic / places",
        (
            "city",
            "country",
            "state",
            "province",
            "county",
            "river",
            "island",
            "united states",
            "kingdom",
        ),
    ),
    (
        "People / organizations",
        ("person", "born", "john", "james", "william", "company", "organization", "university"),
    ),
    ("Year / date", ("year", "date", "january", "february", "march", "april", "2010", "2015")),
    ("Science / nature", ("species", "genus", "family", "chemical", "planet", "astronomy")),
)


def _cluster_label(terms: list[str], used: Counter[str]) -> str:
    weighted = {label: 0.0 for label, _ in _LABEL_RULES}
    for rank, term in enumerate(terms[:30]):
        for label, keywords in _LABEL_RULES:
            if any(keyword in term for keyword in keywords):
                weighted[label] += 1 / (rank + 1)
    best, score = max(weighted.items(), key=lambda item: item[1])
    if score <= 0:
        best = "Sparse / unclear context"
    used[best] += 1
    if used[best] == 1:
        return best
    qualifier = next(
        (
            term.title()
            for term in terms
            if len(term) > 3 and term.casefold() not in best.casefold()
        ),
        str(used[best]),
    )
    return f"{best} · {qualifier}"


def build_global_projection(
    rows: list[dict[str, Any]],
    *,
    cluster_count: int = 10,
    semantic_vectors: np.ndarray | None = None,
) -> GlobalProjection:
    """Build a deterministic, label-blind corpus projection and weighted map cells."""
    if not rows:
        return GlobalProjection((), (), (), np.array([]), np.array([]), np.array([]), (), ())
    texts = [_context_text(row) for row in rows]
    vectorizer = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        max_features=8192,
        min_df=1 if len(rows) < 100 else 8,
        max_df=1.0 if len(rows) < 100 else 0.95,
        sublinear_tf=True,
        stop_words="english",
    )
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        matrix = TfidfVectorizer(lowercase=True, token_pattern=r"(?u)\b\w+\b").fit_transform(
            [text or str(index) for index, text in enumerate(texts)]
        )
    component_count = min(32, matrix.shape[0] - 1, matrix.shape[1] - 1)
    if component_count > 0:
        semantic = TruncatedSVD(n_components=component_count, random_state=0).fit_transform(matrix)
    else:
        semantic = np.zeros((len(rows), 2), dtype=float)
    if semantic.shape[1] < 2:
        semantic = np.column_stack([semantic[:, 0], np.zeros(len(rows))])
    if semantic_vectors is not None:
        # Preview representation: precomputed unit-length MiniLM vectors replace TF-IDF/SVD for
        # placement and regions. On unit vectors Euclidean distance orders neighbours exactly as
        # cosine does, so k-means, interpolation and UMAP agree. TF-IDF still names the regions.
        semantic = np.asarray(semantic_vectors, dtype=np.float32)
    resolved_cluster_count = max(1, min(cluster_count, len(rows)))
    manifold_assignments: np.ndarray | None = None
    # ConceptViz projects the complete feature population with UMAP before
    # screen-space hexbinning. Preserve that manifold here instead of arranging
    # cluster centroids and adding small local offsets, which manufactured long
    # Voronoi-like borders unrelated to target-level neighborhood structure.
    if len(rows) >= 32 and semantic.shape[1] >= 2:
        if len(rows) > 12_000:
            # A full 84k-point UMAP blocks the API for several minutes. Fit the
            # manifold to deterministic semantic landmarks, then restore local
            # target variation around each landmark. All targets still affect
            # landmark fitting and later screen-space dominant-cluster bins.
            landmark_count = min(1_024, max(64, len(rows) // 64))
            landmark_model = MiniBatchKMeans(
                n_clusters=landmark_count,
                random_state=0,
                batch_size=min(4096, len(rows)),
                n_init=1,
                max_iter=60,
            )
            landmark_model.fit(semantic)
            landmark_projection = UMAP(
                n_components=2,
                n_neighbors=min(24, landmark_count - 1),
                min_dist=0.14,
                metric="cosine",
                random_state=0,
                n_jobs=1,
                low_memory=True,
                n_epochs=160,
            ).fit_transform(landmark_model.cluster_centers_)
            landmark_groups = AgglomerativeClustering(
                n_clusters=resolved_cluster_count,
                linkage="ward",
            ).fit_predict(landmark_projection)
            # Interpolate each target from its four closest landmarks instead
            # of snapping it to one micro-cluster. This preserves continuous
            # target-level neighborhoods and avoids artificial island outlines.
            projection_x = np.empty(len(rows), dtype=float)
            projection_y = np.empty(len(rows), dtype=float)
            manifold_assignments = np.empty(len(rows), dtype=int)
            for start in range(0, len(rows), 4096):
                stop = min(len(rows), start + 4096)
                landmark_distances = landmark_model.transform(semantic[start:stop])
                nearest = np.argpartition(landmark_distances, kth=3, axis=1)[:, :4]
                distances = np.take_along_axis(landmark_distances, nearest, axis=1)
                weights = 1 / np.maximum(distances, 1e-6) ** 2
                weights /= weights.sum(axis=1, keepdims=True)
                local_projection = (landmark_projection[nearest] * weights[..., None]).sum(axis=1)
                projection_x[start:stop] = local_projection[:, 0]
                projection_y[start:stop] = local_projection[:, 1]
                closest_landmark = nearest[np.arange(stop - start), np.argmin(distances, axis=1)]
                manifold_assignments[start:stop] = landmark_groups[closest_landmark]
        else:
            projection = UMAP(
                n_components=2,
                n_neighbors=min(30, len(rows) - 1),
                min_dist=0.16,
                metric="cosine",
                random_state=0,
                n_jobs=1,
                low_memory=True,
            ).fit_transform(semantic)
            projection_x = projection[:, 0]
            projection_y = projection[:, 1]
    else:
        # Tiny fixtures do not contain a meaningful neighborhood graph.
        projection_x = semantic[:, 1] if semantic.shape[1] > 2 else semantic[:, 0]
        projection_y = semantic[:, 2] if semantic.shape[1] > 2 else semantic[:, 1]
    if manifold_assignments is not None:
        assignments = manifold_assignments
    elif resolved_cluster_count == 1:
        assignments = np.zeros(len(rows), dtype=int)
    else:
        assignments = MiniBatchKMeans(
            n_clusters=resolved_cluster_count,
            random_state=0,
            batch_size=min(2048, len(rows)),
            n_init=5,
            max_iter=200,
        ).fit_predict(semantic)
    xs = _scale_axis(projection_x)
    ys = _scale_axis(projection_y)
    terms = vectorizer.get_feature_names_out()
    cluster_payloads: list[dict[str, Any]] = []
    label_by_cluster: dict[int, str] = {}
    common_by_cluster: dict[int, list[str]] = {}
    used_labels: Counter[str] = Counter()
    corpus_weights = np.asarray(matrix.mean(axis=0)).ravel()
    for cluster_index in range(resolved_cluster_count):
        indexes = np.flatnonzero(assignments == cluster_index)
        mean_weights = np.asarray(matrix[indexes].mean(axis=0)).ravel()
        common_terms = [
            str(terms[index])
            for index in np.argsort(mean_weights)[::-1]
            if mean_weights[index] > 0 and len(str(terms[index])) >= 3
        ][:12]
        if semantic_vectors is not None:
            # Preview: name the region by its most over-represented words (class-based TF-IDF:
            # mean weight inside the region minus mean weight in the corpus), not by keyword rules.
            distinctive = [
                str(terms[index])
                for index in np.argsort(mean_weights - corpus_weights)[::-1]
                if len(str(terms[index])) >= 3 and not str(terms[index]).replace(" ", "").isdigit()
            ][:3]
            label = ", ".join(distinctive) or "Sparse / unclear context"
        else:
            label = _cluster_label(common_terms, used_labels)
        cluster_id = f"global-context-{cluster_index + 1}"
        label_by_cluster[cluster_index] = label
        common_by_cluster[cluster_index] = common_terms[:4]
        cluster_payloads.append(
            {
                "cluster_id": cluster_id,
                "label": label,
                "center_x": round(float(np.mean(xs[indexes])), 6),
                "center_y": round(float(np.mean(ys[indexes])), 6),
                "annotation_count": len(indexes),
                "table_count": len({str(rows[index]["table_id"]) for index in indexes}),
                "common_context_terms": common_terms[:4],
            }
        )

    # Retain a bounded weighted density summary for compatible adapters. The
    # one-target Canvas layer is transported separately below.
    grid: dict[tuple[int, int], dict[str, Any]] = {}
    for index, row in enumerate(rows):
        key = (min(91, int(xs[index] * 92)), min(67, int(ys[index] * 68)))
        cell = grid.setdefault(
            key,
            {"sum_x": 0.0, "sum_y": 0.0, "count": 0, "tables": set(), "clusters": Counter()},
        )
        cell["sum_x"] += float(xs[index])
        cell["sum_y"] += float(ys[index])
        cell["count"] += 1
        cell["tables"].add(str(row["table_id"]))
        cell["clusters"][int(assignments[index])] += 1
    landscape_points = []
    for key in sorted(grid):
        cell = grid[key]
        dominant_index = cell["clusters"].most_common(1)[0][0]
        landscape_points.append(
            {
                "x": round(cell["sum_x"] / cell["count"], 6),
                "y": round(cell["sum_y"] / cell["count"], 6),
                "annotation_count": cell["count"],
                "table_count": len(cell["tables"]),
                "dominant_cluster_id": f"global-context-{dominant_index + 1}",
                "cluster_counts": {
                    f"global-context-{cluster_index + 1}": count
                    for cluster_index, count in sorted(cell["clusters"].items())
                },
            }
        )
    return GlobalProjection(
        target_ids=tuple(str(row["target_id"]) for row in rows),
        table_ids=tuple(str(row["table_id"]) for row in rows),
        surface_values=tuple(str(row.get("raw_value") or "") for row in rows),
        xs=xs,
        ys=ys,
        cluster_ids=assignments,
        landscape_points=tuple(landscape_points),
        clusters=tuple(cluster_payloads),
    )


def map_representation() -> str:
    """"minilm" by default, so map positions share the embedding the boundary graph uses; set
    VISREVAMP_MAP_REPRESENTATION=tfidf for the earlier TF-IDF/SVD placement. A dataset without
    precomputed MiniLM map vectors falls back to TF-IDF (see global_semantic_map)."""
    return "tfidf" if os.environ.get("VISREVAMP_MAP_REPRESENTATION", "").lower() == "tfidf" else "minilm"


def _minilm_vectors(root: Path, target_ids: list[str]) -> np.ndarray:
    archive = np.load(root / "map-minilm-embeddings.npz")
    index = {str(target): row for row, target in enumerate(archive["target_ids"])}
    missing = [target for target in target_ids if target not in index]
    if missing:
        raise ValueError(f"MiniLM map embeddings are missing {len(missing)} targets; rebuild them")
    return archive["vectors"][[index[target] for target in target_ids]]


@lru_cache(maxsize=3)
def _cached_mammotab_projection(
    path: str, modified_ns: int, representation: str = "tfidf"
) -> GlobalProjection:
    del modified_ns  # The file signature is intentionally part of the cache key.
    rows = pq.read_table(
        path,
        columns=[
            "target_id",
            "table_id",
            "raw_value",
            "normalized_header",
            "row_context",
            "schema_context",
        ],
    ).to_pylist()
    if representation == "minilm":
        vectors = _minilm_vectors(Path(path).parent, [str(row["target_id"]) for row in rows])
        return build_global_projection(rows, semantic_vectors=vectors)
    return build_global_projection(rows)


@lru_cache(maxsize=1)
def _cached_tough_projection(
    target_path: str,
    target_modified_ns: int,
    tables_modified_ns: int,
    required_target_ids: tuple[str, ...],
) -> tuple[GlobalProjection, int]:
    """Reuse the shared projection on a bounded, deterministic real-target sample.

    Tough Tables contains 586k CEA targets. Returning one browser mark per target would make the
    coordinated dashboard unusable, so the adapter projects a transparent 1-in-10 sample while
    always retaining every case used by the review queue. The analytical representation and map
    construction are otherwise exactly the same as MAmmoTab25.
    """
    del target_modified_ns, tables_modified_ns
    required = set(required_target_ids)
    tables = _tough_tables()
    rows: list[dict[str, Any]] = []
    total = 0
    with Path(target_path).open(encoding="utf-8-sig", newline="") as handle:
        for index, target in enumerate(csv.reader(handle)):
            total += 1
            table_id, row_index, column_index = target[0], int(target[1]), int(target[2])
            target_id = f"CEA:{table_id}:{row_index}:{column_index}"
            if index % TOUGH_PROJECTION_SAMPLE_STRIDE and target_id not in required:
                continue
            table_rows = tables.get(table_id, ())
            if not table_rows or row_index >= len(table_rows):
                continue
            headers = table_rows[0]
            source_row = table_rows[row_index]
            rows.append(
                {
                    "target_id": target_id,
                    "table_id": table_id,
                    "raw_value": source_row[column_index] if column_index < len(source_row) else "",
                    "normalized_header": headers[column_index]
                    if column_index < len(headers)
                    else f"col{column_index}",
                    "row_context": " | ".join(source_row),
                    "schema_context": " | ".join(headers),
                }
            )
    return build_global_projection(rows), total


def _biodiv_projection(db: Session) -> GlobalProjection:
    cases = _biodiv_case_pool(db)
    rows = [
        {
            "target_id": case.annotation_id.split(":", 1)[-1],
            "table_id": case.table_id,
            "raw_value": case.surface_value,
            "normalized_header": case.column_context.get("header", ""),
            "row_context": " | ".join(str(value) for value in case.row_context.get("values", [])),
            "schema_context": " | ".join(
                str(value) for value in case.table_context.get("headers", [])
            ),
        }
        for case in cases
    ]
    return build_global_projection(rows)


def _review_points(
    db: Session,
    regions: list[RiskRegion],
    projection: GlobalProjection,
) -> list[SemanticMapPoint]:
    index_by_target = {target_id: index for index, target_id in enumerate(projection.target_ids)}
    cluster_by_id = {item["cluster_id"]: item for item in projection.clusters}
    region_ids = [region.id for region in regions]
    representative_ids = {
        case_id
        for pattern in db.scalars(
            select(ProvisionalPattern).where(ProvisionalPattern.region_id.in_(region_ids))
        ).all()
        for case_id in pattern.representative_case_ids
    }
    points: list[SemanticMapPoint] = []
    for case_id in sorted({case_id for region in regions for case_id in region.case_ids}):
        target_id = case_id.split(":", 1)[-1]
        index = index_by_target.get(target_id)
        record = db.get(AnnotationCaseRecord, case_id)
        if index is None or record is None:
            continue
        cluster_id = f"global-context-{int(projection.cluster_ids[index]) + 1}"
        cluster = cluster_by_id[cluster_id]
        points.append(
            SemanticMapPoint(
                case_id=case_id,
                x=round(float(projection.xs[index]), 6),
                y=round(float(projection.ys[index]), 6),
                surface_value=record.surface_value,
                current_entity=record.current_prediction,
                table_id=record.table_identifier,
                cluster_id=cluster_id,
                cluster_label=cluster["label"],
                cluster_center_x=cluster["center_x"],
                cluster_center_y=cluster["center_y"],
                context_description=(
                    f"{cluster['label']}: {' · '.join(cluster['common_context_terms'][:3])}"
                ),
                common_context_terms=cluster["common_context_terms"],
                is_representative=case_id in representative_ids,
                risk_priority=float((record.risk_signals or {}).get("risk_priority", 0)),
            )
        )
    return points


def _target_corpus(projection: GlobalProjection) -> SemanticTargetCorpus:
    return SemanticTargetCorpus(
        target_ids=list(projection.target_ids),
        table_ids=list(projection.table_ids),
        surface_values=list(projection.surface_values),
        xs=[round(float(value), 6) for value in projection.xs],
        ys=[round(float(value), 6) for value in projection.ys],
        cluster_indices=[int(value) for value in projection.cluster_ids],
    )


def _global_semantic_map_unlocked(
    db: Session,
    dataset_key: str,
    regions: list[RiskRegion],
) -> GlobalSemanticMapResponse:
    dataset_id_by_key = DATASET_IDS
    names = {"mammotab25": "MAmmoTab25", "toughtables": "Tough Tables", "biodivtab": "BioDivTab"}
    if dataset_key not in names:
        raise ValueError(f"Unsupported real dataset: {dataset_key}")
    dataset_id = dataset_id_by_key[dataset_key]
    target_corpus: SemanticTargetCorpus | None
    density_scope = "complete corpus"
    density_count_label = "annotation count"
    representation = REPRESENTATION_VERSION
    if dataset_key == "mammotab25":
        dataset = db.get(Dataset, dataset_id)
        if not dataset:
            raise ValueError("MAmmoTab25 corpus is not ingested")
        targets_path = Path(dataset.metadata_json["official_benchmark"]["root"]) / "targets.parquet"
        if not targets_path.exists():
            raise ValueError("MAmmoTab25 target corpus is unavailable")
        try:
            projection = _cached_mammotab_projection(
                str(targets_path), targets_path.stat().st_mtime_ns, map_representation()
            )
            representation = MINILM_REPRESENTATION_VERSION if map_representation() == "minilm" else REPRESENTATION_VERSION
        except (FileNotFoundError, ValueError) as error:
            # Missing or incomplete MiniLM map vectors: keep the map, on TF-IDF placement.
            logger.warning("MiniLM map vectors unavailable (%s); using TF-IDF placement", error)
            projection = _cached_mammotab_projection(str(targets_path), targets_path.stat().st_mtime_ns, "tfidf")
            representation = REPRESENTATION_VERSION
        annotation_case_count = len(projection.target_ids)
        table_count = len(set(projection.table_ids))
        target_corpus = _target_corpus(projection)
        source = "real CEA targets and surrounding table context"
    elif dataset_key == "toughtables":
        target_path = TOUGH_ROOT / "target/cea_target.csv"
        if not target_path.exists():
            raise ValueError("Tough Tables target corpus is unavailable")
        required = tuple(
            sorted(case_id.split(":", 1)[-1] for region in regions for case_id in region.case_ids)
        )
        table_paths = list((TOUGH_ROOT / "tables").glob("*.csv"))
        tables_modified_ns = max((path.stat().st_mtime_ns for path in table_paths), default=0)
        projection, annotation_case_count = _cached_tough_projection(
            str(target_path),
            target_path.stat().st_mtime_ns,
            tables_modified_ns,
            required,
        )
        table_count = len(_tough_tables())
        target_corpus = None
        density_scope = f"deterministic 1-in-{TOUGH_PROJECTION_SAMPLE_STRIDE} corpus sample"
        density_count_label = "sampled target count"
        source = "real Tough Tables R2 CEA targets and surrounding table context"
    else:
        projection = _biodiv_projection(db)
        annotation_case_count = len(projection.target_ids)
        table_count = len(set(projection.table_ids))
        target_corpus = _target_corpus(projection)
        source = "stored real BioDivTab CEA predictions and source-table context"

    review_points = _review_points(db, regions, projection)
    return GlobalSemanticMapResponse(
        dataset_key=dataset_key,
        dataset_id=dataset_id,
        dataset_name=names[dataset_key],
        available=True,
        annotation_case_count=annotation_case_count,
        table_count=table_count,
        landscape_points=list(projection.landscape_points),
        clusters=list(projection.clusters),
        target_corpus=target_corpus,
        review_case_points=review_points,
        metadata={
            "semantic_map_version": GLOBAL_SEMANTIC_MAP_VERSION,
            "representation": representation,
            "projection": PROJECTION_VERSION,
            "clustering": CLUSTERING_VERSION,
            "cache_scope": "process cache keyed by dataset source signature",
            "source": source,
            "density_scope": density_scope,
            "density_count_label": density_count_label,
            "projection_case_count": len(projection.target_ids),
            "evaluation_labels_used": False,
            "coordinates_computed_upstream": True,
            "rendering_unit": "fixed-area Canvas hexbins over projected CEA targets",
            "authorizes_repair": False,
        },
    )


def global_semantic_map(
    db: Session,
    dataset_key: str,
    regions: list[RiskRegion],
) -> GlobalSemanticMapResponse:
    # UMAP/Numba's workqueue backend is not safe when FastAPI starts projections for multiple
    # endpoints on separate worker threads. The process cache makes this guard relevant only to
    # the first construction of each dataset map; subsequent requests return cached coordinates.
    return run_numba_parallel(lambda: _global_semantic_map_unlocked(db, dataset_key, regions))
