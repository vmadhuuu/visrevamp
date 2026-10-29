"""Runtime-only Phase 4 explanation/serialization profile. No gold or parameter fitting."""

from __future__ import annotations

import hashlib
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.inspection import attach_inspection_evidence  # noqa: E402
from app.boundary_graph.refinement import infer_governed_boundary  # noqa: E402
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402


def main():
    project = Path(__file__).resolve().parents[2]
    frozen = json.loads((project / "docs/benchmarks/phase4-frozen-inference.json").read_text())[
        "source_sha256"
    ]
    for name, expected in frozen.items():
        if hashlib.sha256((project / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen inference file changed: {name}")
    rows = []
    for mention in ("12 years a slave", "labour", "united states"):
        cases = load_population_cases(get_settings().mammotab_data_dir, mention)
        features = tuple(runtime_features(case) for case in cases)
        graph, preparation = prepare_population(features)
        request = BoundaryProposalRequest(
            region_id="runtime-profile",
            seed_annotation_id=cases[0].annotation_id,
            repair_action="Inspect a fixed repair; runtime-only latency profile",
            positive_example_ids=[cases[0].annotation_id],
        )
        samples = []
        for _ in range(5):
            inference = infer_governed_boundary(graph, request, list(cases))
            enriched = attach_inspection_evidence(graph, inference, list(cases))
            started = time.perf_counter()
            payload = enriched.model_dump(mode="json")
            encoded = json.dumps(payload).encode()
            serialization_ms = (time.perf_counter() - started) * 1000
            samples.append(
                {
                    "inference_ms": inference.runtime_ms,
                    "inspection_ms": enriched.inspection_runtime_ms,
                    "serialization_ms": serialization_ms,
                    "json_bytes": len(encoded),
                }
            )
        rows.append(
            {
                "mention": mention,
                "n": len(cases),
                "graph_key": graph.key,
                "preparation_ms": preparation,
                "samples": samples,
                "median": {
                    key: statistics.median(sample[key] for sample in samples) for key in samples[0]
                },
            }
        )
    report = {
        "platform": platform.platform(),
        "definition": "Prepared real Phase 2 populations, five runs, first canonical case supporting, no counterexamples/gold/precision evaluation. JSON size is uncompressed shared inference only. Core inference timing excludes added read-only inspection and serialization.",
        "frozen_source_sha256": frozen,
        "populations": rows,
    }
    path = project / "docs/benchmarks/phase4-inspection-latency.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
