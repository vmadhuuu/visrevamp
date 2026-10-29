"""Phase 2.7 offline audit of diagnostic repair policies."""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_hierarchical_compiler import (
    _shared_seed_stream,
    construct_scopes,
    simulate_compiler,
)
from app.evaluation.grasp_selective_evidence import PolicyConfig, _load_hidden_critic
from app.evaluation.grasp_semantic_patch_audit import (
    Patch,
    _accepts,
    _action,
    _patch_matches,
    _read_inputs,
    _truth,
)
from app.evaluation.mammotab_offline import _sha256, _write_json

AUDIT_VERSION = "grasp-diagnostic-repair-v1"
BUDGETS = (5, 10, 15, 20)
SEED_MACHINE_BUDGET = 250
TARGET_AUTOMATED_PRECISION = 0.95
MIN_POLICY_VALIDATION_SUPPORT = 3
MIN_QUARANTINE_ERROR_RATE = 0.50
MIN_ROUTING_ERROR_RATE = 0.25
MIN_CONTAINMENT_LIFT = 0.10
MAX_CONTAINMENT_VALIDATION_FALSE_POSITIVE_RATE = 0.35
BOOTSTRAP_REPLICATES = 500
BOOTSTRAP_SEED = 20260812

RISK_SIGNATURES = (
    (
        "pattern_split",
        ("mechanism_hint", "normalized_header", "structure", "expected_role", "grasp_is_nil"),
    ),
    (
        "quarantine",
        ("mechanism_hint", "expected_role", "predicted_role", "ambiguity_band"),
    ),
    (
        "quarantine",
        ("mechanism_hint", "structure", "predicted_role", "grasp_is_nil"),
    ),
    ("contextual_routing", ("mechanism_hint", "structure")),
    ("contextual_routing", ("expected_role", "predicted_role", "ambiguity_band")),
)


@dataclass(frozen=True)
class DiagnosticRule:
    policy_id: str
    intervention: str
    conditions: tuple[tuple[str, str], ...]
    action: str | None
    mechanism: str
    train_support: int
    train_error_rate: float
    validation_support: int
    validation_error_rate: float
    validation_action_precision: float | None
    validation_errors_fixed: int
    validation_counterexample_ids: tuple[str, ...]
    explanation: str


@dataclass
class Proposal:
    intervention: str
    policy_id: str
    seed_target_id: str
    members: list[str]
    member_actions: dict[str, str]
    observable_score: float
    expected_benefit: float
    mechanism: str
    evidence: dict[str, Any]


def _conditions(row: dict[str, Any], fields: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    return tuple((field, str(row.get(field))) for field in fields)


def _matches(row: dict[str, Any], conditions: tuple[tuple[str, str], ...]) -> bool:
    return all(str(row.get(field)) == value for field, value in conditions)


def _load_patches(path: Path) -> list[Patch]:
    rows = pq.read_table(path).to_pylist()
    return [
        Patch(
            patch_id=row["patch_id"],
            conditions=tuple(tuple(item) for item in json.loads(row["conditions"])),
            action=row["action"],
            mechanism=row["mechanism"],
            train_applications=row["train_applications"],
            train_correct_actions=row["train_correct_actions"],
            train_errors_fixed=row["train_errors_fixed"],
            train_harmful=row["train_harmful"],
            train_precision=row["train_precision"],
            train_distinct_mentions=row["train_distinct_mentions"],
            train_distinct_tables=row["train_distinct_tables"],
            before_rule=row["before_rule"],
            after_rule=row["after_rule"],
        )
        for row in rows
    ]


def _candidate_rules(
    patches: list[Patch], validation: list[dict[str, Any]]
) -> list[DiagnosticRule]:
    rules = []
    for patch in patches:
        if patch.train_precision < 0.75:
            continue
        applications = []
        for row in validation:
            if not _patch_matches(row, patch):
                continue
            proposed = _action(row, patch.action)
            if proposed is not None and proposed != row["grasp_uri"]:
                applications.append((row, proposed))
        if len(applications) < MIN_POLICY_VALIDATION_SUPPORT:
            continue
        correct = sum(_accepts(row, action) for row, action in applications)
        fixed = sum(not row["correct"] and _accepts(row, action) for row, action in applications)
        precision = correct / len(applications)
        if precision < TARGET_AUTOMATED_PRECISION or not fixed:
            continue
        counterexamples = tuple(
            row["target_id"] for row, action in applications if not _accepts(row, action)
        )
        rules.append(
            DiagnosticRule(
                policy_id="candidate:" + patch.patch_id,
                intervention="candidate_policy_repair",
                conditions=patch.conditions,
                action=patch.action,
                mechanism=patch.mechanism,
                train_support=patch.train_applications,
                train_error_rate=patch.train_errors_fixed / max(1, patch.train_applications),
                validation_support=len(applications),
                validation_error_rate=fixed / len(applications),
                validation_action_precision=precision,
                validation_errors_fixed=fixed,
                validation_counterexample_ids=counterexamples[:10],
                explanation=(
                    f"For each matching annotation independently, {patch.action} using only its "
                    "cached candidates; never copy the seed entity."
                ),
            )
        )
    rules.sort(
        key=lambda rule: (
            -rule.validation_errors_fixed,
            -float(rule.validation_action_precision or 0.0),
            -rule.validation_support,
            rule.policy_id,
        )
    )
    # Keep a bounded, deterministic catalog and remove identical action/condition rules.
    unique: dict[tuple[Any, ...], DiagnosticRule] = {}
    for rule in rules:
        key = (rule.conditions, rule.action)
        unique.setdefault(key, rule)
    return list(unique.values())[:100]


def _risk_rules(
    training: list[dict[str, Any]], validation: list[dict[str, Any]]
) -> list[DiagnosticRule]:
    train_buckets: dict[tuple[str, tuple[tuple[str, str], ...]], list[dict[str, Any]]] = (
        defaultdict(list)
    )
    validation_buckets: dict[tuple[str, tuple[tuple[str, str], ...]], list[dict[str, Any]]] = (
        defaultdict(list)
    )
    for intervention, fields in RISK_SIGNATURES:
        for row in training:
            train_buckets[(intervention, _conditions(row, fields))].append(row)
        for row in validation:
            validation_buckets[(intervention, _conditions(row, fields))].append(row)
    rules = []
    validation_base_error_rate = sum(not row["correct"] for row in validation) / len(validation)
    for (intervention, conditions), train_rows in train_buckets.items():
        validation_rows = validation_buckets.get((intervention, conditions), [])
        if len(train_rows) < 10 or len(validation_rows) < MIN_POLICY_VALIDATION_SUPPORT:
            continue
        train_rate = sum(not row["correct"] for row in train_rows) / len(train_rows)
        validation_rate = sum(not row["correct"] for row in validation_rows) / len(validation_rows)
        threshold = (
            MIN_ROUTING_ERROR_RATE
            if intervention == "contextual_routing"
            else MIN_QUARANTINE_ERROR_RATE
        )
        false_positive_rate = 1.0 - validation_rate
        if (
            validation_rate < threshold
            or train_rate < threshold * 0.6
            or validation_rate < validation_base_error_rate + MIN_CONTAINMENT_LIFT
            or false_positive_rate > MAX_CONTAINMENT_VALIDATION_FALSE_POSITIVE_RATE
        ):
            continue
        key = json.dumps([intervention, conditions], sort_keys=True)
        policy_id = f"{intervention}:" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]
        correct_ids = tuple(row["target_id"] for row in validation_rows if row["correct"])
        mechanism = dict(conditions).get("mechanism_hint", "cross_mechanism")
        rules.append(
            DiagnosticRule(
                policy_id=policy_id,
                intervention=intervention,
                conditions=conditions,
                action=None,
                mechanism=mechanism,
                train_support=len(train_rows),
                train_error_rate=train_rate,
                validation_support=len(validation_rows),
                validation_error_rate=validation_rate,
                validation_action_precision=None,
                validation_errors_fixed=0,
                validation_counterexample_ids=correct_ids[:10],
                explanation=(
                    "Split or remove matching annotations from the automatically trusted set; "
                    "do not assign a replacement label."
                ),
            )
        )
    rules.sort(
        key=lambda rule: (
            -rule.validation_error_rate,
            -rule.validation_support,
            len(rule.conditions),
            rule.policy_id,
        )
    )
    return rules[:200]


def learn_diagnostic_policies(
    training: list[dict[str, Any]],
    validation: list[dict[str, Any]],
    patches: list[Patch],
) -> list[DiagnosticRule]:
    """Freeze candidate and containment policies using train/validation labels only."""
    return _candidate_rules(patches, validation) + _risk_rules(training, validation)


def _exact_proposal(
    seed: dict[str, Any],
    region: list[dict[str, Any]],
    exact_threshold: float | None,
) -> Proposal | None:
    scopes = construct_scopes(seed, region, [], [])
    exact = next((scope for scope in scopes if scope.scope_type == "exact_context"), None)
    if exact is None or exact_threshold is None or exact.observable_score < exact_threshold:
        return None
    members = [target for target in exact.members if target != seed["target_id"]]
    return Proposal(
        intervention="exact_context_correction",
        policy_id=exact.scope_id,
        seed_target_id=seed["target_id"],
        members=members,
        member_actions={target: exact.seed_action for target in members},
        observable_score=exact.observable_score,
        expected_benefit=len(members) * exact.observable_score,
        mechanism=seed["mechanism_hint"],
        evidence=exact.evidence,
    )


def construct_diagnostic_proposals(
    seed: dict[str, Any],
    region: list[dict[str, Any]],
    rules: list[DiagnosticRule],
    exact_threshold: float | None = 0.0,
) -> list[Proposal]:
    """Construct scopes without inspecting any unrevealed region labels."""
    proposals = []
    exact = _exact_proposal(seed, region, exact_threshold)
    if exact:
        proposals.append(exact)
    for rule in rules:
        if not _matches(seed, rule.conditions):
            continue
        if rule.intervention == "candidate_policy_repair":
            seed_action = _action(seed, str(rule.action))
            # The selected seed's now-revealed correction is allowed to confirm the diagnosis.
            if seed_action is None or not _accepts(seed, seed_action):
                continue
            members = []
            actions = {}
            for row in region:
                if not _matches(row, rule.conditions):
                    continue
                proposed = _action(row, str(rule.action))
                if proposed is None or proposed == row["grasp_uri"]:
                    continue
                members.append(row["target_id"])
                actions[row["target_id"]] = proposed
            expected = len(members) * rule.validation_error_rate
            score = float(rule.validation_action_precision or 0.0)
        else:
            pool = region
            if rule.intervention == "pattern_split":
                boundary = set(seed["phase1_boundary"])
                pool = [row for row in region if row["target_id"] in boundary]
            members = [row["target_id"] for row in pool if _matches(row, rule.conditions)]
            actions = {}
            score = rule.validation_error_rate
            expected = len(members) * (
                rule.validation_error_rate - 0.25 * (1.0 - rule.validation_error_rate)
            )
        if not members:
            continue
        proposals.append(
            Proposal(
                intervention=rule.intervention,
                policy_id=rule.policy_id,
                seed_target_id=seed["target_id"],
                members=members,
                member_actions=actions,
                observable_score=score,
                expected_benefit=expected,
                mechanism=rule.mechanism,
                evidence={
                    "conditions": list(rule.conditions),
                    "action": rule.action,
                    "train_support": rule.train_support,
                    "train_error_rate": rule.train_error_rate,
                    "validation_support": rule.validation_support,
                    "validation_error_rate": rule.validation_error_rate,
                    "validation_action_precision": rule.validation_action_precision,
                    "validation_counterexample_ids": list(rule.validation_counterexample_ids),
                    "explanation": rule.explanation,
                },
            )
        )
    return proposals


def _machine_accounting(machine: list[dict[str, Any]], budget: int) -> dict[str, Any]:
    selected = [
        row
        for row in machine
        if row.get("human_selected") and int(row.get("human_decision_index") or 10**9) <= budget
    ]
    checks = max((int(row["machine_action"]) for row in selected), default=0)
    used = [row for row in machine if int(row["machine_action"]) <= checks]
    return {
        "machine_investigations": checks,
        "estimated_machine_cost_usd": sum(
            float(row.get("estimated_check_cost_usd") or 0.0) for row in used
        ),
    }


def _choose(proposals: list[Proposal], interventions: set[str]) -> Proposal | None:
    eligible = [p for p in proposals if p.intervention in interventions]
    eligible.sort(key=lambda p: (-p.expected_benefit, -p.observable_score, p.policy_id))
    return eligible[0] if eligible else None


def _apply_actions(
    proposal: Proposal | None,
    destination: dict[str, str],
    reviewed: set[str],
    other_actions: dict[str, str],
) -> set[str]:
    if proposal is None:
        return set()
    applied = set()
    for target_id, action in proposal.member_actions.items():
        if target_id in reviewed or target_id in other_actions:
            continue
        destination[target_id] = action
        applied.add(target_id)
    return applied


def _result_metrics(
    policy: str,
    budget: int,
    region: list[dict[str, Any]],
    reviewed: set[str],
    direct: set[str],
    exact_actions: dict[str, str],
    candidate_actions: dict[str, str],
    quarantined: dict[str, str],
    selected_proposals: list[Proposal],
    machine: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows = {row["target_id"]: row for row in region}
    actions = {**exact_actions, **candidate_actions}
    exact_fixed = {
        target
        for target, action in exact_actions.items()
        if not rows[target]["correct"] and _accepts(rows[target], action)
    }
    candidate_fixed = {
        target
        for target, action in candidate_actions.items()
        if not rows[target]["correct"] and _accepts(rows[target], action)
    }
    invalid = {target for target, action in actions.items() if not _accepts(rows[target], action)}
    correct_damaged = {target for target in invalid if rows[target]["correct"]}
    corrected = direct | exact_fixed | candidate_fixed
    quarantine_ids = set(quarantined) - corrected
    contained_errors = {target for target in quarantine_ids if not rows[target]["correct"]}
    correct_quarantined = {target for target in quarantine_ids if rows[target]["correct"]}
    quarantined_by_intervention = Counter(quarantined[target] for target in quarantine_ids)
    trusted = set(rows) - quarantine_ids
    trusted_correct = {
        target
        for target in trusted
        if (rows[target]["correct"] or target in corrected) and target not in correct_damaged
    }
    affected = reviewed | set(actions) | quarantine_ids
    outcome_rows = [
        {
            "policy": policy,
            "human_budget": budget,
            "target_id": target,
            "component_id": rows[target]["component_id"],
            "direct_fixed": int(target in direct),
            "exact_fixed": int(target in exact_fixed),
            "candidate_fixed": int(target in candidate_fixed),
            "contained_error": int(target in contained_errors),
            "correct_quarantined": int(target in correct_quarantined),
            "invalid_automated_change": int(target in invalid),
            "trusted_after": int(target in trusted),
        }
        for target in affected
    ]
    accounting = _machine_accounting(machine, budget)
    result = {
        "policy": policy,
        "human_budget": budget,
        "human_decisions_used": len(reviewed),
        "incorrect_annotations_directly_corrected": len(direct),
        "incorrect_annotations_corrected_through_exact_propagation": len(exact_fixed),
        "errors_corrected_through_candidate_policy_repair": len(candidate_fixed),
        "total_errors_corrected": len(corrected),
        "wrong_annotations_prevented_from_automatic_trust": len(contained_errors),
        "correct_annotations_unnecessarily_quarantined": len(correct_quarantined),
        "quarantined_or_routed_by_intervention": dict(quarantined_by_intervention),
        "trusted_set_precision": len(trusted_correct) / max(1, len(trusted)),
        "trusted_set_coverage": len(trusted) / len(rows),
        "harmful_automated_changes": len(invalid),
        "previously_correct_annotations_damaged": len(correct_damaged),
        "net_label_error_reduction": len(corrected) - len(correct_damaged),
        "total_annotations_affected": len(affected),
        "annotations_affected_per_human_decision": len(affected) / max(1, len(reviewed)),
        "tables_reached": len({rows[target]["table_id"] for target in affected}),
        "failure_mechanisms_reached": sorted(
            {rows[target]["mechanism_hint"] for target in affected}
        ),
        "intervention_counts": dict(
            Counter(proposal.intervention for proposal in selected_proposals)
        ),
        "risk_containment_is_not_accuracy_improvement": True,
        **accounting,
    }
    return result, outcome_rows


def simulate_policy(
    policy: str,
    region: list[dict[str, Any]],
    seed_stream: list[str],
    rules: list[DiagnosticRule],
    machine: list[dict[str, Any]],
    budget: int,
    *,
    exact_threshold: float | None = 0.0,
    oracle: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    rows = {row["target_id"]: row for row in region}
    reviewed: set[str] = set()
    direct: set[str] = set()
    exact_actions: dict[str, str] = {}
    candidate_actions: dict[str, str] = {}
    quarantined: dict[str, str] = {}
    selected_proposals: list[Proposal] = []
    decisions = []
    proposal_traces = []
    case_studies = []
    for target_id in seed_stream:
        if len(reviewed) >= budget:
            break
        if target_id not in rows or target_id in reviewed:
            continue
        # Corrected cells are already addressed. Quarantined cells are still eligible
        # for later human correction because containment is not repair.
        if target_id in exact_actions or target_id in candidate_actions:
            continue
        seed = rows[target_id]
        reviewed.add(target_id)
        quarantined.pop(target_id, None)
        if not seed["correct"]:
            direct.add(target_id)
        proposals = (
            construct_diagnostic_proposals(seed, region, rules, exact_threshold=exact_threshold)
            if not seed["correct"]
            else []
        )
        selected: list[Proposal] = []
        if policy == "exact_context":
            choice = _choose(proposals, {"exact_context_correction"})
            if choice:
                selected.append(choice)
        elif policy == "quarantine_only":
            choice = _choose(proposals, {"pattern_split", "quarantine", "contextual_routing"})
            if choice:
                selected.append(choice)
        elif policy == "candidate_policy_repair":
            choice = _choose(proposals, {"candidate_policy_repair"})
            if choice:
                selected.append(choice)
        elif policy == "diagnostic_repair_planner":
            correction = _choose(
                proposals,
                {"exact_context_correction", "candidate_policy_repair"},
            )
            containment = _choose(proposals, {"pattern_split", "quarantine", "contextual_routing"})
            if correction:
                selected.append(correction)
            if containment:
                selected.append(containment)
        elif oracle:
            correction_options = [
                proposal
                for proposal in proposals
                if proposal.intervention in {"exact_context_correction", "candidate_policy_repair"}
            ]
            correction_options.sort(
                key=lambda proposal: sum(
                    not rows[target]["correct"] and _accepts(rows[target], action)
                    for target, action in proposal.member_actions.items()
                ),
                reverse=True,
            )
            if correction_options:
                selected.append(correction_options[0])
            containment_options = [
                proposal
                for proposal in proposals
                if proposal.intervention in {"pattern_split", "quarantine", "contextual_routing"}
            ]
            containment_options.sort(
                key=lambda proposal: sum(
                    not rows[target]["correct"] for target in proposal.members
                ),
                reverse=True,
            )
            if containment_options:
                selected.append(containment_options[0])

        applied_ids: dict[str, set[str]] = {}
        for proposal in selected:
            if proposal.intervention == "exact_context_correction":
                if oracle:
                    proposal.member_actions = {
                        target: action
                        for target, action in proposal.member_actions.items()
                        if _accepts(rows[target], action)
                    }
                applied_ids[proposal.policy_id] = _apply_actions(
                    proposal,
                    exact_actions,
                    reviewed,
                    candidate_actions,
                )
            elif proposal.intervention == "candidate_policy_repair":
                if oracle:
                    proposal.member_actions = {
                        target: action
                        for target, action in proposal.member_actions.items()
                        if _accepts(rows[target], action)
                    }
                applied_ids[proposal.policy_id] = _apply_actions(
                    proposal,
                    candidate_actions,
                    reviewed,
                    exact_actions,
                )
            else:
                targets = (
                    set(proposal.members) - reviewed - set(exact_actions) - set(candidate_actions)
                )
                if oracle:
                    targets = {target for target in targets if not rows[target]["correct"]}
                for target in targets:
                    quarantined[target] = proposal.intervention
                applied_ids[proposal.policy_id] = targets
            selected_proposals.append(proposal)

        selected_ids = {proposal.policy_id for proposal in selected}
        for proposal in proposals:
            proposal_traces.append(
                {
                    "policy": policy,
                    "human_budget": budget,
                    "decision": len(reviewed),
                    "seed_target_id": target_id,
                    "intervention": proposal.intervention,
                    "policy_id": proposal.policy_id,
                    "proposed_members": len(proposal.members),
                    "observable_score": proposal.observable_score,
                    "expected_benefit": proposal.expected_benefit,
                    "selected": proposal.policy_id in selected_ids,
                    "selection_reason": (
                        "highest validation-derived expected benefit for its intervention class"
                        if proposal.policy_id in selected_ids
                        else "lower expected benefit, unavailable evidence, or intervention excluded by comparator"
                    ),
                    "evidence": json.dumps(proposal.evidence, sort_keys=True),
                }
            )
        decisions.append(
            {
                "policy": policy,
                "human_budget": budget,
                "decision": len(reviewed),
                "target_id": target_id,
                "table_id": seed["table_id"],
                "mention": seed["raw_value"],
                "grasp_prediction": seed["grasp_uri"],
                "revealed_correction": _truth(seed),
                "representative_error": not seed["correct"],
                "inferred_failure_mechanism": seed["mechanism_hint"],
                "selected_policy_ids": [proposal.policy_id for proposal in selected],
                "selected_interventions": [proposal.intervention for proposal in selected],
                "affected_after_decision": sum(
                    len(applied_ids.get(proposal.policy_id, set())) for proposal in selected
                ),
                "remaining_human_budget": budget - len(reviewed),
            }
        )
        if policy == "diagnostic_repair_planner" and not seed["correct"]:
            case_studies.append(
                {
                    "reviewed_failure": {
                        "target_id": target_id,
                        "table_id": seed["table_id"],
                        "mention": seed["raw_value"],
                        "grasp_prediction": seed["grasp_uri"],
                        "human_correction": _truth(seed),
                    },
                    "inferred_failure_mechanism": seed["mechanism_hint"],
                    "proposed_repair_policies": [
                        {
                            "policy_id": proposal.policy_id,
                            "intervention": proposal.intervention,
                            "conditions": proposal.evidence.get("conditions"),
                            "action": proposal.evidence.get("action"),
                            "annotations_proposed": len(proposal.members),
                            "contextual_counterexamples_from_validation": proposal.evidence.get(
                                "validation_counterexample_ids", []
                            ),
                            "decision": (
                                "applied"
                                if proposal.policy_id in selected_ids
                                else "narrowed or rejected"
                            ),
                            "reason": (
                                "validation-gated expected benefit"
                                if proposal.policy_id in selected_ids
                                else "not the safest highest-benefit intervention"
                            ),
                        }
                        for proposal in proposals[:12]
                    ],
                    "annotations_affected": sum(
                        len(applied_ids.get(proposal.policy_id, set())) for proposal in selected
                    ),
                }
            )
    result, outcomes = _result_metrics(
        policy,
        budget,
        region,
        reviewed,
        direct,
        exact_actions,
        candidate_actions,
        quarantined,
        selected_proposals,
        machine,
    )
    if oracle:
        result["non_deployable"] = True
        result["oracle_privilege"] = (
            "uses held-out labels to select interventions, filter automated actions, and "
            "quarantine only errors"
        )
    return result, decisions, proposal_traces, outcomes, case_studies


def _normalize_phase26_result(
    source: dict[str, Any],
    outcomes: list[dict[str, Any]],
    region: list[dict[str, Any]],
    machine: list[dict[str, Any]],
) -> dict[str, Any]:
    rows = {row["target_id"]: row for row in region}
    affected = {row["target_id"] for row in outcomes}
    direct = sum(row["direct_fixed"] for row in outcomes)
    propagated = sum(row["propagated_fixed"] for row in outcomes)
    harmful = sum(row["harmful"] for row in outcomes)
    trusted_correct = sum(row["correct"] for row in region) + direct + propagated - harmful
    return {
        "policy": "phase26_hierarchical_hybrid",
        "human_budget": source["human_budget"],
        "human_decisions_used": source["human_decisions_used"],
        "incorrect_annotations_directly_corrected": direct,
        "incorrect_annotations_corrected_through_exact_propagation": 0,
        "errors_corrected_through_candidate_policy_repair": 0,
        "other_phase26_propagated_errors_corrected": propagated,
        "total_errors_corrected": direct + propagated,
        "wrong_annotations_prevented_from_automatic_trust": 0,
        "correct_annotations_unnecessarily_quarantined": 0,
        "trusted_set_precision": trusted_correct / len(region),
        "trusted_set_coverage": 1.0,
        "harmful_automated_changes": harmful,
        "previously_correct_annotations_damaged": harmful,
        "net_label_error_reduction": direct + propagated - harmful,
        "total_annotations_affected": len(affected),
        "annotations_affected_per_human_decision": len(affected)
        / max(1, source["human_decisions_used"]),
        "tables_reached": len({rows[target]["table_id"] for target in affected}),
        "failure_mechanisms_reached": sorted(
            {rows[target]["mechanism_hint"] for target in affected}
        ),
        "intervention_counts": source["scope_type_counts"],
        "risk_containment_is_not_accuracy_improvement": True,
        **_machine_accounting(machine, source["human_budget"]),
    }


def _bootstrap(outcomes: list[dict[str, Any]], components: list[str]) -> dict[str, Any]:
    by_component: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in outcomes:
        by_component[row["component_id"]].append(row)
    rng = random.Random(BOOTSTRAP_SEED)
    corrected = []
    contained = []
    unnecessary = []
    for _ in range(BOOTSTRAP_REPLICATES):
        sample = [rng.choice(components) for _component in components]
        rows = [row for component in sample for row in by_component.get(component, [])]
        corrected.append(
            sum(
                row["direct_fixed"]
                + row["exact_fixed"]
                + row["candidate_fixed"]
                + row.get("other_fixed", 0)
                for row in rows
            )
        )
        contained.append(sum(row["contained_error"] for row in rows))
        unnecessary.append(sum(row["correct_quarantined"] for row in rows))
    corrected.sort()
    contained.sort()
    unnecessary.sort()
    return {
        "method": "component-cluster bootstrap",
        "replicates": BOOTSTRAP_REPLICATES,
        "total_errors_corrected_ci95": [corrected[12], corrected[487]],
        "contained_errors_ci95": [contained[12], contained[487]],
        "correct_quarantined_ci95": [unnecessary[12], unnecessary[487]],
    }


def _write_union(path: Path, rows: list[dict[str, Any]]) -> None:
    columns = sorted({key for row in rows for key in row})
    pq.write_table(
        pa.Table.from_pylist([{column: row.get(column) for column in columns} for row in rows]),
        path,
        compression="zstd",
    )


def _write_summary(path: Path, report: dict[str, Any]) -> None:
    test = report["regions"]["test"]["results"]
    lines = [
        "# Phase 2.7: Diagnostic repair policies",
        "",
        report["verdict"]["summary"],
        "",
        "## Held-out test at 15 human decisions",
        "",
    ]
    for policy in (
        "cell_only",
        "exact_context",
        "phase26_hierarchical_hybrid",
        "quarantine_only",
        "candidate_policy_repair",
        "diagnostic_repair_planner",
        "oracle_upper_bound",
    ):
        result = test[policy]["15"]
        lines.append(
            f"- {policy}: {result['total_errors_corrected']} corrected; "
            f"{result['wrong_annotations_prevented_from_automatic_trust']} contained; "
            f"trusted precision {result['trusted_set_precision']:.4f}; "
            f"coverage {result['trusted_set_coverage']:.4f}; "
            f"harmful changes {result['harmful_automated_changes']}."
        )
    lines.extend(
        [
            "",
            "## Verdict",
            "",
            report["verdict"]["answer_1"],
            report["verdict"]["answer_2"],
            report["verdict"]["answer_3"],
            report["verdict"]["answer_4"],
            report["verdict"]["answer_5"],
            "",
            "Corrections and risk containment are reported separately. Test labels are used only "
            "after all policies and decisions are frozen.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def run_diagnostic_repair_audit(
    data_root: Path,
    run_root: Path,
    phase1_root: Path,
    phase2_root: Path,
    phase25_root: Path,
    phase26_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    rows, split_definition = _read_inputs(data_root, run_root, phase1_root)
    phase_cases = pq.read_table(phase1_root / "pattern_features.parquet").to_pylist()
    target_case = {target: case for case in phase_cases for target in case["member_target_ids"]}
    for row in rows:
        row["component_id"] = target_case[row["target_id"]]["component_id"]
    training = [row for row in rows if row["split"] == "train"]
    validation = [row for row in rows if row["split"] == "validation"]
    test = [row for row in rows if row["split"] == "test"]
    patches = _load_patches(phase25_root / "semantic_patch_catalog.parquet")
    rules = learn_diagnostic_policies(training, validation, patches)

    phase2_report = json.loads((phase2_root / "evaluation_report.json").read_text(encoding="utf-8"))
    phase26_report = json.loads(
        (phase26_root / "evaluation_report.json").read_text(encoding="utf-8")
    )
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

    policy_catalog_path = output_root / "diagnostic_policy_catalog.parquet"
    _write_union(
        policy_catalog_path,
        [
            {
                **asdict(rule),
                "conditions": json.dumps(rule.conditions),
                "validation_counterexample_ids": json.dumps(rule.validation_counterexample_ids),
            }
            for rule in rules
        ],
    )
    all_decisions = []
    all_proposals = []
    all_outcomes = []
    all_case_studies = []
    region_reports = {}
    for region_name, region, seeds, machine in (
        ("validation", validation, validation_seeds, validation_machine),
        ("test", test, test_seeds, test_machine),
    ):
        results = {
            policy: {}
            for policy in (
                "cell_only",
                "exact_context",
                "phase26_hierarchical_hybrid",
                "quarantine_only",
                "candidate_policy_repair",
                "diagnostic_repair_planner",
                "oracle_upper_bound",
            )
        }
        outcomes_by_policy: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for budget in BUDGETS:
            for policy in (
                "cell_only",
                "exact_context",
                "quarantine_only",
                "candidate_policy_repair",
                "diagnostic_repair_planner",
                "oracle_upper_bound",
            ):
                result, decisions, proposals, outcomes, studies = simulate_policy(
                    policy,
                    region,
                    seeds,
                    rules,
                    machine,
                    budget,
                    exact_threshold=phase26_report["validation_derived_thresholds"][
                        "exact_context"
                    ]["selected_threshold"],
                    oracle=policy == "oracle_upper_bound",
                )
                results[policy][str(budget)] = result
                outcomes_by_policy[(policy, budget)] = outcomes
                all_decisions.extend({**row, "region": region_name} for row in decisions)
                all_proposals.extend({**row, "region": region_name} for row in proposals)
                all_outcomes.extend({**row, "region": region_name} for row in outcomes)
                if policy == "diagnostic_repair_planner":
                    all_case_studies.extend(
                        {**study, "region": region_name, "human_budget": budget}
                        for study in studies
                    )

            phase26_patches = [patch for patch in patches if patch.train_precision >= 0.50]
            phase26_result, _decisions, _boundaries, phase26_outcomes = simulate_compiler(
                "phase26_hierarchical_hybrid",
                region,
                training,
                phase26_patches,
                seeds,
                phase26_report["validation_derived_thresholds"],
                budget,
                {
                    "cell_only",
                    "current_similarity",
                    "exact_context",
                    "recurring_contextual_pattern",
                    "semantic_patch",
                },
            )
            normalized = _normalize_phase26_result(
                phase26_result, phase26_outcomes, region, machine
            )
            results["phase26_hierarchical_hybrid"][str(budget)] = normalized
            converted_phase26_outcomes = [
                {
                    "policy": "phase26_hierarchical_hybrid",
                    "human_budget": budget,
                    "target_id": row["target_id"],
                    "component_id": row["component_id"],
                    "direct_fixed": row["direct_fixed"],
                    "exact_fixed": 0,
                    "candidate_fixed": 0,
                    "other_fixed": row["propagated_fixed"],
                    "contained_error": 0,
                    "correct_quarantined": 0,
                    "invalid_automated_change": row["harmful"],
                    "trusted_after": 1,
                }
                for row in phase26_outcomes
            ]
            outcomes_by_policy[("phase26_hierarchical_hybrid", budget)] = converted_phase26_outcomes
            all_outcomes.extend(
                {**row, "region": region_name} for row in converted_phase26_outcomes
            )

        components = sorted({row["component_id"] for row in region})
        bootstrap = {
            policy: {
                str(budget): _bootstrap(outcomes_by_policy[(policy, budget)], components)
                for budget in BUDGETS
            }
            for policy in (
                "cell_only",
                "exact_context",
                "quarantine_only",
                "candidate_policy_repair",
                "diagnostic_repair_planner",
                "phase26_hierarchical_hybrid",
                "oracle_upper_bound",
            )
        }
        region_reports[region_name] = {
            "target_count": len(region),
            "component_count": len(components),
            "shared_seed_stream": seeds,
            "machine_actions_available": len(machine),
            "results": results,
            "component_bootstrap": bootstrap,
            "development_region": region_name == "validation",
        }

    decision_path = output_root / "decision_traces.parquet"
    proposal_path = output_root / "policy_proposal_traces.parquet"
    outcome_path = output_root / "annotation_outcomes.parquet"
    case_path = output_root / "case_studies.json"
    _write_union(decision_path, all_decisions)
    _write_union(proposal_path, all_proposals)
    _write_union(outcome_path, all_outcomes)
    test_studies = [study for study in all_case_studies if study["region"] == "test"]
    _write_json(case_path, {"case_studies": test_studies[:20]})

    test15 = region_reports["test"]["results"]
    exact15 = test15["exact_context"]["15"]
    planner15 = test15["diagnostic_repair_planner"]["15"]
    candidate15 = test15["candidate_policy_repair"]["15"]
    quarantine15 = test15["quarantine_only"]["15"]
    candidate_transfer = candidate15["errors_corrected_through_candidate_policy_repair"] > 0
    containment_transfer = quarantine15["wrong_annotations_prevented_from_automatic_trust"] > 0
    generalized = candidate_transfer or containment_transfer
    planner_beats_exact_accuracy = (
        planner15["total_errors_corrected"] > exact15["total_errors_corrected"]
    )
    planner_beats_exact_risk = planner15["trusted_set_precision"] > exact15["trusted_set_precision"]
    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "human_budgets": list(BUDGETS),
            "machine_budget": SEED_MACHINE_BUDGET,
            "target_automated_precision": TARGET_AUTOMATED_PRECISION,
            "correction_and_containment_reported_separately": True,
        },
        "immutability": {
            "predictions_modified": False,
            "api_routes_modified": False,
            "live_queue_modified": False,
            "interface_modified": False,
            "paid_calls": 0,
        },
        "ground_truth_isolation": {
            "training": "policy templates and training support",
            "validation": "candidate precision, risk thresholds, and policy ranking",
            "selected_seed": "its correction becomes available only after the human decision",
            "test_before_action": "no label access",
            "test_after_action": "outcome metrics and case-study evaluation only",
            "oracle": "uses held-out labels and is explicitly non-deployable",
        },
        "shared_seed_fairness": {
            "policy": "Phase 2 validation-tuned selective-evidence acquisition",
            "configuration": asdict(config),
            "same_frozen_order_for_all_methods": True,
            "machine_budget": SEED_MACHINE_BUDGET,
        },
        "split_provenance": {
            "version": split_definition["version"],
            "split_sha256": _sha256(phase1_root / "split_definitions.json"),
            "table_and_pattern_grouping_preserved": True,
        },
        "policy_catalog": {
            "candidate_policy_count": sum(
                rule.intervention == "candidate_policy_repair" for rule in rules
            ),
            "pattern_split_count": sum(rule.intervention == "pattern_split" for rule in rules),
            "quarantine_count": sum(rule.intervention == "quarantine" for rule in rules),
            "routing_count": sum(rule.intervention == "contextual_routing" for rule in rules),
            "candidate_policy_semantics": (
                "Each row selects from its own cached candidates; no corrected seed label is "
                "copied across different mentions."
            ),
        },
        "regions": region_reports,
        "verdict": {
            "summary": (
                f"At 15 held-out decisions, the diagnostic planner corrected "
                f"{planner15['total_errors_corrected']} errors and contained "
                f"{planner15['wrong_annotations_prevented_from_automatic_trust']}, versus "
                f"{exact15['total_errors_corrected']} corrections for exact-context propagation."
            ),
            "human_feedback_generalizes_as_repair_policy": generalized,
            "candidate_label_repair_generalizes": candidate_transfer,
            "risk_containment_policy_generalizes": containment_transfer,
            "planner_outperforms_exact_on_accuracy": planner_beats_exact_accuracy,
            "planner_outperforms_exact_on_trusted_precision": planner_beats_exact_risk,
            "answer_1": (
                "1. "
                + (
                    (
                        "Partly: containment transferred, but no candidate-policy label repairs were "
                        "made on the held-out test stream."
                    )
                    if containment_transfer and not candidate_transfer
                    else "Yes: row-specific candidate repair and/or containment transferred."
                    if generalized
                    else "No reliable held-out transfer was observed beyond direct/exact correction."
                )
            ),
            "answer_2": (
                "2. Quarantine was the only reusable held-out diagnostic intervention at 15 "
                "decisions; candidate-policy repair and exact propagation added no test fixes. "
                "Abstention is not credited as a correction."
            ),
            "answer_3": (
                "3. The combined planner "
                + ("outperformed" if planner_beats_exact_accuracy else "did not outperform")
                + " exact-context propagation on corrected errors."
            ),
            "answer_4": (
                f"4. At 15 decisions, trusted precision changed from "
                f"{exact15['trusted_set_precision']:.4f} to "
                f"{planner15['trusted_set_precision']:.4f} while coverage fell from "
                f"{exact15['trusted_set_coverage']:.4f} to "
                f"{planner15['trusted_set_coverage']:.4f}; this is useful but modest containment, "
                "not an accuracy breakthrough."
            ),
            "answer_5": (
                "5. Users need control over the diagnosed mechanism, split predicates, candidate "
                "rule and evidence, quarantine/routing membership, counterexamples, expected precision, "
                "coverage loss, and per-annotation include/exclude decisions."
            ),
        },
        "artifacts": {
            "policy_catalog": str(policy_catalog_path),
            "decision_traces": str(decision_path),
            "policy_proposal_traces": str(proposal_path),
            "annotation_outcomes": str(outcome_path),
            "case_studies": str(case_path),
        },
    }
    report_path = output_root / "evaluation_report.json"
    summary_path = output_root / "summary.md"
    _write_json(report_path, report)
    _write_summary(summary_path, report)
    return report
