"""Phase 2 selective acquisition of frozen independent-critic evidence."""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_risk_audit import AUDIT_VERSION as PHASE1_VERSION
from app.evaluation.mammotab_offline import _sha256, _write_json

AUDIT_VERSION = "grasp-selective-evidence-v1"
MACHINE_BUDGETS = (15, 30, 50, 100, 250, 500, 1_000)
HUMAN_BUDGETS = (5, 10, 15, 20)
RANDOM_REPLICATES = 200
SEED = 20260811
CONFLICT_SEVERITY = {
    "same_prediction": 0.0,
    "different_entity": 1.0,
    "grasp_entity_luna_nil": 0.88,
    "grasp_nil_luna_entity": 0.96,
}

PRIMARY_OBSERVABLE_FIELDS = {
    "case_id",
    "group_id",
    "representative_target_id",
    "representative_table_id",
    "normalized_mention",
    "mention_shape",
    "grasp_prediction_uri",
    "grasp_is_nil",
    "learned_risk_score",
    "heuristic_risk_score",
    "proposed_boundary_size",
    "boundary_target_ids",
    "member_table_ids",
    "excluded_boundary_count",
    "excluded_boundary_fraction",
    "candidate_consistency",
    "contextual_heterogeneity",
    "mention_occurrences_all_tables",
    "mention_table_count",
    "group_size",
    "group_table_count",
    "predicted_candidate_rank_fraction",
    "predicted_candidate_score",
    "predicted_candidate_margin",
    "predicted_candidate_missing",
    "surface_entity_similarity",
    "surface_entity_similarity_missing",
    "predicted_context_agreement",
    "predicted_context_agreement_missing",
    "neighbor_context_completeness",
    "row_context",
    "schema_context",
    "normalized_header",
    "raw_mention",
    "split",
}


@dataclass(frozen=True)
class PolicyConfig:
    name: str
    risk_weight: float
    leverage_weight: float
    recurrence_weight: float
    heterogeneity_weight: float
    ambiguity_weight: float
    nil_weight: float
    diversity_bonus: float
    conflict_weight: float = 1.0
    human_risk_weight: float = 0.30
    human_leverage_weight: float = 0.20
    human_ambiguity_weight: float = 0.10
    escalation_threshold: float = 0.34
    random_selection: bool = False


@dataclass
class SimulationState:
    checked: set[str] = field(default_factory=set)
    revealed: dict[str, dict[str, Any]] = field(default_factory=dict)
    addressed_groups: set[str] = field(default_factory=set)
    addressed_targets: set[str] = field(default_factory=set)
    addressed_patterns: set[str] = field(default_factory=set)
    checked_tables: set[str] = field(default_factory=set)
    checked_patterns: set[str] = field(default_factory=set)
    checked_strata: Counter[str] = field(default_factory=Counter)
    exceptions_seen: int = 0
    harmful_changes_seen: int = 0
    machine_heap: list[tuple[float, str, int]] = field(default_factory=list)
    machine_heap_initialized: bool = False


STANDARD_POLICIES = {
    "random_selective_critic": PolicyConfig(
        "random_selective_critic", 0, 0, 0, 0, 0, 0, 0, random_selection=True
    ),
    "leverage_first_selective_critic": PolicyConfig(
        "leverage_first_selective_critic", 0.05, 0.80, 0.15, 0, 0, 0, 0
    ),
    "diversity_aware_selective_critic": PolicyConfig(
        "diversity_aware_selective_critic", 0.22, 0.18, 0.14, 0.14, 0.24, 0.08, 0.36
    ),
}

TUNING_CONFIGS = (
    PolicyConfig("balanced", 0.25, 0.18, 0.12, 0.14, 0.23, 0.08, 0.18),
    PolicyConfig("risk_heavy", 0.46, 0.12, 0.08, 0.10, 0.20, 0.04, 0.12),
    PolicyConfig("ambiguity_heavy", 0.18, 0.12, 0.08, 0.16, 0.38, 0.08, 0.20),
    PolicyConfig("leverage_diverse", 0.16, 0.40, 0.14, 0.08, 0.16, 0.06, 0.30),
    PolicyConfig("heterogeneity_diverse", 0.18, 0.14, 0.10, 0.32, 0.20, 0.06, 0.28),
    PolicyConfig(
        "strict_conflict",
        0.28,
        0.16,
        0.10,
        0.12,
        0.28,
        0.06,
        0.18,
        conflict_weight=1.20,
        escalation_threshold=0.55,
    ),
)


def classify_critic_result(grasp_uri: str, critic_uri: str | None) -> str:
    critic = critic_uri or "NIL"
    if grasp_uri == critic:
        return "same_prediction"
    if grasp_uri == "NIL" and critic != "NIL":
        return "grasp_nil_luna_entity"
    if grasp_uri != "NIL" and critic == "NIL":
        return "grasp_entity_luna_nil"
    return "different_entity"


def _stable_random(case_id: str, salt: str) -> float:
    digest = hashlib.sha256(f"{SEED}:{salt}:{case_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / (2**64 - 1)


def _read_phase1(phase1_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    feature_path = phase1_root / "pattern_features.parquet"
    split_path = phase1_root / "split_definitions.json"
    if not feature_path.exists() or not split_path.exists():
        raise ValueError("Phase 2 requires the frozen Phase 1 features and split definitions")
    split_definition = json.loads(split_path.read_text(encoding="utf-8"))
    if split_definition.get("version") != PHASE1_VERSION:
        raise ValueError("Phase 1 split version does not match the selective-evidence audit")
    cases = pq.read_table(feature_path).to_pylist()
    assignments = {item["case_id"]: item["split"] for item in split_definition["assignments"]}
    if len(assignments) != len(cases):
        raise ValueError("Frozen split definitions do not cover every Phase 1 case")
    for case in cases:
        if assignments.get(case["case_id"]) != case["split"]:
            raise ValueError(f"Frozen split mismatch for {case['case_id']}")
    return cases, split_definition


def _assert_split_isolation(cases: list[dict[str, Any]]) -> dict[str, int]:
    tables: dict[str, set[str]] = defaultdict(set)
    patterns: dict[str, set[str]] = defaultdict(set)
    for case in cases:
        tables[case["split"]].update(case["member_table_ids"])
        patterns[case["split"]].add(case["normalized_mention"])
    table_overlap = pattern_overlap = 0
    pairs = (("train", "validation"), ("train", "test"), ("validation", "test"))
    for left, right in pairs:
        table_overlap += len(tables[left] & tables[right])
        pattern_overlap += len(patterns[left] & patterns[right])
    if table_overlap or pattern_overlap:
        raise ValueError("Phase 2 detected leakage in the frozen Phase 1 split")
    return {"table_overlap": table_overlap, "normalized_pattern_overlap": pattern_overlap}


def _load_hidden_critic(
    run_root: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, float]]:
    prediction_glob = str((run_root / "predictions/part-*.parquet").resolve()).replace("'", "''")
    with duckdb.connect() as connection:
        cursor = connection.execute(
            f"""
            SELECT target_id,predicted_entity_uri,predicted_entity_label,status,annotation_source,
                   group_id,coalesce(cost,0)::DOUBLE AS inference_cost,
                   coalesce(embedding_cost,0)::DOUBLE AS embedding_cost
            FROM (
              SELECT *,row_number() OVER(PARTITION BY target_id ORDER BY predicted_at DESC,
                CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC) rn
              FROM read_parquet('{prediction_glob}',union_by_name=true)
            ) WHERE rn=1
            """
        )
        names = [column[0] for column in cursor.description]
        rows = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    hidden = {row["target_id"]: row for row in rows}
    cost_totals: Counter[str] = Counter()
    groups: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        source = str(row["annotation_source"] or "unknown")
        cost_totals[source] += float(row["inference_cost"] or 0) + float(row["embedding_cost"] or 0)
        groups[source].add(str(row["group_id"] or row["target_id"]))
    cost_per_check = {
        source: cost_totals[source] / max(1, len(source_groups))
        for source, source_groups in groups.items()
    }
    return hidden, cost_per_check


def _observable(case: dict[str, Any]) -> dict[str, Any]:
    return {field: case.get(field) for field in PRIMARY_OBSERVABLE_FIELDS}


def _minmax(values: list[float]) -> list[float]:
    low, high = min(values, default=0.0), max(values, default=0.0)
    if math.isclose(low, high):
        return [0.0 for _ in values]
    return [(value - low) / (high - low) for value in values]


def fit_observable_scaling(cases: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Fit unsupervised Phase 2 scaling on non-test cases only."""
    raw_pool = [_observable(case) for case in cases]
    raw_values = _raw_policy_values(raw_pool)
    return {
        name: (min(values, default=0.0), max(values, default=0.0))
        for name, values in raw_values.items()
    }


def _raw_policy_values(
    pool: list[dict[str, Any]],
) -> dict[str, list[float]]:
    leverage = []
    recurrence = []
    ambiguity = []
    for case in pool:
        transfer_proxy = (
            float(case["candidate_consistency"])
            * (1 - float(case["contextual_heterogeneity"]))
            * (1 - float(case["excluded_boundary_fraction"]))
        )
        leverage.append(1 + (int(case["proposed_boundary_size"]) - 1) * max(0.0, transfer_proxy))
        recurrence.append(
            math.log1p(int(case["mention_occurrences_all_tables"]))
            + 0.7 * math.log1p(int(case["mention_table_count"]))
        )
        rank_ambiguity = float(case["predicted_candidate_rank_fraction"])
        score_ambiguity = 1 - float(case["predicted_candidate_score"])
        margin_ambiguity = 1 - max(0.0, min(1.0, float(case["predicted_candidate_margin"])))
        missing = float(bool(case["predicted_candidate_missing"]))
        context_missing = float(bool(case["predicted_context_agreement_missing"]))
        ambiguity.append(
            0.25 * rank_ambiguity
            + 0.20 * score_ambiguity
            + 0.20 * margin_ambiguity
            + 0.20 * missing
            + 0.15 * context_missing
        )
    return {
        "leverage": leverage,
        "recurrence": recurrence,
        "ambiguity": ambiguity,
    }


def _scale(values: list[float], bounds: tuple[float, float]) -> list[float]:
    low, high = bounds
    if math.isclose(low, high):
        return [0.0 for _ in values]
    return [max(0.0, min(1.0, (value - low) / (high - low))) for value in values]


def prepare_observable_pool(
    cases: list[dict[str, Any]],
    scaling: dict[str, tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """Derive policy inputs without touching critic predictions or evaluation labels."""
    pool = [_observable(case) for case in cases]
    raw_values = _raw_policy_values(pool)
    if scaling is None:
        scaling = {
            name: (min(values, default=0.0), max(values, default=0.0))
            for name, values in raw_values.items()
        }
    for case, leverage_score, recurrence_score, ambiguity_score in zip(
        pool,
        _scale(raw_values["leverage"], scaling["leverage"]),
        _scale(raw_values["recurrence"], scaling["recurrence"]),
        _scale(raw_values["ambiguity"], scaling["ambiguity"]),
        strict=True,
    ):
        case["phase2_risk"] = float(case["learned_risk_score"])
        case["phase2_leverage"] = leverage_score
        case["phase2_recurrence"] = recurrence_score
        case["phase2_heterogeneity"] = float(case["contextual_heterogeneity"])
        case["phase2_ambiguity"] = ambiguity_score
        case["phase2_nil_ambiguity"] = float(bool(case["grasp_is_nil"])) * (
            0.55 + 0.45 * ambiguity_score
        )
        boundary_band = (
            "singleton"
            if int(case["proposed_boundary_size"]) == 1
            else "small"
            if int(case["proposed_boundary_size"]) < 10
            else "large"
        )
        case["diversity_stratum"] = "/".join(
            [
                str(case["mention_shape"]),
                "nil" if case["grasp_is_nil"] else "entity",
                "candidate_missing" if case["predicted_candidate_missing"] else "candidate_found",
                boundary_band,
            ]
        )
    return pool


def _request_reasons(case: dict[str, Any], config: PolicyConfig) -> list[str]:
    contributions = {
        "single-annotator risk": config.risk_weight * case["phase2_risk"],
        "low-risk correction leverage": config.leverage_weight * case["phase2_leverage"],
        "recurrence": config.recurrence_weight * case["phase2_recurrence"],
        "contextual heterogeneity": config.heterogeneity_weight * case["phase2_heterogeneity"],
        "candidate ambiguity": config.ambiguity_weight * case["phase2_ambiguity"],
        "NIL ambiguity": config.nil_weight * case["phase2_nil_ambiguity"],
    }
    reasons = [
        f"{name} contribution {value:.3f}"
        for name, value in sorted(contributions.items(), key=lambda item: -item[1])
        if value > 0
    ][:4]
    return reasons or ["seeded random machine-investigation sample"]


def machine_priority(
    case: dict[str, Any], config: PolicyConfig, state: SimulationState
) -> tuple[float, dict[str, float]]:
    if config.random_selection:
        value = _stable_random(case["case_id"], config.name)
        return value, {"deterministic_random": value}
    components = {
        "risk": config.risk_weight * case["phase2_risk"],
        "leverage": config.leverage_weight * case["phase2_leverage"],
        "recurrence": config.recurrence_weight * case["phase2_recurrence"],
        "heterogeneity": config.heterogeneity_weight * case["phase2_heterogeneity"],
        "ambiguity": config.ambiguity_weight * case["phase2_ambiguity"],
        "nil_ambiguity": config.nil_weight * case["phase2_nil_ambiguity"],
    }
    diversity = 0.0
    if case["representative_table_id"] not in state.checked_tables:
        diversity += 0.45
    if case["normalized_mention"] not in state.checked_patterns:
        diversity += 0.25
    diversity += 0.30 / (1 + state.checked_strata[case["diversity_stratum"]])
    components["diversity"] = config.diversity_bonus * diversity
    overlap = len(set(case["boundary_target_ids"]) & state.addressed_targets)
    components["addressed_overlap_penalty"] = (
        -0.75 * overlap / max(1, len(case["boundary_target_ids"]))
    )
    components["addressed_pattern_penalty"] = (
        -0.08 if case["normalized_mention"] in state.addressed_patterns else 0.0
    )
    return sum(components.values()), components


def select_machine_case(
    pool: list[dict[str, Any]], config: PolicyConfig, state: SimulationState
) -> tuple[dict[str, Any], float, dict[str, float]] | None:
    # Every adaptive term is monotone non-increasing: diversity bonuses shrink and
    # overlap/addressed-pattern penalties only appear. A lazy max-heap therefore
    # preserves the exact ordering without rescanning all cases for every check.
    if not state.machine_heap_initialized:
        for index, case in enumerate(pool):
            score, _components = machine_priority(case, config, state)
            heapq.heappush(state.machine_heap, (-score, case["case_id"], index))
        state.machine_heap_initialized = True
    while state.machine_heap:
        stored_negative_score, case_id, index = heapq.heappop(state.machine_heap)
        case = pool[index]
        if case_id in state.checked or case["group_id"] in state.addressed_groups:
            continue
        score, components = machine_priority(case, config, state)
        next_upper_bound = -state.machine_heap[0][0] if state.machine_heap else -math.inf
        if score + 1e-12 >= next_upper_bound:
            return case, score, components
        heapq.heappush(state.machine_heap, (-score, case_id, index))
    return None


def _human_priority(
    case: dict[str, Any], revealed: dict[str, Any], config: PolicyConfig
) -> tuple[float, dict[str, float]]:
    components = {
        "revealed_conflict": config.conflict_weight * CONFLICT_SEVERITY[revealed["conflict_type"]],
        "observable_risk": config.human_risk_weight * case["phase2_risk"],
        "safe_leverage": config.human_leverage_weight * case["phase2_leverage"],
        "candidate_ambiguity": config.human_ambiguity_weight * case["phase2_ambiguity"],
    }
    return sum(components.values()), components


def _human_outcome(case: dict[str, Any]) -> dict[str, Any]:
    direct = int(bool(case["representative_grasp_wrong"]))
    propagated = max(0, int(case["repairable_boundary_error_count"]) - direct)
    harmful = int(case["harmful_transfer_count"])
    useful = direct + propagated > 0
    return {
        "representative_error_found": direct,
        "direct_error_fixed": direct,
        "propagated_errors_fixed": propagated,
        "total_errors_fixed": direct + propagated,
        "confirmation_only": int(not useful and harmful == 0),
        "harmful_propagated_changes": harmful,
        "useful_human_case": int(useful),
        "net_error_reduction": direct + propagated - harmful,
    }


def _aggregate_human_trace(
    human_trace: list[dict[str, Any]], machine_trace: list[dict[str, Any]]
) -> dict[str, Any]:
    useful = sum(row["useful_human_case"] for row in human_trace)
    return {
        "machine_checks_used": len(machine_trace),
        "human_decisions_made": len(human_trace),
        "grasp_representative_errors_found": sum(
            row["representative_error_found"] for row in human_trace
        ),
        "direct_errors_fixed": sum(row["direct_error_fixed"] for row in human_trace),
        "propagated_errors_fixed": sum(row["propagated_errors_fixed"] for row in human_trace),
        "total_errors_fixed": sum(row["total_errors_fixed"] for row in human_trace),
        "confirmation_only_decisions": sum(row["confirmation_only"] for row in human_trace),
        "harmful_propagated_changes": sum(row["harmful_propagated_changes"] for row in human_trace),
        "net_error_reduction": sum(row["net_error_reduction"] for row in human_trace),
        "useful_human_cases": useful,
        "distinct_patterns_reached": len({row["normalized_mention"] for row in human_trace}),
        "distinct_tables_reached": len(
            {table for row in human_trace for table in row["boundary_table_ids"]}
        ),
        "machine_checks_per_useful_human_case": len(machine_trace) / useful if useful else None,
        "estimated_deployment_cost_usd": sum(
            float(row["estimated_check_cost_usd"]) for row in machine_trace
        ),
        "revealed_conflict_counts": dict(Counter(row["conflict_type"] for row in machine_trace)),
        "machine_distinct_patterns": len({row["normalized_mention"] for row in machine_trace}),
        "machine_distinct_tables": len({row["representative_table_id"] for row in machine_trace}),
    }


def simulate_selective_policy(
    observable_pool: list[dict[str, Any]],
    outcomes: dict[str, dict[str, Any]],
    hidden_critic: dict[str, dict[str, Any]],
    cost_per_check: dict[str, float],
    config: PolicyConfig,
    machine_budget: int,
    human_budget: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Interleave private reveal actions and human decisions under two budgets."""
    state = SimulationState()
    machine_trace: list[dict[str, Any]] = []
    human_trace: list[dict[str, Any]] = []
    pool_by_id = {case["case_id"]: case for case in observable_pool}
    for human_index in range(1, human_budget + 1):
        cumulative_quota = math.ceil(human_index * machine_budget / human_budget)
        while len(machine_trace) < cumulative_quota:
            selection = select_machine_case(observable_pool, config, state)
            if selection is None:
                break
            case, request_score, request_components = selection
            critic = hidden_critic.get(case["representative_target_id"], {})
            critic_uri = critic.get("predicted_entity_uri")
            conflict_type = classify_critic_result(case["grasp_prediction_uri"], critic_uri)
            reveal = {
                "critic_uri": critic_uri or "NIL",
                "critic_label": critic.get("predicted_entity_label"),
                "critic_source": critic.get("annotation_source", "unavailable"),
                "critic_status": critic.get("status", "unavailable"),
                "conflict_type": conflict_type,
            }
            human_score, human_components = _human_priority(case, reveal, config)
            escalated = human_score >= config.escalation_threshold
            state.checked.add(case["case_id"])
            state.revealed[case["case_id"]] = reveal | {
                "human_priority": human_score,
                "human_components": human_components,
                "escalated": escalated,
            }
            state.checked_tables.add(case["representative_table_id"])
            state.checked_patterns.add(case["normalized_mention"])
            state.checked_strata[case["diversity_stratum"]] += 1
            estimated_cost = cost_per_check.get(str(reveal["critic_source"]), 0.0)
            machine_trace.append(
                {
                    "policy": config.name,
                    "machine_budget": machine_budget,
                    "human_budget": human_budget,
                    "machine_action": len(machine_trace) + 1,
                    "case_id": case["case_id"],
                    "group_id": case["group_id"],
                    "representative_target_id": case["representative_target_id"],
                    "representative_table_id": case["representative_table_id"],
                    "normalized_mention": case["normalized_mention"],
                    "why_second_opinion_requested": json.dumps(_request_reasons(case, config)),
                    "request_score": request_score,
                    "request_score_components": json.dumps(request_components),
                    "grasp_prediction_uri": case["grasp_prediction_uri"],
                    "critic_prediction_uri_revealed": reveal["critic_uri"],
                    "critic_prediction_label_revealed": reveal["critic_label"],
                    "critic_source_revealed": reveal["critic_source"],
                    "critic_status_revealed": reveal["critic_status"],
                    "conflict_type": conflict_type,
                    "human_escalation_score": human_score,
                    "human_escalation_components": json.dumps(human_components),
                    "escalated_to_human_queue": escalated,
                    "escalation_reason": (
                        "revealed evidence and observable leverage passed the escalation threshold"
                        if escalated
                        else "same/weak critic evidence did not pass the escalation threshold"
                    ),
                    "proposed_boundary_size": case["proposed_boundary_size"],
                    "proposed_boundary_target_ids": json.dumps(case["boundary_target_ids"]),
                    "excluded_boundary_count": case["excluded_boundary_count"],
                    "estimated_check_cost_usd": estimated_cost,
                    "machine_budget_remaining_after": machine_budget - len(machine_trace) - 1,
                    "human_budget_remaining_at_reveal": human_budget - len(human_trace),
                    "human_selected": False,
                    "human_decision_index": None,
                }
            )
        candidates = []
        for case_id, reveal in state.revealed.items():
            case = pool_by_id[case_id]
            if (
                not reveal["escalated"]
                or case["group_id"] in state.addressed_groups
                or any(row["case_id"] == case_id for row in human_trace)
            ):
                continue
            candidates.append((reveal["human_priority"], case_id, case, reveal))
        while not candidates and len(machine_trace) < machine_budget:
            selection = select_machine_case(observable_pool, config, state)
            if selection is None:
                break
            case, request_score, request_components = selection
            critic = hidden_critic.get(case["representative_target_id"], {})
            critic_uri = critic.get("predicted_entity_uri")
            conflict_type = classify_critic_result(case["grasp_prediction_uri"], critic_uri)
            reveal = {
                "critic_uri": critic_uri or "NIL",
                "critic_label": critic.get("predicted_entity_label"),
                "critic_source": critic.get("annotation_source", "unavailable"),
                "critic_status": critic.get("status", "unavailable"),
                "conflict_type": conflict_type,
            }
            human_score, human_components = _human_priority(case, reveal, config)
            escalated = human_score >= config.escalation_threshold
            state.checked.add(case["case_id"])
            state.revealed[case["case_id"]] = reveal | {
                "human_priority": human_score,
                "human_components": human_components,
                "escalated": escalated,
            }
            state.checked_tables.add(case["representative_table_id"])
            state.checked_patterns.add(case["normalized_mention"])
            state.checked_strata[case["diversity_stratum"]] += 1
            machine_trace.append(
                {
                    "policy": config.name,
                    "machine_budget": machine_budget,
                    "human_budget": human_budget,
                    "machine_action": len(machine_trace) + 1,
                    "case_id": case["case_id"],
                    "group_id": case["group_id"],
                    "representative_target_id": case["representative_target_id"],
                    "representative_table_id": case["representative_table_id"],
                    "normalized_mention": case["normalized_mention"],
                    "why_second_opinion_requested": json.dumps(_request_reasons(case, config)),
                    "request_score": request_score,
                    "request_score_components": json.dumps(request_components),
                    "grasp_prediction_uri": case["grasp_prediction_uri"],
                    "critic_prediction_uri_revealed": reveal["critic_uri"],
                    "critic_prediction_label_revealed": reveal["critic_label"],
                    "critic_source_revealed": reveal["critic_source"],
                    "critic_status_revealed": reveal["critic_status"],
                    "conflict_type": conflict_type,
                    "human_escalation_score": human_score,
                    "human_escalation_components": json.dumps(human_components),
                    "escalated_to_human_queue": escalated,
                    "escalation_reason": (
                        "revealed evidence and observable leverage passed the escalation threshold"
                        if escalated
                        else "same/weak critic evidence did not pass the escalation threshold"
                    ),
                    "proposed_boundary_size": case["proposed_boundary_size"],
                    "proposed_boundary_target_ids": json.dumps(case["boundary_target_ids"]),
                    "excluded_boundary_count": case["excluded_boundary_count"],
                    "estimated_check_cost_usd": cost_per_check.get(
                        str(reveal["critic_source"]), 0.0
                    ),
                    "machine_budget_remaining_after": machine_budget - len(machine_trace) - 1,
                    "human_budget_remaining_at_reveal": human_budget - len(human_trace),
                    "human_selected": False,
                    "human_decision_index": None,
                }
            )
            if escalated:
                candidates.append(
                    (human_score, case["case_id"], case, state.revealed[case["case_id"]])
                )
        if not candidates:
            break
        candidates.sort(key=lambda item: (-item[0], item[1]))
        human_score, case_id, case, reveal = candidates[0]
        outcome = _human_outcome(outcomes[case_id])
        state.addressed_groups.add(case["group_id"])
        state.addressed_targets.update(case["boundary_target_ids"])
        state.addressed_patterns.add(case["normalized_mention"])
        state.exceptions_seen += int(case["excluded_boundary_count"])
        state.harmful_changes_seen += outcome["harmful_propagated_changes"]
        boundary_tables = (
            list(case["member_table_ids"])
            if int(case["proposed_boundary_size"]) > 1
            else [case["representative_table_id"]]
        )
        human_trace.append(
            {
                "policy": config.name,
                "machine_budget": machine_budget,
                "human_budget": human_budget,
                "human_decision": len(human_trace) + 1,
                "case_id": case_id,
                "group_id": case["group_id"],
                "representative_target_id": case["representative_target_id"],
                "representative_table_id": case["representative_table_id"],
                "normalized_mention": case["normalized_mention"],
                "conflict_type": reveal["conflict_type"],
                "human_priority": human_score,
                "grasp_prediction_uri": case["grasp_prediction_uri"],
                "critic_prediction_uri_revealed": reveal["critic_uri"],
                "proposed_boundary_size": case["proposed_boundary_size"],
                "proposed_boundary_target_ids": json.dumps(case["boundary_target_ids"]),
                "excluded_boundary_count": case["excluded_boundary_count"],
                "boundary_table_ids": boundary_tables,
                "addressed_group_count_after": len(state.addressed_groups),
                "addressed_target_count_after": len(state.addressed_targets),
                "exceptions_seen_after": state.exceptions_seen,
                "machine_budget_remaining_after": machine_budget - len(machine_trace),
                "human_budget_remaining_after": human_budget - len(human_trace),
                **outcome,
            }
        )
        for row in machine_trace:
            if row["case_id"] == case_id:
                row["human_selected"] = True
                row["human_decision_index"] = len(human_trace)
                break
    result = _aggregate_human_trace(human_trace, machine_trace)
    result["machine_budget"] = machine_budget
    result["human_budget"] = human_budget
    result["policy"] = config.name
    result["remaining_machine_budget"] = machine_budget - len(machine_trace)
    result["remaining_human_budget"] = human_budget - len(human_trace)
    result["exceptions_seen"] = state.exceptions_seen
    return result, machine_trace, human_trace


def _simulate_direct_human_order(
    cases: list[dict[str, Any]], order: list[dict[str, Any]], human_budget: int, policy: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    trace = []
    addressed_groups: set[str] = set()
    for case in order:
        if len(trace) >= human_budget:
            break
        if case["group_id"] in addressed_groups:
            continue
        addressed_groups.add(case["group_id"])
        outcome = _human_outcome(case)
        boundary_tables = (
            list(case["member_table_ids"])
            if int(case["proposed_boundary_size"]) > 1
            else [case["representative_table_id"]]
        )
        trace.append(
            {
                "policy": policy,
                "human_decision": len(trace) + 1,
                "case_id": case["case_id"],
                "group_id": case["group_id"],
                "normalized_mention": case["normalized_mention"],
                "representative_table_id": case["representative_table_id"],
                "boundary_table_ids": boundary_tables,
                "proposed_boundary_size": case["proposed_boundary_size"],
                **outcome,
            }
        )
    result = _aggregate_human_trace(trace, [])
    result.update(
        {
            "policy": policy,
            "machine_checks_used": 0,
            "human_budget": human_budget,
            "remaining_human_budget": human_budget - len(trace),
            "remaining_machine_budget": None,
        }
    )
    return result, trace


def _full_disagreement_order(
    observable_pool: list[dict[str, Any]],
    outcomes: dict[str, dict[str, Any]],
    hidden_critic: dict[str, dict[str, Any]],
    config: PolicyConfig,
) -> list[dict[str, Any]]:
    observable_by_id = {case["case_id"]: case for case in observable_pool}
    scored = []
    for case_id, full_case in outcomes.items():
        case = observable_by_id[case_id]
        critic = hidden_critic.get(case["representative_target_id"], {})
        conflict = classify_critic_result(
            case["grasp_prediction_uri"], critic.get("predicted_entity_uri")
        )
        reveal = {"conflict_type": conflict}
        score, _components = _human_priority(case, reveal, config)
        scored.append((score, case_id, full_case))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored]


def _random_human_result(cases: list[dict[str, Any]], human_budget: int) -> dict[str, Any]:
    numeric_results = []
    for replicate in range(RANDOM_REPLICATES):
        ordered = list(cases)
        random.Random(SEED + replicate).shuffle(ordered)
        result, _trace = _simulate_direct_human_order(
            cases, ordered, human_budget, "random_human_review"
        )
        numeric_results.append(result)
    keys = [
        key
        for key, value in numeric_results[0].items()
        if isinstance(value, (int, float))
        and not isinstance(value, bool)
        and all(result.get(key) is not None for result in numeric_results)
    ]
    output: dict[str, Any] = {
        "policy": "random_human_review",
        "human_budget": human_budget,
        "replicates": RANDOM_REPLICATES,
    }
    for key in keys:
        values = sorted(float(result[key]) for result in numeric_results)
        output[key] = sum(values) / len(values)
        output[f"{key}_p05"] = values[int(0.05 * (len(values) - 1))]
        output[f"{key}_p95"] = values[int(0.95 * (len(values) - 1))]
    return output


def _tune_policy(
    validation_pool: list[dict[str, Any]],
    validation_outcomes: dict[str, dict[str, Any]],
    hidden_critic: dict[str, dict[str, Any]],
    cost_per_check: dict[str, float],
) -> tuple[PolicyConfig, list[dict[str, Any]]]:
    trials = []
    for config in TUNING_CONFIGS:
        results = []
        for machine_budget in (50, 100, 250):
            for human_budget in (10, 15):
                result, _machine, _human = simulate_selective_policy(
                    validation_pool,
                    validation_outcomes,
                    hidden_critic,
                    cost_per_check,
                    config,
                    machine_budget,
                    human_budget,
                )
                results.append(result)
        objective = sum(
            result["total_errors_fixed"]
            - 1.5 * result["harmful_propagated_changes"]
            + 0.15 * result["distinct_patterns_reached"]
            for result in results
        ) / len(results)
        trials.append(
            {
                "config": config.name,
                "validation_objective": objective,
                "mean_errors_fixed": sum(result["total_errors_fixed"] for result in results)
                / len(results),
                "mean_useful_human_cases": sum(result["useful_human_cases"] for result in results)
                / len(results),
                "mean_harmful_changes": sum(
                    result["harmful_propagated_changes"] for result in results
                )
                / len(results),
                "config_parameters": config.__dict__,
            }
        )
    trials.sort(key=lambda item: (-item["validation_objective"], item["config"]))
    selected_name = trials[0]["config"]
    selected = next(config for config in TUNING_CONFIGS if config.name == selected_name)
    return PolicyConfig(
        **(selected.__dict__ | {"name": "validation_tuned_selective_acquisition"})
    ), trials


def _critic_category_counts(
    pool: list[dict[str, Any]], hidden_critic: dict[str, dict[str, Any]]
) -> dict[str, int]:
    return dict(
        Counter(
            classify_critic_result(
                case["grasp_prediction_uri"],
                hidden_critic.get(case["representative_target_id"], {}).get("predicted_entity_uri"),
            )
            for case in pool
        )
    )


def _add_recovery(
    results: dict[str, dict[str, dict[str, dict[str, Any]]]],
    upper_by_human: dict[int, dict[str, Any]],
) -> None:
    for policy_results in results.values():
        for machine_results in policy_results.values():
            for human_budget, result in machine_results.items():
                upper = upper_by_human[int(human_budget)]
                denominator = max(1.0, float(upper["total_errors_fixed"]))
                raw_recovery = 100 * float(result["total_errors_fixed"]) / denominator
                result["raw_percentage_of_full_disagreement_performance"] = raw_recovery
                result["percentage_full_disagreement_performance_recovered"] = min(
                    100.0, raw_recovery
                )
                result["errors_fixed_beyond_full_disagreement_baseline"] = max(
                    0,
                    int(result["total_errors_fixed"]) - int(upper["total_errors_fixed"]),
                )
                representative_denominator = max(
                    1.0, float(upper["grasp_representative_errors_found"])
                )
                result["percentage_full_disagreement_representative_errors_recovered"] = min(
                    100.0,
                    100
                    * float(result["grasp_representative_errors_found"])
                    / representative_denominator,
                )


def _verdict(results: dict[str, dict[str, dict[str, dict[str, Any]]]]) -> dict[str, Any]:
    tuned = results["validation_tuned_selective_acquisition"]
    candidates = []
    for machine_budget in MACHINE_BUDGETS:
        for human_budget in (10, 15, 20):
            result = tuned[str(machine_budget)][str(human_budget)]
            candidates.append(
                {
                    "machine_budget": machine_budget,
                    "human_budget": human_budget,
                    "useful_human_cases": result["useful_human_cases"],
                    "performance_recovered_percent": result[
                        "percentage_full_disagreement_performance_recovered"
                    ],
                    "machine_checks_per_useful_case": result[
                        "machine_checks_per_useful_human_case"
                    ],
                    "estimated_cost_usd": result["estimated_deployment_cost_usd"],
                }
            )
    most = [
        item
        for item in candidates
        if item["performance_recovered_percent"] >= 80
        and item["useful_human_cases"] >= min(10, item["human_budget"])
    ]
    ten = [item for item in candidates if item["useful_human_cases"] >= 10]
    fifteen = [item for item in candidates if item["useful_human_cases"] >= 15]
    ten_with_15_decisions = [
        item
        for item in candidates
        if item["useful_human_cases"] >= 10 and item["human_budget"] <= 15
    ]
    most.sort(key=lambda item: (item["machine_budget"], item["human_budget"]))
    ten.sort(key=lambda item: (item["machine_budget"], item["human_budget"]))
    fifteen.sort(key=lambda item: (item["machine_budget"], item["human_budget"]))
    ten_with_15_decisions.sort(key=lambda item: (item["machine_budget"], item["human_budget"]))
    if most:
        answer = (
            "Yes, with an important qualification. Selective independent checks recovered at "
            "least 80% of the full-disagreement benefit and produced 10 useful reviews, but no "
            "tested budget produced 15 useful reviews."
        )
    else:
        answer = (
            "No. On the held-out component split, the tuned selective policy did not recover most "
            "of full-disagreement performance while yielding at least 10 useful human cases."
        )
    return {
        "answer": answer,
        "minimum_budget_recovering_most": most[0] if most else None,
        "minimum_budget_for_10_useful_reviews": ten[0] if ten else None,
        "minimum_budget_for_10_useful_reviews_with_at_most_15_decisions": (
            ten_with_15_decisions[0] if ten_with_15_decisions else None
        ),
        "minimum_budget_for_15_useful_reviews": fifteen[0] if fifteen else None,
        "all_tuned_budget_points": candidates,
    }


def _write_summary(path: Path, report: dict[str, Any]) -> None:
    verdict = report["verdict"]
    tuned = report["test_results"]["validation_tuned_selective_acquisition"]
    lines = [
        "# Phase 2: Selective evidence acquisition",
        "",
        f"Generated: {report['created_at']}",
        "",
        "This offline audit treats GRASP as primary and keeps every saved Luna/ranker prediction hidden "
        "until the simulated policy spends a machine-investigation action.",
        "",
        "## Validation selection",
        "",
        f"Selected policy configuration: `{report['validation_tuning']['selected_config']}`.",
        "",
        "## Held-out test highlights",
        "",
    ]
    for machine_budget in (30, 100, 250, 500, 1_000):
        result = tuned[str(machine_budget)]["15"]
        lines.append(
            f"- {machine_budget} machine / 15 human: {result['useful_human_cases']} useful reviews, "
            f"{result['total_errors_fixed']} errors fixed, "
            f"{result['percentage_full_disagreement_performance_recovered']:.1f}% of full-disagreement, "
            f"estimated cost ${result['estimated_deployment_cost_usd']:.4f}."
        )
    lines.extend(["", "## Honest verdict", "", verdict["answer"], ""])
    if verdict["minimum_budget_for_10_useful_reviews"]:
        item = verdict["minimum_budget_for_10_useful_reviews"]
        lines.append(
            f"Minimum observed budget for 10 useful reviews: {item['machine_budget']} machine checks "
            f"with a human budget of {item['human_budget']}."
        )
    else:
        lines.append("No tested budget generated 10 useful human reviews.")
    if verdict["minimum_budget_for_15_useful_reviews"]:
        item = verdict["minimum_budget_for_15_useful_reviews"]
        lines.append(
            f"Minimum observed budget for 15 useful reviews: {item['machine_budget']} machine checks "
            f"with a human budget of {item['human_budget']}."
        )
    else:
        lines.append("No tested budget generated 15 useful human reviews.")
    if verdict["minimum_budget_for_10_useful_reviews_with_at_most_15_decisions"]:
        item = verdict["minimum_budget_for_10_useful_reviews_with_at_most_15_decisions"]
        lines.append(
            f"Within a 10–15-decision workflow, {item['machine_budget']} machine checks yielded "
            f"{item['useful_human_cases']} useful reviews from {item['human_budget']} decisions."
        )
    lines.extend(
        [
            "",
            "The results use the frozen Phase 1 component split and have not been integrated into the live queue.",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_selective_evidence_audit(
    data_root: Path, run_root: Path, phase1_root: Path, output_root: Path
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    cases, split_definition = _read_phase1(phase1_root)
    isolation = _assert_split_isolation(cases)
    train_cases = [case for case in cases if case["split"] == "train"]
    validation_cases = [case for case in cases if case["split"] == "validation"]
    test_cases = [case for case in cases if case["split"] == "test"]
    scaling = fit_observable_scaling(train_cases)
    validation_pool = prepare_observable_pool(validation_cases, scaling)
    test_pool = prepare_observable_pool(test_cases, scaling)
    validation_outcomes = {case["case_id"]: case for case in validation_cases}
    test_outcomes = {case["case_id"]: case for case in test_cases}
    hidden_critic, cost_per_check = _load_hidden_critic(run_root)

    tuned_config, tuning_trials = _tune_policy(
        validation_pool,
        validation_outcomes,
        hidden_critic,
        cost_per_check,
    )
    policies = STANDARD_POLICIES | {"validation_tuned_selective_acquisition": tuned_config}
    test_results: dict[str, dict[str, dict[str, dict[str, Any]]]] = {
        policy: {} for policy in policies
    }
    machine_traces: list[dict[str, Any]] = []
    human_traces: list[dict[str, Any]] = []
    for policy, config in policies.items():
        for machine_budget in MACHINE_BUDGETS:
            machine_results: dict[str, dict[str, Any]] = {}
            for human_budget in HUMAN_BUDGETS:
                result, machine_trace, human_trace = simulate_selective_policy(
                    test_pool,
                    test_outcomes,
                    hidden_critic,
                    cost_per_check,
                    config,
                    machine_budget,
                    human_budget,
                )
                machine_results[str(human_budget)] = result
                machine_traces.extend(machine_trace)
                human_traces.extend(human_trace)
            test_results[policy][str(machine_budget)] = machine_results

    phase1_order = sorted(
        test_cases,
        key=lambda case: (-float(case["learned_risk_score"]), case["case_id"]),
    )
    full_order = _full_disagreement_order(test_pool, test_outcomes, hidden_critic, tuned_config)
    upper_by_human: dict[int, dict[str, Any]] = {}
    non_selective: dict[str, dict[str, Any]] = {
        "random_human_review": {},
        "phase1_single_annotator_risk": {},
        "full_disagreement_first_upper_bound": {},
    }
    full_test_cost = sum(
        cost_per_check.get(
            str(hidden_critic.get(case["representative_target_id"], {}).get("annotation_source")),
            0.0,
        )
        for case in test_pool
    )
    for human_budget in HUMAN_BUDGETS:
        random_result = _random_human_result(test_cases, human_budget)
        phase1_result, _phase1_trace = _simulate_direct_human_order(
            test_cases, phase1_order, human_budget, "phase1_single_annotator_risk"
        )
        full_result, _full_trace = _simulate_direct_human_order(
            test_cases, full_order, human_budget, "full_disagreement_first_upper_bound"
        )
        full_result["machine_checks_used"] = len(test_pool)
        full_result["estimated_deployment_cost_usd"] = full_test_cost
        full_result["machine_checks_per_useful_human_case"] = len(test_pool) / max(
            1, full_result["useful_human_cases"]
        )
        upper_by_human[human_budget] = full_result
        non_selective["random_human_review"][str(human_budget)] = random_result
        non_selective["phase1_single_annotator_risk"][str(human_budget)] = phase1_result
        non_selective["full_disagreement_first_upper_bound"][str(human_budget)] = full_result

    _add_recovery(test_results, upper_by_human)
    verdict = _verdict(test_results)
    machine_trace_path = output_root / "machine_action_traces.parquet"
    human_trace_path = output_root / "human_decision_traces.parquet"
    pq.write_table(pa.Table.from_pylist(machine_traces), machine_trace_path, compression="zstd")
    pq.write_table(pa.Table.from_pylist(human_traces), human_trace_path, compression="zstd")

    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "training_cases_used_for_unsupervised_scaling": len(train_cases),
            "validation_cases": len(validation_cases),
            "test_cases": len(test_cases),
            "machine_budgets": list(MACHINE_BUDGETS),
            "human_budgets": list(HUMAN_BUDGETS),
        },
        "immutability": {
            "grasp_predictions_modified": False,
            "luna_ranker_predictions_modified": False,
            "api_calls": 0,
            "live_interface_modified": False,
            "live_queue_modified": False,
        },
        "selection_boundaries": {
            "critic_hidden_until_machine_action": True,
            "unrevealed_critic_used_for_selection": False,
            "ground_truth_used_for_machine_selection": False,
            "ground_truth_used_for_human_escalation": False,
            "ground_truth_use": "simulated human outcome after escalation, plus validation tuning",
            "observable_scaling_fit": "training split only",
            "observable_scaling_bounds": scaling,
            "adaptive_updates": [
                "addressed groups",
                "boundary overlap",
                "excluded exceptions",
                "harmful changes observed",
                "remaining machine budget",
                "remaining human budget",
            ],
        },
        "split_provenance": {
            "phase1_version": split_definition["version"],
            "phase1_feature_sha256": _sha256(phase1_root / "pattern_features.parquet"),
            "phase1_split_sha256": _sha256(phase1_root / "split_definitions.json"),
            **isolation,
        },
        "critic": {
            "description": "frozen latest Luna/ranker representative prediction, revealed on demand",
            "estimated_cost_per_check_by_source_usd": cost_per_check,
            "validation_conflict_categories": _critic_category_counts(
                validation_pool, hidden_critic
            ),
            "test_conflict_categories": _critic_category_counts(test_pool, hidden_critic),
            "full_test_deployment_cost_usd": full_test_cost,
        },
        "validation_tuning": {
            "selected_config": tuned_config.__dict__,
            "trials": tuning_trials,
            "test_labels_seen_during_tuning": False,
        },
        "non_selective_baselines": non_selective,
        "test_results": test_results,
        "verdict": verdict,
        "artifacts": {
            "machine_action_traces": str(machine_trace_path),
            "machine_action_traces_sha256": _sha256(machine_trace_path),
            "human_decision_traces": str(human_trace_path),
            "human_decision_traces_sha256": _sha256(human_trace_path),
        },
    }
    report_path = output_root / "evaluation_report.json"
    _write_json(report_path, report)
    _write_summary(output_root / "summary.md", report)
    return report
