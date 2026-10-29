"""Config-driven deterministic budget sweeps for the offline simulation."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from sim import metrics
from sim.actions import Actions, SimulationState
from sim.cost import CostModel
from sim.loaders import load_dataset
from sim.loaders.mammotab25 import SimulationDataset
from sim.oracle import OracleReviewer
from sim.policies import (
    AdaptivePolicy,
    confidence_order,
    corpus_order,
    legacy_confidence_order,
    random_order,
    size_greedy_order,
)
from sim.policies.risk_score import label_blind_risk
from sim.scope import ScopeModels, ScopeResult

ROOT = Path(__file__).resolve().parent


def _error_breakdown(initial: np.ndarray, current: np.ndarray, gold: np.ndarray) -> dict[str, int]:
    fixed = (initial != gold) & (current == gold)
    damaged = (initial == gold) & (current != gold)
    non_nil_initial, non_nil_gold = initial != "NIL", gold != "NIL"
    return {
        "benefit_wrong_qid": int(np.sum(fixed & non_nil_initial & non_nil_gold)),
        "benefit_over_link": int(np.sum(fixed & non_nil_initial & ~non_nil_gold)),
        "benefit_under_link": int(np.sum(fixed & ~non_nil_initial & non_nil_gold)),
        # Initial-error classes and metric damage are disjoint by definition; retain explicit
        # zeros and additionally report which gold class was damaged.
        "damage_wrong_qid": 0,
        "damage_over_link": 0,
        "damage_under_link": 0,
        "damage_gold_qid": int(np.sum(damaged & non_nil_gold)),
        "damage_gold_nil": int(np.sum(damaged & ~non_nil_gold)),
    }


def _metrics_row(
    state: SimulationState,
    observations: pd.DataFrame,
    *,
    policy: str,
    budget: float,
    compute_budget: int,
    seed: int,
    deployable: bool = True,
) -> dict[str, Any]:
    repairs = [row for row in state.decision_log if row["action"] == "repair"]
    inspections = [row for row in state.decision_log if row["action"] == "inspect"]
    target_mentions = {
        str(observations.at[int(row["target"]), "normalized_value"]) for row in repairs
    }
    gold_counts = pd.DataFrame(
        {"mention": observations["normalized_value"], "gold": state.gold}
    ).groupby("mention")["gold"].nunique()
    heterogeneous = sum(gold_counts.get(mention, 1) > 1 for mention in target_mentions)
    selected_mentions = {
        str(observations.at[int(row["target"]), "normalized_value"]) for row in inspections
    }
    heterogeneous_selected = sum(gold_counts.get(mention, 1) > 1 for mention in selected_mentions)
    net = metrics.net_benefit(state.initial, state.current, state.gold)
    row = {
        "policy": policy,
        "deployable": deployable,
        "human_effort_budget": float(budget),
        "compute_budget": int(compute_budget),
        "seed": int(seed),
        "benefit": metrics.benefit(state.initial, state.current, state.gold),
        "damage": metrics.damage(state.initial, state.current, state.gold),
        "net_benefit": net,
        "trusted_coverage": metrics.trusted_coverage(state.statuses),
        "unresolved": metrics.unresolved(state.statuses),
        "human_effort": float(state.human_spent),
        "compute_cost": float(state.compute_spent),
        "accuracy": metrics.accuracy(state.current, state.gold),
        "annotations_touched": metrics.annotations_touched(state.statuses),
        "net_benefit_per_effort_unit": metrics.net_benefit_per_effort_unit(net, state.human_spent),
        "repair_target_populations": len(target_mentions),
        "heterogeneous_repair_target_populations": int(heterogeneous),
        "heterogeneous_repair_target_rate": heterogeneous / len(target_mentions) if target_mentions else 0.0,
        "selected_target_populations": len(selected_mentions),
        "heterogeneous_selected_target_populations": int(heterogeneous_selected),
        "heterogeneous_selected_target_rate": heterogeneous_selected / len(selected_mentions) if selected_mentions else 0.0,
        "affected_precision": float(np.mean([r["affected_precision"] for r in repairs])) if repairs else np.nan,
        "affected_recall": float(np.mean([r["affected_recall"] for r in repairs])) if repairs else np.nan,
        **_error_breakdown(state.initial, state.current, state.gold),
    }
    row.update({f"actions_{key}": int(value) for key, value in state.action_counts.items()})
    row.setdefault("actions_nil", 0)
    row.setdefault("actions_scoped_nil_repair", 0)
    return row


def _finish_review(
    index: int,
    decision: str,
    actions: Actions,
    scopes: ScopeModels,
    budget: float,
    scope: ScopeResult,
) -> str:
    remaining = budget - actions.state.human_spent
    if decision == "cannot decide":
        if remaining >= actions.costs.action("defer"):
            actions.defer(index)
        return "abstain"
    if str(actions.state.current[index]) == decision:
        if remaining >= actions.costs.action("preserve"):
            actions.preserve(index)
        return "preserve"
    if (
        scope.name == "cell_only"
        and decision == "NIL"
        and remaining >= actions.costs.action("nil")
    ):
        actions.nil(index)
        return "repair"
    repair_cost = actions.costs.action("repair_authorize", k=scope.k)
    if remaining >= repair_cost:
        actions.repair(index, decision, scope.indices, scopes.population(index), scope_name=scope.name, k=scope.k)
        return "repair"
    if remaining >= actions.costs.action("defer"):
        actions.defer(index)
    return "abstain"


def _adaptive_scope(
    policy: AdaptivePolicy,
    scopes: ScopeModels,
    index: int,
    decision: str,
    remaining_after_inspect: float,
    config: dict[str, Any],
    gold: np.ndarray,
) -> ScopeResult:
    mention = str(policy.frame.at[index, "normalized_value"])
    expected = policy.expected_precision[mention]
    tau, k = float(config["scope"]["policy_tau"]), int(config["scope"]["adaptive_k"])
    candidates = [scopes.cell_only(index), scopes.propagate_all(index, tau), scopes.grasp_safe_propagate(index)]
    boundary_cost = 1 + k
    if remaining_after_inspect >= boundary_cost:
        candidates.append(scopes.boundary_taught(index, decision, gold, tau=tau, k=k))
    best, best_utility = candidates[0], 1.0
    for candidate in candidates[1:]:
        precision = min(0.99, expected + (0.10 if candidate.name.startswith("boundary_taught") else 0.0))
        if candidate.name == "grasp_safe_propagate":
            precision = max(precision, float(policy.frame.at[index, "grasp_context_homogeneity"]))
        net_value = len(candidate.indices) * (2 * precision - 1)
        cost = 1 + candidate.k
        utility = net_value / cost
        if utility > best_utility:
            best, best_utility = candidate, utility
    return best


def run_one(
    dataset: SimulationDataset,
    scopes: ScopeModels,
    adaptive_template: AdaptivePolicy,
    costs: CostModel,
    config: dict[str, Any],
    *, policy_name: str, budget: float, compute_budget: int, seed: int,
) -> tuple[dict[str, Any], list[dict[str, object]]]:
    observations = dataset.observations
    gold, initial = dataset.gold_for_oracle(), dataset.initial_for_metrics()
    state = SimulationState(initial, gold)
    oracle = OracleReviewer(
        gold, seed=seed, cannot_decide_rate=config["reviewer"]["cannot_decide_rate"],
        reviewer_error_rate=config["reviewer"]["reviewer_error_rate"],
    )
    actions = Actions(state, oracle, costs)
    rng = np.random.default_rng(seed + compute_budget * 1009)
    missing_default = float(config["risk_score"]["missing_candidate_default"])
    scopes.rng = np.random.default_rng(seed)
    adaptive = adaptive_template.fresh()
    available = np.ones(len(observations), dtype=bool)
    if policy_name == "random":
        order = random_order(len(observations), seed)
    elif policy_name == "confidence":
        order = confidence_order(observations, missing_default)
    elif policy_name == "confidence_legacy":
        order = legacy_confidence_order(observations, missing_default)
    elif policy_name == "uniform_reannotate":
        order = corpus_order(observations)
    elif policy_name == "size_greedy":
        order = size_greedy_order(observations)
    else:
        order = np.asarray([], dtype=int)
    pointer = 0
    conflicts: list[int] = []
    if policy_name == "uniform_reannotate":
        for index in order[: int(compute_budget / costs.call("verify"))]:
            before = str(state.current[index])
            p_correct = float(config["verification"].get("p_strong_correct", dataset.calibration["p_strong_correct"]))
            after = actions.verify(int(index), p_correct=p_correct, rng=rng)
            if after != before:
                conflicts.append(int(index))
        order = np.asarray(conflicts, dtype=int)
    while state.human_spent + costs.action("inspect") + min(costs.action("defer"), costs.action("preserve")) <= budget:
        if policy_name == "adaptive":
            index = adaptive.choose(available)
            if index is None:
                break
            if state.compute_spent + costs.call("verify") <= compute_budget:
                p_correct = float(config["verification"].get("p_strong_correct", dataset.calibration["p_strong_correct"]))
                actions.verify(index, p_correct=p_correct, rng=rng)
        else:
            while pointer < len(order) and not available[int(order[pointer])]:
                pointer += 1
            if pointer >= len(order):
                break
            index = int(order[pointer])
            pointer += 1
        available[index] = False
        decision = actions.inspect(index)
        if policy_name in {"random", "confidence", "confidence_legacy", "uniform_reannotate"}:
            scope = scopes.cell_only(index)
        elif policy_name == "size_greedy":
            scope = scopes.propagate_all(index, float(config["scope"]["policy_tau"]))
        else:
            scope = _adaptive_scope(
                adaptive, scopes, index, decision,
                budget - state.human_spent, config, gold,
            ) if decision != "cannot decide" else scopes.cell_only(index)
        outcome = _finish_review(index, decision, actions, scopes, budget, scope)
        if outcome == "repair":
            available[scope.indices] = False
        if policy_name == "adaptive":
            population = scopes.population(index)
            exception = decision != "cannot decide" and np.any(gold[population] != decision)
            adaptive.update(index, outcome=outcome, exception=bool(exception))
    row = _metrics_row(
        state, observations, policy=policy_name, budget=budget,
        compute_budget=compute_budget, seed=seed,
    )
    return row, state.decision_log


def _oracle_ranking_reference(
    dataset: SimulationDataset, scopes: ScopeModels, costs: CostModel, config: dict[str, Any],
    *, budget: float, compute_budget: int, seed: int,
) -> tuple[dict[str, Any], list[dict[str, object]]]:
    state = SimulationState(dataset.initial_for_metrics(), dataset.gold_for_oracle())
    oracle = OracleReviewer(state.gold, seed=seed)
    actions = Actions(state, oracle, costs)
    error_first = (state.initial != state.gold).astype(int)
    order = np.lexsort((dataset.observations["target_id"].to_numpy(), -error_first))
    for index in order:
        if state.human_spent + 1.5 > budget:
            break
        decision = actions.inspect(int(index))
        _finish_review(int(index), decision, actions, scopes, budget, scopes.cell_only(int(index)))
    return _metrics_row(
        state, dataset.observations, policy="oracle_ranking_cell_only", budget=budget,
        compute_budget=compute_budget, seed=seed, deployable=False,
    ), state.decision_log


def scope_benchmark(
    dataset: SimulationDataset, scopes: ScopeModels, config: dict[str, Any]
) -> pd.DataFrame:
    gold, initial, frame = dataset.gold_for_oracle(), dataset.initial_for_metrics(), dataset.observations
    population_sizes = frame.groupby("normalized_value")["target_id"].transform("size").to_numpy()
    gold_counts = pd.DataFrame({"mention": frame["normalized_value"], "gold": gold}).groupby("mention")["gold"].nunique()
    homogeneity = frame["normalized_value"].map(gold_counts).eq(1).map({True: "homogeneous", False: "heterogeneous"}).to_numpy()
    buckets = pd.cut(population_sizes, [1, 4, 9, 49, np.inf], labels=["2-4", "5-9", "10-49", "50+"]).astype(str)
    eligible = np.flatnonzero(
        (initial != gold) & (population_sizes >= 2)
        & frame["normalized_value"].astype(str).str.strip().ne("").to_numpy()
    )
    rng = np.random.default_rng(config["scope"]["benchmark_seed"])
    scopes.rng = np.random.default_rng(config["scope"]["benchmark_seed"])
    minimum = int(config["scope"]["benchmark_min_per_stratum"])
    seeds: list[int] = []
    for size_bucket in ["2-4", "5-9", "10-49", "50+"]:
        for homogeneous in ["homogeneous", "heterogeneous"]:
            cell = eligible[(buckets[eligible] == size_bucket) & (homogeneity[eligible] == homogeneous)]
            if len(cell):
                seeds.extend(rng.choice(cell, size=minimum, replace=len(cell) < minimum).tolist())
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        correction, population = str(gold[seed]), scopes.population(int(seed))
        gold_scope = population[gold[population] == correction]
        base = {"seed_target": int(seed), "size_bucket": str(buckets[seed]),
                "homogeneity": str(homogeneity[seed]), "correction": correction}

        def record(
            result: ScopeResult, model: str, tau: float | None, k: int,
            expected: np.ndarray = gold_scope, metadata: dict[str, Any] = base,
        ) -> None:
            precision, recall = metrics.affected_set_precision_recall(result.indices, expected)
            false_positive = np.setdiff1d(result.indices, expected, assume_unique=False)
            rows.append({
                **metadata, "model": model, "tau": tau, "k": k,
                "precision": precision, "recall": recall,
                "false_positive_count": len(false_positive),
                "false_positive_gold_nil": int(np.sum(gold[false_positive] == "NIL")),
            })
        record(scopes.cell_only(int(seed)), "cell_only", None, 0)
        for tau in config["scope"]["tau_values"]:
            baseline = scopes.propagate_all(int(seed), float(tau))
            record(baseline, "propagate_all", float(tau), 0)
            for k in config["scope"]["k_values"]:
                taught = scopes.boundary_taught(int(seed), correction, gold, tau=float(tau), k=int(k))
                record(taught, "boundary_taught", float(tau), int(k))
        grasp = scopes.grasp_safe_propagate(int(seed))
        record(grasp, "grasp_safe_propagate", None, 0)
    return pd.DataFrame(rows)


def corpus_damage_projection(dataset: SimulationDataset, scopes: ScopeModels, config: dict[str, Any]) -> pd.DataFrame:
    """Project a correct seed repair in every repairable recurring population."""
    gold, initial, frame = dataset.gold_for_oracle(), dataset.initial_for_metrics(), dataset.observations
    seeds = []
    for indices in frame.groupby("normalized_value", sort=True).indices.values():
        population = np.asarray(indices, dtype=int)
        errors = population[initial[population] != gold[population]]
        if len(population) >= 2 and len(errors) and str(frame.at[int(population[0]), "normalized_value"]).strip():
            seeds.append(int(errors[0]))
    specs: list[tuple[str, float | None, int]] = [("cell_only", None, 0)]
    specs += [("propagate_all", float(tau), 0) for tau in config["scope"]["tau_values"]]
    specs += [("grasp_safe_propagate", None, 0)]
    specs += [("boundary_taught", float(config["scope"]["policy_tau"]), int(k)) for k in config["scope"]["k_values"]]
    rows = []
    for model, tau, k in specs:
        scopes.rng = np.random.default_rng(config["scope"]["benchmark_seed"])
        totals = {key: 0 for key in ["total_affected", "benefit", "damage", "damage_gold_nil", "damage_gold_qid"]}
        for seed in seeds:
            correction = str(gold[seed])
            if model == "cell_only":
                result = scopes.cell_only(seed)
            elif model == "propagate_all":
                result = scopes.propagate_all(seed, float(tau))
            elif model == "grasp_safe_propagate":
                result = scopes.grasp_safe_propagate(seed)
            else:
                result = scopes.boundary_taught(seed, correction, gold, tau=float(tau), k=k)
            affected = result.indices
            fixed = (initial[affected] != gold[affected]) & (gold[affected] == correction)
            damaged = (initial[affected] == gold[affected]) & (gold[affected] != correction)
            totals["total_affected"] += len(affected)
            totals["benefit"] += int(np.sum(fixed))
            totals["damage"] += int(np.sum(damaged))
            totals["damage_gold_nil"] += int(np.sum(damaged & (gold[affected] == "NIL")))
            totals["damage_gold_qid"] += int(np.sum(damaged & (gold[affected] != "NIL")))
        rows.append({"model": model, "tau": tau, "k": k, **totals,
                     "net": totals["benefit"] - totals["damage"]})
    return pd.DataFrame(rows)


def risk_blind_spot(dataset: SimulationDataset, missing_default: float) -> pd.DataFrame:
    frame, gold, initial = dataset.observations, dataset.gold_for_oracle(), dataset.initial_for_metrics()
    risk = label_blind_risk(frame, missing_default)
    percentile = pd.Series(risk).rank(method="average", pct=True).to_numpy()
    classes = np.full(len(frame), "correct", dtype=object)
    classes[(initial != "NIL") & (gold != "NIL") & (initial != gold)] = "wrong-QID"
    classes[(initial != "NIL") & (gold == "NIL")] = "over-link"
    classes[(initial == "NIL") & (gold != "NIL")] = "under-link"
    return pd.DataFrame({"error_class": classes, "risk": risk,
                         "risk_percentile": percentile}).query("error_class != 'correct'")


def run(config_path: Path, output_root: Path | None = None) -> Path:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    costs = CostModel.from_yaml(ROOT / "configs/cost_model.yaml")
    dataset = load_dataset(config["dataset"])
    observations = dataset.observations
    scopes = ScopeModels(observations, seed=config["scope"]["benchmark_seed"])
    adaptive_template = AdaptivePolicy(
        observations, scopes, float(config["risk_score"]["missing_candidate_default"])
    )
    budgets = config["human_effort_budgets"]["headline"] + config["human_effort_budgets"]["saturation"]
    rows, logs = [], []
    for compute_budget in config["compute_budgets"]:
        for seed in config["seeds"]:
            for budget in budgets:
                for policy in config["policies"]:
                    row, decision_log = run_one(
                        dataset, scopes, adaptive_template, costs, config,
                        policy_name=policy, budget=budget, compute_budget=compute_budget, seed=seed,
                    )
                    rows.append(row)
                    logs.extend({"run": len(rows) - 1, **entry} for entry in decision_log)
                ceiling, ceiling_log = _oracle_ranking_reference(
                    dataset, scopes, costs, config, budget=budget,
                    compute_budget=compute_budget, seed=seed,
                )
                rows.append(ceiling)
                logs.extend({"run": len(rows) - 1, **entry} for entry in ceiling_log)
    scope_rows = scope_benchmark(dataset, scopes, config)
    projection = corpus_damage_projection(dataset, scopes, config)
    blind_spot = risk_blind_spot(dataset, float(config["risk_score"]["missing_candidate_default"]))
    output = (output_root or ROOT / "results") / config["run_id"]
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output / "runs.csv", index=False)
    scope_rows.to_csv(output / "scope_benchmark.csv", index=False)
    projection.to_csv(output / "corpus_damage_projection.csv", index=False)
    blind_spot.to_csv(output / "risk_blind_spot.csv", index=False)
    with (output / "decision_log.jsonl").open("w", encoding="utf-8") as stream:
        for entry in logs:
            stream.write(json.dumps(entry, sort_keys=True) + "\n")
    (output / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    sensitivity = {}
    for value in config["risk_score"]["sensitivity_values"]:
        risk = label_blind_risk(observations, float(value))
        sensitivity_config = copy.deepcopy(config)
        sensitivity_config["risk_score"]["missing_candidate_default"] = float(value)
        outcome_rows = []
        for seed in config["seeds"]:
            for budget in config["human_effort_budgets"]["headline"]:
                outcome, _ = run_one(
                    dataset, scopes, adaptive_template, costs, sensitivity_config,
                    policy_name="confidence", budget=budget, compute_budget=0, seed=seed,
                )
                outcome_rows.append(outcome)
        outcomes = pd.DataFrame(outcome_rows)
        sensitivity[str(value)] = {
            "mean_risk": float(np.mean(risk)), "top_100_mean": float(np.mean(np.sort(risk)[-100:])),
            "mean_net_benefit_by_headline_budget": {
                str(int(key)): float(value)
                for key, value in outcomes.groupby("human_effort_budget")["net_benefit"].mean().items()
            },
        }
    # Direct pre/post fairness comparison for the over-link-aware risk term.
    before_after_rows = []
    for scorer_policy, label in [("confidence_legacy", "before"), ("confidence", "after")]:
        for seed in config["seeds"]:
            for budget in config["human_effort_budgets"]["headline"]:
                outcome, _ = run_one(
                    dataset, scopes, adaptive_template, costs, config,
                    policy_name=scorer_policy, budget=budget, compute_budget=0, seed=seed,
                )
                outcome["version"] = label
                before_after_rows.append(outcome)
    before_after = pd.DataFrame(before_after_rows)
    before_after.to_csv(output / "risk_score_before_after.csv", index=False)

    p_strong_rows = []
    for value in config["verification"]["p_strong_correct_values"]:
        variant = copy.deepcopy(config)
        variant["verification"]["p_strong_correct"] = float(value)
        for policy in config["policies"]:
            for compute_budget in [500, 2000]:
                for seed in config["seeds"]:
                    outcome, _ = run_one(
                        dataset, scopes, adaptive_template, costs, variant,
                        policy_name=policy, budget=40, compute_budget=compute_budget, seed=seed,
                    )
                    outcome["p_strong_correct"] = float(value)
                    p_strong_rows.append(outcome)
    p_strong = pd.DataFrame(p_strong_rows)
    p_strong.to_csv(output / "p_strong_sensitivity.csv", index=False)

    reviewer_rows = []
    for dimension, values in [
        ("reviewer_error_rate", config["sensitivity"]["reviewer_error_rates"]),
        ("cannot_decide_rate", config["sensitivity"]["cannot_decide_rates"]),
    ]:
        for value in values:
            variant = copy.deepcopy(config)
            variant["reviewer"]["reviewer_error_rate"] = float(value) if dimension == "reviewer_error_rate" else 0.0
            variant["reviewer"]["cannot_decide_rate"] = float(value) if dimension == "cannot_decide_rate" else 0.0
            for policy in config["policies"]:
                for seed in config["seeds"]:
                    for budget in config["human_effort_budgets"]["headline"]:
                        outcome, _ = run_one(
                            dataset, scopes, adaptive_template, costs, variant,
                            policy_name=policy, budget=budget,
                            compute_budget=int(config["sensitivity"]["compute_budget"]), seed=seed,
                        )
                        outcome.update({"sensitivity_dimension": dimension, "sensitivity_value": float(value)})
                        reviewer_rows.append(outcome)
    reviewer_sensitivity = pd.DataFrame(reviewer_rows)
    reviewer_sensitivity.to_csv(output / "reviewer_sensitivity.csv", index=False)

    run_frame = pd.DataFrame(rows)
    action_columns = ["actions_nil", "actions_scoped_nil_repair"]
    deployable_frame = run_frame[run_frame["deployable"]]
    action_by_policy_budget = (
        deployable_frame.groupby(["policy", "human_effort_budget", "compute_budget"])[action_columns]
        .agg(["mean", "sum"]).reset_index()
    )
    action_by_policy_budget.columns = [
        "policy", "human_effort_budget", "compute_budget", "mean_actions_nil", "total_actions_nil",
        "mean_scoped_nil_repairs", "total_scoped_nil_repairs",
    ]
    blind_summary = blind_spot.groupby("error_class")["risk_percentile"].agg(["mean", "median"])
    blind_summary["fraction_top_decile"] = blind_spot.groupby("error_class")["risk_percentile"].apply(lambda values: float(np.mean(values >= 0.9)))
    p_summary = p_strong.groupby(["p_strong_correct", "policy", "compute_budget"])["net_benefit"].mean().unstack()
    saturation = []
    for (value, policy), values in p_summary.iterrows():
        at_500, at_2000 = float(values.get(500, np.nan)), float(values.get(2000, np.nan))
        saturation.append({"p_strong_correct": float(value), "policy": policy,
                           "mean_net_500": at_500, "mean_net_2000": at_2000,
                           "improvement_500_to_2000": at_2000 - at_500,
                           "no_improvement": bool(at_2000 <= at_500)})
    scope_error = (
        scope_rows.groupby(["model", "tau", "k"], dropna=False)[
            ["false_positive_count", "false_positive_gold_nil"]
        ].sum().reset_index()
    )
    scope_error["fraction_precision_errors_gold_nil"] = np.divide(
        scope_error["false_positive_gold_nil"], scope_error["false_positive_count"],
        out=np.zeros(len(scope_error), dtype=float),
        where=scope_error["false_positive_count"].to_numpy() > 0,
    )
    scope_error["tau"] = scope_error["tau"].astype(object).where(scope_error["tau"].notna(), None)
    stratum_sizes = scope_rows.groupby(["size_bucket", "homogeneity"])["seed_target"].nunique().reset_index(name="unique_annotations")
    summary = {
        "run_id": config["run_id"], "dataset": dataset.name,
        "annotation_count": len(observations), "sampled": False,
        "sample_size": len(observations), "sample_seed": config["sampling"]["seed"],
        "baseline": {"correct": 64272, "incorrect": 20635, "accuracy": 64272 / 84907,
                     "benefit_ceiling": 20635, "damage_ceiling": 64272},
        "verification_calibration": dataset.calibration,
        "verification_sanity_check": {
            "scope": "116 cached targeted annotations; supplemental only",
            "targeted_first_pass_correct": 10,
            "targeted_plus_verifier_correct": 20,
        },
        "risk_missing_candidate_sensitivity": sensitivity,
        "scope_benchmark_sample_size": int(scope_rows["seed_target"].nunique()),
        "scope_benchmark_rows": len(scope_rows),
        "scope_benchmark_min_per_stratum": int(config["scope"]["benchmark_min_per_stratum"]),
        "scope_benchmark_seed": int(config["scope"]["benchmark_seed"]),
        "scope_benchmark_strata": stratum_sizes.to_dict(orient="records"),
        "scope_precision_error_gold_nil_fraction": scope_error.to_dict(orient="records"),
        "raw_action_counts": run_frame.filter(like="actions_").fillna(0).sum().astype(int).to_dict(),
        "raw_action_counts_by_policy": {
            policy: group.filter(like="actions_").fillna(0).sum().astype(int).to_dict()
            for policy, group in run_frame.groupby("policy")
        },
        "policy_column_whitelist": list(dataset.observations.columns),
        "nil_actions_by_policy_budget": action_by_policy_budget.to_dict(orient="records"),
        "risk_score_before_after": (
            before_after.groupby(["version", "human_effort_budget"])[["net_benefit", "benefit_over_link"]]
            .mean().reset_index().to_dict(orient="records")
        ),
        "risk_blind_spot": blind_summary.reset_index().to_dict(orient="records"),
        "p_strong_compute_saturation": saturation,
        "reviewer_sensitivity": (
            reviewer_sensitivity.groupby(["sensitivity_dimension", "sensitivity_value", "policy", "human_effort_budget"])["net_benefit"]
            .mean().reset_index().to_dict(orient="records")
        ),
        "gold_leaking_reference": "oracle ranking, cell-only scope; plotting-only and not deployable",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    from sim.plots import create_all_plots

    create_all_plots(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=ROOT / "configs/experiment.yaml")
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args()
    print(run(args.config, args.output_root))


if __name__ == "__main__":
    main()
