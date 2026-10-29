"""Reproducible real-population timings; explicitly whitelisted runtime Parquet sources only."""

from __future__ import annotations

import argparse
import json
import platform
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.representation import LocalMiniLMEncoder  # noqa: E402
from app.boundary_graph.service import graph_summary, prepare_population  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.schemas import AnnotationCase  # noqa: E402


def load_population_cases(root: Path, mention: str):
    benchmark = root / "benchmark/semtab-2025-round-1"
    # Inspect all runtime raw strings, so population membership uses the exact normalization contract.
    inventory = pq.read_table(
        benchmark / "targets.parquet", columns=["target_id", "raw_value"]
    ).to_pylist()
    ids = sorted(
        item["target_id"]
        for item in inventory
        if normalize_surface(item["raw_value"]) == normalize_surface(mention)
    )
    targets = pq.read_table(
        benchmark / "targets.parquet",
        columns=["target_id", "table_id", "row_index", "column_index", "raw_value"],
        filters=[("target_id", "in", ids)],
    ).to_pylist()
    tables = sorted({item["table_id"] for item in targets})
    rows = pq.read_table(
        benchmark / "rows.parquet",
        columns=["table_id", "row_index", "values"],
        filters=[("table_id", "in", tables)],
    ).to_pylist()
    row_map = {(item["table_id"], item["row_index"]): item["values"] for item in rows}
    columns = pq.read_table(
        benchmark / "columns.parquet",
        columns=["table_id", "column_index", "display_name"],
        filters=[("table_id", "in", tables)],
    ).to_pylist()
    headers = {}
    for item in sorted(columns, key=lambda item: (item["table_id"], item["column_index"])):
        headers.setdefault(item["table_id"], []).append(item["display_name"])
    names = {
        item["table_id"]: item["display_name"]
        for item in pq.read_table(
            benchmark / "tables.parquet",
            columns=["table_id", "display_name"],
            filters=[("table_id", "in", tables)],
        ).to_pylist()
    }
    predictions = {
        item["target_id"]: item
        for item in pq.read_table(
            root / "external_baselines/adfr_grasp_published/predictions.parquet",
            columns=[
                "target_id",
                "predicted_entity_uri",
                "predicted_entity_label",
                "candidate_list",
            ],
            filters=[("target_id", "in", ids)],
        ).to_pylist()
    }
    result = []
    ranker_candidates = {
        item["target_id"]: item["candidate_list"]
        for item in pq.read_table(
            root
            / "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/predictions/part-ranker.parquet",
            columns=["target_id", "candidate_list"],
            filters=[("target_id", "in", ids)],
        ).to_pylist()
    }
    for target in targets:
        prediction = predictions[target["target_id"]]
        candidates = ranker_candidates.get(target["target_id"], prediction["candidate_list"])
        candidates = (
            json.loads(candidates or "[]")
            if isinstance(candidates, str)
            else list(candidates or [])
        )
        candidate_features = [
            {
                "entity_id": item.get("uri") or item.get("entity_id") or "",
                "uri": item.get("uri"),
                "label": item.get("label"),
                "description": item.get("description"),
                "aliases": item.get("aliases", []),
                "types": item.get("types", []),
                "evidence": {
                    "ranker_score": item.get("ranker_score"),
                    "retrieval_score": item.get("retrieval_score"),
                },
            }
            for item in candidates
        ]
        table_headers = headers[target["table_id"]]
        result.append(
            AnnotationCase.model_validate(
                {
                    "annotation_id": f"mammotab25:{target['target_id']}",
                    "dataset_id": "mammotab25-full",
                    "table_id": target["table_id"],
                    "row_index": target["row_index"],
                    "surface_value": target["raw_value"],
                    "column_index": target["column_index"],
                    "row_context": {"values": row_map[(target["table_id"], target["row_index"])]},
                    "column_context": {"header": table_headers[target["column_index"]]},
                    "table_context": {
                        "headers": table_headers,
                        "display_name": names[target["table_id"]],
                    },
                    "dataset_metadata": {"annotation_type": "CEA"},
                    "current_predicted_entity": {
                        "entity_id": prediction["predicted_entity_uri"],
                        "label": prediction["predicted_entity_label"],
                    },
                    "candidate_entities": candidate_features,
                }
            )
        )
    return tuple(sorted(result, key=lambda item: item.annotation_id))


def load_population(root: Path, mention: str):
    return tuple(runtime_features(case) for case in load_population_cases(root, mention))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("../docs/benchmarks/phase2-boundary-graph.json")
    )
    parser.add_argument("--warm-runs", type=int, default=5)
    args = parser.parse_args()
    settings = get_settings()
    setup_start = time.perf_counter()
    encoder = LocalMiniLMEncoder(settings.boundary_encoder_dir)
    setup_ms = (time.perf_counter() - setup_start) * 1000
    report = {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "model_setup_ms": setup_ms,
        "encoder_version": encoder.version,
        "measurement": "One empty persistent cache per full real mention population; 5 warm disk reads include source retrieval and feature extraction. CPU ONNX, two threads, batches of 32, 256-token limit. No gold accessed.",
        "populations": [],
    }
    for size, mention in [
        ("small", "12 years a slave"),
        ("medium", "labour"),
        ("large", "united states"),
    ]:
        with tempfile.TemporaryDirectory(
            prefix="visrevamp-phase2-", dir="/private/tmp"
        ) as directory:
            started = time.perf_counter()
            feature_start = started
            features = load_population(settings.mammotab_data_dir, mention)
            source_ms = (time.perf_counter() - feature_start) * 1000
            graph, timings = prepare_population(
                features, encoder=encoder, cache_directory=Path(directory)
            )
            cold_ms = (time.perf_counter() - started) * 1000
            cold_summary = graph_summary(graph, timings)
            warm_totals, warm_preparation = [], []
            for _ in range(args.warm_runs):
                started = time.perf_counter()
                features = load_population(settings.mammotab_data_dir, mention)
                warm, warm_timings = prepare_population(
                    features, encoder=encoder, cache_directory=Path(directory)
                )
                assert warm.cache_hit and warm.representation.cache_hit
                warm_totals.append((time.perf_counter() - started) * 1000)
                warm_preparation.append(warm_timings["total_ms"])
            report["populations"].append(
                {
                    "size": size,
                    "mention": mention,
                    "n": len(features),
                    "cold_source_features_ms": source_ms,
                    "cold_prepare": cold_summary,
                    "cold_source_and_prepare_ms": cold_ms,
                    "warm_source_and_prepare_ms": warm_totals,
                    "warm_prepare_ms": warm_preparation,
                    "warm_source_and_prepare_median_ms": statistics.median(warm_totals),
                    "warm_prepare_median_ms": statistics.median(warm_preparation),
                    "cache_bytes": sum(
                        path.stat().st_size for path in Path(directory).rglob("*") if path.is_file()
                    ),
                }
            )
            print(
                json.dumps(
                    {
                        "mention": mention,
                        "n": len(features),
                        "cold_ms": cold_ms,
                        "warm_prepare_median_ms": statistics.median(warm_preparation),
                        "warm_with_source_median_ms": statistics.median(warm_totals),
                    }
                ),
                flush=True,
            )
    report["peak_process_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
