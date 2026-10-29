"""Phase 3.5 offline population split, development sweep, frozen held-out comparison."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import platform
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_boundary_inference import aggregate, evaluation_metadata, order_key  # noqa: E402
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.annotations.grouping import normalize_surface  # noqa: E402
from app.boundary_graph.cache import atomic_json, digest  # noqa: E402
from app.boundary_graph.features import runtime_features  # noqa: E402
from app.boundary_graph.inference import infer_boundary  # noqa: E402
from app.boundary_graph.refinement import (  # noqa: E402
    MODEL_VERSION,
    DecisionConfig,
    decision_masks,
    infer_governed_boundary,
    prepare_decision_evidence,
)
from app.boundary_graph.service import prepare_population  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.real_data.margin_baseline import strongest_example_margin  # noqa: E402
from app.schemas import BoundaryProposalRequest  # noqa: E402

STRATA = (("small", 5, 30), ("medium", 30, 100), ("large", 100, 10**9))


def validate_frozen_selection(selection, manifest):
    payload = {key: value for key, value in selection.items() if key != "selection_key"}
    if selection.get("selection_key") != digest(payload):
        raise ValueError("Frozen operating point content hash does not match")
    if selection["split_key"] != digest(manifest):
        raise ValueError("Frozen operating point belongs to a different population split")
    mentions = [row["mention"] for row in manifest]
    if len(mentions) != len(set(mentions)):
        raise ValueError("Mention populations must occur in exactly one split")


def split_populations(populations: Counter, fresh_per_size: int = 60):
    rows = []
    previously_exposed = set()
    for _, lower, upper in STRATA:
        previously_exposed.update(
            sorted((m for m, n in populations.items() if lower <= n < upper), key=order_key)[:20]
        )
    previously_exposed.update({"12 years a slave", "labour", "united states"})
    for size, lower, upper in STRATA:
        eligible = [m for m, n in populations.items() if lower <= n < upper]
        old = sorted(set(eligible) & previously_exposed)
        rows.extend(
            {
                "mention": m,
                "n": populations[m],
                "size": size,
                "split": "development",
                "source": "previous_phase3",
            }
            for m in old
        )
        fresh = sorted(
            set(eligible) - previously_exposed,
            key=lambda m: hashlib.sha256(f"phase35-population-split-v1:{m}".encode()).hexdigest(),
        )[:fresh_per_size]
        for index, mention in enumerate(fresh):
            rows.append(
                {
                    "mention": mention,
                    "n": populations[mention],
                    "size": size,
                    "split": "development" if index % 2 == 0 else "held_out",
                    "source": "fresh",
                }
            )
    return rows


def candidate_configs():
    configs = []
    for local_dominance, connection, local in itertools.product(
        (0.90, 0.95), (0.75, 0.85), (0.50, 0.80)
    ):
        base = DecisionConfig(
            local_evidence_dominance=local_dominance,
            include_connection=connection,
            local_consistency=local,
            one_sided_connection=max(0.85, connection),
        )
        configs.append(base)
        configs.append(replace(base, variant="hybrid_veto"))
        configs.append(replace(base, variant="hybrid_intersection"))
        for positive, margin, one_sided in itertools.product(
            (0.45, 0.52, 0.60), (0.0, 0.09, 0.18), (0.62, 0.70)
        ):
            configs.append(
                replace(
                    base,
                    variant="hybrid_gate",
                    margin_positive=positive,
                    margin_balance=margin,
                    margin_one_sided_positive=one_sided,
                )
            )
    return configs


def scenario_metrics(
    masks, correct_before, repairable, correction_matches, changes, teachers, omit_teachers=False
):
    include, _, unresolved = masks
    evaluated = ~teachers if omit_teachers else np.ones(len(teachers), dtype=bool)
    affected = include & changes & evaluated
    scope = repairable & evaluated
    return {
        "evaluated_cases": int(evaluated.sum()),
        "affected": int(affected.sum()),
        "gold_scope": int(scope.sum()),
        "true_positive": int((affected & scope).sum()),
        "benefit": int((affected & ~correct_before & correction_matches).sum()),
        "damage": int((affected & correct_before & ~correction_matches).sum()),
        "unresolved": int((unresolved & evaluated).sum()),
        "likely_includes": int((include & evaluated).sum()),
    }


def choose_operating_point(points, baseline, graph):
    """Development only: match both precision views and damage before maximizing nonteacher recall."""
    baseline_precision = baseline["nonteacher"]["affected_set_precision"]
    baseline_recall = baseline["nonteacher"]["affected_set_recall"]
    gain = max(0.0, graph["nonteacher"]["affected_set_recall"] - baseline_recall)
    feasible = []
    for point in points:
        a, n = point["all"], point["nonteacher"]
        if (
            a["affected_set_precision"] is not None
            and n["affected_set_precision"] is not None
            and a["affected_set_precision"] >= baseline["all"]["affected_set_precision"]
            and n["affected_set_precision"] >= baseline_precision
            and a["damage"] <= baseline["all"]["damage"]
        ):
            feasible.append(point)
    meaningful = [
        p
        for p in feasible
        if p["nonteacher"]["affected_set_recall"] >= baseline_recall + 0.10 * gain
    ]
    pool = meaningful or feasible
    if not pool:
        # Honest fallback: do not claim that the target was met.
        pool = points
        selected = max(
            pool,
            key=lambda p: (
                (p["nonteacher"]["affected_set_precision"] or 0),
                -p["all"]["damage"],
                p["nonteacher"]["affected_set_recall"] or 0,
                p["id"],
            ),
        )
    else:
        selected = max(
            pool,
            key=lambda p: (
                p["nonteacher"]["affected_set_recall"],
                -p["all"]["damage"],
                p["nonteacher"]["affected_set_precision"],
                {"support": 3, "hybrid_veto": 2, "hybrid_gate": 1, "hybrid_intersection": 0}[
                    p["configuration"]["variant"]
                ],
                p["id"],
            ),
        )
    return {
        "selected_id": selected["id"],
        "configuration": selected["configuration"],
        "target_met_on_development": bool(meaningful),
        "safety_feasible_on_development": bool(feasible),
        "feasible_count": len(feasible),
        "meaningful_count": len(meaningful),
        "minimum_gain_fraction": 0.10,
        "development_metrics": selected,
    }


def summarize(runs):
    output = {}
    for dimension in ("overall", "size", "population_kind", "error_type", "k", "evidence_state"):
        groups = defaultdict(list)
        for run in runs:
            groups[
                (
                    run["split"],
                    run["algorithm"],
                    "all" if dimension == "overall" else str(run[dimension]),
                )
            ].append(run)
        output[dimension] = [
            {
                "split": split,
                "algorithm": algorithm,
                "group": group,
                "scenarios": len(rows),
                "all": aggregate([r["all"] for r in rows]),
                "nonteacher": aggregate([r["nonteacher"] for r in rows]),
                "runtime_median_ms": statistics.median(r["runtime_ms"] for r in rows),
                "runtime_p95_ms": float(np.percentile([r["runtime_ms"] for r in rows], 95)),
            }
            for (split, algorithm, group), rows in sorted(groups.items())
        ]
    return output


def collect(
    split, manifest, accepted, configurations, sweep_totals, runs, timings, diagnostics=None
):
    settings = get_settings()
    rows = [row for row in manifest if row["split"] == split]
    skipped = []
    for position, row in enumerate(rows, 1):
        cases = load_population_cases(settings.mammotab_data_dir, row["mention"])
        features = tuple(runtime_features(case) for case in cases)
        ids = [feature.case_id for feature in features]
        predictions = np.asarray([feature.prediction_id or "NIL" for feature in features])
        if len(ids) != row["n"] or any(not accepted.get(identifier) for identifier in ids):
            raise ValueError("Population membership or evaluation gold is incomplete")
        correct_before = np.asarray(
            [
                prediction in accepted[identifier]
                for identifier, prediction in zip(ids, predictions, strict=True)
            ]
        )
        seeds = {}
        for index in sorted(range(len(ids)), key=lambda i: order_key(ids[i])):
            if correct_before[index]:
                continue
            error_type = (
                "over_link"
                if accepted[ids[index]] == {"NIL"}
                else "under_link"
                if predictions[index] == "NIL"
                else "wrong_qid"
            )
            seeds.setdefault(error_type, index)
        if not seeds:
            skipped.append(row["mention"])
            continue
        graph, preparation = prepare_population(features)
        timings.append({**row, "preparation_ms": preparation, "graph_cache_hit": graph.cache_hit})
        for error_type, seed_index in seeds.items():
            seed = ids[seed_index]
            correction = sorted(accepted[seed])[0]
            correction_matches = np.asarray(
                [correction in accepted[identifier] for identifier in ids]
            )
            changes = predictions != correction
            repairable = ~correct_before & correction_matches
            pool = sorted(
                (identifier for identifier in ids if identifier != seed),
                key=lambda i: order_key(f"{seed}:{i}"),
            )
            for k in (1, 2, 3):
                teachers = {seed, *pool[: k - 1]}
                teacher_mask = np.asarray([identifier in teachers for identifier in ids])
                positive = sorted(
                    identifier for identifier in teachers if correction in accepted[identifier]
                )
                negative = sorted(teachers - set(positive))
                request = BoundaryProposalRequest(
                    region_id="offline",
                    seed_annotation_id=seed,
                    repair_action=f"Replace with {correction}",
                    positive_example_ids=positive,
                    counterexample_ids=negative,
                )
                started = time.perf_counter()
                margin = strongest_example_margin(list(cases), request, teacher_pairs_only=True)
                margin_ms = (time.perf_counter() - started) * 1000
                base = infer_boundary(
                    graph, positive, negative, repair_action=request.repair_action
                )
                started = time.perf_counter()
                evidence = prepare_decision_evidence(graph, base, margin=margin)
                local_ms = (time.perf_counter() - started) * 1000
                metric_args = (
                    correct_before,
                    repairable,
                    correction_matches,
                    changes,
                    teacher_mask,
                )
                if diagnostics is not None:
                    graph_affected = evidence.base_include & changes & ~teacher_mask
                    margin_affected = evidence.margin_include & changes & ~teacher_mask
                    groups = {}
                    for name, selected in (
                        ("shared", graph_affected & margin_affected),
                        ("graph_only", graph_affected & ~margin_affected),
                        ("margin_only", margin_affected & ~graph_affected),
                    ):
                        groups[name] = scenario_metrics(
                            (selected, np.zeros(len(ids), dtype=bool), ~selected),
                            *metric_args,
                            omit_teachers=True,
                        )
                    budget = min(int(graph_affected.sum()), int(margin_affected.sum()))
                    matched = {}
                    for name, candidates, primary, secondary in (
                        ("graph", graph_affected, evidence.include, evidence.balance),
                        (
                            "margin",
                            margin_affected,
                            evidence.positive_similarity,
                            np.nan_to_num(evidence.legacy_balance),
                        ),
                    ):
                        indexes = np.flatnonzero(candidates)
                        ranked = indexes[
                            np.lexsort((indexes, -secondary[indexes], -primary[indexes]))
                        ][:budget]
                        selected = np.zeros(len(ids), dtype=bool)
                        selected[ranked] = True
                        matched[name] = scenario_metrics(
                            (selected, np.zeros(len(ids), dtype=bool), ~selected),
                            *metric_args,
                            omit_teachers=True,
                        )
                    diagnostics.append(
                        {
                            "mention": row["mention"],
                            "seed": seed,
                            "k": k,
                            "groups": groups,
                            "matched_budget": budget,
                            "matched": matched,
                        }
                    )
                if sweep_totals is not None:
                    for index, config in enumerate(configurations):
                        masks = decision_masks(evidence, config)
                        for subset, omit in (("all", False), ("nonteacher", True)):
                            result = scenario_metrics(masks, *metric_args, omit_teachers=omit)
                            total = sweep_totals[index][subset]
                            for key, value in result.items():
                                total[key] += value
                algorithms = [
                    (
                        "margin",
                        (
                            evidence.margin_include,
                            evidence.margin_exclude,
                            ~(evidence.margin_include | evidence.margin_exclude),
                        ),
                        margin_ms,
                    ),
                    (
                        "graph",
                        (
                            evidence.base_include,
                            evidence.base_exclude,
                            ~(evidence.base_include | evidence.base_exclude),
                        ),
                        base.runtime_ms,
                    ),
                ]
                if sweep_totals is None:
                    for name, config in configurations.items():
                        started = time.perf_counter()
                        masks = decision_masks(evidence, config)
                        decision_ms = (time.perf_counter() - started) * 1000
                        algorithms.append(
                            (
                                name,
                                masks,
                                base.runtime_ms
                                + local_ms
                                + decision_ms
                                + (margin_ms if config.variant.startswith("hybrid") else 0),
                            )
                        )
                # Runtime figures below include evidence preparation + vector decision mapping.
                # Also time the actual shared DTO wrapper once per selected variant/scenario.
                wrapper_times = {}
                if sweep_totals is None:
                    for name, config in configurations.items():
                        final = infer_governed_boundary(graph, request, list(cases), config=config)
                        wrapper_times[name] = final.runtime_ms
                        expected = decision_masks(evidence, config)
                        if [
                            node.suggestion == "likely_include" for node in final.nodes
                        ] != expected[0].tolist() or [
                            node.suggestion == "likely_exclude" for node in final.nodes
                        ] != expected[1].tolist():
                            raise AssertionError("Offline mapping and runtime DTO diverged")
                common = {
                    "split": split,
                    "mention": row["mention"],
                    "size": row["size"],
                    "n": len(ids),
                    "seed": seed,
                    "error_type": error_type,
                    "population_kind": "homogeneous"
                    if correction_matches.all()
                    else "exception_bearing",
                    "k": k,
                    "evidence_state": base.evidence_state,
                    "positive_teachers": positive,
                    "negative_teachers": negative,
                    "graph_key": graph.key,
                    "converged": base.converged,
                }
                for name, masks, runtime in algorithms:
                    runs.append(
                        {
                            **common,
                            "algorithm": name,
                            "runtime_ms": wrapper_times.get(name, runtime),
                            "all": scenario_metrics(masks, *metric_args),
                            "nonteacher": scenario_metrics(masks, *metric_args, omit_teachers=True),
                        }
                    )
        print(f"{split} {position}/{len(rows)} {row['mention']!r} n={len(ids)}", flush=True)
    return skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh-per-size", type=int, default=60)
    parser.add_argument("--output-directory", type=Path, default=Path("../docs/benchmarks/phase35"))
    parser.add_argument("--stage", choices=("development", "held_out", "all"), default="all")
    args = parser.parse_args()
    directory = args.output_directory
    directory.mkdir(parents=True, exist_ok=True)
    root = get_settings().mammotab_data_dir
    paths = {
        name: directory / f"{name}.json"
        for name in ("split", "development", "selection", "held-out", "sweep")
    }
    if args.stage != "held_out":
        inventory = pq.read_table(
            root / "benchmark/semtab-2025-round-1/targets.parquet", columns=["raw_value"]
        ).to_pylist()
        populations = Counter(normalize_surface(row["raw_value"]) for row in inventory)
        manifest = split_populations(populations, args.fresh_per_size)
        atomic_json(
            paths["split"],
            {
                "manifest": manifest,
                "manifest_key": digest(manifest),
                "selection_rule": "Prior 60 Phase 3 populations and profile populations are development-only. Fresh mentions hash-sorted within size; alternating development/held-out. Split saved before gold is read.",
            },
        )
    else:
        manifest = json.loads(paths["split"].read_text())["manifest"]
    # Gold is confined here, never attached to graph, runtime features, configuration, or shared DTO.
    truth = pq.read_table(
        root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
        columns=["target_id", "accepted_uris", "label_state"],
    ).to_pylist()
    accepted = {
        f"mammotab25:{r['target_id']}": {"NIL"}
        if r["label_state"] == "NIL"
        else set(r["accepted_uris"])
        for r in truth
    }
    metadata = {
        "platform": platform.platform(),
        **evaluation_metadata(root),
        "refinement_model_version": MODEL_VERSION,
        "split_key": digest(manifest),
        "metric_definition": "Hypothetical explicit acceptance of all likely-includes; affected precision/recall and benefit/damage as Phase 3. Primary selection uses nonteacher cases. Counts repeat k=1/2/3 scenarios, not unique corpus repairs. No execution/authorization.",
        "runtime_definition": "Prepared Phase 2 graph; full runtime wrapper includes propagation, local consistency, margin gate when needed, and shared DTO. Baseline computes exact existing heuristic with sparse N by teacher semantic cosines. Source retrieval/encoding/DB/HTTP/render excluded.",
    }
    if args.stage != "held_out":
        configs = candidate_configs()
        totals = [{"all": defaultdict(int), "nonteacher": defaultdict(int)} for _ in configs]
        runs, timings = [], []
        skipped = collect("development", manifest, accepted, configs, totals, runs, timings)
        summaries = summarize(runs)
        baseline = next(s for s in summaries["overall"] if s["algorithm"] == "margin")
        graph = next(s for s in summaries["overall"] if s["algorithm"] == "graph")
        points = [
            {
                "id": digest(asdict(config)),
                "configuration": asdict(config),
                "all": aggregate([total["all"]]),
                "nonteacher": aggregate([total["nonteacher"]]),
            }
            for config, total in zip(configs, totals, strict=True)
        ]
        support = choose_operating_point(
            [p for p in points if p["configuration"]["variant"] == "support"], baseline, graph
        )
        hybrid = choose_operating_point(
            [p for p in points if p["configuration"]["variant"].startswith("hybrid")],
            baseline,
            graph,
        )
        candidate = choose_operating_point(points, baseline, graph)
        gate = choose_operating_point(
            [p for p in points if p["configuration"]["variant"] == "hybrid_gate"], baseline, graph
        )
        intersection = choose_operating_point(
            [p for p in points if p["configuration"]["variant"] == "hybrid_intersection"],
            baseline,
            graph,
        )
        selection = {
            "split_key": digest(manifest),
            "selection_rule": "Development only: both all/nonteacher precision >= existing margin and damage <= existing margin; target >=10% of raw graph nonteacher recall gap, then maximize recall, minimize damage, maximize precision, prefer simpler variant (support > veto > gate > intersection), stable ID tie-break. If no target-feasible point, report limitation and choose safety-feasible fallback.",
            "support": support,
            "hybrid": hybrid,
            "candidate": candidate,
            "hybrid_gate": gate,
            "hybrid_intersection": intersection,
            "baseline": baseline,
            "graph": graph,
        }
        selection["selection_key"] = digest(selection)
        atomic_json(paths["sweep"], {"metadata": metadata, "points": points})
        atomic_json(
            paths["development"],
            {
                "metadata": metadata,
                "runs": runs,
                "summaries": summaries,
                "population_timings": timings,
                "skipped_no_errors": skipped,
            },
        )
        # Freeze before any held-out inference/outcomes are examined. Runtime YAML is not touched here.
        atomic_json(paths["selection"], selection)
        print(
            "FROZEN DEVELOPMENT SELECTION",
            json.dumps({k: selection[k] for k in ("support", "hybrid", "candidate")}, indent=2),
            flush=True,
        )
    if args.stage != "development":
        selection = json.loads(paths["selection"].read_text())
        validate_frozen_selection(selection, manifest)
        configs = {
            "graph_support": DecisionConfig(**selection["support"]["configuration"]),
            "graph_margin": DecisionConfig(**selection["hybrid"]["configuration"]),
            "graph_margin_gate": DecisionConfig(**selection["hybrid_gate"]["configuration"]),
            "graph_margin_intersection": DecisionConfig(
                **selection["hybrid_intersection"]["configuration"]
            ),
        }
        runs, timings = [], []
        diagnostics = []
        skipped = collect("held_out", manifest, accepted, configs, None, runs, timings, diagnostics)
        report = {
            "metadata": metadata,
            "selection_key": selection["selection_key"],
            "configurations": {name: asdict(config) for name, config in configs.items()},
            "runs": runs,
            "summaries": summarize(runs),
            "population_timings": timings,
            "skipped_no_errors": skipped,
            "coverage_diagnostics": {
                "runs": diagnostics,
                "overlap": {
                    name: aggregate([d["groups"][name] for d in diagnostics])
                    for name in ("shared", "graph_only", "margin_only")
                },
                "matched_budget": {
                    name: aggregate([d["matched"][name] for d in diagnostics])
                    for name in ("graph", "margin")
                },
                "ranking": "Same affected inclusion budget per scenario, min(graph affected, margin affected); teachers omitted. Graph ranks by include support then balance; margin by positive similarity then margin; canonical ID ties. Gold is never used to rank.",
            },
        }
        atomic_json(paths["held-out"], report)
        print("HELD-OUT RESULTS", json.dumps(report["summaries"]["overall"], indent=2))


if __name__ == "__main__":
    main()
