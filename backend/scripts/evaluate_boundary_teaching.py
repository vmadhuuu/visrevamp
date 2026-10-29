"""Phase 5: exactly random, uncertainty-only, and the frozen boundary-query score offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import statistics
import sys
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_boundary_inference import aggregate, evaluation_metadata, order_key  # noqa: E402
from evaluate_boundary_refinement import scenario_metrics, validate_frozen_selection  # noqa: E402
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.boundary_graph.cache import atomic_json, digest  # noqa: E402
from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.refinement import decision_config, infer_governed_boundary  # noqa: E402
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.boundary_graph.teaching import QUERY_VERSION, QueryConfig, rank_queries  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402

ALGORITHMS = ("random", "uncertainty_only", "teach_next")
PROTOCOL_VERSION = "phase5-additional-teaching-v1"


def choose_case(algorithm, graph, inference, cases, rng):
    if algorithm not in ALGORITHMS:
        raise ValueError("Only the three specified acquisition methods are supported")
    ranked = rank_queries(graph, inference, cases, require_impact=algorithm == "teach_next")
    if not ranked.rankings:
        return None, ranked.runtime_ms
    if algorithm == "random":
        # Uniform canonical pool; gold does not enter the choice or the RNG seed.
        pool = sorted(item.case_id for item in ranked.rankings)
        return rng.choice(pool), ranked.runtime_ms
    if algorithm == "uncertainty_only":
        chosen = min(ranked.rankings, key=lambda item: (-item.components.uncertainty, item.case_id))
    else:
        chosen = ranked.recommendation
    return chosen.case_id, ranked.runtime_ms


def source_hashes(project):
    frozen = json.loads((project / "docs/benchmarks/phase4-frozen-inference.json").read_text())[
        "source_sha256"
    ]
    for name, expected in frozen.items():
        if hashlib.sha256((project / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Frozen inference source changed: {name}")
    return {
        **frozen,
        **{
            name: hashlib.sha256((project / name).read_bytes()).hexdigest()
            for name in (
                "backend/app/boundary_graph/teaching.py",
                "backend/scripts/evaluate_boundary_teaching.py",
                "frontend/src/features/repair-boundary/boundarySpectrum.ts",
            )
        },
    }


def validate_protocol(protocol, manifest, hashes):
    if protocol.get("protocol_key") != digest(
        {k: v for k, v in protocol.items() if k != "protocol_key"}
    ):
        raise ValueError("Frozen teaching protocol content hash mismatch")
    if protocol["split_key"] != digest(manifest) or protocol["source_sha256"] != hashes:
        raise ValueError("Teaching protocol requires the unchanged population split and sources")
    if protocol["query_configuration"] != asdict(QueryConfig()) or protocol[
        "inference_configuration"
    ] != asdict(decision_config()):
        raise ValueError("Teaching or inference parameters differ from the frozen protocol")


def summarize(runs):
    summaries = {}
    for dimension in ("overall", "size", "population_kind", "error_type"):
        groups = defaultdict(list)
        for run in runs:
            groups[
                (
                    run["algorithm"],
                    run["budget"],
                    "all" if dimension == "overall" else run[dimension],
                )
            ].append(run)
        summaries[dimension] = [
            {
                "algorithm": algorithm,
                "budget": budget,
                "group": group,
                "scenarios": len(rows),
                "feasible_budget_scenarios": sum(row["judgments"] == budget for row in rows),
                "additional_judgments": sum(row["judgments"] for row in rows),
                "mean_additional_judgments": statistics.mean(row["judgments"] for row in rows),
                "all": aggregate([row["all"] for row in rows]),
                "unqueried": aggregate([row["unqueried"] for row in rows]),
                "feasible_only": aggregate(
                    [row["all"] for row in rows if row["judgments"] == budget]
                ),
                "inference_median_ms": statistics.median(row["inference_ms"] for row in rows),
                "query_median_ms": statistics.median(row["query_ms"] for row in rows),
            }
            for (algorithm, budget, group), rows in sorted(groups.items())
        ]
    return summaries


def collect(manifest, accepted, split):
    runs, preparation, skipped = [], [], []
    root = get_settings().mammotab_data_dir
    rows = [row for row in manifest if row["split"] == split]
    for position, row in enumerate(rows, 1):
        cases = list(load_population_cases(root, row["mention"]))
        features = tuple(runtime_features(case) for case in cases)
        ids = [feature.case_id for feature in features]
        if len(ids) != row["n"] or any(not accepted.get(identifier) for identifier in ids):
            raise ValueError("Incomplete population membership or offline evaluation truth")
        predictions = np.asarray([feature.prediction_id or "NIL" for feature in features])
        correct_before = np.asarray(
            [
                prediction in accepted[identifier]
                for identifier, prediction in zip(ids, predictions, strict=True)
            ]
        )
        seeds = {}
        for i in sorted(range(len(ids)), key=lambda i: order_key(ids[i])):
            if correct_before[i]:
                continue
            kind = (
                "over_link"
                if accepted[ids[i]] == {"NIL"}
                else "under_link"
                if predictions[i] == "NIL"
                else "wrong_qid"
            )
            seeds.setdefault(kind, i)
        if not seeds:
            skipped.append(row["mention"])
            continue
        graph, timings = prepare_population(features)
        preparation.append({**row, "preparation_ms": timings, "graph_key": graph.key})
        for kind, i in seeds.items():
            correction = sorted(accepted[ids[i]])[0]
            matches = np.asarray([correction in accepted[identifier] for identifier in ids])
            repairable, changes = ~correct_before & matches, predictions != correction
            initial = BoundaryProposalRequest(
                region_id="offline",
                seed_annotation_id=ids[i],
                repair_action=f"Replace with {correction}",
                positive_example_ids=[ids[i]],
            )
            common = {
                "mention": row["mention"],
                "size": row["size"],
                "n": len(ids),
                "seed": ids[i],
                "error_type": kind,
                "population_kind": "homogeneous" if matches.all() else "exception_bearing",
                "graph_key": graph.key,
            }
            for algorithm in ALGORITHMS:
                request = initial.model_copy(deep=True)
                inference = infer_governed_boundary(graph, request, cases)
                rng = random.Random(f"phase5-random-v1:{row['mention']}:{ids[i]}")
                trajectory = []
                stopped = False
                for budget in range(4):
                    query_ms = 0
                    if budget and not stopped:
                        chosen, query_ms = choose_case(algorithm, graph, inference, cases, rng)
                        if chosen is None:
                            stopped = True
                        else:
                            # Oracle applicability enters ONLY here, AFTER runtime-only selection.
                            positive = correction in accepted[chosen]
                            field = "positive_example_ids" if positive else "counterexample_ids"
                            request = request.model_copy(
                                deep=True,
                                update={field: sorted([*getattr(request, field), chosen])},
                            )
                            started = time.perf_counter()
                            inference = infer_governed_boundary(graph, request, cases)
                            trajectory.append(
                                {
                                    "case_id": chosen,
                                    "teaching_role": "supporting" if positive else "counterexample",
                                    "wall_inference_ms": (time.perf_counter() - started) * 1000,
                                }
                            )
                    teachers = set(request.positive_example_ids) | set(request.counterexample_ids)
                    teacher_mask = np.asarray([identifier in teachers for identifier in ids])
                    masks = tuple(
                        np.asarray([node.suggestion == label for node in inference.nodes])
                        for label in ("likely_include", "likely_exclude", "unresolved")
                    )
                    args = (masks, correct_before, repairable, matches, changes, teacher_mask)
                    runs.append(
                        {
                            **common,
                            "algorithm": algorithm,
                            "budget": budget,
                            "judgments": len(trajectory),
                            "stopped": stopped,
                            "trajectory": list(trajectory),
                            "all": scenario_metrics(*args),
                            "unqueried": scenario_metrics(*args, omit_teachers=True),
                            "query_ms": query_ms,
                            "inference_ms": inference.runtime_ms,
                        }
                    )
        print(f"{split} {position}/{len(rows)} {row['mention']!r} n={len(ids)}", flush=True)
    return runs, preparation, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("development", "held_out"), default="development")
    parser.add_argument("--output-directory", type=Path, default=Path("../docs/benchmarks/phase5"))
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[2]
    manifest = json.loads((project / "docs/benchmarks/phase35/split.json").read_text())["manifest"]
    selection = json.loads((project / "docs/benchmarks/phase35/selection.json").read_text())
    validate_frozen_selection(selection, manifest)
    if selection["support"]["configuration"] != asdict(decision_config()):
        raise ValueError("Runtime conservative inference differs from accepted Phase 3.5")
    hashes = source_hashes(project)
    directory = args.output_directory
    directory.mkdir(parents=True, exist_ok=True)
    protocol_path = directory / "protocol.json"
    if args.stage == "development":
        if protocol_path.exists():
            protocol = json.loads(protocol_path.read_text())
        else:
            protocol = {
                "version": PROTOCOL_VERSION,
                "query_version": QUERY_VERSION,
                "query_configuration": asdict(QueryConfig()),
                "inference_configuration": asdict(decision_config()),
                "algorithms": list(ALGORITHMS),
                "split_key": digest(manifest),
                "source_sha256": hashes,
                "selection_rule": "Fixed engineering weights/impact guard before gold access; no acquisition parameter sweep or gold-based fitting. One canonical erroneous seed per available error type, initial supporting evidence; sequential budgets 0/1/2/3. Oracle applicability only after runtime-only query selection.",
                "candidate_rule": "Observable context/eligibility and unused teachers only; full mention population is the offline boundary, without capped UI region. Random uniform and uncertainty-only continue with eligible low-impact cases; Teach Next uses its neutral impact guard. No simulated authorization.",
                "stopping_rule": "Carry stopped boundaries forward at remaining budgets, report actual judgments and feasible-only cohorts separately. Feasible-only cohorts differ and are not paired method comparisons.",
                "metric_rule": "Hypothetical explicit acceptance of likely includes; all and unqueried metrics. Repeated scenario/budget counts, not actual authorized or executed corpus repairs. Full-population offline scope differs from region-limited live editing.",
            }
            protocol["protocol_key"] = digest(protocol)
            atomic_json(protocol_path, protocol)
    else:
        protocol = json.loads(protocol_path.read_text())
    validate_protocol(protocol, manifest, hashes)
    root = get_settings().mammotab_data_dir
    # Evaluation truth is loaded after the frozen runtime-only protocol is validated.
    truth = pq.read_table(
        root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
        columns=["target_id", "accepted_uris", "label_state"],
    ).to_pylist()
    accepted = {
        f"mammotab25:{row['target_id']}": {"NIL"}
        if row["label_state"] == "NIL"
        else set(row["accepted_uris"])
        for row in truth
    }
    runs, timings, skipped = collect(manifest, accepted, args.stage)
    report = {
        "metadata": {
            "platform": platform.platform(),
            **evaluation_metadata(root),
            "protocol_key": protocol["protocol_key"],
            "split": args.stage,
            "held_out_note": "Existing Phase 3.5 held-out populations; acquisition was frozen without outcome fitting. These populations have been evaluated before and are not a new independent final test set.",
        },
        "runs": runs,
        "summaries": summarize(runs),
        "population_timings": timings,
        "skipped_no_errors": skipped,
    }
    atomic_json(directory / f"{args.stage}.json", report)
    print(json.dumps(report["summaries"]["overall"], indent=2), flush=True)


if __name__ == "__main__":
    main()
