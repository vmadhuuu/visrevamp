"""Offline-only oracle comparison. Never imported by runtime app code; no parameter fitting."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.graph import GraphConfig  # noqa: E402
from app.boundary_graph.inference import (  # noqa: E402
    MODEL_VERSION,
    infer_boundary,
    inference_config,
)
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.real_data.discovery import pattern_config  # noqa: E402
from app.real_data.margin_baseline import strongest_example_margin  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402


def order_key(value: str):
    return hashlib.sha256(f"phase3-eval-seed-20260917:{value}".encode()).hexdigest()


def evaluation_metadata(root: Path):
    paths = (
        "benchmark/semtab-2025-round-1/targets.parquet",
        "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
        "external_baselines/adfr_grasp_published/predictions.parquet",
        "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/predictions/part-ranker.parquet",
    )
    return {
        "model_version": MODEL_VERSION,
        "graph_configuration": asdict(GraphConfig()),
        "baseline_configuration": {
            key: pattern_config()[key] for key in ("proposal", "similarity")
        },
        "encoder_manifest": json.loads(
            (get_settings().boundary_encoder_dir / "manifest.json").read_text()
        ),
        "source_signatures": {
            path: {
                "size_bytes": (root / path).stat().st_size,
                "mtime_ns": (root / path).stat().st_mtime_ns,
            }
            for path in paths
        },
    }


def metrics(ids, predictions, accepted, correction, included, unresolved, omitted=()):
    """Hypothetical acceptance of likely-includes; unchanged labels are outside affected sets."""
    evaluated = set(ids) - set(omitted)
    affected = {i for i in evaluated if i in included and predictions[i] != correction}
    scope = {
        i for i in evaluated if correction in accepted[i] and predictions[i] not in accepted[i]
    }
    tp = len(affected & scope)
    benefit = sum(predictions[i] not in accepted[i] and correction in accepted[i] for i in affected)
    damage = sum(predictions[i] in accepted[i] and correction not in accepted[i] for i in affected)
    return {
        "evaluated_cases": len(evaluated),
        "affected": len(affected),
        "gold_scope": len(scope),
        "true_positive": tp,
        "benefit": benefit,
        "damage": damage,
        "unresolved": len(set(unresolved) & evaluated),
    }


def aggregate(rows):
    totals = {key: sum(row[key] for row in rows) for key in rows[0]} if rows else {}
    if not totals:
        return {}
    totals.update(
        {
            "affected_set_precision": totals["true_positive"] / totals["affected"]
            if totals["affected"]
            else None,
            "affected_set_recall": totals["true_positive"] / totals["gold_scope"]
            if totals["gold_scope"]
            else None,
            "unresolved_fraction": totals["unresolved"] / totals["evaluated_cases"]
            if totals["evaluated_cases"]
            else None,
        }
    )
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-size", type=int, default=20)
    parser.add_argument(
        "--output", type=Path, default=Path("../docs/benchmarks/phase3-boundary-inference.json")
    )
    args = parser.parse_args()
    settings = get_settings()
    root = settings.mammotab_data_dir
    inventory = pq.read_table(
        root / "benchmark/semtab-2025-round-1/targets.parquet", columns=["raw_value"]
    ).to_pylist()
    populations = Counter(normalize_surface(row["raw_value"]) for row in inventory)
    selected = []
    for size, lower, upper in [("small", 5, 30), ("medium", 30, 100), ("large", 100, 10**9)]:
        mentions = sorted((m for m, n in populations.items() if lower <= n < upper), key=order_key)[
            : args.per_size
        ]
        selected.extend((size, mention) for mention in mentions)
    # This is the only gold read. It stays in this script and is never passed to infer_boundary.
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
    report = {
        "platform": platform.platform(),
        **evaluation_metadata(root),
        "parameters": asdict(inference_config()),
        "selection": "20 populations per size stratum, ordered by SHA256 of fixed seed plus runtime normalized mention, before gold access. Complete populations, not review caps. Up to one error seed per wrong-entity/over-link/under-link type per population. Nested k=1,2,3 teaching with deterministic random additional cases and simulated oracle labels.",
        "metric_definition": "Micro averages across repair scenarios; hypothetical explicit acceptance of all likely-includes. Affected cases change prediction; gold scope is initially incorrect cases repairable by this exact entity/NIL. No execution or authorization occurs. Held-out metrics omit teaching cases; repeated scenarios reuse populations.",
        "caveat": "Oracle-chosen correct repair and simulated oracle teaching, one fixed seed, one dataset and one baseline. Descriptive comparison, not parameter selection or calibrated confidence.",
        "sampled_populations": len(selected),
        "populations_without_error_seeds": [],
        "runs": [],
        "population_timings": [],
    }
    for position, (size, mention) in enumerate(selected, 1):
        started = time.perf_counter()
        cases = load_population_cases(root, mention)
        source_ms = (time.perf_counter() - started) * 1000
        features = tuple(runtime_features(case) for case in cases)
        predictions = {f.case_id: f.prediction_id or "NIL" for f in features}
        ids = sorted(predictions)
        if any(not accepted.get(identifier) for identifier in ids):
            raise ValueError("Missing/unsupported gold label; cannot silently assign NIL")
        seeds = {}
        for identifier in sorted(ids, key=order_key):
            if predictions[identifier] in accepted[identifier]:
                continue
            error_type = (
                "over_link"
                if accepted[identifier] == {"NIL"}
                else "under_link"
                if predictions[identifier] == "NIL"
                else "wrong_entity"
            )
            seeds.setdefault(error_type, identifier)
        if not seeds:
            report["populations_without_error_seeds"].append(mention)
            continue
        graph, preparation = prepare_population(features)
        report["population_timings"].append(
            {
                "mention": mention,
                "size": size,
                "n": len(ids),
                "source_ms": source_ms,
                **preparation,
                "graph_cache_hit": graph.cache_hit,
                "representation_cache_hit": graph.representation.cache_hit,
            }
        )
        for error_type, seed in seeds.items():
            correction = sorted(accepted[seed])[0]
            pool = sorted(
                (identifier for identifier in ids if identifier != seed),
                key=lambda i: order_key(f"{seed}:{i}"),
            )
            for k in (1, 2, 3):
                teachers = [seed, *pool[: k - 1]]
                positive = [
                    identifier for identifier in teachers if correction in accepted[identifier]
                ]
                negative = [
                    identifier for identifier in teachers if correction not in accepted[identifier]
                ]
                action = f"Replace with {correction}"
                request = BoundaryProposalRequest(
                    region_id="offline",
                    seed_annotation_id=seed,
                    repair_action=action,
                    positive_example_ids=positive,
                    counterexample_ids=negative,
                )
                started = time.perf_counter()
                baseline = strongest_example_margin(list(cases), request)
                baseline_ms = (time.perf_counter() - started) * 1000
                graph_result = infer_boundary(graph, positive, negative, repair_action=action)
                for algorithm, nodes, runtime in [
                    ("margin", baseline, baseline_ms),
                    (
                        "graph",
                        [n.model_dump() for n in graph_result.nodes],
                        graph_result.runtime_ms,
                    ),
                ]:
                    includes = {
                        node["case_id"] for node in nodes if node["suggestion"] == "likely_include"
                    }
                    unresolved = {
                        node["case_id"] for node in nodes if node["suggestion"] == "unresolved"
                    }
                    report["runs"].append(
                        {
                            "mention": mention,
                            "n": len(ids),
                            "size": size,
                            "seed": seed,
                            "error_type": error_type,
                            "population_kind": "homogeneous"
                            if all(correction in accepted[i] for i in ids)
                            else "exception_bearing",
                            "k": k,
                            "positive_teachers": positive,
                            "negative_teachers": negative,
                            "algorithm": algorithm,
                            "runtime_ms": runtime,
                            "all": metrics(
                                ids, predictions, accepted, correction, includes, unresolved
                            ),
                            "held_out": metrics(
                                ids,
                                predictions,
                                accepted,
                                correction,
                                includes,
                                unresolved,
                                teachers,
                            ),
                            "converged": graph_result.converged if algorithm == "graph" else None,
                        }
                    )
        print(f"{position}/{len(selected)} {size} {mention!r} n={len(ids)}", flush=True)
    summaries = {}
    for dimension in ("overall", "k", "size", "error_type", "population_kind"):
        groups = defaultdict(list)
        for run in report["runs"]:
            groups[
                (run["algorithm"], "all" if dimension == "overall" else str(run[dimension]))
            ].append(run)
        summaries[dimension] = [
            {
                "algorithm": algorithm,
                "group": group,
                "scenarios": len(runs),
                "all": aggregate([run["all"] for run in runs]),
                "held_out": aggregate([run["held_out"] for run in runs]),
                "runtime_median_ms": statistics.median(run["runtime_ms"] for run in runs),
                "runtime_p95_ms": sorted(run["runtime_ms"] for run in runs)[
                    max(0, int(0.95 * len(runs)) - 1)
                ],
            }
            for (algorithm, group), runs in sorted(groups.items())
        ]
    report["summaries"] = summaries
    report["evaluated_unique_populations"] = len(report["population_timings"])
    report["evaluated_unique_cases"] = sum(p["n"] for p in report["population_timings"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(summaries["overall"], indent=2))


if __name__ == "__main__":
    main()
