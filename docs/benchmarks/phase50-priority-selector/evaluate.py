"""Exploratory expected-repair-utility ranking from View 1's label-blind fields.

Fit only on development outcomes. The historically inspected held-out portion
is diagnostic, not a pristine confirmatory test. No live queue is changed.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor
from sklearn.model_selection import KFold

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "docs/benchmarks/phase48-view1-budget/eligible-tasks.csv"
COMPONENTS = (
    "recurrence",
    "source_tables",
    "prediction_disagreement",
    "candidate_ambiguity",
    "candidate_coverage_gap",
    "contextual_diversity",
    "existing_risk",
)
TYPES = ("Ambiguous Entity", "Missing Candidate / NIL", "Conflicting Recurring Link")
K_VALUES = (1, 2, 3, 5, 10, 17, 18)


def load_rows() -> list[dict]:
    rows = []
    with SOURCE.open(newline="") as handle:
        for source in csv.DictReader(handle):
            mention = source["population_key"]
            split = source["split"]
            if not split:
                digest = hashlib.sha1(f"selector-v1::{mention}".encode()).hexdigest()
                split = (
                    "held_out"
                    if int(digest[:8], 16) / 0xFFFFFFFF < 0.4
                    else "development"
                )
            rows.append(
                {
                    "mention": mention,
                    "review_type": source["review_type"],
                    "priority_score": float(source["priority_score"]),
                    "size": int(source["occurrences"]),
                    "split": split,
                    "observed": source["has_phase47_session"] == "True",
                    "net": int(source["net"]),
                    "hurt": int(source["hurt"]),
                    "components": [
                        float(source[f"component_{name}"]) for name in COMPONENTS
                    ],
                }
            )
    return rows


def features(rows: list[dict]) -> np.ndarray:
    return np.array(
        [
            row["components"]
            + [math.log1p(row["size"])]
            + [float(row["review_type"] == name) for name in TYPES]
            for row in rows
        ],
        dtype=float,
    )


def expected_utility(
    train: list[dict], test: list[dict]
) -> tuple[np.ndarray, np.ndarray]:
    x_train = features(train)
    y = np.array([row["net"] for row in train], dtype=float)
    clf = GradientBoostingClassifier(
        n_estimators=120,
        max_depth=2,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    ).fit(x_train, y > 0)
    reg = GradientBoostingRegressor(
        n_estimators=120,
        max_depth=2,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    ).fit(x_train[y > 0], np.log1p(y[y > 0]))
    x_test = features(test)
    probability = clf.predict_proba(x_test)[:, 1]
    magnitude = np.expm1(np.clip(reg.predict(x_test), 0, 6))
    harm = np.array([row["hurt"] for row in train], dtype=float)
    harm_clf = GradientBoostingClassifier(
        n_estimators=120,
        max_depth=2,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    ).fit(x_train, harm > 0)
    harm_reg = GradientBoostingRegressor(
        n_estimators=120,
        max_depth=2,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    ).fit(x_train[harm > 0], np.log1p(harm[harm > 0]))
    expected_harm = harm_clf.predict_proba(x_test)[:, 1] * np.expm1(
        np.clip(harm_reg.predict(x_test), 0, 6)
    )
    return probability * magnitude, expected_harm


def ordered(rows: list[dict], scores: np.ndarray, balanced: bool) -> list[int]:
    ranking = sorted(
        range(len(rows)), key=lambda i: (-float(scores[i]), rows[i]["mention"])
    )
    if not balanced:
        return ranking
    counts = dict.fromkeys(TYPES, 0)
    selected = []
    for index in ranking:
        name = rows[index]["review_type"]
        if counts[name] < 6:
            selected.append(index)
            counts[name] += 1
        if len(selected) == 18:
            break
    return selected


def curve(rows: list[dict], order: list[int]) -> dict:
    return {
        str(k): {
            "net": sum(rows[i]["net"] for i in order[:k]),
            "hurt": sum(rows[i]["hurt"] for i in order[:k]),
            "mentions": [rows[i]["mention"] for i in order[:k]],
        }
        for k in K_VALUES
    }


def methods(train: list[dict], test: list[dict]) -> dict:
    current_scores = np.array([row["priority_score"] for row in test])
    model_scores, harm_scores = expected_utility(train, test)
    return {
        "current_balanced": curve(test, ordered(test, current_scores, True)),
        "utility_balanced": curve(test, ordered(test, model_scores, True)),
        "utility_unbalanced": curve(test, ordered(test, model_scores, False)),
        "harm_aware_unbalanced": curve(
            test, ordered(test, model_scores - 3 * harm_scores, False)
        ),
    }


def main() -> None:
    rows = load_rows()
    # Session-conditional diagnostic: exclude populations skipped before the
    # frozen HarmonyGNN protocol built a repair session.
    dev = [row for row in rows if row["observed"] and row["split"] == "development"]
    held = [row for row in rows if row["observed"] and row["split"] == "held_out"]
    if not dev or not held or any(not row["observed"] for row in dev + held):
        raise ValueError("Queue training and evaluation require observed sessions")
    kfold = KFold(n_splits=5, shuffle=True, random_state=42)
    folds = []
    for train_indices, test_indices in kfold.split(dev):
        folds.append(
            methods([dev[i] for i in train_indices], [dev[i] for i in test_indices])
        )
    cv = {
        method: {
            str(k): {
                "mean_net": float(
                    np.mean([fold[method][str(k)]["net"] for fold in folds])
                ),
                "mean_hurt": float(
                    np.mean([fold[method][str(k)]["hurt"] for fold in folds])
                ),
            }
            for k in K_VALUES
        }
        for method in folds[0]
    }
    # Select on development CV. These held-out outcomes have been inspected in
    # earlier project experiments, so this remains exploratory.
    contenders = ("utility_balanced", "utility_unbalanced", "harm_aware_unbalanced")
    selected = max(
        contenders,
        key=lambda name: (
            cv[name]["10"]["mean_net"] - 3 * cv[name]["10"]["mean_hurt"],
            -cv[name]["10"]["mean_hurt"],
            name == "utility_balanced",
        ),
    )
    heldout = methods(dev, held)
    phase49 = json.loads(
        (ROOT / "docs/benchmarks/phase49-teaching-selection/results.json").read_text()
    )["per_population"]
    heldout_probe = {
        method: {
            str(k): {
                "net": sum(
                    phase49[mention]["policies"]["probe_proposal"]["net"]
                    for mention in values[str(k)]["mentions"]
                ),
                "hurt": sum(
                    phase49[mention]["policies"]["probe_proposal"]["hurt"]
                    for mention in values[str(k)]["mentions"]
                ),
            }
            for k in K_VALUES
        }
        for method, values in heldout.items()
    }
    full_utility, full_harm = expected_utility(dev, rows)
    full_scores = (
        full_utility - 3 * full_harm
        if selected == "harm_aware_unbalanced"
        else full_utility
    )
    full_order = ordered(rows, full_scores, selected == "utility_balanced")[:18]
    candidate = []
    for rank, index in enumerate(full_order, 1):
        row = rows[index]
        probe = (
            phase49.get(row["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
        )
        candidate.append(
            {
                "rank": rank,
                "mention": row["mention"],
                "split": row["split"],
                "observed": row["observed"],
                "review_type": row["review_type"],
                "utility_score": float(full_scores[index]),
                "recorded_net": row["net"] if row["observed"] else None,
                "probe_net": int(probe["net"]) if probe else None,
            }
        )
    result = {
        "status": "exploratory; historical held-out outcomes have already been inspected",
        "source": str(SOURCE.relative_to(ROOT)),
        "development_tasks": len(dev),
        "held_out_tasks": len(held),
        "unobserved_tasks": sum(not row["observed"] for row in rows),
        "features": list(COMPONENTS) + ["log_occurrences"] + list(TYPES),
        "selected_on_development": selected,
        "harm_penalty": 3,
        "development_cv": cv,
        "held_out_diagnostic": heldout,
        "held_out_probe_diagnostic": heldout_probe,
        "full_pool_candidate": candidate,
    }
    # Full frozen-protocol diagnostic: the cache builder scans every mention
    # and skips those with no valid correction/session. They contribute zero
    # *under this specific simulator*, though human repair potential is unknown.
    protocol_dev = [row for row in rows if row["split"] == "development"]
    protocol_held = [row for row in rows if row["split"] == "held_out"]
    protocol_folds = []
    for train_indices, test_indices in kfold.split(protocol_dev):
        protocol_folds.append(
            methods(
                [protocol_dev[i] for i in train_indices],
                [protocol_dev[i] for i in test_indices],
            )
        )
    protocol_cv = {
        method: {
            str(k): {
                "mean_net": float(
                    np.mean([fold[method][str(k)]["net"] for fold in protocol_folds])
                ),
                "mean_hurt": float(
                    np.mean([fold[method][str(k)]["hurt"] for fold in protocol_folds])
                ),
            }
            for k in K_VALUES
        }
        for method in protocol_folds[0]
    }
    protocol_selected = max(
        contenders,
        key=lambda name: (
            protocol_cv[name]["10"]["mean_net"]
            - 3 * protocol_cv[name]["10"]["mean_hurt"],
            -protocol_cv[name]["10"]["mean_hurt"],
            name == "utility_balanced",
        ),
    )
    protocol_heldout = methods(protocol_dev, protocol_held)
    held_utility, held_harm = expected_utility(protocol_dev, protocol_held)
    held_scores = (
        held_utility - 3 * held_harm
        if protocol_selected == "harm_aware_unbalanced"
        else held_utility
    )
    held_order = ordered(
        protocol_held, held_scores, protocol_selected == "utility_balanced"
    )
    if protocol_selected == "utility_balanced":
        held_order += [
            index
            for index in ordered(protocol_held, held_scores, False)
            if index not in set(held_order)
        ]
    held_ranked = [
        {
            "rank": rank,
            "mention": protocol_held[index]["mention"],
            "split": "held_out",
            "has_session": protocol_held[index]["observed"],
            "review_type": protocol_held[index]["review_type"],
            "utility_score": float(held_scores[index]),
            "simulator_net": protocol_held[index]["net"],
            "simulator_hurt": protocol_held[index]["hurt"],
            "probe_net": phase49.get(protocol_held[index]["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
            .get("net", 0),
            "probe_hurt": phase49.get(protocol_held[index]["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
            .get("hurt", 0),
        }
        for rank, index in enumerate(held_order[:60], 1)
    ]
    current_scores = np.array([row["priority_score"] for row in protocol_held])
    current_order = ordered(protocol_held, current_scores, True)
    current_selected = set(current_order)
    current_order += [
        index
        for index in ordered(protocol_held, current_scores, False)
        if index not in current_selected
    ]
    current_ranked = [
        {
            "rank": rank,
            "mention": protocol_held[index]["mention"],
            "split": "held_out",
            "has_session": protocol_held[index]["observed"],
            "review_type": protocol_held[index]["review_type"],
            "utility_score": float(current_scores[index]),
            "simulator_net": protocol_held[index]["net"],
            "simulator_hurt": protocol_held[index]["hurt"],
            "probe_net": phase49.get(protocol_held[index]["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
            .get("net", 0),
            "probe_hurt": phase49.get(protocol_held[index]["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
            .get("hurt", 0),
        }
        for rank, index in enumerate(current_order[:60], 1)
    ]
    protocol_probe = {
        method: {
            str(k): {
                "net": sum(
                    phase49.get(mention, {})
                    .get("policies", {})
                    .get("probe_proposal", {})
                    .get("net", 0)
                    for mention in values[str(k)]["mentions"]
                ),
                "hurt": sum(
                    phase49.get(mention, {})
                    .get("policies", {})
                    .get("probe_proposal", {})
                    .get("hurt", 0)
                    for mention in values[str(k)]["mentions"]
                ),
            }
            for k in K_VALUES
        }
        for method, values in protocol_heldout.items()
    }
    protocol_utility, protocol_harm = expected_utility(protocol_dev, rows)
    protocol_scores = (
        protocol_utility - 3 * protocol_harm
        if protocol_selected == "harm_aware_unbalanced"
        else protocol_utility
    )
    protocol_order = ordered(
        rows, protocol_scores, protocol_selected == "utility_balanced"
    )[:18]
    protocol_candidate = [
        {
            "rank": rank,
            "mention": rows[index]["mention"],
            "split": rows[index]["split"],
            "has_session": rows[index]["observed"],
            "review_type": rows[index]["review_type"],
            "utility_score": float(protocol_scores[index]),
            "simulator_net": rows[index]["net"],
            "probe_net": phase49.get(rows[index]["mention"], {})
            .get("policies", {})
            .get("probe_proposal", {})
            .get("net", 0),
        }
        for rank, index in enumerate(protocol_order, 1)
    ]
    result["full_protocol"] = {
        "interpretation": "No session means zero gain under the frozen simulator, not measured human potential",
        "development_tasks": len(protocol_dev),
        "held_out_tasks": len(protocol_held),
        "selected_on_development": protocol_selected,
        "development_cv": protocol_cv,
        "held_out_diagnostic": protocol_heldout,
        "held_out_probe_diagnostic": protocol_probe,
        "held_out_top60": held_ranked,
        "held_out_current_top60": current_ranked,
        "candidate": protocol_candidate,
    }
    (HERE / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Development", len(dev), "held-out", len(held), "selected", selected)
    for name in heldout:
        print(
            name,
            [
                (k, heldout[name][str(k)]["net"], heldout[name][str(k)]["hurt"])
                for k in K_VALUES
            ],
        )
    print(
        "candidate",
        [(row["mention"], row["recorded_net"], row["probe_net"]) for row in candidate],
    )
    print("Full protocol selected", protocol_selected)
    for name in protocol_heldout:
        print(
            name,
            [
                (
                    k,
                    protocol_heldout[name][str(k)]["net"],
                    protocol_heldout[name][str(k)]["hurt"],
                )
                for k in K_VALUES
            ],
        )


if __name__ == "__main__":
    main()
