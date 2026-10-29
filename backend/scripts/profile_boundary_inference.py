"""Boundary-inference latency on complete runtime-only populations; never reads gold."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.inference import infer_boundary  # noqa: E402
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.real_data.margin_baseline import strongest_example_margin  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument(
        "--output", type=Path, default=Path("../docs/benchmarks/phase3-boundary-latency.json")
    )
    args = parser.parse_args()
    report = {
        "platform": platform.platform(),
        "measurement": "10 repeated one-supporting-example inferences on cached graph; baseline refits its TF-IDF representation per call, as the old endpoint did. Fixed first canonical case as teacher. Cold graph preparation uses an empty temporary cache. Source/model/graph preparation reported separately; not HTTP/network/render latency. Runtime-only inputs, no gold.",
        "populations": [],
    }
    for size, mention in [
        ("small", "12 years a slave"),
        ("medium", "labour"),
        ("large", "united states"),
    ]:
        started = time.perf_counter()
        cases = load_population_cases(get_settings().mammotab_data_dir, mention)
        source_ms = (time.perf_counter() - started) * 1000
        features = tuple(runtime_features(case) for case in cases)
        teacher = features[0].case_id
        request = BoundaryProposalRequest(
            region_id="profile",
            seed_annotation_id=teacher,
            repair_action="Profile repair",
            positive_example_ids=[teacher],
        )
        with tempfile.TemporaryDirectory(
            prefix="visrevamp-phase3-", dir="/private/tmp"
        ) as directory:
            graph, cold = prepare_population(features, cache_directory=Path(directory))
            warm, warm_timings = prepare_population(features, cache_directory=Path(directory))
            inference_ms, margin_ms = [], []
            for _ in range(args.runs):
                result = infer_boundary(warm, [teacher], [], repair_action=request.repair_action)
                inference_ms.append(result.runtime_ms)
                started = time.perf_counter()
                strongest_example_margin(list(cases), request)
                margin_ms.append((time.perf_counter() - started) * 1000)
            report["populations"].append(
                {
                    "size": size,
                    "mention": mention,
                    "n": len(features),
                    "source_ms": source_ms,
                    "cold_preparation_ms": cold,
                    "warm_preparation_ms": warm_timings,
                    "graph_cache_hit": warm.cache_hit,
                    "representation_cache_hit": warm.representation.cache_hit,
                    "iterations": result.iterations,
                    "inference_median_ms": statistics.median(inference_ms),
                    "inference_max_ms": max(inference_ms),
                    "baseline_median_ms": statistics.median(margin_ms),
                    "baseline_max_ms": max(margin_ms),
                    "counts": result.counts,
                }
            )
        print(json.dumps(report["populations"][-1], indent=2), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
