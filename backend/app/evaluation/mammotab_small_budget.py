"""Offline 5–20 decision verification study for frozen MammoTab25 baselines."""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.mammotab_cross_table import (
    GENERIC,
    TARGET_TABLES,
    TOTAL_TABLES,
    TOTAL_TARGETS,
    _accepts,
    _oracle,
    _records,
    _safe_mention,
)
from app.evaluation.mammotab_offline import _sql_path, _write_json

BUDGETS = (5, 10, 15, 20)
RANDOM_REPLICATES = 200
POLICIES = (
    "random",
    "uncertainty",
    "largest_group_first",
    "disagreement_first",
    "current_visrevamp",
    "revised_risk_safe_leverage",
)


@dataclass
class AdaptiveState:
    reviewed: Counter[str] = field(default_factory=Counter)
    representative_errors: Counter[str] = field(default_factory=Counter)
    propagated_total: Counter[str] = field(default_factory=Counter)
    propagated_correct: Counter[str] = field(default_factory=Counter)


def _load_rows(root: Path) -> list[dict[str, Any]]:
    grasp = root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
    luna = root / (
        "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/"
        "evaluation/offline-v1/targets.parquet"
    )
    context_members = root / "external_baselines/adfr_grasp_published/groups.parquet"
    corpus = root / "mammotab.duckdb"
    with duckdb.connect() as connection:
        connection.execute(f"ATTACH '{_sql_path(corpus)}' AS corpus (READ_ONLY)")
        return _records(
            connection.execute(
                f"""
                SELECT g.target_id,g.table_id,g.row_index,g.column_index,g.raw_value,
                  g.normalized_value,g.normalized_header,g.row_context,g.schema_context,
                  coalesce(i.caption,'') caption,g.challenge_tags,g.inferred_semantic_type,
                  g.group_id,c.representative_target_id,c.context_similarity,c.context_homogeneity,
                  c.prediction_agreement,c.safe_to_propagate,c.safety_reasons,
                  g.label_state,g.official_label,g.accepted_uris,
                  g.predicted_entity_uri grasp_uri,g.predicted_entity_label grasp_label,
                  g.correct grasp_correct,g.system_disagreement,
                  l.predicted_entity_uri luna_uri,l.predicted_entity_label luna_label,
                  coalesce(l.correct,false) luna_correct,l.status luna_status,l.model_confidence luna_confidence,
                  l.uncertainty luna_uncertainty,l.requires_review luna_requires_review,
                  l.impact_priority luna_impact_priority,l.annotation_source luna_source,
                  l.propagation_status luna_propagation_status,l.alternatives luna_alternatives,
                  l.conflicting_evidence luna_conflicting_evidence
                FROM read_parquet('{_sql_path(grasp)}') g
                JOIN read_parquet('{_sql_path(luna)}') l USING(target_id)
                JOIN read_parquet('{_sql_path(context_members)}') c USING(target_id)
                LEFT JOIN corpus.table_index i ON i.table_id=g.table_id
                ORDER BY g.target_id
                """
            )
        )


def _json_count(value: Any) -> int:
    if not value:
        return 0
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
        return len(parsed) if isinstance(parsed, list) else 0
    except (TypeError, ValueError):
        return 0


def _risk_class(case: dict[str, Any]) -> str:
    representative = case["representative"]
    prediction = case["prediction_uri"]
    mention = str(representative["normalized_value"] or "")
    if case["baseline"] == "luna_ranker" and representative["luna_status"] != "predicted":
        return "unresolved"
    if case["disagreement_rate"] > 0 and prediction in {None, "NIL"}:
        return "disagreement_nil"
    if case["disagreement_rate"] > 0:
        return "disagreement"
    if re.fullmatch(r"[+-]?[0-9][0-9._:/-]*", mention):
        return "numeric"
    if mention in GENERIC or len(re.sub(r"[^\w]+", "", mention)) <= 2:
        return "generic"
    return "regular_cross" if case["table_count"] > 1 else "regular_local"


def _observable_risk(case: dict[str, Any]) -> tuple[float, list[str]]:
    representative = case["representative"]
    risk = 0.12
    reasons = ["base review risk 0.12"]
    disagreement = case["credible_disagreement_rate"]
    if disagreement:
        contribution = 0.42 * disagreement
        risk += contribution
        reasons.append(f"credibility-weighted Luna–GRASP disagreement +{contribution:.2f}")
    if case["prediction_uri"] in {None, "NIL"}:
        risk += 0.12
        reasons.append("NIL/missing prediction +0.12")
    mention = str(representative["normalized_value"] or "")
    if not _safe_mention(mention):
        risk += 0.14
        reasons.append("generic, short, or numeric mention +0.14")
    heterogeneity = 1.0 - case["context_homogeneity"]
    if heterogeneity:
        contribution = 0.14 * heterogeneity
        risk += contribution
        reasons.append(f"context heterogeneity +{contribution:.2f}")
    candidate_conflict = 1.0 - case["candidate_agreement"]
    if candidate_conflict:
        contribution = 0.12 * candidate_conflict
        risk += contribution
        reasons.append(f"candidate disagreement +{contribution:.2f}")
    if case["baseline"] == "luna_ranker":
        confidence = representative["luna_confidence"]
        if confidence is not None:
            contribution = 0.16 * (1.0 - float(confidence))
            risk += contribution
            reasons.append(f"low Luna/ranker confidence +{contribution:.2f}")
        uncertainty = representative["luna_uncertainty"]
        if uncertainty == "high":
            risk += 0.14
            reasons.append("high uncertainty +0.14")
        elif uncertainty == "medium":
            risk += 0.07
            reasons.append("medium uncertainty +0.07")
        if representative["luna_status"] != "predicted":
            risk += 0.20
            reasons.append("unresolved/failed Luna result +0.20")
        alternative_count = min(4, _json_count(representative["luna_alternatives"]))
        if alternative_count:
            contribution = 0.02 * alternative_count
            risk += contribution
            reasons.append(f"{alternative_count} alternatives +{contribution:.2f}")
    return min(1.0, risk), reasons


def _adaptive_multipliers(case: dict[str, Any], state: AdaptiveState) -> tuple[float, float]:
    bucket = case["risk_class"]
    reviewed = state.reviewed[bucket]
    errors = state.representative_errors[bucket]
    risk_multiplier = ((2 + errors) / (4 + reviewed)) / 0.5
    propagated = state.propagated_total[bucket]
    correct = state.propagated_correct[bucket]
    transfer_multiplier = ((19 + correct) / (20 + propagated)) / 0.95
    return risk_multiplier, transfer_multiplier


def _revised_score(
    case: dict[str, Any], state: AdaptiveState | None = None
) -> tuple[float, dict[str, Any]]:
    risk = case["observable_risk"]
    risk_multiplier, transfer_multiplier = (1.0, 1.0)
    if state is not None:
        risk_multiplier, transfer_multiplier = _adaptive_multipliers(case, state)
    transfer_proxy = (
        case["context_homogeneity"]
        * case["candidate_agreement"]
        * case["boundary_safety"]
        * transfer_multiplier
    )
    transfer_proxy = max(0.0, min(1.0, transfer_proxy))
    safe_leverage = 1.0 + (case["proposed_blast_radius"] - 1) * transfer_proxy
    recurrence_bonus = 1.0 + 0.08 * math.log2(max(1, case["table_count"]))
    score = risk * risk_multiplier * safe_leverage * recurrence_bonus
    return score, {
        "observable_risk": risk,
        "adaptive_risk_multiplier": risk_multiplier,
        "transfer_proxy": transfer_proxy,
        "adaptive_transfer_multiplier": transfer_multiplier,
        "safe_leverage": safe_leverage,
        "cross_table_bonus": recurrence_bonus,
    }


def _build_cases(rows: list[dict[str, Any]], baseline: str) -> list[dict[str, Any]]:
    uri_field = "grasp_uri" if baseline == "adfr_grasp_published" else "luna_uri"
    label_field = "grasp_label" if baseline == "adfr_grasp_published" else "luna_label"
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["group_id"]].append(row)
    cases = []
    for group_id, full_members in sorted(grouped.items()):
        by_prediction: dict[str | None, list[dict[str, Any]]] = defaultdict(list)
        for row in full_members:
            by_prediction[row[uri_field]].append(row)
        for prediction, matching in sorted(by_prediction.items(), key=lambda item: str(item[0])):
            candidate_agreement = len(matching) / len(full_members)
            representative = next(
                (row for row in matching if row["target_id"] == row["representative_target_id"]),
                max(
                    matching,
                    key=lambda row: (float(row["context_similarity"] or 0), row["target_id"]),
                ),
            )
            context_homogeneity = float(representative["context_homogeneity"] or 0)
            blockers = json.loads(representative["safety_reasons"] or "[]")
            boundary_safe = (
                len(matching) > 1
                and _safe_mention(str(representative["normalized_value"] or ""))
                and context_homogeneity >= 0.75
                and candidate_agreement >= 0.80
            )
            partitions = [matching] if boundary_safe else [[row] for row in matching]
            for members in partitions:
                member_ids = sorted(row["target_id"] for row in members)
                case_id = (
                    "mvc-"
                    + hashlib.sha256(
                        (baseline + "\x1f" + "\x1f".join(member_ids)).encode()
                    ).hexdigest()[:20]
                )
                case = {
                    "case_id": case_id,
                    "baseline": baseline,
                    "group_id": group_id,
                    "representative": representative if representative in members else members[0],
                    "members": members,
                    "prediction_uri": prediction,
                    "prediction_label": representative[label_field],
                    "proposed_blast_radius": len(members),
                    "full_group_size": len(full_members),
                    "excluded_member_count": len(full_members) - len(members),
                    "table_count": len({row["table_id"] for row in members}),
                    "context_homogeneity": context_homogeneity,
                    "candidate_agreement": candidate_agreement,
                    "boundary_safety": 1.0 if len(members) > 1 else 0.0,
                    "boundary_reasons": blockers
                    + ([] if boundary_safe else ["propagation subdivided or blocked"]),
                    "disagreement_count": sum(row["system_disagreement"] for row in members),
                    "disagreement_rate": sum(row["system_disagreement"] for row in members)
                    / len(members),
                }
                if baseline == "adfr_grasp_published":
                    comparison_weights = [
                        (
                            float(row["luna_confidence"] or 0.5)
                            if row["system_disagreement"] and row["luna_status"] == "predicted"
                            else 0.0
                        )
                        for row in members
                    ]
                    case["credible_disagreement_rate"] = sum(comparison_weights) / len(members)
                else:
                    case["credible_disagreement_rate"] = case["disagreement_rate"]
                risk, reasons = _observable_risk(case)
                case["observable_risk"] = risk
                case["risk_reasons"] = reasons
                case["risk_class"] = _risk_class(case)
                score, components = _revised_score(case)
                case["initial_revised_score"] = score
                case["initial_score_components"] = components
                current = (
                    float(case["representative"]["luna_impact_priority"] or 0)
                    if baseline == "luna_ranker"
                    else math.log2(len(members) + 1)
                )
                case["current_visrevamp_score"] = current
                uncertainty = case["representative"]["luna_uncertainty"]
                confidence = case["representative"]["luna_confidence"]
                case["uncertainty_score"] = (
                    2 if uncertainty == "high" else 1 if uncertainty == "medium" else 0
                ) + (1 - float(confidence) if confidence is not None else 0)
                cases.append(case)
    return cases


def _policy_score(case: dict[str, Any], policy: str) -> tuple[Any, ...]:
    if policy == "uncertainty":
        return (case["uncertainty_score"], case["proposed_blast_radius"])
    if policy == "largest_group_first":
        return (case["proposed_blast_radius"], case["table_count"])
    if policy == "disagreement_first":
        return (
            case["disagreement_count"],
            case["disagreement_rate"],
            case["proposed_blast_radius"],
        )
    if policy == "current_visrevamp":
        return (case["current_visrevamp_score"], case["proposed_blast_radius"])
    return (case["initial_revised_score"],)


def _evaluate_selection(
    baseline: str,
    cases: list[dict[str, Any]],
    selected: list[dict[str, Any]],
    *,
    adaptive_trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    correct_field = "grasp_correct" if baseline == "adfr_grasp_published" else "luna_correct"
    initial_correct = sum(row[correct_field] for case in cases for row in case["members"])
    current_correct = initial_correct
    direct_fixed = 0
    propagated_fixed = 0
    harmful = 0
    tables: set[str] = set()
    trustworthy = 0
    initial_observable_risk_mass = sum(
        case["observable_risk"] * case["proposed_blast_radius"] for case in cases
    )
    remaining_observable_risk_mass = initial_observable_risk_mass
    step_results = []
    for decision, case in enumerate(selected, start=1):
        representative = case["representative"]
        oracle = _oracle(representative)
        members = case["members"]
        rep_initial_correct = bool(representative[correct_field])
        direct = int(not rep_initial_correct)
        additional = 0
        step_harmful = 0
        safe_touched = 0
        before = sum(bool(row[correct_field]) for row in members)
        after = 0
        for row in members:
            accepts = _accepts(row, oracle)
            after += int(accepts)
            safe_touched += int(accepts)
            if row is not representative:
                additional += int(not row[correct_field] and accepts)
                step_harmful += int(row[correct_field] and not accepts)
            tables.add(row["table_id"])
        current_correct += after - before
        direct_fixed += direct
        propagated_fixed += additional
        harmful += step_harmful
        trustworthy += safe_touched
        remaining_observable_risk_mass -= case["observable_risk"] * case["proposed_blast_radius"]
        trace = adaptive_trace[decision - 1] if adaptive_trace else {}
        step_results.append(
            {
                "decision": decision,
                "case_id": case["case_id"],
                "target_id": representative["target_id"],
                "table_id": representative["table_id"],
                "row_index": representative["row_index"],
                "column_index": representative["column_index"],
                "mention": representative["raw_value"],
                "header": representative["normalized_header"],
                "row_context": representative["row_context"],
                "schema_context": representative["schema_context"],
                "prediction_uri": case["prediction_uri"],
                "prediction_label": case["prediction_label"],
                "human_oracle_evaluation_only": oracle,
                "risk_class": case["risk_class"],
                "risk_reasons": case["risk_reasons"],
                "proposed_blast_radius": case["proposed_blast_radius"],
                "full_group_size": case["full_group_size"],
                "excluded_member_count": case["excluded_member_count"],
                "distinct_tables_in_case": case["table_count"],
                "context_homogeneity": case["context_homogeneity"],
                "candidate_agreement": case["candidate_agreement"],
                "disagreement_rate": case["disagreement_rate"],
                "boundary_reasons": case["boundary_reasons"],
                "direct_error_fixed": direct,
                "propagated_errors_fixed": additional,
                "safe_annotations_touched": safe_touched,
                "harmful_propagations": step_harmful,
                "net_error_reduction": after - before,
                "accuracy_after": current_correct / TOTAL_TARGETS,
                "cumulative_trustworthy_coverage": trustworthy / TOTAL_TARGETS,
                "cumulative_remaining_errors": TOTAL_TARGETS - current_correct,
                "remaining_observable_risk_mass": max(0.0, remaining_observable_risk_mass),
                "remaining_observable_risk_fraction": max(
                    0.0,
                    remaining_observable_risk_mass / initial_observable_risk_mass,
                ),
                **trace,
            }
        )
    return {
        "human_decisions": len(selected),
        "directly_corrected_annotations": direct_fixed,
        "additional_annotations_corrected_through_propagation": propagated_fixed,
        "total_errors_fixed_gross": direct_fixed + propagated_fixed,
        "harmful_propagations": harmful,
        "net_error_reduction": current_correct - initial_correct,
        "initial_accuracy": initial_correct / TOTAL_TARGETS,
        "final_accuracy": current_correct / TOTAL_TARGETS,
        "accuracy_improvement": (current_correct - initial_correct) / TOTAL_TARGETS,
        "distinct_tables_affected": len(tables),
        "trustworthy_annotations_covered": trustworthy,
        "trustworthy_coverage_gained": trustworthy / TOTAL_TARGETS,
        "trustworthy_coverage_per_decision": trustworthy / max(1, len(selected)),
        "initial_observable_risk_mass": initial_observable_risk_mass,
        "remaining_observable_risk_mass": max(0.0, remaining_observable_risk_mass),
        "steps": step_results,
    }


def _adaptive_order(
    cases: list[dict[str, Any]], baseline: str, budget: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    correct_field = "grasp_correct" if baseline == "adfr_grasp_published" else "luna_correct"
    state = AdaptiveState()
    remaining = {case["case_id"]: case for case in cases}
    selected = []
    trace = []
    static_order = sorted(cases, key=lambda case: (-case["initial_revised_score"], case["case_id"]))
    static_rank = {case["case_id"]: index + 1 for index, case in enumerate(static_order)}
    for decision in range(1, budget + 1):
        scored = []
        for case in remaining.values():
            score, components = _revised_score(case, state)
            scored.append((score, case["case_id"], case, components))
        scored.sort(key=lambda item: (-item[0], item[1]))
        score, _case_id, case, components = scored[0]
        runner_up = scored[1] if len(scored) > 1 else None
        selected.append(case)
        trace.append(
            {
                "adaptive_score_at_selection": score,
                "adaptive_components": components,
                "static_initial_rank": static_rank[case["case_id"]],
                "runner_up_case_id": runner_up[1] if runner_up else None,
                "runner_up_score": runner_up[0] if runner_up else None,
                "ranking_recomputed_after_previous_decision": decision > 1,
            }
        )
        del remaining[case["case_id"]]
        representative = case["representative"]
        oracle = _oracle(representative)
        bucket = case["risk_class"]
        state.reviewed[bucket] += 1
        state.representative_errors[bucket] += int(not representative[correct_field])
        for member in case["members"]:
            if member is representative:
                continue
            state.propagated_total[bucket] += 1
            state.propagated_correct[bucket] += int(_accepts(member, oracle))
    return selected, trace


def _static_order(cases: list[dict[str, Any]], policy: str, seed: int = 42) -> list[dict[str, Any]]:
    ordered = list(cases)
    if policy == "random":
        random.Random(seed).shuffle(ordered)
        return ordered
    return sorted(
        cases,
        key=lambda case: (*(-value for value in _policy_score(case, policy)), case["case_id"]),
    )


def _summary_without_steps(result: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if key != "steps"}


def _random_summary(baseline: str, cases: list[dict[str, Any]], budget: int) -> dict[str, Any]:
    results = [
        _evaluate_selection(baseline, cases, _static_order(cases, "random", seed)[:budget])
        for seed in range(RANDOM_REPLICATES)
    ]
    numeric = [
        key
        for key, value in results[0].items()
        if key != "steps" and isinstance(value, (int, float))
    ]
    summary: dict[str, Any] = {"replicates": RANDOM_REPLICATES}
    for key in numeric:
        values = sorted(float(result[key]) for result in results)
        summary[key] = sum(values) / len(values)
        summary[f"{key}_p05"] = values[max(0, math.ceil(0.05 * len(values)) - 1)]
        summary[f"{key}_p95"] = values[min(len(values) - 1, math.ceil(0.95 * len(values)) - 1)]
    return summary


def _case_public(case: dict[str, Any]) -> dict[str, Any]:
    representative = case["representative"]
    return {
        "case_id": case["case_id"],
        "baseline": case["baseline"],
        "target_id": representative["target_id"],
        "table_id": representative["table_id"],
        "row_index": representative["row_index"],
        "column_index": representative["column_index"],
        "mention": representative["raw_value"],
        "normalized_mention": representative["normalized_value"],
        "header": representative["normalized_header"],
        "row_context": representative["row_context"],
        "schema_context": representative["schema_context"],
        "caption": representative["caption"],
        "prediction_uri": case["prediction_uri"],
        "prediction_label": case["prediction_label"],
        "observable_risk": case["observable_risk"],
        "risk_class": case["risk_class"],
        "risk_reasons": json.dumps(case["risk_reasons"]),
        "proposed_blast_radius": case["proposed_blast_radius"],
        "full_group_size": case["full_group_size"],
        "excluded_member_count": case["excluded_member_count"],
        "distinct_tables": case["table_count"],
        "context_homogeneity": case["context_homogeneity"],
        "candidate_agreement": case["candidate_agreement"],
        "disagreement_rate": case["disagreement_rate"],
        "credible_disagreement_rate": case["credible_disagreement_rate"],
        "boundary_reasons": json.dumps(case["boundary_reasons"]),
        "estimated_safe_leverage": case["initial_score_components"]["safe_leverage"],
        "revised_utility": case["initial_revised_score"],
        "current_visrevamp_score": case["current_visrevamp_score"],
    }


def run_small_budget_study(root: Path, output_root: Path) -> dict[str, Any]:
    rows = _load_rows(root)
    if len(rows) != TOTAL_TARGETS:
        raise ValueError("Small-budget study requires all 84,907 frozen targets")
    output_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "study_version": "mammotab-small-attention-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "targets": TOTAL_TARGETS,
            "published_subset_tables": TOTAL_TABLES,
            "tables_with_cea_targets": TARGET_TABLES,
            "budgets": list(BUDGETS),
        },
        "immutability": {
            "llm_or_api_calls": 0,
            "luna_annotations_modified": False,
            "grasp_annotations_modified": False,
            "ground_truth_selection_use": False,
            "ground_truth_grouping_use": False,
            "ground_truth_ranking_use": False,
            "ground_truth_use": "Only after a case is selected, as simulated human response and evaluation",
        },
        "policy_definitions": {
            "random": f"Mean and 5th–95th percentile over {RANDOM_REPLICATES} seeds",
            "uncertainty": "Luna/ranker uncertainty and confidence; unavailable for published GRASP",
            "largest_group_first": "Largest approved propagation boundary first",
            "disagreement_first": "Most Luna–GRASP disagreements, then disagreement rate and boundary size",
            "current_visrevamp": "Existing impact priority for Luna; group-size fallback for GRASP",
            "revised_risk_safe_leverage": (
                "Observable risk × context/candidate-gated safe leverage × cross-table recurrence; "
                "recomputed after every revealed human outcome"
            ),
        },
        "baselines": {},
    }
    risk_rows = []
    inspector_rows = []
    pattern_member_rows = []
    blast_rows = []
    blast_step_rows = []
    rows_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        rows_by_group[row["group_id"]].append(row)
    for baseline in ("adfr_grasp_published", "luna_ranker"):
        cases = _build_cases(rows, baseline)
        risk_rows.extend(_case_public(case) for case in cases)
        baseline_report: dict[str, Any] = {
            "case_count": len(cases),
            "results": {},
            "adaptive_audit": {},
        }
        for budget in BUDGETS:
            budget_results: dict[str, Any] = {"random": _random_summary(baseline, cases, budget)}
            for policy in POLICIES[1:-1]:
                if policy == "uncertainty" and baseline == "adfr_grasp_published":
                    budget_results[policy] = {
                        "available": False,
                        "reason": "Published GRASP CSV contains no confidence or uncertainty",
                    }
                    continue
                selected = _static_order(cases, policy)[:budget]
                budget_results[policy] = _summary_without_steps(
                    _evaluate_selection(baseline, cases, selected)
                )
            adaptive_selected, trace = _adaptive_order(cases, baseline, budget)
            adaptive_result = _evaluate_selection(
                baseline, cases, adaptive_selected, adaptive_trace=trace
            )
            budget_results["revised_risk_safe_leverage"] = _summary_without_steps(adaptive_result)
            report_steps = budget in {10, 15}
            if report_steps:
                baseline_report["adaptive_audit"][str(budget)] = adaptive_result["steps"]
            if budget == 15:
                static_selected = _static_order(cases, "revised_risk_safe_leverage")[:budget]
                static_result = _evaluate_selection(baseline, cases, static_selected)
                static_ids = [case["case_id"] for case in static_selected]
                adaptive_ids = [case["case_id"] for case in adaptive_selected]
                baseline_report["adaptive_test"] = {
                    "ranking_recomputed_each_step": True,
                    "static_top_15_case_ids": static_ids,
                    "adaptive_top_15_case_ids": adaptive_ids,
                    "same_order": static_ids == adaptive_ids,
                    "same_selected_set": set(static_ids) == set(adaptive_ids),
                    "positions_changed": sum(
                        left != right for left, right in zip(static_ids, adaptive_ids, strict=True)
                    ),
                    "static_result": _summary_without_steps(static_result),
                    "adaptive_result": _summary_without_steps(adaptive_result),
                }
                for case, step in zip(adaptive_selected, adaptive_result["steps"], strict=True):
                    selected_ids = {row["target_id"] for row in case["members"]}
                    oracle = step["human_oracle_evaluation_only"]
                    for member in rows_by_group[case["group_id"]]:
                        baseline_uri = (
                            member["grasp_uri"]
                            if baseline == "adfr_grasp_published"
                            else member["luna_uri"]
                        )
                        pattern_member_rows.append(
                            {
                                "baseline": baseline,
                                "decision": step["decision"],
                                "case_id": case["case_id"],
                                "group_id": case["group_id"],
                                "target_id": member["target_id"],
                                "table_id": member["table_id"],
                                "row_index": member["row_index"],
                                "column_index": member["column_index"],
                                "mention": member["raw_value"],
                                "header": member["normalized_header"],
                                "row_context": member["row_context"],
                                "schema_context": member["schema_context"],
                                "caption": member["caption"],
                                "context_similarity": member["context_similarity"],
                                "context_homogeneity": member["context_homogeneity"],
                                "baseline_prediction_uri": baseline_uri,
                                "comparison_prediction_uri": (
                                    member["luna_uri"]
                                    if baseline == "adfr_grasp_published"
                                    else member["grasp_uri"]
                                ),
                                "included_in_blast_radius": member["target_id"] in selected_ids,
                                "boundary_status": (
                                    "included"
                                    if member["target_id"] in selected_ids
                                    else "excluded_prediction_or_context_boundary"
                                ),
                                "accepts_representative_correction_evaluation_only": _accepts(
                                    member, oracle
                                ),
                                "official_label_evaluation_only": member["official_label"],
                                "label_state_evaluation_only": member["label_state"],
                            }
                        )
                blast_step_rows.extend(
                    {"baseline": baseline, "budget": 15, **step}
                    for step in adaptive_result["steps"]
                )
            baseline_report["results"][str(budget)] = budget_results
            for policy, result in budget_results.items():
                if result.get("available") is False:
                    continue
                blast_rows.append(
                    {"baseline": baseline, "budget": budget, "policy": policy, **result}
                )
            if report_steps:
                for step in adaptive_result["steps"]:
                    inspector_rows.append({"baseline": baseline, "budget": budget, **step})
        report["baselines"][baseline] = baseline_report

    pq.write_table(
        pa.Table.from_pylist(risk_rows),
        output_root / "risk-leverage-overview.parquet",
        compression="zstd",
    )
    pq.write_table(
        pa.Table.from_pylist(inspector_rows),
        output_root / "selected-pattern-inspector.parquet",
        compression="zstd",
    )
    pq.write_table(
        pa.Table.from_pylist(pattern_member_rows),
        output_root / "cross-table-pattern-inspector.parquet",
        compression="zstd",
    )
    pq.write_table(
        pa.Table.from_pylist(blast_rows),
        output_root / "blast-radius-coverage-summary.parquet",
        compression="zstd",
    )
    pq.write_table(
        pa.Table.from_pylist(blast_step_rows),
        output_root / "correction-blast-coverage-steps.parquet",
        compression="zstd",
    )
    _write_json(output_root / "report.json", report)
    _write_json(
        output_root / "adaptive-selection-audit.json",
        {baseline: data["adaptive_audit"] for baseline, data in report["baselines"].items()},
    )
    return report


if __name__ == "__main__":
    backend_root = Path(__file__).resolve().parents[2]
    data_root = backend_root / "data/mammotab25"
    result = run_small_budget_study(data_root, data_root / "analysis/small-attention-v1")
    print(json.dumps(result, indent=2, default=str))
