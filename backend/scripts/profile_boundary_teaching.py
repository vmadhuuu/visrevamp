"""Actual prepared-population Teach Next and two-alternative preview timings, no gold."""

import json
import platform
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.refinement import infer_governed_boundary  # noqa: E402
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.boundary_graph.teaching import preview_teaching, rank_queries  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402


def main():
    rows = []
    for mention in ("12 years a slave", "labour", "united states"):
        cases = list(load_population_cases(get_settings().mammotab_data_dir, mention))
        graph, preparation = prepare_population(tuple(runtime_features(case) for case in cases))
        request = BoundaryProposalRequest(
            region_id="profile",
            seed_annotation_id=cases[0].annotation_id,
            repair_action="Fixed repair, runtime-only profile",
            positive_example_ids=[cases[0].annotation_id],
            counterexample_ids=[cases[-1].annotation_id],
        )
        inference = infer_governed_boundary(graph, request, cases)
        samples = []
        for _ in range(5):
            query = rank_queries(graph, inference, cases)
            chosen = query.recommendation
            fallback = False
            if chosen is None:
                pool = rank_queries(graph, inference, cases, require_impact=False).rankings
                chosen = pool[0] if pool else None
                fallback = True
            preview = preview_teaching(graph, inference, cases, chosen.case_id) if chosen else None
            samples.append(
                {
                    "query_ms": query.runtime_ms,
                    "preview_ms": preview.runtime_ms if preview else None,
                    "supporting_inference_ms": preview.supporting.inference_ms if preview else None,
                    "counterexample_inference_ms": preview.counterexample.inference_ms
                    if preview
                    else None,
                    "preview_case_id": chosen.case_id if chosen else None,
                    "preview_fallback": fallback,
                }
            )
        numeric = (
            "query_ms",
            "preview_ms",
            "supporting_inference_ms",
            "counterexample_inference_ms",
        )
        rows.append(
            {
                "mention": mention,
                "n": len(cases),
                "graph_key": graph.key,
                "preparation_ms": preparation,
                "samples": samples,
                "median": {
                    name: statistics.median(
                        [sample[name] for sample in samples if sample[name] is not None]
                    )
                    if any(sample[name] is not None for sample in samples)
                    else None
                    for name in numeric
                },
            }
        )
    report = {
        "platform": platform.platform(),
        "definition": "Five runs on actual prepared Phase 2 populations, first/last canonical cases as fixed supporting/counterexample evidence; no gold or accuracy evaluation. Full mention boundary; no region cap. Core ranking/preview excludes source retrieval, graph preparation, DB, serialization, HTTP and UI. When no high-impact query exists, an unused inspectable case is used only to profile preview latency and is marked fallback.",
        "populations": rows,
    }
    path = Path(__file__).resolve().parents[2] / "docs/benchmarks/phase5/latency.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
