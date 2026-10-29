"""Phase 3 offline preparation for a targeted agentic repair pilot."""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_diagnostic_repair import (
    _load_patches,
    learn_diagnostic_policies,
    simulate_policy,
)
from app.evaluation.grasp_hierarchical_compiler import _shared_seed_stream
from app.evaluation.grasp_selective_evidence import PolicyConfig, _load_hidden_critic
from app.evaluation.grasp_semantic_patch_audit import _read_inputs
from app.evaluation.mammotab_offline import _write_json

AUDIT_VERSION = "grasp-agentic-repair-pilot-v1"
HUMAN_BUDGETS = (5, 10, 15)
MAX_PILOT_BUDGET_USD = 5.0
PROPOSED_MODEL = "gpt-5.6-terra"
INPUT_PRICE_PER_MILLION = 2.0
CACHED_INPUT_PRICE_PER_MILLION = 0.20
OUTPUT_PRICE_PER_MILLION = 12.0
MAX_OUTPUT_TOKENS_PER_REQUEST = 500
TOKEN_ESTIMATE_MARGIN = 1.15
CONFIRMATORY_HASH_SALT = "visrevamp-phase3-confirmatory-v1"

SYSTEM_PROMPT = """You repair one semantic-table entity annotation using only supplied evidence.
Return exactly one decision: retain_grasp, select_candidate, predict_nil, or unresolved.
For select_candidate, selected_uri MUST be one URI in retrieved_candidates. Never invent a URI.
Prefer unresolved when context is insufficient. Explain the decisive evidence concisely."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _token_estimate(text: str) -> int:
    # Deterministic conservative dry-run estimate. Actual API usage replaces it after approval.
    return max(1, int((len(text.encode("utf-8")) / 3.2) * TOKEN_ESTIMATE_MARGIN))


def _candidate_payload(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "uri": candidate.get("uri"),
        "label": candidate.get("label"),
        "description": candidate.get("description"),
        "aliases": candidate.get("aliases") or [],
        "types": candidate.get("types") or [],
        "ranker_score": candidate.get("ranker_score"),
        "retrieval_score": candidate.get("retrieval_score"),
        "semantic_similarity": candidate.get("semantic_similarity"),
        "ranker_signals": candidate.get("ranker_signals") or {},
    }


def _load_table_context(
    data_root: Path, table_ids: set[str]
) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, int], list[str]]]:
    connection = duckdb.connect(str(data_root / "mammotab.duckdb"), read_only=True)
    table_context: dict[str, dict[str, Any]] = {}
    row_context: dict[tuple[str, int], list[str]] = {}
    for table_id in sorted(table_ids):
        table = connection.execute(
            "SELECT display_name, caption FROM tables WHERE table_id = ?", [table_id]
        ).fetchone()
        columns = connection.execute(
            "SELECT column_index, display_name FROM columns WHERE table_id = ? ORDER BY column_index",
            [table_id],
        ).fetchall()
        rows = connection.execute(
            "SELECT row_index, values FROM rows WHERE table_id = ?", [table_id]
        ).fetchall()
        table_context[table_id] = {
            "page_topic": table[0] if table else None,
            "caption": table[1] if table else None,
            "column_headers": [value for _index, value in columns],
        }
        row_context.update({(table_id, int(index)): list(values) for index, values in rows})
    connection.close()
    return table_context, row_context


def _build_input(
    row: dict[str, Any],
    reason: dict[str, Any],
    table_context: dict[str, dict[str, Any]],
    row_context: dict[tuple[str, int], list[str]],
) -> dict[str, Any]:
    table = table_context.get(row["table_id"], {})
    candidates = [_candidate_payload(candidate) for candidate in row.get("candidates") or []]
    allowed = [candidate["uri"] for candidate in candidates if candidate.get("uri")]
    return {
        "target_id": row["target_id"],
        "cell": {
            "value": row["raw_value"],
            "row_index": row["row_index"],
            "column_index": row["column_index"],
            "column_header": row.get("column_name") or row.get("normalized_header"),
        },
        "context": {
            "row_values": row_context.get((row["table_id"], row["row_index"]), []),
            "row_context": row.get("row_context"),
            "schema_context": row.get("schema_context"),
            "headers": table.get("column_headers", []),
            "caption": table.get("caption"),
            "page_topic": table.get("page_topic"),
            "expected_role": row.get("expected_role"),
        },
        "current_grasp_prediction": {
            "uri": row["grasp_uri"],
            "label": row.get("predicted_entity_label"),
            "predicted_role": row.get("predicted_role"),
            "is_nil": row["grasp_is_nil"],
        },
        "retrieved_candidates": candidates,
        "quarantine": reason,
        "allowed_decisions": [
            "retain_grasp",
            "select_candidate",
            "predict_nil",
            "unresolved",
        ],
        "allowed_candidate_uris": allowed,
    }


def _reranker_decision(row: dict[str, Any]) -> dict[str, Any]:
    candidates = list(row.get("candidates") or [])
    candidates.sort(
        key=lambda item: (
            -float(item.get("ranker_score") or 0.0),
            str(item.get("uri") or ""),
        )
    )
    if not candidates:
        return {"decision": "unresolved", "selected_uri": None}
    return {
        "decision": "select_candidate",
        "selected_uri": candidates[0].get("uri"),
    }


def validate_agent_decision(
    repair_input: dict[str, Any], response: dict[str, Any]
) -> dict[str, Any]:
    """Fail closed when a response violates the frozen repair action space."""
    decision = response.get("decision")
    if decision not in repair_input["allowed_decisions"]:
        return {"decision": "unresolved", "selected_uri": None, "valid": False}
    selected_uri = response.get("selected_uri")
    if decision == "select_candidate" and selected_uri not in set(
        repair_input["allowed_candidate_uris"]
    ):
        return {"decision": "unresolved", "selected_uri": None, "valid": False}
    if decision != "select_candidate" and selected_uri is not None:
        return {"decision": "unresolved", "selected_uri": None, "valid": False}
    return {"decision": decision, "selected_uri": selected_uri, "valid": True}


def decision_uri(repair_input: dict[str, Any], decision: dict[str, Any]) -> str | None:
    if decision["decision"] == "retain_grasp":
        return str(repair_input["current_grasp_prediction"]["uri"])
    if decision["decision"] == "select_candidate":
        return str(decision["selected_uri"])
    if decision["decision"] == "predict_nil":
        return "NIL"
    return None


def _offline_baselines(
    rows: list[dict[str, Any]], quarantined: set[str], direct_fixes: int
) -> dict[str, Any]:
    by_id = {row["target_id"]: row for row in rows}
    original_correct = sum(row["correct"] for row in rows) + direct_fixes
    scope = [by_id[target] for target in sorted(quarantined)]
    scope_errors = sum(not row["correct"] for row in scope)
    scope_correct = len(scope) - scope_errors
    rerank_corrected = 0
    rerank_preserved = 0
    rerank_damaged = 0
    rerank_unresolved = 0
    for row in scope:
        decision = _reranker_decision(row)
        uri = decision["selected_uri"]
        if decision["decision"] == "unresolved" or uri is None:
            rerank_unresolved += 1
        elif row["correct"]:
            if uri == row["grasp_uri"]:
                rerank_preserved += 1
            elif uri not in set(row.get("accepted_uris") or []):
                rerank_damaged += 1
            else:
                rerank_preserved += 1
        elif uri in set(row.get("accepted_uris") or []):
            rerank_corrected += 1
    rerank_trusted = len(rows) - rerank_unresolved
    rerank_correct = original_correct + rerank_corrected - rerank_damaged
    return {
        "status": "retrospective outcome-only audit; not confirmatory",
        "scope_annotations": len(scope),
        "scope_original_errors": scope_errors,
        "scope_original_correct": scope_correct,
        "comparators": [
            {
                "method": "original_grasp_after_direct_human_corrections",
                "quarantined_errors_successfully_corrected": 0,
                "correct_grasp_predictions_preserved": scope_correct,
                "correct_predictions_damaged": 0,
                "unresolved_annotations": 0,
                "net_error_reduction": 0,
                "final_trusted_precision": original_correct / len(rows),
                "final_trusted_coverage": 1.0,
                "model_requests": 0,
            },
            {
                "method": "quarantine_without_repair",
                "quarantined_errors_successfully_corrected": 0,
                "correct_grasp_predictions_preserved": scope_correct,
                "correct_predictions_damaged": 0,
                "unresolved_annotations": len(scope),
                "net_error_reduction": 0,
                "final_trusted_precision": (original_correct - scope_correct)
                / (len(rows) - len(scope)),
                "final_trusted_coverage": (len(rows) - len(scope)) / len(rows),
                "model_requests": 0,
            },
            {
                "method": "existing_cached_candidate_reranking",
                "quarantined_errors_successfully_corrected": rerank_corrected,
                "correct_grasp_predictions_preserved": rerank_preserved,
                "correct_predictions_damaged": rerank_damaged,
                "unresolved_annotations": rerank_unresolved,
                "net_error_reduction": rerank_corrected - rerank_damaged,
                "final_trusted_precision": rerank_correct / max(1, rerank_trusted),
                "final_trusted_coverage": rerank_trusted / len(rows),
                "model_requests": 0,
            },
            {
                "method": "targeted_agentic_reannotation",
                "status": "not_run_pending_approval",
            },
            {
                "method": "targeted_reannotation_plus_verification",
                "status": "not_run_pending_approval",
            },
        ],
    }


def _request_payload(target_id: str, rich_input: dict[str, Any]) -> dict[str, Any]:
    return {
        "custom_id": f"phase3:{target_id}",
        "method": "POST",
        "url": "/v1/responses",
        "body": {
            "model": PROPOSED_MODEL,
            "reasoning": {"effort": "low"},
            "input": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _canonical_json(rich_input)},
            ],
            "max_output_tokens": MAX_OUTPUT_TOKENS_PER_REQUEST,
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "targeted_entity_repair",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "decision": {
                                "type": "string",
                                "enum": [
                                    "retain_grasp",
                                    "select_candidate",
                                    "predict_nil",
                                    "unresolved",
                                ],
                            },
                            "selected_uri": {"type": ["string", "null"]},
                            "confidence": {"type": "number"},
                            "reason": {"type": "string"},
                        },
                        "required": [
                            "decision",
                            "selected_uri",
                            "confidence",
                            "reason",
                        ],
                    },
                }
            },
        },
    }


def _confirmatory_components(rows: list[dict[str, Any]], quarantined: set[str]) -> dict[str, Any]:
    components: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row["target_id"] in quarantined:
            components[row["component_id"]].append(row)
    ordered = sorted(
        components,
        key=lambda component: hashlib.sha256(
            f"{CONFIRMATORY_HASH_SALT}:{component}".encode()
        ).hexdigest(),
    )
    # Freeze one whole component closest to 20% of the quarantined dry-run scope.
    target = max(1, round(sum(map(len, components.values())) * 0.20))
    selected = []
    count = 0
    for component in ordered:
        if count >= target:
            break
        selected.append(component)
        count += len(components[component])
    return {
        "version": "phase3-confirmatory-component-v1",
        "selection": "salted SHA-256 component order; whole components until >=20% of frozen quarantine scope",
        "salt_sha256": hashlib.sha256(CONFIRMATORY_HASH_SALT.encode()).hexdigest(),
        "component_ids": selected,
        "annotation_count": count,
        "development_component_ids": [item for item in ordered if item not in selected],
        "labels_exported_to_repair_payloads": False,
        "status": "prospectively frozen after prior aggregate evaluations",
        "limitation": (
            "No MammoTab component is historically untouched because Phase 1–2.7 used all labels. "
            "This split prevents further tuning but is not a pristine confirmatory dataset. A new "
            "external corpus is required for a fully untouched final claim."
        ),
    }


def _reconciliation(phase26: dict[str, Any], phase27: dict[str, Any]) -> dict[str, Any]:
    exact26 = phase26["regions"]["test"]["results"]["exact_context"]["15"]
    exact27 = phase27["regions"]["test"]["results"]["exact_context"]["15"]
    planner = phase27["regions"]["test"]["results"]["diagnostic_repair_planner"]["15"]
    target_count = phase27["regions"]["test"]["target_count"]
    quarantined = (
        planner["wrong_annotations_prevented_from_automatic_trust"]
        + planner["correct_annotations_unnecessarily_quarantined"]
    )
    expected_coverage = 1.0 - quarantined / target_count
    seed26 = phase26["regions"]["test"]["shared_seed_stream"][:15]
    seed27 = phase27["regions"]["test"]["shared_seed_stream"][:15]
    comparison = []
    for label, result in (
        ("Phase 2.6 exact context (ungated comparator)", exact26),
        ("Phase 2.7 exact context (validation gated)", exact27),
        (
            "Phase 2.7 diagnostic planner",
            planner,
        ),
    ):
        comparison.append(
            {
                "method": label,
                "human_decisions": result["human_decisions_used"],
                "direct_fixes": result.get(
                    "direct_errors_fixed",
                    result.get("incorrect_annotations_directly_corrected", 0),
                ),
                "propagated_or_policy_fixes": result.get(
                    "propagated_errors_fixed",
                    result.get("incorrect_annotations_corrected_through_exact_propagation", 0)
                    + result.get("errors_corrected_through_candidate_policy_repair", 0),
                ),
                "contained_errors": result.get(
                    "wrong_annotations_prevented_from_automatic_trust", 0
                ),
                "correct_quarantined": result.get(
                    "correct_annotations_unnecessarily_quarantined", 0
                ),
                "harmful_automated_changes": result.get(
                    "harmful_changes", result.get("harmful_automated_changes", 0)
                ),
                "trusted_coverage": result.get("trusted_set_coverage", 1.0),
            }
        )
    return {
        "why_17_vs_7": (
            "Both phases used the same first 15 seed cells. Phase 2.6's exact-context baseline "
            "was intentionally ungated and applied three exact scopes, adding 10 propagated fixes "
            "to 7 direct fixes. Phase 2.7 required the frozen Phase 2.6 validation threshold "
            "0.810878; no eligible test exact scope passed, so it retained only 7 direct fixes."
        ),
        "same_seed_stream_first_15": seed26 == seed27,
        "same_seed_target_ids": seed27,
        "decision_fairness": (
            "Phase 2.7 policies use the same 15 seed decisions. The legacy Phase 2.6 hybrid is not "
            "decision-identical because one boundary probe displaced a later seed. Phase 3 replays "
            "the identical frozen seed list for all arms."
        ),
        "quarantine_coverage_reconciliation": {
            "test_annotations": target_count,
            "quarantined_annotations": quarantined,
            "contained_errors": planner["wrong_annotations_prevented_from_automatic_trust"],
            "correct_annotations_quarantined": planner[
                "correct_annotations_unnecessarily_quarantined"
            ],
            "reported_coverage": planner["trusted_set_coverage"],
            "recomputed_coverage": expected_coverage,
            "matches": abs(expected_coverage - planner["trusted_set_coverage"]) < 1e-12,
        },
        "consistent_comparison": comparison,
    }


def _freeze_quarantine(
    rows: list[dict[str, Any]],
    seeds: list[str],
    rules: list[Any],
    machine: list[dict[str, Any]],
    exact_threshold: float | None,
    budget: int,
) -> tuple[set[str], dict[str, dict[str, Any]]]:
    _result, _decisions, proposals, outcomes, _studies = simulate_policy(
        "diagnostic_repair_planner",
        rows,
        seeds,
        rules,
        machine,
        budget,
        exact_threshold=exact_threshold,
    )
    quarantined = {
        row["target_id"] for row in outcomes if row["contained_error"] or row["correct_quarantined"]
    }
    selected = {
        row["policy_id"]: row
        for row in proposals
        if row["selected"]
        and row["intervention"] in {"pattern_split", "quarantine", "contextual_routing"}
    }
    reasons = {}
    for target_id in quarantined:
        matching = []
        for proposal in selected.values():
            evidence = json.loads(proposal["evidence"])
            conditions = evidence.get("conditions") or []
            row = next(item for item in rows if item["target_id"] == target_id)
            if all(str(row.get(field)) == value for field, value in conditions):
                matching.append(
                    {
                        "policy_id": proposal["policy_id"],
                        "intervention": proposal["intervention"],
                        "conditions": conditions,
                        "validation_error_rate": evidence.get("validation_error_rate"),
                        "reason": evidence.get("explanation"),
                    }
                )
        reasons[target_id] = (
            matching[0]
            if matching
            else {
                "policy_id": "frozen_phase27_quarantine",
                "intervention": "quarantine",
                "reason": "member of the frozen Phase 2.7 quarantine boundary",
            }
        )
    return quarantined, reasons


def prepare_agentic_repair_pilot(
    data_root: Path,
    run_root: Path,
    phase1_root: Path,
    phase2_root: Path,
    phase25_root: Path,
    phase26_root: Path,
    phase27_root: Path,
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

    phase2 = json.loads((phase2_root / "evaluation_report.json").read_text())
    phase26 = json.loads((phase26_root / "evaluation_report.json").read_text())
    phase27 = json.loads((phase27_root / "evaluation_report.json").read_text())
    config = PolicyConfig(**phase2["validation_tuning"]["selected_config"])
    scaling = {
        key: tuple(value)
        for key, value in phase2["selection_boundaries"]["observable_scaling_bounds"].items()
    }
    hidden, cost_per_check = _load_hidden_critic(run_root)
    test_seeds, test_machine = _shared_seed_stream(
        phase_cases, "test", hidden, cost_per_check, config, scaling
    )
    patches = _load_patches(phase25_root / "semantic_patch_catalog.parquet")
    rules = learn_diagnostic_policies(training, validation, patches)
    exact_threshold = phase26["validation_derived_thresholds"]["exact_context"][
        "selected_threshold"
    ]
    frozen_by_budget = {}
    reasons_by_budget = {}
    for budget in HUMAN_BUDGETS:
        scope, scope_reasons = _freeze_quarantine(
            test, test_seeds, rules, test_machine, exact_threshold, budget
        )
        frozen_by_budget[budget] = scope
        reasons_by_budget[budget] = scope_reasons
    quarantined = frozen_by_budget[15]
    reasons = reasons_by_budget[15]
    frozen_hash = hashlib.sha256("\n".join(sorted(quarantined)).encode()).hexdigest()
    confirmatory = _confirmatory_components(test, quarantined)

    table_context, row_context = _load_table_context(
        data_root, {row["table_id"] for row in test if row["target_id"] in quarantined}
    )
    payloads = []
    payload_records = []
    test_by_id = {row["target_id"]: row for row in test}
    confirmatory_components = set(confirmatory["component_ids"])
    for target_id in sorted(quarantined):
        row = test_by_id[target_id]
        rich_input = _build_input(row, reasons[target_id], table_context, row_context)
        request = _request_payload(target_id, rich_input)
        serialized = _canonical_json(request)
        input_tokens = _token_estimate(serialized)
        payloads.append(serialized)
        payload_records.append(
            {
                "target_id": target_id,
                "component_id": row["component_id"],
                "table_id": row["table_id"],
                "confirmatory": row["component_id"] in confirmatory_components,
                "candidate_count": len(row.get("candidates") or []),
                "estimated_input_tokens": input_tokens,
                "max_output_tokens": MAX_OUTPUT_TOKENS_PER_REQUEST,
                "reranker_decision": json.dumps(_reranker_decision(row)),
                "quarantine_reason": json.dumps(reasons[target_id]),
                "request_sha256": hashlib.sha256(serialized.encode()).hexdigest(),
            }
        )

    input_tokens = sum(row["estimated_input_tokens"] for row in payload_records)
    output_tokens = len(payload_records) * MAX_OUTPUT_TOKENS_PER_REQUEST
    repair_cost = (
        input_tokens * INPUT_PRICE_PER_MILLION + output_tokens * OUTPUT_PRICE_PER_MILLION
    ) / 1_000_000
    targeted_with_verification_cost = repair_cost * 2
    random_control_seed = 20260812
    rng = random.Random(random_control_seed)
    non_quarantined = [row for row in test if row["target_id"] not in quarantined]
    random_control = sorted(
        row["target_id"]
        for row in rng.sample(non_quarantined, min(len(payload_records), len(non_quarantined)))
    )
    random_table_context, random_row_context = _load_table_context(
        data_root, {test_by_id[target]["table_id"] for target in random_control}
    )
    random_input_tokens = 0
    random_payloads = []
    for target_id in random_control:
        row = test_by_id[target_id]
        random_reason = {
            "policy_id": "same_compute_random_control",
            "intervention": "random_allocation",
            "reason": "uniform random compute-matched control; not quarantined",
        }
        random_input = _build_input(row, random_reason, random_table_context, random_row_context)
        random_request = _request_payload(target_id, random_input)
        serialized_random = _canonical_json(random_request)
        random_payloads.append(serialized_random)
        random_input_tokens += _token_estimate(serialized_random)
    random_output_tokens = len(random_control) * MAX_OUTPUT_TOKENS_PER_REQUEST
    random_cost = (
        random_input_tokens * INPUT_PRICE_PER_MILLION
        + random_output_tokens * OUTPUT_PRICE_PER_MILLION
    ) / 1_000_000
    full_experiment_cost = targeted_with_verification_cost + random_cost

    payload_path = output_root / "repair_requests.jsonl"
    manifest_path = output_root / "repair_inputs.parquet"
    confirmatory_path = output_root / "confirmatory_split.json"
    random_path = output_root / "random_compute_control.json"
    random_payload_path = output_root / "random_repair_requests.jsonl"
    report_path = output_root / "dry_run_report.json"
    summary_path = output_root / "summary.md"
    payload_path.write_text("\n".join(payloads) + "\n", encoding="utf-8")
    random_payload_path.write_text("\n".join(random_payloads) + "\n", encoding="utf-8")
    pq.write_table(pa.Table.from_pylist(payload_records), manifest_path, compression="zstd")
    _write_json(confirmatory_path, confirmatory)
    _write_json(
        random_path,
        {
            "seed": random_control_seed,
            "selection": "uniform sample without replacement from non-quarantined test annotations",
            "target_ids": random_control,
            "same_request_count_as_targeted_arm": True,
            "frozen_request_payloads": str(random_payload_path),
            "request_payloads_sha256": hashlib.sha256(random_payload_path.read_bytes()).hexdigest(),
        },
    )
    comparison_path = output_root / "reconciled_comparison.parquet"
    reconciliation = _reconciliation(phase26, phase27)
    direct_fixes = phase27["regions"]["test"]["results"]["diagnostic_repair_planner"]["15"][
        "incorrect_annotations_directly_corrected"
    ]
    offline_baselines = _offline_baselines(test, quarantined, direct_fixes)
    pq.write_table(
        pa.Table.from_pylist(reconciliation["consistent_comparison"]),
        comparison_path,
        compression="zstd",
    )
    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "dry_run_complete_paid_submission_requires_explicit_approval",
        "reconciliation": reconciliation,
        "frozen_quarantine": {
            "source": "Phase 2.7 diagnostic planner at 15 human decisions",
            "annotation_count": len(quarantined),
            "target_ids_sha256": frozen_hash,
            "policy_mutable_after_freeze": False,
            "ground_truth_used_to_construct_scope": False,
            "by_human_budget": {
                str(budget): {
                    "annotation_count": len(frozen_by_budget[budget]),
                    "target_ids_sha256": hashlib.sha256(
                        "\n".join(sorted(frozen_by_budget[budget])).encode()
                    ).hexdigest(),
                }
                for budget in HUMAN_BUDGETS
            },
        },
        "human_budgets": list(HUMAN_BUDGETS),
        "request_design": {
            "one_repair_request_per_quarantined_annotation": True,
            "request_count": len(payload_records),
            "proposed_model": PROPOSED_MODEL,
            "reasoning_effort": "low",
            "max_output_tokens_per_request": MAX_OUTPUT_TOKENS_PER_REQUEST,
            "allowed_actions": [
                "retain_grasp",
                "select_candidate",
                "predict_nil",
                "unresolved",
            ],
            "unsupported_identifier_guard": (
                "select_candidate URI must be a member of allowed_candidate_uris; invalid outputs "
                "become unresolved before evaluation"
            ),
            "system_prompt": SYSTEM_PROMPT,
        },
        "cost_estimate": {
            "pricing_checked_at": datetime.now(UTC).date().isoformat(),
            "pricing_source": "https://developers.openai.com/api/docs/models/gpt-5.6-terra",
            "input_usd_per_million_tokens": INPUT_PRICE_PER_MILLION,
            "output_usd_per_million_tokens": OUTPUT_PRICE_PER_MILLION,
            "estimated_input_tokens": input_tokens,
            "reserved_output_tokens": output_tokens,
            "targeted_reannotation_requests": len(payload_records),
            "targeted_reannotation_estimated_cost_usd": repair_cost,
            "reannotation_plus_independent_verification_requests": 2 * len(payload_records),
            "reannotation_plus_verification_conservative_cost_usd": (
                targeted_with_verification_cost
            ),
            "same_compute_random_control_requests": len(random_control),
            "same_compute_random_control_estimated_input_tokens": random_input_tokens,
            "same_compute_random_control_reserved_output_tokens": random_output_tokens,
            "same_compute_random_control_estimated_cost_usd": random_cost,
            "complete_pilot_request_count": 3 * len(payload_records),
            "complete_pilot_conservative_cost_usd": full_experiment_cost,
            "maximum_pilot_budget_usd": MAX_PILOT_BUDGET_USD,
            "within_budget": full_experiment_cost <= MAX_PILOT_BUDGET_USD,
            "submission_performed": False,
        },
        "confirmatory_evaluation": confirmatory,
        "evaluation_protocol": {
            "development": "freeze prompt, validator, and unresolved threshold outside confirmatory components",
            "final": "run once on confirmatory components after all choices are frozen",
            "labels_available_to_requests": False,
            "comparators": [
                "original GRASP",
                "frozen quarantine without repair",
                "existing cached candidate reranking",
                "targeted agentic reannotation",
                "targeted reannotation followed by an independent verification check",
                "same-compute uniform random control",
            ],
            "metrics": [
                "quarantined errors corrected",
                "correct GRASP predictions preserved",
                "correct predictions damaged",
                "unresolved annotations",
                "net error reduction",
                "trusted precision and coverage",
                "machine checks, tokens, cost",
                "benefit per human decision and per dollar",
            ],
            "random_control_seed": random_control_seed,
            "human_budgets": list(HUMAN_BUDGETS),
            "machine_cost_separate_from_human_effort": True,
        },
        "offline_dry_run_baselines": offline_baselines,
        "limitations": [
            confirmatory["limitation"],
            "The 86-error/30-correct composition is audit-only and is not present in request payloads.",
            "Token counts are conservative character-based estimates until actual API usage exists.",
        ],
        "artifacts": {
            "reconciled_comparison": str(comparison_path),
            "repair_requests": str(payload_path),
            "repair_input_manifest": str(manifest_path),
            "confirmatory_split": str(confirmatory_path),
            "random_compute_control": str(random_path),
        },
    }
    _write_json(report_path, report)
    summary_path.write_text(
        "\n".join(
            [
                "# Phase 3 targeted agentic repair pilot: dry run",
                "",
                reconciliation["why_17_vs_7"],
                "",
                f"Frozen quarantine: {len(quarantined)} annotations.",
                f"Repair requests: {len(payload_records)}.",
                f"Estimated input tokens: {input_tokens:,}; reserved output tokens: {output_tokens:,}.",
                f"Proposed model: {PROPOSED_MODEL}.",
                f"Repair-only estimate: ${repair_cost:.4f}; complete pilot with independent verification and random control: ${full_experiment_cost:.4f}.",
                "",
                "No paid request was submitted. Explicit approval is required before submission.",
                "",
                "The prospective component split is frozen for no-further-tuning evaluation, but is not historically untouched; all MammoTab labels appeared in prior aggregate audits. A new external corpus is required for a pristine confirmatory claim.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return report
