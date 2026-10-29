"""One-off gold analysis for the rejected consequence estimator and boundary heuristics.

This module is intentionally outside production packages and is never imported by runtime code.
It reports frozen metrics only; it does not search, tune, or write estimator parameters.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sim import metrics
from sim.loaders.mammotab25 import RANKER, load
from sim.scope import ScopeModels
from sklearn.tree import DecisionTreeClassifier

from app.real_data.discovery import (
    MultiSignalSimilarity,
    PatternCaseFeatures,
    pattern_config,
)


@dataclass(frozen=True)
class ClassMetrics:
    precision: float
    recall: float
    accuracy: float
    base_rate: float
    support: int


def _class_metrics(actual: np.ndarray, predicted: np.ndarray, positive: bool) -> ClassMetrics:
    expected = actual == positive
    observed = predicted == positive
    true_positive = int(np.sum(expected & observed))
    predicted_positive = int(np.sum(observed))
    actual_positive = int(np.sum(expected))
    return ClassMetrics(
        precision=true_positive / predicted_positive if predicted_positive else 0.0,
        recall=true_positive / actual_positive if actual_positive else 0.0,
        accuracy=float(np.mean(actual == predicted)) if len(actual) else 0.0,
        base_rate=actual_positive / len(actual) if len(actual) else 0.0,
        support=actual_positive,
    )


def _risk(frame: pd.DataFrame) -> np.ndarray:
    sizes = frame.groupby("normalized_value")["target_id"].transform("size").to_numpy(int)
    result = np.zeros(len(frame), dtype=float)
    for size in np.unique(sizes):
        selected = sizes == size
        result[selected] = metrics.estimate_current_error_risk(
            candidate_counts=frame.loc[selected, "candidate_count"].fillna(0).to_numpy(float),
            top1_ranker_scores=frame.loc[selected, "top1_ranker_score"].fillna(0).to_numpy(float),
            ranker_margins=frame.loc[selected, "ranker_margin"].fillna(0).to_numpy(float),
            candidate_score_variances=frame.loc[selected, "candidate_score_variance"]
            .fillna(0)
            .to_numpy(float),
            annotator_disagreements=frame.loc[selected, "system_disagreement"].to_numpy(float),
            population_size=int(size),
        )
    return result


def _seed_similarities(
    scopes: ScopeModels, frame: pd.DataFrame, initial: np.ndarray, gold: np.ndarray
) -> np.ndarray:
    values = np.zeros(len(frame), dtype=float)
    for indices in frame.groupby("normalized_value", sort=True).indices.values():
        population = np.asarray(indices, dtype=int)
        errors = population[initial[population] != gold[population]]
        seed = int(errors[0] if len(errors) else population[0])
        selected, similarities = scopes.similarities(seed)
        values[selected] = similarities
    return values


def _calibration(risk: np.ndarray, actual_error: np.ndarray) -> list[dict[str, float | int]]:
    bins = pd.qcut(risk, 10, labels=False, duplicates="drop")
    rows = []
    for index in sorted(np.unique(bins)):
        selected = np.asarray(bins == index)
        rows.append(
            {
                "bin": int(index) + 1,
                "count": int(np.sum(selected)),
                "mean_predicted_error_risk": float(np.mean(risk[selected])),
                "observed_error_rate": float(np.mean(actual_error[selected])),
            }
        )
    return rows


def estimator_validation(dataset, scopes: ScopeModels) -> dict[str, object]:
    frame = dataset.observations
    initial, gold = dataset.initial_for_metrics(), dataset.gold_for_oracle()
    actual_error = initial != gold
    risk = _risk(frame)
    similarity = _seed_similarities(scopes, frame, initial, gold)
    benefit, damage = metrics.projection_contributions(risk, similarity)
    asymmetric_fix = benefit >= damage
    symmetric_fix = risk * similarity >= (1.0 - risk) * (1.0 - similarity)

    def report(predicted_fix: np.ndarray) -> dict[str, object]:
        return {
            "would_fix": asdict(_class_metrics(actual_error, predicted_fix, True)),
            "at_risk": asdict(_class_metrics(actual_error, predicted_fix, False)),
            "overall_accuracy": float(np.mean(actual_error == predicted_fix)),
        }

    return {
        "annotations": len(frame),
        "actual_error_base_rate": float(np.mean(actual_error)),
        "deployed_asymmetric": report(asymmetric_fix),
        "symmetric_similarity_factors_1_0": report(symmetric_fix),
        "error_risk_calibration": _calibration(risk, actual_error),
    }


def _tokens(value: object) -> set[str]:
    return set(re.findall(r"[\w]+", str(value).casefold(), flags=re.UNICODE))


def _normalize(value: object) -> str:
    return " ".join(sorted(_tokens(value)))


def _candidate_ids(value: object) -> tuple[str, ...]:
    items = json.loads(value or "[]") if isinstance(value, str) else list(value or [])
    return tuple(
        sorted(
            str(item.get("uri") or item.get("entity_id"))
            for item in items
            if item.get("uri") or item.get("entity_id")
        )
    )


def _runtime_features(
    frame: pd.DataFrame, candidates: dict[str, tuple[str, ...]], population: np.ndarray
) -> list[PatternCaseFeatures]:
    features = []
    for position in population:
        row = frame.loc[int(position)]
        schema = str(row["schema_context"] or "")
        header = str(row["normalized_header"] or "")
        headers = [item.strip() for item in schema.split("|") if item.strip()]
        features.append(
            PatternCaseFeatures(
                case_id=str(row["target_id"]),
                annotation_type="CEA",
                target_text=str(row["raw_value"]),
                normalized_target=_normalize(row["raw_value"]),
                semantic_context_text=" | ".join([header, schema, str(row["row_context"] or "")]),
                header_signature=_normalize(schema),
                structural_signature=f"CEA:{_normalize(header)}:{int(row['column_index'])}:{len(headers)}",
                current_prediction_signature=str(row["predicted_entity_uri"] or ""),
                candidate_signature=candidates.get(str(row["target_id"]), ()),
                risk_features={},
            )
        )
    return features


def _sample_seeds(
    scopes: ScopeModels,
    frame: pd.DataFrame,
    initial: np.ndarray,
    gold: np.ndarray,
    count: int,
    seed: int,
    teaching_tau: float,
) -> list[int]:
    sizes = frame.groupby("normalized_value")["target_id"].transform("size").to_numpy()
    candidates = np.flatnonzero((initial != gold) & (sizes >= 4))
    eligible: list[int] = []
    for position in candidates:
        correction = gold[position]
        teaching_pool = scopes.propagate_all(int(position), teaching_tau).indices
        teaching_gold = gold[teaching_pool]
        if np.any(teaching_gold == correction) and np.any(teaching_gold != correction):
            eligible.append(int(position))
    eligible_array = np.asarray(eligible, dtype=int)
    rng = np.random.default_rng(seed)
    if len(eligible_array) <= count:
        return eligible_array.tolist()
    buckets = pd.cut(sizes[eligible_array], [3, 9, 49, np.inf], labels=False)
    selected: list[int] = []
    for bucket in sorted(np.unique(buckets)):
        members = eligible_array[np.asarray(buckets == bucket)]
        take = min(len(members), max(1, count // len(np.unique(buckets))))
        selected.extend(map(int, rng.choice(members, size=take, replace=False)))
    if len(selected) < count:
        remaining = np.setdiff1d(eligible_array, np.asarray(selected))
        selected.extend(
            map(
                int,
                rng.choice(
                    remaining, size=min(count - len(selected), len(remaining)), replace=False
                ),
            )
        )
    return selected[:count]


def boundary_agreement(
    dataset, scopes: ScopeModels, *, sample_size: int, random_seed: int
) -> list[dict[str, float | int]]:
    frame, initial, gold = (
        dataset.observations,
        dataset.initial_for_metrics(),
        dataset.gold_for_oracle(),
    )
    ranker = pd.read_parquet(RANKER, columns=["target_id", "candidate_list"])
    candidates = {
        str(row.target_id): _candidate_ids(row.candidate_list)
        for row in ranker.itertuples(index=False)
    }
    config = pattern_config()["proposal"]
    rng = np.random.default_rng(random_seed)
    teaching_sizes = (1, 3, 5)
    teaching_tau = 0.80
    accumulators = {
        k: {
            "seeds": 0,
            "members": 0,
            "agree": 0,
            "runtime_tp": 0,
            "runtime_n": 0,
            "tree_tp": 0,
            "tree_n": 0,
            "gold_n": 0,
        }
        for k in teaching_sizes
    }

    for seed in _sample_seeds(
        scopes,
        frame,
        initial,
        gold,
        sample_size,
        random_seed,
        teaching_tau,
    ):
        correction = str(gold[seed])
        population, similarities = scopes.similarities(seed)
        teaching_pool = scopes.propagate_all(seed, teaching_tau).indices
        positives = teaching_pool[gold[teaching_pool] == correction]
        negatives = teaching_pool[gold[teaching_pool] != correction]
        if not len(positives) or not len(negatives):
            continue
        features = _runtime_features(frame, candidates, population)
        runtime_similarity = MultiSignalSimilarity(features)
        local_by_global = {int(item): local for local, item in enumerate(population)}
        similarity_by_index = dict(zip(population, similarities, strict=True))
        gold_scope = gold[population] == correction
        for k in teaching_sizes:
            train_pos = rng.choice(positives, size=k, replace=len(positives) < k)
            train_neg = rng.choice(negatives, size=k, replace=len(negatives) < k)
            train = np.concatenate([train_pos, train_neg])
            labels = np.concatenate([np.ones(k, dtype=int), np.zeros(k, dtype=int)])
            tree = DecisionTreeClassifier(max_depth=3, min_samples_leaf=2, random_state=0)
            tree.fit(scopes._boundary_features(train, seed, similarity_by_index), labels)
            tree_selected = tree.predict(
                scopes._boundary_features(population, seed, similarity_by_index)
            ).astype(bool)
            tree_selected[local_by_global[seed]] = True

            positive_locals = [local_by_global[int(item)] for item in train_pos]
            negative_locals = [local_by_global[int(item)] for item in train_neg]
            runtime_selected = np.zeros(len(population), dtype=bool)
            for local in range(len(population)):
                positive_score = max(
                    runtime_similarity.pair(local, item)[0] for item in positive_locals
                )
                negative_score = max(
                    runtime_similarity.pair(local, item)[0] for item in negative_locals
                )
                margin = positive_score - negative_score
                runtime_selected[local] = positive_score >= float(
                    config["positive_similarity_threshold"]
                ) and margin >= float(config["margin_threshold"])

            row = accumulators[k]
            row["seeds"] += 1
            row["members"] += len(population)
            row["agree"] += int(np.sum(runtime_selected == tree_selected))
            row["runtime_tp"] += int(np.sum(runtime_selected & gold_scope))
            row["runtime_n"] += int(np.sum(runtime_selected))
            row["tree_tp"] += int(np.sum(tree_selected & gold_scope))
            row["tree_n"] += int(np.sum(tree_selected))
            row["gold_n"] += int(np.sum(gold_scope))

    rows = []
    for k, row in accumulators.items():
        rows.append(
            {
                "examples_per_class": k,
                "seeds": row["seeds"],
                "population_decisions": row["members"],
                "classification_agreement": row["agree"] / row["members"]
                if row["members"]
                else 0.0,
                "runtime_affected_precision": row["runtime_tp"] / row["runtime_n"]
                if row["runtime_n"]
                else 0.0,
                "runtime_affected_recall": row["runtime_tp"] / row["gold_n"]
                if row["gold_n"]
                else 0.0,
                "tree_affected_precision": row["tree_tp"] / row["tree_n"] if row["tree_n"] else 0.0,
                "tree_affected_recall": row["tree_tp"] / row["gold_n"] if row["gold_n"] else 0.0,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample-seeds", type=int, default=48)
    parser.add_argument("--random-seed", type=int, default=20260915)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    dataset = load()
    scopes = ScopeModels(dataset.observations, seed=args.random_seed)
    report = {
        "estimator_validation": estimator_validation(dataset, scopes),
        "boundary_model_agreement": boundary_agreement(
            dataset, scopes, sample_size=args.sample_seeds, random_seed=args.random_seed
        ),
        "method": {
            "estimator_seed": "First gold-incorrect annotation per normalized mention, else first annotation; every corpus annotation scored once.",
            "boundary_sample": f"Up to {args.sample_seeds} gold-incorrect seeds from mention populations of at least four whose sim propagate_all(tau=0.8) teaching pools contain both gold classes, stratified by population size.",
            "runtime_representation": "Production MultiSignalSimilarity and proposal thresholds over loader-equivalent MAmmoTab context and candidate features.",
        },
    }
    rendered = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
