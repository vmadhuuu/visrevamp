"""Leakage-resistant Phase 1 verification-risk audit for frozen GRASP predictions."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.evaluation.mammotab_offline import _sha256, _sql_path, _write_json

AUDIT_VERSION = "grasp-verification-risk-v1"
SPLIT_SEED = 20260810
BUDGETS = (5, 10, 15, 20)
RANDOM_REPLICATES = 500
GENERIC_VALUES = {
    "",
    "-",
    "--",
    "?",
    "na",
    "n/a",
    "nil",
    "none",
    "null",
    "unknown",
    "other",
    "x",
    "q1",
    "q2",
    "q3",
    "q4",
}

FEATURE_GROUPS: dict[str, list[str]] = {
    "mention_shape": [
        "mention_char_length_log",
        "mention_token_count_log",
        "mention_digit_ratio",
        "mention_alpha_ratio",
        "mention_punctuation_ratio",
        "mention_is_numeric",
        "mention_is_acronym",
        "mention_has_punctuation",
        "mention_is_generic",
    ],
    "prediction": ["grasp_is_nil"],
    "candidate": [
        "surface_entity_similarity",
        "surface_entity_similarity_missing",
        "predicted_candidate_rank_fraction",
        "predicted_candidate_score",
        "predicted_candidate_margin",
        "predicted_candidate_missing",
        "candidate_count_log",
    ],
    "context": [
        "table_context_completeness",
        "row_context_completeness",
        "neighbor_context_completeness",
        "predicted_context_agreement",
        "predicted_context_agreement_missing",
    ],
    "recurrence_boundary": [
        "mention_occurrences_same_table_log",
        "mention_occurrences_all_tables_log",
        "mention_table_count_log",
        "group_size_log",
        "group_table_count_log",
        "contextual_heterogeneity",
        "candidate_consistency",
        "excluded_boundary_fraction",
    ],
}
MODEL_FEATURES = [feature for group in FEATURE_GROUPS.values() for feature in group]


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE))


def _token_set(value: str) -> set[str]:
    return set(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE))


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _surface_similarity(surface: str, names: list[str]) -> float | None:
    normalized_surface = _normalize(surface)
    normalized_names = [_normalize(name) for name in names if _normalize(name)]
    if not normalized_surface or not normalized_names:
        return None
    surface_tokens = _token_set(normalized_surface)
    return max(
        0.70 * SequenceMatcher(None, normalized_surface, name).ratio()
        + 0.30 * _jaccard(surface_tokens, _token_set(name))
        for name in normalized_names
    )


def _safe_json_list(value: Any) -> list[dict[str, Any]]:
    if not value:
        return []
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _observable_rows(data_root: Path, run_root: Path) -> list[dict[str, Any]]:
    """Load only artifacts that existed before human verification or ground-truth joins."""
    baseline_root = data_root / "external_baselines/adfr_grasp_published"
    benchmark_root = data_root / "benchmark/semtab-2025-round-1"
    corpus_db = data_root / "mammotab.duckdb"
    ranker_path = run_root / "predictions/part-ranker.parquet"
    required = [
        baseline_root / "predictions.parquet",
        baseline_root / "groups.parquet",
        benchmark_root / "targets.parquet",
        benchmark_root / "rows.parquet",
        benchmark_root / "tables.parquet",
        ranker_path,
        corpus_db,
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise ValueError(f"GRASP risk audit is missing observable artifacts: {missing}")
    with duckdb.connect() as connection:
        connection.execute(f"ATTACH '{_sql_path(corpus_db)}' AS corpus (READ_ONLY)")
        cursor = connection.execute(
            f"""
            SELECT p.target_id,p.table_id,p.row_index,p.column_index,p.predicted_entity_uri,
                   t.raw_value,t.normalized_value,t.normalized_header,t.row_context,t.schema_context,
                   coalesce(i.caption,'') caption,r.values,bt.row_count,bt.column_count,
                   g.group_id,g.group_size,g.representative_target_id,g.is_representative,
                   g.context_similarity,g.context_homogeneity,g.prediction_agreement,
                   g.safe_to_propagate,g.safe_member_count,g.excluded_member_count,g.safety_reasons,
                   ranker.candidate_list
            FROM read_parquet('{_sql_path(baseline_root / "predictions.parquet")}') p
            JOIN read_parquet('{_sql_path(benchmark_root / "targets.parquet")}') t
              ON t.target_id=p.target_id
            JOIN read_parquet('{_sql_path(benchmark_root / "rows.parquet")}') r
              ON r.table_id=p.table_id AND r.row_index=p.row_index
            JOIN read_parquet('{_sql_path(benchmark_root / "tables.parquet")}') bt
              ON bt.table_id=p.table_id
            JOIN read_parquet('{_sql_path(baseline_root / "groups.parquet")}') g
              ON g.target_id=p.target_id
            LEFT JOIN read_parquet('{_sql_path(ranker_path)}') ranker
              ON ranker.target_id=p.target_id
            LEFT JOIN corpus.table_index i ON i.table_id=p.table_id
            ORDER BY p.target_id
            """
        )
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _mention_shape(raw: str) -> dict[str, Any]:
    stripped = raw.strip()
    compact = re.sub(r"\s+", "", stripped)
    alpha_count = sum(character.isalpha() for character in compact)
    digit_count = sum(character.isdigit() for character in compact)
    punctuation_count = sum(not character.isalnum() for character in compact)
    denominator = max(1, len(compact))
    alpha_only = "".join(character for character in stripped if character.isalpha())
    acronym = bool(
        2 <= len(alpha_only) <= 12
        and alpha_only.isupper()
        and not any(character.islower() for character in stripped)
    )
    numeric = bool(re.fullmatch(r"[+-]?[0-9][0-9.,_:/-]*", stripped))
    normalized = stripped.casefold()
    if normalized in GENERIC_VALUES:
        shape = "generic"
    elif numeric:
        shape = "numeric"
    elif acronym:
        shape = "acronym"
    elif punctuation_count:
        shape = "punctuated"
    else:
        shape = "text"
    return {
        "mention_shape": shape,
        "mention_char_length": len(stripped),
        "mention_char_length_log": math.log1p(len(stripped)),
        "mention_token_count": len(_token_set(stripped)),
        "mention_token_count_log": math.log1p(len(_token_set(stripped))),
        "mention_digit_ratio": digit_count / denominator,
        "mention_alpha_ratio": alpha_count / denominator,
        "mention_punctuation_ratio": punctuation_count / denominator,
        "mention_is_numeric": numeric,
        "mention_is_acronym": acronym,
        "mention_has_punctuation": punctuation_count > 0,
        "mention_is_generic": normalized in GENERIC_VALUES or len(_normalize(stripped)) <= 2,
    }


def _candidate_features(representative: dict[str, Any]) -> dict[str, Any]:
    candidates = _safe_json_list(representative.get("candidate_list"))
    prediction = representative["predicted_entity_uri"]
    selected_index = next(
        (index for index, candidate in enumerate(candidates) if candidate.get("uri") == prediction),
        None,
    )
    selected = candidates[selected_index] if selected_index is not None else None
    selected_score = float(selected.get("ranker_score", 0.0)) if selected else 0.0
    other_scores = [
        float(candidate.get("ranker_score", 0.0) or 0.0)
        for index, candidate in enumerate(candidates)
        if index != selected_index
    ]
    margin = selected_score - max(other_scores, default=0.0) if selected else 0.0
    names = []
    context_agreement: float | None = None
    context_token_agreement: float | None = None
    cached_label = None
    if selected:
        cached_label = str(selected.get("label") or "") or None
        names = [str(selected.get("label") or ""), *(selected.get("aliases") or [])]
        semantic = selected.get("semantic_similarity")
        if semantic is not None:
            context_agreement = max(0.0, min(1.0, float(semantic)))
        candidate_text = " ".join(
            [
                str(selected.get("label") or ""),
                str(selected.get("description") or ""),
                " ".join(selected.get("aliases") or []),
                " ".join(selected.get("types") or []),
            ]
        )
        context_text = " ".join(
            [
                str(representative.get("normalized_header") or ""),
                str(representative.get("caption") or ""),
                str(representative.get("row_context") or ""),
                str(representative.get("schema_context") or ""),
            ]
        )
        context_token_agreement = _jaccard(_token_set(candidate_text), _token_set(context_text))
        if context_agreement is None:
            context_agreement = context_token_agreement
    similarity = _surface_similarity(str(representative["raw_value"] or ""), names)
    return {
        "cached_predicted_entity_label": cached_label,
        "candidate_count": len(candidates),
        "candidate_count_log": math.log1p(len(candidates)),
        "predicted_candidate_rank": (selected_index + 1) if selected_index is not None else None,
        "predicted_candidate_rank_fraction": (
            (selected_index + 1) / max(1, len(candidates)) if selected_index is not None else 1.0
        ),
        "predicted_candidate_score": selected_score,
        "predicted_candidate_margin": margin,
        "predicted_candidate_missing": selected is None,
        "surface_entity_similarity": similarity if similarity is not None else 0.0,
        "surface_entity_similarity_missing": similarity is None,
        "predicted_context_agreement": context_agreement if context_agreement is not None else 0.0,
        "predicted_context_agreement_missing": context_agreement is None,
        "predicted_context_token_agreement": context_token_agreement,
    }


def _heuristic_risk(case: dict[str, Any]) -> tuple[float, list[str]]:
    """Transparent, label-free audit score; deliberately not a calibrated probability."""
    score = 0.05
    reasons = ["base audit priority +0.05"]

    def add(amount: float, reason: str) -> None:
        nonlocal score
        if amount > 0:
            score += amount
            reasons.append(f"{reason} +{amount:.3f}")

    add(0.16 * float(case["mention_is_generic"]), "generic/very short mention")
    add(0.08 * float(case["mention_is_numeric"]), "numeric mention")
    add(0.04 * float(case["mention_is_acronym"]), "acronym-like mention")
    add(0.04 * min(1.0, case["mention_punctuation_ratio"] * 3), "punctuation burden")
    add(0.10 * float(case["grasp_is_nil"]), "GRASP NIL prediction")
    if case["surface_entity_similarity_missing"]:
        add(0.10, "predicted entity absent from cached candidates")
    else:
        add(0.18 * (1 - case["surface_entity_similarity"]), "surface/entity mismatch")
    if case["predicted_candidate_missing"]:
        add(0.08, "cached candidate rank unavailable")
    else:
        add(0.14 * case["predicted_candidate_rank_fraction"], "weak cached candidate rank")
        add(0.08 * max(0.0, -case["predicted_candidate_margin"]), "negative score margin")
    if case["predicted_context_agreement_missing"]:
        add(0.05, "entity/context agreement unavailable")
    else:
        add(0.12 * (1 - case["predicted_context_agreement"]), "low entity/context agreement")
    add(0.10 * case["contextual_heterogeneity"], "heterogeneous pattern context")
    add(0.10 * (1 - case["candidate_consistency"]), "inconsistent GRASP predictions")
    add(0.06 * (1 - case["neighbor_context_completeness"]), "sparse neighboring context")
    add(0.05 * case["excluded_boundary_fraction"], "excluded boundary cases")
    return min(1.0, score), reasons


def build_observable_cases(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Construct every primary feature before any reference-label access."""
    mention_counts = Counter(str(row["normalized_value"] or "") for row in rows)
    same_table_counts = Counter(
        (row["table_id"], str(row["normalized_value"] or "")) for row in rows
    )
    mention_tables: dict[str, set[str]] = defaultdict(set)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        normalized = str(row["normalized_value"] or "")
        mention_tables[normalized].add(row["table_id"])
        grouped[row["group_id"]].append(row)
    cases: list[dict[str, Any]] = []
    for group_id, members in sorted(grouped.items()):
        representative = next(
            (row for row in members if row["target_id"] == row["representative_target_id"]),
            members[0],
        )
        normalized = str(representative["normalized_value"] or "")
        boundary = members if bool(representative["safe_to_propagate"]) else [representative]
        values = [str(value or "") for value in representative.get("values") or []]
        nonempty = sum(bool(value.strip()) for value in values)
        neighbor_values = [
            value for index, value in enumerate(values) if index != representative["column_index"]
        ]
        nonempty_neighbors = sum(bool(value.strip()) for value in neighbor_values)
        table_context = (
            sum(
                [
                    bool(str(representative.get("normalized_header") or "").strip()),
                    bool(str(representative.get("caption") or "").strip()),
                    bool(str(representative.get("schema_context") or "").strip()),
                ]
            )
            / 3
        )
        case = {
            "case_id": "grc-" + hashlib.sha256(group_id.encode()).hexdigest()[:24],
            "group_id": group_id,
            "representative_target_id": representative["target_id"],
            "representative_table_id": representative["table_id"],
            "representative_row_index": int(representative["row_index"]),
            "representative_column_index": int(representative["column_index"]),
            "raw_mention": str(representative["raw_value"] or ""),
            "normalized_mention": normalized,
            "normalized_header": str(representative.get("normalized_header") or ""),
            "row_context": str(representative.get("row_context") or ""),
            "schema_context": str(representative.get("schema_context") or ""),
            "caption": str(representative.get("caption") or ""),
            "grasp_prediction_uri": str(representative["predicted_entity_uri"] or ""),
            "grasp_is_nil": representative["predicted_entity_uri"] == "NIL",
            "member_target_ids": sorted(row["target_id"] for row in members),
            "member_table_ids": sorted({row["table_id"] for row in members}),
            "boundary_target_ids": sorted(row["target_id"] for row in boundary),
            "excluded_target_ids": sorted(
                row["target_id"] for row in members if row not in boundary
            ),
            "group_size": len(members),
            "group_size_log": math.log1p(len(members)),
            "group_table_count": len({row["table_id"] for row in members}),
            "group_table_count_log": math.log1p(len({row["table_id"] for row in members})),
            "proposed_boundary_size": len(boundary),
            "excluded_boundary_count": len(members) - len(boundary),
            "excluded_boundary_fraction": (len(members) - len(boundary)) / len(members),
            "boundary_is_propagatable": len(boundary) > 1,
            "boundary_reasons": str(representative.get("safety_reasons") or "[]"),
            "contextual_heterogeneity": 1 - float(representative.get("context_homogeneity") or 0.0),
            "candidate_consistency": float(representative.get("prediction_agreement") or 0.0),
            "mention_occurrences_same_table": same_table_counts[
                (representative["table_id"], normalized)
            ],
            "mention_occurrences_same_table_log": math.log1p(
                same_table_counts[(representative["table_id"], normalized)]
            ),
            "mention_occurrences_all_tables": mention_counts[normalized],
            "mention_occurrences_all_tables_log": math.log1p(mention_counts[normalized]),
            "mention_table_count": len(mention_tables[normalized]),
            "mention_table_count_log": math.log1p(len(mention_tables[normalized])),
            "table_row_count": int(representative.get("row_count") or 0),
            "table_column_count": int(representative.get("column_count") or len(values)),
            "table_context_completeness": table_context,
            "row_context_completeness": nonempty / max(1, len(values)),
            "neighbor_context_completeness": nonempty_neighbors / max(1, len(neighbor_values)),
            "neighbor_cell_count": len(neighbor_values),
            "neighbor_nonempty_count": nonempty_neighbors,
        }
        case.update(_mention_shape(case["raw_mention"]))
        case.update(_candidate_features(representative))
        score, reasons = _heuristic_risk(case)
        case["heuristic_risk_score"] = score
        case["heuristic_risk_reasons"] = json.dumps(reasons)
        cases.append(case)
    return cases


def build_leakage_resistant_splits(
    rows: list[dict[str, Any]], cases: list[dict[str, Any]]
) -> tuple[dict[str, str], dict[str, Any]]:
    graph = _UnionFind()
    for row in rows:
        graph.union(f"table:{row['table_id']}", f"pattern:{row['normalized_value']}")
    component_tables: dict[str, set[str]] = defaultdict(set)
    component_patterns: dict[str, set[str]] = defaultdict(set)
    table_root: dict[str, str] = {}
    for row in rows:
        root = graph.find(f"table:{row['table_id']}")
        table_root[row["table_id"]] = root
        component_tables[root].add(row["table_id"])
        component_patterns[root].add(str(row["normalized_value"] or ""))
    component_ids = {
        root: "cmp-"
        + hashlib.sha256("\x1f".join(sorted(component_tables[root])).encode()).hexdigest()[:20]
        for root in component_tables
    }
    component_cases: dict[str, list[str]] = defaultdict(list)
    case_component: dict[str, str] = {}
    for case in cases:
        component = component_ids[table_root[case["representative_table_id"]]]
        component_cases[component].append(case["case_id"])
        case_component[case["case_id"]] = component
    target_fraction = {"train": 0.80, "validation": 0.10, "test": 0.10}
    target_counts = {name: len(cases) * fraction for name, fraction in target_fraction.items()}
    assigned_counts = {name: 0 for name in target_fraction}
    component_split: dict[str, str] = {}
    for component, case_ids in sorted(
        component_cases.items(), key=lambda item: (-len(item[1]), item[0])
    ):
        deficits = {
            split: target_counts[split] - assigned_counts[split] for split in target_fraction
        }
        destination = max(deficits, key=lambda split: (deficits[split], split))
        component_split[component] = destination
        assigned_counts[destination] += len(case_ids)
    assignments = {
        case_id: component_split[component] for case_id, component in case_component.items()
    }
    for case in cases:
        case["component_id"] = case_component[case["case_id"]]
        case["split"] = assignments[case["case_id"]]

    split_tables: dict[str, set[str]] = defaultdict(set)
    split_patterns: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        component = component_ids[table_root[row["table_id"]]]
        split = component_split[component]
        split_tables[split].add(row["table_id"])
        split_patterns[split].add(str(row["normalized_value"] or ""))
    for left, right in (("train", "validation"), ("train", "test"), ("validation", "test")):
        if split_tables[left] & split_tables[right]:
            raise ValueError(f"Table leakage detected between {left} and {right}")
        if split_patterns[left] & split_patterns[right]:
            raise ValueError(f"Normalized-pattern leakage detected between {left} and {right}")
    components = []
    root_by_id = {component_id: root for root, component_id in component_ids.items()}
    for component, case_ids in sorted(component_cases.items()):
        root = root_by_id[component]
        components.append(
            {
                "component_id": component,
                "split": component_split[component],
                "case_count": len(case_ids),
                "table_count": len(component_tables[root]),
                "normalized_pattern_count": len(component_patterns[root]),
            }
        )
    definition = {
        "version": AUDIT_VERSION,
        "seed": SPLIT_SEED,
        "method": "connected components of the table-to-normalized-pattern bipartite graph",
        "target_fractions": target_fraction,
        "actual_case_counts": dict(Counter(assignments.values())),
        "leakage_checks": {
            "table_overlap": 0,
            "normalized_pattern_overlap": 0,
            "features_and_groups_built_before_ground_truth": True,
        },
        "components": components,
        "assignments": [
            {
                "case_id": case_id,
                "component_id": case_component[case_id],
                "split": assignments[case_id],
            }
            for case_id in sorted(assignments)
        ],
    }
    return assignments, definition


def _accepts(truth: dict[str, Any], entity: str) -> bool:
    if truth["label_state"] == "NIL":
        return entity == "NIL"
    return entity in set(truth.get("accepted_uris") or [])


def _oracle(truth: dict[str, Any]) -> str:
    if truth["label_state"] == "NIL":
        return "NIL"
    return str(truth.get("official_label") or (truth.get("accepted_uris") or [""])[0])


def attach_evaluation_labels(cases: list[dict[str, Any]], ground_truth_path: Path) -> None:
    """Join references only after observable cases and immutable split assignments exist."""
    truth_rows = pq.read_table(ground_truth_path).to_pylist()
    truth = {row["target_id"]: row for row in truth_rows}
    for case in cases:
        representative_truth = truth[case["representative_target_id"]]
        oracle = _oracle(representative_truth)
        representative_wrong = not _accepts(representative_truth, case["grasp_prediction_uri"])
        errors = repairable = harmful = 0
        for target_id in case["boundary_target_ids"]:
            member_truth = truth[target_id]
            member_prediction = next(
                prediction
                for member_id, prediction in zip(
                    case["member_target_ids"], case["member_prediction_uris"], strict=True
                )
                if member_id == target_id
            )
            initially_correct = _accepts(member_truth, member_prediction)
            accepts_correction = _accepts(member_truth, oracle)
            errors += int(not initially_correct)
            repairable += int(not initially_correct and accepts_correction)
            harmful += int(initially_correct and not accepts_correction)
        case["representative_grasp_wrong"] = representative_wrong
        case["boundary_error_count"] = errors
        case["repairable_boundary_error_count"] = repairable
        case["harmful_transfer_count"] = harmful
        case["representative_oracle_evaluation_only"] = oracle


def _prepare_member_predictions(rows: list[dict[str, Any]], cases: list[dict[str, Any]]) -> None:
    predictions = {row["target_id"]: row["predicted_entity_uri"] for row in rows}
    for case in cases:
        case["member_prediction_uris"] = [
            str(predictions[target_id]) for target_id in case["member_target_ids"]
        ]


def _matrix(cases: list[dict[str, Any]], features: list[str]) -> np.ndarray:
    return np.asarray(
        [[float(case[feature]) for feature in features] for case in cases], dtype=float
    )


def _labels(cases: list[dict[str, Any]]) -> np.ndarray:
    return np.asarray([int(case["representative_grasp_wrong"]) for case in cases], dtype=int)


def _fit_model(
    train: list[dict[str, Any]], validation: list[dict[str, Any]], features: list[str]
) -> tuple[Pipeline, dict[str, Any]]:
    best: tuple[float, float, Pipeline] | None = None
    trials = []
    for c_value in (0.03, 0.1, 0.3, 1.0, 3.0):
        model = Pipeline(
            [
                ("scale", StandardScaler()),
                (
                    "logistic",
                    LogisticRegression(
                        C=c_value,
                        max_iter=2_000,
                        solver="liblinear",
                        random_state=SPLIT_SEED,
                    ),
                ),
            ]
        )
        model.fit(_matrix(train, features), _labels(train))
        scores = model.predict_proba(_matrix(validation, features))[:, 1]
        ap = float(average_precision_score(_labels(validation), scores))
        trials.append({"C": c_value, "validation_auprc": ap})
        candidate = (ap, -c_value, model)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        raise ValueError("No learned-risk model was fitted")
    return best[2], {"selected_C": -best[1], "validation_trials": trials}


def _calibration(y_true: np.ndarray, scores: np.ndarray, bins: int = 10) -> dict[str, Any]:
    boundaries = np.linspace(0.0, 1.0, bins + 1)
    records = []
    ece = 0.0
    for index in range(bins):
        lower, upper = boundaries[index], boundaries[index + 1]
        mask = (scores >= lower) & (scores <= upper if index == bins - 1 else scores < upper)
        count = int(mask.sum())
        if not count:
            continue
        mean_score = float(scores[mask].mean())
        error_rate = float(y_true[mask].mean())
        ece += count / len(y_true) * abs(mean_score - error_rate)
        records.append(
            {
                "lower": float(lower),
                "upper": float(upper),
                "count": count,
                "mean_score": mean_score,
                "observed_error_rate": error_rate,
            }
        )
    return {
        "brier_score": float(brier_score_loss(y_true, scores)),
        "expected_calibration_error": ece,
        "bins": records,
    }


def _selection_summary(selected: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "precision": sum(case["representative_grasp_wrong"] for case in selected)
        / max(1, len(selected)),
        "representative_errors_discovered": sum(
            case["representative_grasp_wrong"] for case in selected
        ),
        "errors_inside_low_risk_boundaries": sum(case["boundary_error_count"] for case in selected),
        "potential_errors_repairable": sum(
            case["repairable_boundary_error_count"] for case in selected
        ),
        "harmful_propagation_members": sum(case["harmful_transfer_count"] for case in selected),
        "propagatable_cases": sum(case["proposed_boundary_size"] > 1 for case in selected),
        "targets_inside_boundaries": sum(case["proposed_boundary_size"] for case in selected),
    }


def _ordered(cases: list[dict[str, Any]], score_field: str) -> list[dict[str, Any]]:
    return sorted(cases, key=lambda case: (-float(case[score_field]), case["case_id"]))


def _policy_report(
    cases: list[dict[str, Any]], score_field: str, *, calibrated: bool
) -> dict[str, Any]:
    ordered = _ordered(cases, score_field)
    y_true = _labels(cases)
    scores = np.asarray([float(case[score_field]) for case in cases])
    report = {
        "score_field": score_field,
        "auprc": float(average_precision_score(y_true, scores)),
        "top_k": {str(budget): _selection_summary(ordered[:budget]) for budget in BUDGETS},
    }
    report["calibration"] = (
        _calibration(y_true, scores)
        if calibrated
        else {"available": False, "reason": "Ranking score is not a probability."}
    )
    return report


def _random_report(cases: list[dict[str, Any]]) -> dict[str, Any]:
    summaries: dict[int, list[dict[str, Any]]] = defaultdict(list)
    aps = []
    y_true = _labels(cases)
    for seed in range(RANDOM_REPLICATES):
        rng = random.Random(seed)
        shuffled = list(cases)
        rng.shuffle(shuffled)
        for budget in BUDGETS:
            summaries[budget].append(_selection_summary(shuffled[:budget]))
        random_scores = np.asarray([rng.random() for _ in cases])
        aps.append(float(average_precision_score(y_true, random_scores)))
    top_k = {}
    for budget, results in summaries.items():
        top_k[str(budget)] = {}
        for key in results[0]:
            values = sorted(float(result[key]) for result in results)
            top_k[str(budget)][key] = sum(values) / len(values)
            top_k[str(budget)][f"{key}_p05"] = values[int(0.05 * (len(values) - 1))]
            top_k[str(budget)][f"{key}_p95"] = values[int(0.95 * (len(values) - 1))]
    return {
        "replicates": RANDOM_REPLICATES,
        "mean_auprc": sum(aps) / len(aps),
        "top_k": top_k,
        "calibration": {"available": False, "reason": "Random order has no risk probability."},
    }


def _optional_disagreement(
    cases: list[dict[str, Any]], run_root: Path
) -> tuple[dict[str, Any], dict[str, bool]]:
    luna_glob = str((run_root / "predictions/part-*.parquet").resolve()).replace("'", "''")
    with duckdb.connect() as connection:
        cursor = connection.execute(
            f"""
            SELECT target_id,predicted_entity_uri FROM (
              SELECT target_id,predicted_entity_uri,
                row_number() OVER(PARTITION BY target_id ORDER BY predicted_at DESC,
                  CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC) rn
              FROM read_parquet('{luna_glob}',union_by_name=true)
            ) WHERE rn=1
            """
        )
        luna = dict(cursor.fetchall())
    disagreement = {
        case["case_id"]: luna.get(case["representative_target_id"]) != case["grasp_prediction_uri"]
        for case in cases
    }
    for case in cases:
        case["_optional_disagreement_score"] = float(disagreement[case["case_id"]])
    report = _policy_report(cases, "_optional_disagreement_score", calibrated=False)
    for case in cases:
        case.pop("_optional_disagreement_score", None)
    report["primary_feature"] = False
    report["external_annotator_required"] = True
    return report, disagreement


def _feature_importance(model: Pipeline, features: list[str]) -> list[dict[str, Any]]:
    coefficients = model.named_steps["logistic"].coef_[0]
    return sorted(
        [
            {
                "feature": feature,
                "standardized_coefficient": float(coefficient),
                "absolute_importance": abs(float(coefficient)),
            }
            for feature, coefficient in zip(features, coefficients, strict=True)
        ],
        key=lambda item: (-item["absolute_importance"], item["feature"]),
    )


def _ablation_report(
    train: list[dict[str, Any]],
    validation: list[dict[str, Any]],
    test: list[dict[str, Any]],
    c: float,
) -> dict[str, Any]:
    full_model = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "logistic",
                LogisticRegression(
                    C=c, max_iter=2_000, solver="liblinear", random_state=SPLIT_SEED
                ),
            ),
        ]
    )
    full_model.fit(_matrix(train, MODEL_FEATURES), _labels(train))
    full_ap = float(
        average_precision_score(
            _labels(test), full_model.predict_proba(_matrix(test, MODEL_FEATURES))[:, 1]
        )
    )
    output = {"full_auprc": full_ap, "drop_feature_group": {}}
    for group, removed in FEATURE_GROUPS.items():
        kept = [feature for feature in MODEL_FEATURES if feature not in removed]
        model, _ = _fit_model(train, validation, kept)
        scores = model.predict_proba(_matrix(test, kept))[:, 1]
        ap = float(average_precision_score(_labels(test), scores))
        output["drop_feature_group"][group] = {
            "test_auprc": ap,
            "auprc_change_vs_full": ap - full_ap,
        }
    return output


def _case_evidence(case: dict[str, Any], disagreement: dict[str, bool]) -> dict[str, Any]:
    return {
        "case_id": case["case_id"],
        "split": case["split"],
        "representative": {
            "target_id": case["representative_target_id"],
            "table_id": case["representative_table_id"],
            "row_index": case["representative_row_index"],
            "column_index": case["representative_column_index"],
            "mention": case["raw_mention"],
            "header": case["normalized_header"],
            "row_context": case["row_context"],
            "schema_context": case["schema_context"],
            "grasp_prediction_uri": case["grasp_prediction_uri"],
            "cached_entity_label": case["cached_predicted_entity_label"],
        },
        "scores": {
            "learned_risk": case["learned_risk_score"],
            "heuristic_risk": case["heuristic_risk_score"],
            "largest_group": case["largest_group_score"],
            "recurrence": case["recurrence_score"],
            "luna_grasp_disagreement_external": disagreement[case["case_id"]],
        },
        "observable_evidence": {
            "mention_shape": case["mention_shape"],
            "surface_entity_similarity": case["surface_entity_similarity"],
            "predicted_candidate_rank": case["predicted_candidate_rank"],
            "predicted_candidate_score": case["predicted_candidate_score"],
            "predicted_candidate_margin": case["predicted_candidate_margin"],
            "predicted_context_agreement": case["predicted_context_agreement"],
            "neighbor_context_completeness": case["neighbor_context_completeness"],
            "mention_occurrences_all_tables": case["mention_occurrences_all_tables"],
            "mention_table_count": case["mention_table_count"],
            "group_size": case["group_size"],
            "group_table_count": case["group_table_count"],
            "contextual_heterogeneity": case["contextual_heterogeneity"],
            "candidate_consistency": case["candidate_consistency"],
            "proposed_boundary_size": case["proposed_boundary_size"],
            "excluded_boundary_count": case["excluded_boundary_count"],
            "heuristic_reasons": json.loads(case["heuristic_risk_reasons"]),
        },
        "held_out_evaluation": {
            "representative_grasp_wrong": case["representative_grasp_wrong"],
            "boundary_error_count": case["boundary_error_count"],
            "repairable_boundary_error_count": case["repairable_boundary_error_count"],
            "harmful_transfer_count": case["harmful_transfer_count"],
            "oracle_entity_evaluation_only": case["representative_oracle_evaluation_only"],
        },
    }


def _conclusion(report: dict[str, Any]) -> dict[str, Any]:
    learned = report["test_evaluation"]["interpretable_learned_risk"]["top_k"]
    random_result = report["test_evaluation"]["random"]["top_k"]
    at_10, at_15 = learned["10"], learned["15"]
    random_15 = random_result["15"]
    useful = (
        at_15["precision"] > random_15["precision"]
        and at_15["representative_errors_discovered"] >= 5
    )
    ablations = report["ablations"]["drop_feature_group"]
    ordered = sorted(ablations.items(), key=lambda item: item[1]["auprc_change_vs_full"])
    useful_signals = [group for group, result in ordered if result["auprc_change_vs_full"] < -0.002]
    weak_signals = [group for group, result in ordered if result["auprc_change_vs_full"] >= -0.002]
    answer = (
        "Yes, on this held-out split observable single-annotator evidence located a useful GRASP "
        "error pocket within 10–15 decisions."
        if useful
        else "Not reliably on this held-out split: observable single-annotator evidence did not "
        "produce a sufficiently concentrated GRASP error pocket within 10–15 decisions."
    )
    return {
        "answer": answer,
        "budget_10": at_10,
        "budget_15": at_15,
        "random_budget_15": random_15,
        "signals_with_positive_ablation_evidence": useful_signals,
        "signals_with_weak_or_redundant_ablation_evidence": weak_signals,
        "caveat": (
            "The leakage-safe component split is strongly imbalanced because recurring mentions connect "
            "most benchmark tables; results measure transfer to disconnected table-pattern components."
        ),
    }


def _write_summary(path: Path, report: dict[str, Any]) -> None:
    learned = report["test_evaluation"]["interpretable_learned_risk"]
    heuristic = report["test_evaluation"]["heuristic_risk"]
    conclusion = report["conclusion"]
    lines = [
        "# Phase 1: GRASP verification-risk audit",
        "",
        f"Generated: {report['created_at']}",
        "",
        "This audit leaves the published GRASP and saved Luna predictions unchanged, performs no "
        "provider inference, and builds observable features and split components before opening ground truth.",
        "",
        "## Leakage-resistant split",
        "",
        f"- Train cases: {report['split_summary']['train']:,}",
        f"- Validation cases: {report['split_summary']['validation']:,}",
        f"- Test cases: {report['split_summary']['test']:,}",
        "- Table overlap: 0",
        "- Normalized-pattern overlap: 0",
        "",
        "The split is intentionally imbalanced: the largest connected table-pattern component must stay "
        "whole to prevent indirect recurrence leakage.",
        "",
        "## Held-out results",
        "",
        f"- Learned-risk AUPRC: {learned['auprc']:.4f}",
        f"- Heuristic-risk AUPRC: {heuristic['auprc']:.4f}",
    ]
    for budget in (10, 15):
        result = learned["top_k"][str(budget)]
        lines.append(
            f"- Learned top {budget}: precision {result['precision']:.3f}; "
            f"{result['representative_errors_discovered']} representative errors; "
            f"{result['potential_errors_repairable']} potentially repairable errors; "
            f"{result['harmful_propagation_members']} harmful transfers."
        )
    lines.extend(
        [
            "",
            "## Honest answer",
            "",
            conclusion["answer"],
            "",
            "Signals supported by held-out ablations: "
            + (", ".join(conclusion["signals_with_positive_ablation_evidence"]) or "none"),
            "",
            "Weak or redundant signal families: "
            + (", ".join(conclusion["signals_with_weak_or_redundant_ablation_evidence"]) or "none"),
            "",
            conclusion["caveat"],
            "",
            "The learned score is an evaluation model, not yet part of the live verification queue.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_immutable_splits(path: Path, definition: dict[str, Any]) -> None:
    serialized = json.dumps(definition, indent=2, sort_keys=True) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != serialized:
        raise ValueError(f"Immutable split definition changed: {path}")
    if not path.exists():
        path.write_text(serialized, encoding="utf-8")


def run_grasp_risk_audit(data_root: Path, run_root: Path, output_root: Path) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    rows = _observable_rows(data_root, run_root)
    cases = build_observable_cases(rows)
    _prepare_member_predictions(rows, cases)
    _assignments, split_definition = build_leakage_resistant_splits(rows, cases)

    source_paths = {
        "grasp_predictions": data_root
        / "external_baselines/adfr_grasp_published/predictions.parquet",
        "grasp_groups": data_root / "external_baselines/adfr_grasp_published/groups.parquet",
        "benchmark_targets_without_labels": data_root
        / "benchmark/semtab-2025-round-1/targets.parquet",
        "cached_candidate_ranker": run_root / "predictions/part-ranker.parquet",
    }
    split_definition["observable_source_sha256"] = {
        name: _sha256(path) for name, path in source_paths.items()
    }
    split_path = output_root / "split_definitions.json"
    _write_immutable_splits(split_path, split_definition)

    ground_truth_path = data_root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet"
    attach_evaluation_labels(cases, ground_truth_path)
    train = [case for case in cases if case["split"] == "train"]
    validation = [case for case in cases if case["split"] == "validation"]
    test = [case for case in cases if case["split"] == "test"]
    if not train or not validation or not test:
        raise ValueError(
            "Leakage-resistant audit requires non-empty train, validation, and test cases"
        )

    model, tuning = _fit_model(train, validation, MODEL_FEATURES)
    learned_scores = model.predict_proba(_matrix(cases, MODEL_FEATURES))[:, 1]
    for case, learned_score in zip(cases, learned_scores, strict=True):
        case["learned_risk_score"] = float(learned_score)
        case["largest_group_score"] = float(case["group_size"])
        case["recurrence_score"] = float(
            case["mention_occurrences_all_tables"] + 2 * case["mention_table_count"]
        )

    optional_disagreement, disagreement = _optional_disagreement(test, run_root)
    learned_report = _policy_report(test, "learned_risk_score", calibrated=True)
    heuristic_report = _policy_report(test, "heuristic_risk_score", calibrated=False)
    # A reliability diagram is still useful for the bounded heuristic, while preserving its status.
    heuristic_scores = np.asarray([case["heuristic_risk_score"] for case in test])
    heuristic_report["score_reliability_diagnostic"] = _calibration(_labels(test), heuristic_scores)
    evaluation = {
        "interpretable_learned_risk": learned_report,
        "heuristic_risk": heuristic_report,
        "largest_group_first": _policy_report(test, "largest_group_score", calibrated=False),
        "recurrence_only": _policy_report(test, "recurrence_score", calibrated=False),
        "random": _random_report(test),
        "luna_grasp_disagreement_first_optional": optional_disagreement,
    }
    importance = _feature_importance(model, MODEL_FEATURES)
    ablations = _ablation_report(train, validation, test, float(tuning["selected_C"]))
    ordered_test = _ordered(test, "learned_risk_score")
    top_test = ordered_test[:20]
    top_cases = [_case_evidence(case, disagreement) for case in top_test]
    correct_examples = []
    incorrect_examples = []
    for rank, case in enumerate(ordered_test, start=1):
        evidence = _case_evidence(case, disagreement) | {"learned_test_rank": rank}
        if case["representative_grasp_wrong"] and len(correct_examples) < 5:
            correct_examples.append(evidence)
        if not case["representative_grasp_wrong"] and len(incorrect_examples) < 5:
            incorrect_examples.append(evidence)
        if len(correct_examples) == len(incorrect_examples) == 5:
            break

    # Keep the primary Parquet free of the optional Luna-GRASP comparison field.
    feature_path = output_root / "pattern_features.parquet"
    pq.write_table(pa.Table.from_pylist(cases), feature_path, compression="zstd")
    top_path = output_root / "top_20_test_cases.json"
    _write_json(top_path, {"ranking": "interpretable_learned_risk", "cases": top_cases})
    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "target_count": len(rows),
            "potential_verification_cases": len(cases),
            "budgets": list(BUDGETS),
            "primary_task": "representative GRASP error risk",
        },
        "immutability": {
            "grasp_predictions_modified": False,
            "luna_predictions_modified": False,
            "new_llm_inference": False,
            "paid_api_calls": 0,
            "live_queue_integration": False,
        },
        "leakage_controls": {
            "features_built_before_ground_truth_join": True,
            "groups_built_before_ground_truth_join": True,
            "splits_built_before_ground_truth_join": True,
            "tables_crossing_splits": 0,
            "normalized_patterns_crossing_splits": 0,
            "ground_truth_use": "labels and held-out evaluation only",
            "luna_grasp_disagreement_in_primary_features": False,
        },
        "split_summary": dict(Counter(case["split"] for case in cases)),
        "split_error_prevalence": {
            split: sum(case["representative_grasp_wrong"] for case in split_cases)
            / len(split_cases)
            for split, split_cases in {
                "train": train,
                "validation": validation,
                "test": test,
            }.items()
        },
        "model": {
            "type": "standardized logistic regression",
            "trained_split": "train only",
            "validation_use": "regularization selection only",
            "features": MODEL_FEATURES,
            "feature_groups": FEATURE_GROUPS,
            **tuning,
        },
        "test_prevalence": float(_labels(test).mean()),
        "test_evaluation": evaluation,
        "feature_importance": importance,
        "ablations": ablations,
        "examples": {
            "correctly_prioritized_errors": correct_examples,
            "incorrectly_prioritized_correct_annotations": incorrect_examples,
        },
        "artifacts": {
            "pattern_features": str(feature_path),
            "pattern_features_sha256": _sha256(feature_path),
            "split_definitions": str(split_path),
            "split_definitions_sha256": _sha256(split_path),
            "top_20_test_cases": str(top_path),
            "top_20_test_cases_sha256": _sha256(top_path),
        },
    }
    report["conclusion"] = _conclusion(report)
    report_path = output_root / "evaluation_report.json"
    _write_json(report_path, report)
    _write_summary(output_root / "summary.md", report)
    return report
