"""Phase 2.6 offline hierarchical correction compiler audit."""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_selective_evidence import (
    PolicyConfig,
    _load_hidden_critic,
    prepare_observable_pool,
    simulate_selective_policy,
)
from app.evaluation.grasp_semantic_patch_audit import (
    Patch,
    _accepts,
    _action,
    _patch_matches,
    _read_inputs,
    _refine_patch,
    _truth,
    mine_patches,
)
from app.evaluation.mammotab_offline import _sha256, _write_json

AUDIT_VERSION = "grasp-hierarchical-compiler-v1"
BUDGETS = (5, 10, 15, 20)
SEED_MACHINE_BUDGET = 250
TARGET_PROPAGATION_PRECISION = 0.95
BOOTSTRAP_REPLICATES = 500
BOOTSTRAP_SEED = 20260812
MIN_COMPILER_PATCH_PRECISION = 0.50
MAX_PATCH_PROPOSALS_PER_SEED = 8


@dataclass
class Scope:
    scope_type: str
    scope_id: str
    seed_target_id: str
    action_kind: str
    seed_action: str
    members: list[str]
    member_actions: dict[str, str]
    observable_score: float
    evidence: dict[str, Any]
    patch_id: str | None = None


def _tokens(value: str | None) -> set[str]:
    return set(str(value or "").casefold().split())


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def _context_similarity(seed: dict[str, Any], member: dict[str, Any]) -> float:
    row = _jaccard(_tokens(seed.get("row_context")), _tokens(member.get("row_context")))
    schema = float(seed.get("schema_context") == member.get("schema_context"))
    header = float(seed.get("normalized_header") == member.get("normalized_header"))
    role = float(seed.get("expected_role") == member.get("expected_role"))
    return 0.35 * row + 0.25 * schema + 0.20 * header + 0.20 * role


def _changed_members(
    members: list[dict[str, Any]], actions: dict[str, str], reviewed: set[str]
) -> list[dict[str, Any]]:
    return [
        member
        for member in members
        if member["target_id"] not in reviewed
        and actions.get(member["target_id"]) not in {None, member["grasp_uri"]}
    ]


def _semantic_scope(
    seed: dict[str, Any],
    region: list[dict[str, Any]],
    training: list[dict[str, Any]],
    patches: list[Patch],
    excluded_patch_id: str | None,
    refinement_cache: dict[tuple[str, tuple[tuple[str, str], ...]], Patch | None],
) -> Scope | None:
    candidates = []
    seed_truth = _truth(seed)
    matching = [patch for patch in patches if _patch_matches(seed, patch)]
    matching.sort(
        key=lambda patch: (
            -(patch.train_precision * patch.train_errors_fixed),
            -patch.train_precision,
            patch.patch_id,
        )
    )
    for patch in matching[:MAX_PATCH_PROPOSALS_PER_SEED]:
        proposed_seed = _action(seed, patch.action)
        if proposed_seed is None or not _accepts(seed, proposed_seed):
            continue
        current = patch
        if current.train_precision < TARGET_PROPAGATION_PRECISION:
            observable_signature = tuple(
                (field, str(seed[field]))
                for field in (
                    "mention_shape",
                    "expected_role",
                    "predicted_role",
                    "header_role",
                    "structure",
                    "ambiguity_band",
                    "grasp_is_nil",
                )
            )
            cache_key = (current.patch_id, observable_signature)
            if cache_key not in refinement_cache:
                refinement_cache[cache_key] = _refine_patch(current, seed, [(seed, True)], training)
            refined = refinement_cache[cache_key]
            if refined is None:
                continue
            current = refined
        if current.patch_id == excluded_patch_id:
            continue
        actions: dict[str, str] = {}
        members = []
        for row in region:
            if not _patch_matches(row, current):
                continue
            action = _action(row, current.action)
            if action is None or action == row["grasp_uri"]:
                continue
            actions[row["target_id"]] = action
            members.append(row)
        if not members:
            continue
        score = current.train_precision
        candidates.append(
            (
                len(members) * score,
                current.patch_id,
                Scope(
                    scope_type="semantic_patch",
                    scope_id=f"semantic:{current.patch_id}",
                    seed_target_id=seed["target_id"],
                    action_kind=current.action,
                    seed_action=seed_truth,
                    members=[row["target_id"] for row in members],
                    member_actions=actions,
                    observable_score=score,
                    evidence={
                        "conditions": list(current.conditions),
                        "training_precision": current.train_precision,
                        "training_applications": current.train_applications,
                        "training_distinct_mentions": current.train_distinct_mentions,
                        "before_rule": current.before_rule,
                        "after_rule": current.after_rule,
                    },
                    patch_id=current.patch_id,
                ),
            )
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def construct_scopes(
    seed: dict[str, Any],
    region: list[dict[str, Any]],
    training: list[dict[str, Any]],
    patches: list[Patch],
    excluded_patch_id: str | None = None,
    refinement_cache: dict[tuple[str, tuple[tuple[str, str], ...]], Patch | None] | None = None,
) -> list[Scope]:
    truth = _truth(seed)
    by_id = {row["target_id"]: row for row in region}
    scopes = [
        Scope(
            "cell_only",
            f"cell:{seed['target_id']}",
            seed["target_id"],
            "human_correction",
            truth,
            [seed["target_id"]],
            {seed["target_id"]: truth},
            1.0,
            {"reason": "selected cell only"},
        )
    ]
    current_members = [
        by_id[target_id] for target_id in seed["phase1_boundary"] if target_id in by_id
    ]
    if len(current_members) > 1:
        score = min(_context_similarity(seed, member) for member in current_members)
        scopes.append(
            Scope(
                "current_similarity",
                f"similarity:{seed['phase1_case_id']}",
                seed["target_id"],
                "propagate_seed_correction",
                truth,
                [row["target_id"] for row in current_members],
                {row["target_id"]: truth for row in current_members},
                score,
                {"phase1_boundary": True, "minimum_context_similarity": score},
            )
        )
    exact_members = [
        row
        for row in region
        if row["normalized_value"] == seed["normalized_value"]
        and row["normalized_header"] == seed["normalized_header"]
        and row["schema_context"] == seed["schema_context"]
    ]
    if len(exact_members) > 1:
        score = sum(_context_similarity(seed, member) for member in exact_members) / len(
            exact_members
        )
        scopes.append(
            Scope(
                "exact_context",
                "exact:"
                + json.dumps(
                    [
                        seed["normalized_value"],
                        seed["normalized_header"],
                        seed["schema_context"],
                    ]
                ),
                seed["target_id"],
                "propagate_seed_correction",
                truth,
                [row["target_id"] for row in exact_members],
                {row["target_id"]: truth for row in exact_members},
                score,
                {
                    "same_normalized_mention": True,
                    "same_header": True,
                    "same_schema": True,
                    "mean_context_similarity": score,
                },
            )
        )
    pattern_members = [
        row
        for row in region
        if row["normalized_value"] == seed["normalized_value"]
        and row["header_role"] == seed["header_role"]
        and row["structure"] == seed["structure"]
        and row["expected_role"] == seed["expected_role"]
    ]
    if len(pattern_members) > 1:
        score = sum(_context_similarity(seed, member) for member in pattern_members) / len(
            pattern_members
        )
        scopes.append(
            Scope(
                "recurring_contextual_pattern",
                "pattern:"
                + json.dumps(
                    [
                        seed["normalized_value"],
                        seed["header_role"],
                        seed["structure"],
                        seed["expected_role"],
                    ]
                ),
                seed["target_id"],
                "propagate_seed_correction",
                truth,
                [row["target_id"] for row in pattern_members],
                {row["target_id"]: truth for row in pattern_members},
                score,
                {
                    "same_normalized_mention": True,
                    "compatible_header_role": seed["header_role"],
                    "compatible_structure": seed["structure"],
                    "mean_context_similarity": score,
                },
            )
        )
    semantic = _semantic_scope(
        seed,
        region,
        training,
        patches,
        excluded_patch_id,
        refinement_cache if refinement_cache is not None else {},
    )
    if semantic:
        scopes.append(semantic)
    return scopes


def _scope_evaluation(scope: Scope, rows_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    changed = [
        target_id
        for target_id in scope.members
        if target_id in rows_by_id
        and scope.member_actions.get(target_id) != rows_by_id[target_id]["grasp_uri"]
    ]
    correct = [
        target_id
        for target_id in changed
        if _accepts(rows_by_id[target_id], scope.member_actions[target_id])
    ]
    fixed = [target_id for target_id in correct if not rows_by_id[target_id]["correct"]]
    harmful = [
        target_id
        for target_id in changed
        if rows_by_id[target_id]["correct"]
        and not _accepts(rows_by_id[target_id], scope.member_actions[target_id])
    ]
    return {
        "changed": len(changed),
        "correct_actions": len(correct),
        "errors_fixed": len(fixed),
        "harmful": len(harmful),
        "precision": len(correct) / len(changed) if changed else 1.0,
    }


def calibrate_thresholds(
    validation: list[dict[str, Any]],
    training: list[dict[str, Any]],
    patches: list[Patch],
    validation_seeds: list[str],
) -> dict[str, dict[str, Any]]:
    rows_by_id = {row["target_id"]: row for row in validation}
    observations: dict[str, list[tuple[Scope, dict[str, Any]]]] = defaultdict(list)
    refinement_cache: dict[tuple[str, tuple[tuple[str, str], ...]], Patch | None] = {}
    for target_id in validation_seeds:
        seed = rows_by_id.get(target_id)
        if not seed:
            continue
        for scope in construct_scopes(
            seed,
            validation,
            training,
            patches,
            refinement_cache=refinement_cache,
        ):
            if scope.scope_type == "cell_only":
                continue
            observations[scope.scope_type].append((scope, _scope_evaluation(scope, rows_by_id)))
    thresholds = {}
    for scope_type in (
        "current_similarity",
        "exact_context",
        "recurring_contextual_pattern",
        "semantic_patch",
    ):
        values = observations.get(scope_type, [])
        candidate_thresholds = sorted(
            {round(scope.observable_score, 6) for scope, _evaluation in values}
        )
        selected = None
        trials = []
        for threshold in candidate_thresholds:
            accepted = [
                (scope, evaluation)
                for scope, evaluation in values
                if scope.observable_score >= threshold
            ]
            changed = sum(evaluation["changed"] for _scope, evaluation in accepted)
            correct = sum(evaluation["correct_actions"] for _scope, evaluation in accepted)
            fixed = sum(evaluation["errors_fixed"] for _scope, evaluation in accepted)
            harmful = sum(evaluation["harmful"] for _scope, evaluation in accepted)
            precision = correct / changed if changed else 1.0
            trial = {
                "threshold": threshold,
                "accepted_scopes": len(accepted),
                "changed": changed,
                "errors_fixed": fixed,
                "harmful": harmful,
                "precision": precision,
            }
            trials.append(trial)
            if changed and precision >= TARGET_PROPAGATION_PRECISION:
                if selected is None or (fixed, changed, precision) > (
                    selected["errors_fixed"],
                    selected["changed"],
                    selected["precision"],
                ):
                    selected = trial
        thresholds[scope_type] = {
            "selected_threshold": (selected["threshold"] if selected else None),
            "validation_performance": selected,
            "candidate_scope_count": len(values),
            "target_precision": TARGET_PROPAGATION_PRECISION,
            "trials": trials,
        }
    return thresholds


def _boundary_case(
    scope: Scope,
    seed: dict[str, Any],
    rows_by_id: dict[str, dict[str, Any]],
    reviewed: set[str],
) -> dict[str, Any] | None:
    candidates = [
        rows_by_id[target_id]
        for target_id in scope.members
        if target_id in rows_by_id
        and target_id not in reviewed
        and scope.member_actions.get(target_id) != rows_by_id[target_id]["grasp_uri"]
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda row: (
            _context_similarity(seed, row),
            -float(row["ambiguity_band"] in {"missing", "high"}),
            -float(row["table_id"] != seed["table_id"]),
            -float(row["normalized_value"] != seed["normalized_value"]),
            row["target_id"],
        )
    )
    return candidates[0]


def _shared_seed_stream(
    phase_cases: list[dict[str, Any]],
    split: str,
    hidden_critic: dict[str, dict[str, Any]],
    cost_per_check: dict[str, float],
    config: PolicyConfig,
    scaling: dict[str, tuple[float, float]],
) -> tuple[list[str], list[dict[str, Any]]]:
    cases = [case for case in phase_cases if case["split"] == split]
    pool = prepare_observable_pool(cases, scaling)
    outcomes = {case["case_id"]: case for case in cases}
    _result, machine, human = simulate_selective_policy(
        pool,
        outcomes,
        hidden_critic,
        cost_per_check,
        config,
        SEED_MACHINE_BUDGET,
        max(BUDGETS),
    )
    return [row["representative_target_id"] for row in human], machine


def _metrics(
    policy: str,
    budget: int,
    reviewed: set[str],
    direct: set[str],
    propagated: dict[str, str],
    rows_by_id: dict[str, dict[str, Any]],
    followups: int,
    scopes_applied: list[Scope],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    correct_propagated = {
        target_id
        for target_id, action in propagated.items()
        if _accepts(rows_by_id[target_id], action)
    }
    propagated_fixed = {
        target_id
        for target_id in correct_propagated
        if not rows_by_id[target_id]["correct"] and target_id not in reviewed
    }
    harmful = {
        target_id
        for target_id, action in propagated.items()
        if rows_by_id[target_id]["correct"] and not _accepts(rows_by_id[target_id], action)
    }
    affected = reviewed | set(propagated)
    outcome_rows = []
    for target_id in affected:
        outcome_rows.append(
            {
                "policy": policy,
                "human_budget": budget,
                "target_id": target_id,
                "component_id": rows_by_id[target_id]["component_id"],
                "direct_fixed": int(target_id in direct),
                "propagated_fixed": int(target_id in propagated_fixed),
                "harmful": int(target_id in harmful),
            }
        )
    result = {
        "policy": policy,
        "human_budget": budget,
        "human_decisions_used": len(reviewed),
        "direct_errors_fixed": len(direct),
        "propagated_errors_fixed": len(propagated_fixed),
        "total_errors_corrected": len(direct | propagated_fixed),
        "propagation_precision": len(correct_propagated) / len(propagated) if propagated else None,
        "harmful_changes": len(harmful),
        "fixes_per_human_decision": len(direct | propagated_fixed) / max(1, len(reviewed)),
        "distinct_tables_reached": len(
            {rows_by_id[target_id]["table_id"] for target_id in affected}
        ),
        "distinct_mentions_reached": len(
            {rows_by_id[target_id]["normalized_value"] for target_id in affected}
        ),
        "propagation_coverage": len(propagated) / len(rows_by_id),
        "abstention_rate": 1 - len(propagated) / max(1, len(rows_by_id) - len(reviewed)),
        "follow_up_boundary_checks": followups,
        "seeds_reviewed": len(reviewed) - followups,
        "scopes_applied": len(scopes_applied),
        "scope_type_counts": dict(Counter(scope.scope_type for scope in scopes_applied)),
        "patch_usage": dict(Counter(scope.patch_id for scope in scopes_applied if scope.patch_id)),
    }
    return result, outcome_rows


def simulate_baseline(
    policy: str,
    region: list[dict[str, Any]],
    training: list[dict[str, Any]],
    patches: list[Patch],
    seed_stream: list[str],
    budget: int,
    scope_type: str,
    oracle: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    rows_by_id = {row["target_id"]: row for row in region}
    reviewed: set[str] = set()
    direct: set[str] = set()
    propagated: dict[str, str] = {}
    applied = []
    traces = []
    refinement_cache: dict[tuple[str, tuple[tuple[str, str], ...]], Patch | None] = {}
    for target_id in seed_stream:
        if len(reviewed) >= budget:
            break
        if target_id not in rows_by_id or target_id in reviewed or target_id in propagated:
            continue
        seed = rows_by_id[target_id]
        reviewed.add(target_id)
        if not seed["correct"]:
            direct.add(target_id)
        scopes = construct_scopes(
            seed,
            region,
            training,
            patches,
            refinement_cache=refinement_cache,
        )
        candidates = [scope for scope in scopes if scope.scope_type == scope_type]
        if oracle:
            candidates = scopes
            candidates.sort(
                key=lambda scope: (
                    _scope_evaluation(scope, rows_by_id)["errors_fixed"],
                    _scope_evaluation(scope, rows_by_id)["precision"],
                    len(scope.members),
                ),
                reverse=True,
            )
        selected = candidates[0] if candidates else scopes[0]
        for member_id, action in selected.member_actions.items():
            if member_id != target_id and member_id not in reviewed:
                if oracle and not _accepts(rows_by_id[member_id], action):
                    continue
                propagated[member_id] = action
        applied.append(selected)
        traces.append(
            {
                "policy": policy,
                "human_budget": budget,
                "decision": len(reviewed),
                "decision_role": "seed",
                "seed_target_id": target_id,
                "scope_type": selected.scope_type,
                "scope_id": selected.scope_id,
                "proposed_members": len(selected.members),
                "seed_selection_source": "shared_selective_evidence_stream",
                "ground_truth_revealed": _truth(seed),
            }
        )
    result, outcomes = _metrics(
        policy, budget, reviewed, direct, propagated, rows_by_id, 0, applied
    )
    if oracle:
        result["non_deployable"] = True
        result["oracle_privilege"] = (
            "uses held-out labels to choose the best scope and exclude harmful members"
        )
    return result, traces, outcomes


def simulate_compiler(
    policy: str,
    region: list[dict[str, Any]],
    training: list[dict[str, Any]],
    patches: list[Patch],
    seed_stream: list[str],
    thresholds: dict[str, dict[str, Any]],
    budget: int,
    allowed_scope_types: set[str],
    excluded_patch_id: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    rows_by_id = {row["target_id"]: row for row in region}
    reviewed: set[str] = set()
    direct: set[str] = set()
    propagated: dict[str, str] = {}
    applied: list[Scope] = []
    decisions = []
    boundary_searches = []
    followups = 0
    seed_index = 0
    refinement_cache: dict[tuple[str, tuple[tuple[str, str], ...]], Patch | None] = {}
    while len(reviewed) < budget and seed_index < len(seed_stream):
        target_id = seed_stream[seed_index]
        seed_index += 1
        if target_id not in rows_by_id or target_id in reviewed or target_id in propagated:
            continue
        seed = rows_by_id[target_id]
        reviewed.add(target_id)
        if not seed["correct"]:
            direct.add(target_id)
        decisions.append(
            {
                "policy": policy,
                "human_budget": budget,
                "decision": len(reviewed),
                "decision_role": "seed",
                "seed_target_id": target_id,
                "seed_selection_source": "shared_selective_evidence_stream",
                "ground_truth_revealed": _truth(seed),
                "remaining_budget": budget - len(reviewed),
            }
        )
        scopes = construct_scopes(
            seed,
            region,
            training,
            patches,
            excluded_patch_id,
            refinement_cache,
        )
        eligible = []
        for scope in scopes:
            if scope.scope_type not in allowed_scope_types:
                continue
            members = [rows_by_id[target] for target in scope.members if target in rows_by_id]
            changes = _changed_members(members, scope.member_actions, reviewed)
            boundary = _boundary_case(scope, seed, rows_by_id, reviewed)
            threshold = (
                thresholds.get(scope.scope_type, {}).get("selected_threshold")
                if scope.scope_type != "cell_only"
                else 0.0
            )
            passes = threshold is not None and scope.observable_score >= threshold
            expected = len(changes) * scope.observable_score
            boundary_searches.append(
                {
                    "policy": policy,
                    "human_budget": budget,
                    "seed_target_id": target_id,
                    "scope_type": scope.scope_type,
                    "scope_id": scope.scope_id,
                    "patch_id": scope.patch_id,
                    "observable_score": scope.observable_score,
                    "validation_threshold": threshold,
                    "passes_threshold": passes,
                    "expected_corrected_errors": expected,
                    "proposed_changes": len(changes),
                    "boundary_target_id": boundary["target_id"] if boundary else None,
                    "boundary_selection_evidence": (
                        "lowest context compatibility, then candidate ambiguity and cross-table/cross-mention diversity"
                        if boundary
                        else "no unchecked boundary member"
                    ),
                    "scope_evidence": json.dumps(scope.evidence, default=str),
                }
            )
            if passes and changes:
                eligible.append((expected, len(changes), scope.scope_id, scope, boundary))
        eligible.sort(key=lambda item: (-item[0], -item[1], item[2]))
        selected = eligible[0] if eligible else None
        if selected and selected[3].scope_type != "cell_only":
            _expected, _size, _scope_id, scope, boundary = selected
            if boundary is not None and len(reviewed) < budget:
                reviewed.add(boundary["target_id"])
                followups += 1
                if not boundary["correct"]:
                    direct.add(boundary["target_id"])
                proposed = scope.member_actions[boundary["target_id"]]
                probe_supports = _accepts(boundary, proposed)
                decisions.append(
                    {
                        "policy": policy,
                        "human_budget": budget,
                        "decision": len(reviewed),
                        "decision_role": "boundary_probe",
                        "seed_target_id": target_id,
                        "target_id": boundary["target_id"],
                        "scope_type": scope.scope_type,
                        "scope_id": scope.scope_id,
                        "proposed_action": proposed,
                        "probe_supports_scope": probe_supports,
                        "ground_truth_revealed": _truth(boundary),
                        "remaining_budget": budget - len(reviewed),
                    }
                )
                if not probe_supports:
                    selected = None
            if selected:
                for member_id, action in scope.member_actions.items():
                    if member_id not in reviewed:
                        propagated[member_id] = action
                applied.append(scope)
        # Updating reviewed and propagated IDs changes the remaining plan before
        # the next shared seed is considered; already addressed seeds are skipped.
    result, outcomes = _metrics(
        policy,
        budget,
        reviewed,
        direct,
        propagated,
        rows_by_id,
        followups,
        applied,
    )
    return result, decisions, boundary_searches, outcomes


def _bootstrap(outcomes: list[dict[str, Any]], component_universe: list[str]) -> dict[str, Any]:
    by_component: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in outcomes:
        by_component[row["component_id"]].append(row)
    rng = random.Random(BOOTSTRAP_SEED)
    totals = []
    harmful = []
    components = sorted(component_universe)
    for _replicate in range(BOOTSTRAP_REPLICATES):
        sampled = [rng.choice(components) for _ in components]
        totals.append(
            sum(
                row["direct_fixed"] + row["propagated_fixed"]
                for component in sampled
                for row in by_component.get(component, [])
            )
        )
        harmful.append(
            sum(row["harmful"] for component in sampled for row in by_component.get(component, []))
        )
    totals.sort()
    harmful.sort()
    return {
        "method": "component-cluster bootstrap",
        "replicates": BOOTSTRAP_REPLICATES,
        "total_errors_corrected_ci95": [totals[12], totals[487]],
        "harmful_changes_ci95": [harmful[12], harmful[487]],
    }


def _component_summary(
    outcomes: list[dict[str, Any]], component_universe: list[str]
) -> list[dict[str, Any]]:
    by_component: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in outcomes:
        by_component[row["component_id"]].append(row)
    return [
        {
            "component_id": component,
            "reviewed_or_changed": len(by_component.get(component, [])),
            "direct_errors_fixed": sum(
                row["direct_fixed"] for row in by_component.get(component, [])
            ),
            "propagated_errors_fixed": sum(
                row["propagated_fixed"] for row in by_component.get(component, [])
            ),
            "harmful_changes": sum(row["harmful"] for row in by_component.get(component, [])),
        }
        for component in sorted(component_universe)
    ]


def _phase25_fairness(phase25_root: Path) -> dict[str, Any]:
    report_path = phase25_root / "evaluation_report.json"
    if not report_path.exists():
        raise ValueError("Phase 2.6 requires the completed Phase 2.5 report")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    cell = report["held_out_results"]["cell_only"]["15"]
    exact = report["held_out_results"]["mention_header_schema_context"]["15"]
    semantic = report["held_out_results"]["feasible_semantic_patch_95"]["15"]
    return {
        "phase25_shared_seed_policy": False,
        "fairness_conclusion": (
            "Phase 2.5 correction units did not receive the same seed stream, so its raw 0/9/91/48 "
            "comparison is not a fair causal estimate of scope leverage. Phase 2.6 replaces it."
        ),
        "why_cell_only_fixed_zero": (
            "Cell-only ranked the Phase 1 learned-risk score and its first 15 test cells were all "
            "correct. Semantic patches separately ranked patch-compatible, high-leverage seeds, "
            "yielding 12 direct fixes. The difference is seed selection, not cell correction efficacy."
        ),
        "cell_only_15": cell,
        "semantic_patch_15": semantic,
        "exact_context_91_fix_audit": {
            "reported_total": exact["total_errors_fixed"],
            "direct": exact["direct_errors_fixed"],
            "propagated": exact["propagated_errors_fixed"],
            "precision": exact["patch_precision"],
            "harmful": exact["harmful_corrections"],
            "human_decisions": exact["human_decisions_used"],
            "decision_accounting": "one independently ranked group seed per decision; no boundary probes",
            "ground_truth_usage": (
                "seed labels were revealed after label-free ranking to supply each correction; all "
                "other held-out labels were used only afterward to score propagation"
            ),
        },
        "held_out_label_influence_audit": {
            "seed_selection": False,
            "patch_construction": False,
            "boundary_selection": False,
            "ranking": False,
            "allowed_uses": [
                "simulated correction after a selected seed decision",
                "simulated outcome after a selected boundary-probe decision",
                "final evaluation",
                "validation-only threshold derivation",
                "non-deployable oracle",
            ],
        },
    }


def _write_summary(path: Path, report: dict[str, Any]) -> None:
    test = report["regions"]["test"]["results"]
    lines = [
        "# Phase 2.6: Hierarchical correction compiler",
        "",
        report["verdict"]["summary"],
        "",
        "## Fairness correction",
        "",
        report["phase25_fairness_audit"]["fairness_conclusion"],
        "",
        "## Held-out test at 15 decisions",
        "",
    ]
    for policy in (
        "cell_only",
        "current_similarity",
        "exact_context",
        "semantic_patch",
        "hierarchical_hybrid",
        "hierarchical_hybrid_without_dominant_patch",
        "oracle_ceiling",
    ):
        result = test[policy]["15"]
        lines.append(
            f"- {policy}: {result['total_errors_corrected']} corrected; "
            f"precision {result['propagation_precision']}; harmful {result['harmful_changes']}."
        )
    lines.extend(
        [
            "",
            "## Verdict",
            "",
            f"1. Hybrid beats the fair exact baseline: "
            f"{report['verdict']['does_hybrid_reliably_outperform_exact_baseline']}.",
            f"2. Semantic patches add held-out value beyond exact patterns: "
            f"{report['verdict']['does_semantic_patching_add_beyond_exact_patterns']}.",
            f"3. Improvement is distributed across patches: "
            f"{report['verdict']['semantic_improvement_distributed_across_patches']}.",
            f"4. Cross-region propagation precision is demonstrated: "
            f"{report['verdict']['cross_region_precision_transport_demonstrated']}.",
            "5. A future interface should show the seed/correction, nested scope predicates and counts, "
            "KG/candidate evidence, boundary cases and exclusions, the validation threshold and uncertainty, "
            "and controls to remove, split, restrict, or reject the boundary.",
            "",
            "Validation is used to derive propagation thresholds; test labels are outcome-only. "
            "The hybrid abstained from propagation on test at 15 decisions, so its zero harmful changes "
            "do not establish transported propagation precision. No compatible local Wikidata relationship "
            "snapshot was available.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def run_hierarchical_compiler_audit(
    data_root: Path,
    run_root: Path,
    phase1_root: Path,
    phase2_root: Path,
    phase25_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    rows, split_definition = _read_inputs(data_root, run_root, phase1_root)
    phase_cases = pq.read_table(phase1_root / "pattern_features.parquet").to_pylist()
    target_case = {
        target_id: case for case in phase_cases for target_id in case["member_target_ids"]
    }
    for row in rows:
        row["component_id"] = target_case[row["target_id"]]["component_id"]
    training = [row for row in rows if row["split"] == "train"]
    validation = [row for row in rows if row["split"] == "validation"]
    test = [row for row in rows if row["split"] == "test"]
    patches = [
        patch
        for patch in mine_patches(training)
        if patch.train_precision >= MIN_COMPILER_PATCH_PRECISION
    ]
    phase2_report = json.loads((phase2_root / "evaluation_report.json").read_text(encoding="utf-8"))
    config = PolicyConfig(**phase2_report["validation_tuning"]["selected_config"])
    scaling = {
        key: tuple(value)
        for key, value in phase2_report["selection_boundaries"]["observable_scaling_bounds"].items()
    }
    hidden, cost_per_check = _load_hidden_critic(run_root)
    validation_seeds, validation_machine = _shared_seed_stream(
        phase_cases, "validation", hidden, cost_per_check, config, scaling
    )
    test_seeds, test_machine = _shared_seed_stream(
        phase_cases, "test", hidden, cost_per_check, config, scaling
    )
    thresholds = calibrate_thresholds(validation, training, patches, validation_seeds)
    # Define the dominant patch on the validation development region, then freeze
    # that ablation for every reported region including held-out test.
    validation_dominance, _decisions, _boundaries, _outcomes = simulate_compiler(
        "dominant_patch_selection_validation_only",
        validation,
        training,
        patches,
        validation_seeds,
        thresholds,
        max(BUDGETS),
        {
            "cell_only",
            "current_similarity",
            "exact_context",
            "recurring_contextual_pattern",
            "semantic_patch",
        },
    )
    validation_patch_usage = Counter(validation_dominance["patch_usage"])
    dominant_patch_id = (
        validation_patch_usage.most_common(1)[0][0] if validation_patch_usage else None
    )
    region_reports = {}
    all_decisions = []
    all_boundaries = []
    all_outcomes = []
    for region_name, region, seeds, machine in (
        ("validation", validation, validation_seeds, validation_machine),
        ("test", test, test_seeds, test_machine),
    ):
        results: dict[str, dict[str, Any]] = {
            policy: {}
            for policy in (
                "cell_only",
                "current_similarity",
                "exact_context",
                "semantic_patch",
                "hierarchical_hybrid",
                "hierarchical_hybrid_without_dominant_patch",
                "oracle_ceiling",
            )
        }
        region_outcomes: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for budget in BUDGETS:
            for policy, scope_type in (
                ("cell_only", "cell_only"),
                ("current_similarity", "current_similarity"),
                ("exact_context", "exact_context"),
            ):
                result, decisions, outcomes = simulate_baseline(
                    policy,
                    region,
                    training,
                    patches,
                    seeds,
                    budget,
                    scope_type,
                )
                results[policy][str(budget)] = result
                all_decisions.extend({**row, "region": region_name} for row in decisions)
                region_outcomes[(policy, budget)] = outcomes
            result, decisions, boundaries, outcomes = simulate_compiler(
                "semantic_patch",
                region,
                training,
                patches,
                seeds,
                thresholds,
                budget,
                {"cell_only", "semantic_patch"},
            )
            results["semantic_patch"][str(budget)] = result
            all_decisions.extend({**row, "region": region_name} for row in decisions)
            all_boundaries.extend({**row, "region": region_name} for row in boundaries)
            region_outcomes[("semantic_patch", budget)] = outcomes
            result, decisions, boundaries, outcomes = simulate_compiler(
                "hierarchical_hybrid",
                region,
                training,
                patches,
                seeds,
                thresholds,
                budget,
                {
                    "cell_only",
                    "current_similarity",
                    "exact_context",
                    "recurring_contextual_pattern",
                    "semantic_patch",
                },
            )
            results["hierarchical_hybrid"][str(budget)] = result
            all_decisions.extend({**row, "region": region_name} for row in decisions)
            all_boundaries.extend({**row, "region": region_name} for row in boundaries)
            region_outcomes[("hierarchical_hybrid", budget)] = outcomes
            result, decisions, outcomes = simulate_baseline(
                "oracle_ceiling",
                region,
                training,
                patches,
                seeds,
                budget,
                "cell_only",
                oracle=True,
            )
            results["oracle_ceiling"][str(budget)] = result
            all_decisions.extend({**row, "region": region_name} for row in decisions)
            region_outcomes[("oracle_ceiling", budget)] = outcomes
        exclusion = dominant_patch_id
        for budget in BUDGETS:
            result, decisions, boundaries, outcomes = simulate_compiler(
                "hierarchical_hybrid_without_dominant_patch",
                region,
                training,
                patches,
                seeds,
                thresholds,
                budget,
                {
                    "cell_only",
                    "current_similarity",
                    "exact_context",
                    "recurring_contextual_pattern",
                    "semantic_patch",
                },
                excluded_patch_id=exclusion,
            )
            results["hierarchical_hybrid_without_dominant_patch"][str(budget)] = result
            all_decisions.extend({**row, "region": region_name} for row in decisions)
            all_boundaries.extend({**row, "region": region_name} for row in boundaries)
            region_outcomes[
                (
                    "hierarchical_hybrid_without_dominant_patch",
                    budget,
                )
            ] = outcomes
        components = sorted({row["component_id"] for row in region})
        bootstrap = {
            policy: {
                str(budget): _bootstrap(region_outcomes[(policy, budget)], components)
                for budget in BUDGETS
            }
            for policy in results
        }
        component_results_at_15 = {
            policy: _component_summary(region_outcomes[(policy, 15)], components)
            for policy in results
        }
        for (_policy, _budget), outcomes in region_outcomes.items():
            all_outcomes.extend({**row, "region": region_name} for row in outcomes)
        region_reports[region_name] = {
            "target_count": len(region),
            "component_count": len(components),
            "shared_seed_stream": seeds,
            "machine_checks": len(machine),
            "results": results,
            "component_bootstrap": bootstrap,
            "component_results_at_15": component_results_at_15,
            "development_region": region_name == "validation",
        }
    test15 = region_reports["test"]["results"]
    hybrid = test15["hierarchical_hybrid"]["15"]
    exact = test15["exact_context"]["15"]
    semantic = test15["semantic_patch"]["15"]
    ablated = test15["hierarchical_hybrid_without_dominant_patch"]["15"]
    answer1 = hybrid["total_errors_corrected"] > exact["total_errors_corrected"]
    answer2 = semantic["total_errors_corrected"] > exact["total_errors_corrected"]
    distributed = (
        len(hybrid["patch_usage"]) > 1
        and ablated["total_errors_corrected"] >= 0.8 * hybrid["total_errors_corrected"]
    )
    region_precisions = {
        region: region_reports[region]["results"]["hierarchical_hybrid"]["15"][
            "propagation_precision"
        ]
        for region in ("validation", "test")
    }
    high_precision_where_applied = all(
        precision is None or precision >= TARGET_PROPAGATION_PRECISION
        for precision in region_precisions.values()
    )
    cross_region_transport = all(
        precision is not None and precision >= TARGET_PROPAGATION_PRECISION
        for precision in region_precisions.values()
    )
    verdict = {
        "summary": (
            f"At 15 decisions on held-out test, the hierarchical hybrid corrected {hybrid['total_errors_corrected']} "
            f"errors versus {exact['total_errors_corrected']} for the fair shared-seed exact-context baseline."
        ),
        "does_hybrid_reliably_outperform_exact_baseline": answer1,
        "does_hybrid_reliably_outperform_phase25_91_fix_result": False,
        "phase25_91_fix_result_is_fair_comparator": False,
        "fair_shared_seed_exact_context_at_15": exact["total_errors_corrected"],
        "does_semantic_patching_add_beyond_exact_patterns": answer2,
        "semantic_improvement_distributed_across_patches": distributed,
        "dominant_patch_id": dominant_patch_id,
        "hybrid_without_dominant_patch_at_15": ablated["total_errors_corrected"],
        "observed_precision_meets_target_where_propagation_was_applied": (
            high_precision_where_applied
        ),
        "cross_region_precision_transport_demonstrated": cross_region_transport,
        "cross_region_precision_note": (
            "Validation propagation was precise, but the hybrid made no propagated test changes "
            "at 15 decisions; abstention is safe but does not demonstrate transport."
        ),
        "interface_evidence_recommendation": [
            "seed mention, GRASP prediction, and revealed human correction",
            "four nested scope previews with target/table counts",
            "exact mention, header, schema, and context predicates",
            "semantic-patch before/after DSL and training support",
            "cached candidate labels, aliases, descriptions, ranks, margins, and role evidence",
            "most informative included boundary case and excluded counterexamples",
            "validation-derived threshold, expected benefit, abstention reason, and uncertainty",
            "controls to choose cell/exact/pattern/semantic scope, remove members, split, or reject",
        ],
    }
    decision_path = output_root / "decision_traces.parquet"
    boundary_path = output_root / "scope_boundary_traces.parquet"
    outcome_path = output_root / "component_outcomes.parquet"

    def write_union(rows_to_write: list[dict[str, Any]], path: Path) -> None:
        columns = sorted({key for row in rows_to_write for key in row})
        pq.write_table(
            pa.Table.from_pylist(
                [{column: row.get(column) for column in columns} for row in rows_to_write]
            ),
            path,
            compression="zstd",
        )

    write_union(all_decisions, decision_path)
    write_union(all_boundaries, boundary_path)
    write_union(all_outcomes, outcome_path)
    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "budgets": list(BUDGETS),
            "seed_machine_budget": SEED_MACHINE_BUDGET,
            "propagation_precision_target": TARGET_PROPAGATION_PRECISION,
            "minimum_patch_proposal_training_precision": MIN_COMPILER_PATCH_PRECISION,
            "maximum_matching_patch_proposals_per_seed": MAX_PATCH_PROPOSALS_PER_SEED,
        },
        "immutability": {
            "predictions_modified": False,
            "api_routes_modified": False,
            "live_queue_modified": False,
            "interface_modified": False,
            "paid_model_calls": 0,
        },
        "phase25_fairness_audit": _phase25_fairness(phase25_root),
        "shared_seed_policy": {
            "name": "Phase 2 validation-tuned selective-evidence acquisition",
            "configuration": asdict(config),
            "same_order_supplied_to_all_methods": True,
            "held_out_labels_used": False,
            "critic_revealed_only_after_machine_action": True,
        },
        "ground_truth_isolation": {
            "seed_selection": "none",
            "scope_construction": "only the already revealed seed correction",
            "patch_construction": "training labels only",
            "boundary_selection": "none",
            "scope_ranking": "none; validation labels derive fixed thresholds",
            "follow_up": "the selected boundary label becomes visible as a simulated human decision",
            "evaluation": "all region labels after actions are frozen",
            "oracle": "all held-out labels; non-deployable",
        },
        "kg_resource_audit": {
            "compatible_local_wikidata_relationship_snapshot": False,
            "download_performed": False,
            "available_label_free_evidence": [
                "candidate labels",
                "candidate aliases",
                "candidate descriptions",
                "rank and score margin",
                "description-inferred coarse roles",
            ],
            "unavailable_relationships": [
                "instance of (P31)",
                "subclass of (P279)",
                "occupation (P106)",
                "country (P17)",
                "part of (P361)",
            ],
        },
        "validation_derived_thresholds": thresholds,
        "split_provenance": {
            "phase1_version": split_definition["version"],
            "phase1_split_sha256": _sha256(phase1_root / "split_definitions.json"),
        },
        "regions": region_reports,
        "dominant_patch_ablation": {
            "dominant_patch_id": dominant_patch_id,
            "selection": (
                "most frequently applied semantic patch at budget 20 on the validation "
                "development region; frozen before held-out test evaluation"
            ),
        },
        "verdict": verdict,
        "artifacts": {
            "decision_traces": str(decision_path),
            "scope_boundary_traces": str(boundary_path),
            "component_outcomes": str(outcome_path),
        },
    }
    _write_json(output_root / "evaluation_report.json", report)
    _write_summary(output_root / "summary.md", report)
    return report
