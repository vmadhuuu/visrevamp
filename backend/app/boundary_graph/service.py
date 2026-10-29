from __future__ import annotations

import fcntl
import time
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.core.config import get_settings
from app.db.models import AnnotationCaseRecord, RiskRegion
from app.real_data.discovery import full_mention_population_cases

from .features import ALLOWED_FEATURE_FIELDS, FEATURE_VERSION, RuntimeCaseFeatures, runtime_features
from .graph import ContextGraph, GraphConfig, prepare_graph
from .representation import (
    CHANNELS,
    EmbeddingCache,
    LocalMiniLMEncoder,
    SemanticEncoder,
    TfidfBaselineEncoder,
    prepare_representation,
)


@lru_cache(maxsize=2)
def local_encoder(model_directory: str) -> LocalMiniLMEncoder:
    return LocalMiniLMEncoder(Path(model_directory))


def population_features(
    db: Session, region_id: str, seed_id: str
) -> tuple[RuntimeCaseFeatures, ...]:
    region = db.get(RiskRegion, region_id)
    if region is None:
        raise LookupError("Risk region not found")
    seed = db.get(AnnotationCaseRecord, seed_id)
    if seed is None or seed_id not in region.case_ids or seed.dataset_id != region.dataset_id:
        raise ValueError("Seed is outside the selected region")
    key = str(
        (region.metadata_json or {}).get("dataset_key")
        or (seed.dataset_metadata or {}).get("dataset_key")
        or ""
    )
    # Existing adapters retrieve the full source population rather than the capped review task.
    cases = full_mention_population_cases(db, dataset_key=key, seed_record=seed)
    by_id = {case.annotation_id: runtime_features(case) for case in cases}
    # Saved runtime snapshots contain current predictions/candidate evidence, including human edits.
    stored = db.scalars(
        select(AnnotationCaseRecord).where(AnnotationCaseRecord.dataset_id == seed.dataset_id)
    ).all()
    seed_feature = _record_features(seed)
    for record in stored:
        if normalize_surface(record.surface_value) == seed_feature.normalized_mention:
            feature = _record_features(record)
            if feature.annotation_type == seed_feature.annotation_type:
                by_id[feature.case_id] = feature
    return tuple(
        by_id[case_id]
        for case_id in sorted(by_id)
        if by_id[case_id].dataset_id == seed_feature.dataset_id
        and by_id[case_id].annotation_type == seed_feature.annotation_type
        and by_id[case_id].normalized_mention == seed_feature.normalized_mention
    )


def _record_features(record: AnnotationCaseRecord) -> RuntimeCaseFeatures:
    # Persistence calls the annotation ID `id`; copy only the public feature whitelist.
    payload = {
        field: getattr(
            record, "current_prediction" if field == "current_predicted_entity" else field
        )
        for field in ALLOWED_FEATURE_FIELDS["case"]
        if field != "annotation_id"
    }
    return runtime_features({"annotation_id": record.id, **payload})


def prepare_population(
    features: tuple[RuntimeCaseFeatures, ...],
    *,
    config: GraphConfig = GraphConfig(),
    encoder: SemanticEncoder | None = None,
    cache_directory: Path | None = None,
    semantic_mode: str = "minilm",
) -> tuple[ContextGraph, dict[str, float]]:
    settings = get_settings()
    features = tuple(sorted(features, key=lambda case: case.case_id))
    scopes = {(case.dataset_id, case.annotation_type, case.normalized_mention) for case in features}
    if (
        len(scopes) > 1
        or len({case.case_id for case in features}) != len(features)
        or any(not case.case_id or not case.dataset_id for case in features)
    ):
        raise ValueError("Expected one mention population with unique case IDs")
    root = cache_directory or settings.boundary_graph_cache_dir
    root.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    if semantic_mode not in {"minilm", "tfidf"}:
        raise ValueError("Semantic mode must be minilm or explicit tfidf baseline")
    encoder = encoder or (
        TfidfBaselineEncoder()
        if semantic_mode == "tfidf"
        else local_encoder(str(settings.boundary_encoder_dir.resolve()))
    )
    timings = {"encoder_setup_ms": (time.perf_counter() - start) * 1000}
    # One population/config job at a time per process group; atomic files permit safe readers.
    # The global preparation lock avoids duplicate heavy encoding across different populations too.
    with (root / "prepare.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            stage = time.perf_counter()
            representation = prepare_representation(
                features,
                root / "representations",
                EmbeddingCache(root / "embeddings", encoder),
                semantic_mode=semantic_mode,
            )
            timings["representation_ms"] = (time.perf_counter() - stage) * 1000
            stage = time.perf_counter()
            graph = prepare_graph(representation, root / "graphs", config)
            timings["graph_ms"] = (time.perf_counter() - stage) * 1000
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    timings["total_ms"] = (time.perf_counter() - start) * 1000
    return graph, timings


def graph_summary(graph: ContextGraph, timings: dict[str, float]) -> dict[str, Any]:
    representation = graph.representation
    features = representation.features
    return {
        "graph_key": graph.key,
        "representation_key": representation.key,
        "feature_version": FEATURE_VERSION,
        "encoder_version": representation.encoder_version,
        "builder_version": graph.builder_version,
        "configuration": asdict(graph.config),
        "population_size": len(features),
        "case_ids": [case.case_id for case in features],
        "normalized_mention": features[0].normalized_mention if features else "",
        "edge_count": graph.adjacency.nnz // 2,
        "isolated_count": int((graph.adjacency.getnnz(axis=1) == 0).sum()),
        "channel_dimensions": {name: representation.channels[name].shape[1] for name in CHANNELS},
        "cache": {
            "representation_hit": representation.cache_hit,
            "graph_hit": graph.cache_hit,
            "newly_encoded_texts": representation.encoded_texts,
        },
        "timings_ms": timings,
    }


def inspect_case(graph: ContextGraph, case_id: str) -> dict[str, Any]:
    ids = [case.case_id for case in graph.representation.features]
    if case_id not in ids:
        raise ValueError("Case is outside this graph's mention population")
    position = ids.index(case_id)
    feature = graph.representation.features[position]
    return {
        "features": asdict(feature),
        "semantic_text": feature.semantic_text,
        "schema_text": feature.schema_text,
        "neighbors": [
            {
                "case_id": ids[target],
                "similarity": float(graph.adjacency[position, target]),
                "channels": graph.edge_evidence(position, int(target)),
            }
            for target in graph.adjacency[position].indices
        ],
    }
