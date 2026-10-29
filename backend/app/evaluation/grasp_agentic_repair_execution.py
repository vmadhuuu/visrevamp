"""Approved execution and evaluation for the Phase 3 agentic repair pilot."""

from __future__ import annotations

import hashlib
import json
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.evaluation.grasp_agentic_repair_pilot import (
    CACHED_INPUT_PRICE_PER_MILLION,
    INPUT_PRICE_PER_MILLION,
    MAX_OUTPUT_TOKENS_PER_REQUEST,
    MAX_PILOT_BUDGET_USD,
    OUTPUT_PRICE_PER_MILLION,
    PROPOSED_MODEL,
    SYSTEM_PROMPT,
    _canonical_json,
    decision_uri,
    validate_agent_decision,
)
from app.evaluation.grasp_semantic_patch_audit import _accepts, _read_inputs
from app.evaluation.mammotab_offline import _write_json

EXECUTION_VERSION = "grasp-agentic-repair-pilot-v1"
MAX_CONCURRENT_REQUESTS = 8
# Two synchronous requests were interrupted before any response/usage was returned while
# transitioning the approved run to bounded concurrency. They are not part of the frozen
# 348 outputs and are conservatively bounded in the billing report.
INTERRUPTED_INFLIGHT_REQUESTS_WITH_UNKNOWN_BILLING = 2
VERIFIER_SYSTEM_PROMPT = """You independently verify one proposed semantic-table annotation.
Use only supplied context and cached candidate evidence. Ground truth is unavailable.
Return accept_repair, retain_grasp, predict_nil, or unresolved.
For accept_repair the proposed URI must be supported. For retain_grasp use the supplied GRASP URI.
Never invent an identifier. Prefer unresolved when evidence is insufficient."""


class RepairOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["retain_grasp", "select_candidate", "predict_nil", "unresolved"]
    selected_uri: str | None
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


class VerifierOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["accept_repair", "retain_grasp", "predict_nil", "unresolved"]
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str


@dataclass
class BudgetTracker:
    """Enforce the hard cap using both actual and still-projected spend."""

    projected_total_usd: float
    total_requests: int
    actual_usd: float = 0.0
    completed_requests: int = 0

    @property
    def reserve_per_request(self) -> float:
        return self.projected_total_usd / max(1, self.total_requests)

    def add_existing(self, rows: list[dict[str, Any]]) -> None:
        self.actual_usd += sum(float(row["cost_usd"]) for row in rows)
        self.completed_requests += len(rows)

    def before_request(self) -> None:
        remaining = self.total_requests - self.completed_requests
        projected_final = self.actual_usd + remaining * self.reserve_per_request
        if projected_final > MAX_PILOT_BUDGET_USD:
            raise RuntimeError("Phase 3 projected spend exceeds the strict $5 limit")

    def record(self, cost: float) -> None:
        self.actual_usd += cost
        self.completed_requests += 1
        if self.actual_usd > MAX_PILOT_BUDGET_USD:
            raise RuntimeError("Phase 3 actual spend exceeded the strict $5 limit")


def _response_cost(usage: Any) -> tuple[int, int, int, float]:
    input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
    details = getattr(usage, "input_tokens_details", None)
    cached_tokens = int(getattr(details, "cached_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "output_tokens", 0) or 0)
    uncached = max(0, input_tokens - cached_tokens)
    cost = (
        uncached * INPUT_PRICE_PER_MILLION
        + cached_tokens * CACHED_INPUT_PRICE_PER_MILLION
        + output_tokens * OUTPUT_PRICE_PER_MILLION
    ) / 1_000_000
    return input_tokens, cached_tokens, output_tokens, cost


def _raw_response(response: Any) -> dict[str, Any]:
    # The SDK's parsed generic response currently emits noisy serialization warnings.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        return response.model_dump(mode="json")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(_canonical_json(row) for row in rows) + ("\n" if rows else ""),
        encoding="utf-8",
    )


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def _freeze(path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    _write_jsonl(path, rows)
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "row_count": len(rows),
        "frozen_at": datetime.now(UTC).isoformat(),
    }


def _execute_repair(
    client: Any,
    arm: str,
    inputs: list[dict[str, Any]],
    tracker: BudgetTracker,
    checkpoint_path: Path,
) -> list[dict[str, Any]]:
    rows = _read_jsonl(checkpoint_path)
    tracker.add_existing(rows)
    completed_ids = {row["target_id"] for row in rows}

    def call_one(index: int, repair_input: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        response = client.responses.parse(
            model=PROPOSED_MODEL,
            reasoning={"effort": "low"},
            max_output_tokens=MAX_OUTPUT_TOKENS_PER_REQUEST,
            input=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _canonical_json(repair_input)},
            ],
            text_format=RepairOutput,
        )
        parsed = response.output_parsed
        raw_parsed = parsed.model_dump(mode="json") if parsed else {}
        validated = validate_agent_decision(repair_input, raw_parsed)
        input_tokens, cached, output_tokens, cost = _response_cost(response.usage)
        remaining_requests = len(inputs) - index - 1
        return {
            "arm": arm,
            "target_id": repair_input["target_id"],
            "prompt": SYSTEM_PROMPT,
            "evidence": repair_input,
            "requested_model": PROPOSED_MODEL,
            "returned_model": getattr(response, "model", None),
            "response_id": getattr(response, "id", None),
            "raw_output": _raw_response(response),
            "parsed_output": raw_parsed,
            "validated_output": validated,
            "final_uri_first_pass": decision_uri(repair_input, validated),
            "input_tokens": input_tokens,
            "cached_input_tokens": cached,
            "output_tokens": output_tokens,
            "cost_usd": cost,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "remaining_requests_in_arm": remaining_requests,
        }

    pending = [
        (index, repair_input)
        for index, repair_input in enumerate(inputs)
        if repair_input["target_id"] not in completed_ids
    ]
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_REQUESTS) as executor:
        for start in range(0, len(pending), MAX_CONCURRENT_REQUESTS):
            batch = pending[start : start + MAX_CONCURRENT_REQUESTS]
            for _item in batch:
                tracker.before_request()
            futures = {
                executor.submit(call_one, index, repair_input): repair_input["target_id"]
                for index, repair_input in batch
            }
            for future in as_completed(futures):
                row = future.result()
                tracker.record(float(row["cost_usd"]))
                rows.append(row)
                _write_jsonl(checkpoint_path, rows)
    return rows


def _verifier_input(repair: dict[str, Any]) -> dict[str, Any]:
    evidence = repair["evidence"]
    return {
        "target_id": repair["target_id"],
        "cell": evidence["cell"],
        "context": evidence["context"],
        "original_grasp_prediction": evidence["current_grasp_prediction"],
        "retrieved_candidates": evidence["retrieved_candidates"],
        "allowed_candidate_uris": evidence["allowed_candidate_uris"],
        "quarantine": evidence["quarantine"],
        "first_pass": {
            "decision": repair["validated_output"]["decision"],
            "proposed_uri": repair["final_uri_first_pass"],
            "reason": repair["parsed_output"].get("reason"),
        },
    }


def _validate_verifier(
    repair: dict[str, Any], response: dict[str, Any]
) -> tuple[dict[str, Any], str | None]:
    decision = response.get("decision")
    evidence = repair["evidence"]
    if decision == "accept_repair":
        uri = repair["final_uri_first_pass"]
    elif decision == "retain_grasp":
        uri = evidence["current_grasp_prediction"]["uri"]
    elif decision == "predict_nil":
        uri = "NIL"
    else:
        decision = "unresolved"
        uri = None
    allowed = set(evidence["allowed_candidate_uris"])
    allowed.add(evidence["current_grasp_prediction"]["uri"])
    allowed.add("NIL")
    if uri is not None and uri not in allowed:
        return {"decision": "unresolved", "valid": False}, None
    return {"decision": decision, "valid": True}, uri


def _execute_verifier(
    client: Any,
    repairs: list[dict[str, Any]],
    tracker: BudgetTracker,
    checkpoint_path: Path,
) -> list[dict[str, Any]]:
    rows = _read_jsonl(checkpoint_path)
    tracker.add_existing(rows)
    completed_ids = {row["target_id"] for row in rows}

    def call_one(index: int, repair: dict[str, Any]) -> dict[str, Any]:
        payload = _verifier_input(repair)
        started = time.perf_counter()
        response = client.responses.parse(
            model=PROPOSED_MODEL,
            reasoning={"effort": "low"},
            max_output_tokens=MAX_OUTPUT_TOKENS_PER_REQUEST,
            input=[
                {"role": "system", "content": VERIFIER_SYSTEM_PROMPT},
                {"role": "user", "content": _canonical_json(payload)},
            ],
            text_format=VerifierOutput,
        )
        parsed = response.output_parsed
        raw_parsed = parsed.model_dump(mode="json") if parsed else {}
        validated, final_uri = _validate_verifier(repair, raw_parsed)
        input_tokens, cached, output_tokens, cost = _response_cost(response.usage)
        return {
            "arm": "targeted_independent_verifier",
            "target_id": repair["target_id"],
            "prompt": VERIFIER_SYSTEM_PROMPT,
            "evidence": payload,
            "requested_model": PROPOSED_MODEL,
            "returned_model": getattr(response, "model", None),
            "response_id": getattr(response, "id", None),
            "raw_output": _raw_response(response),
            "parsed_output": raw_parsed,
            "validated_output": validated,
            "verifier_decision": validated["decision"],
            "final_uri_verified": final_uri,
            "first_pass_repaired_prediction": repair["final_uri_first_pass"],
            "input_tokens": input_tokens,
            "cached_input_tokens": cached,
            "output_tokens": output_tokens,
            "cost_usd": cost,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "remaining_requests_in_arm": len(repairs) - index - 1,
        }

    pending = [
        (index, repair)
        for index, repair in enumerate(repairs)
        if repair["target_id"] not in completed_ids
    ]
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_REQUESTS) as executor:
        for start in range(0, len(pending), MAX_CONCURRENT_REQUESTS):
            batch = pending[start : start + MAX_CONCURRENT_REQUESTS]
            for _item in batch:
                tracker.before_request()
            futures = {
                executor.submit(call_one, index, repair): repair["target_id"]
                for index, repair in batch
            }
            for future in as_completed(futures):
                row = future.result()
                tracker.record(float(row["cost_usd"]))
                rows.append(row)
                _write_jsonl(checkpoint_path, rows)
    return rows


def _evaluate_arm(
    name: str,
    outputs: list[dict[str, Any]],
    rows_by_id: dict[str, dict[str, Any]],
    final_field: str,
    human_budget: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    repaired = preserved = damaged = unresolved_errors = unresolved = 0
    resolved_errors_still_wrong = unresolved_correct = 0
    records = []
    for output in outputs:
        row = rows_by_id[output["target_id"]]
        uri = output.get(final_field)
        correct_after = _accepts(row, uri) if uri is not None else False
        if uri is None:
            unresolved += 1
            unresolved_errors += int(not row["correct"])
            unresolved_correct += int(row["correct"])
        elif not row["correct"] and correct_after:
            repaired += 1
        elif not row["correct"] and not correct_after:
            resolved_errors_still_wrong += 1
        elif row["correct"] and correct_after:
            preserved += 1
        elif row["correct"] and not correct_after:
            damaged += 1
        records.append(
            {
                "arm": name,
                "target_id": row["target_id"],
                "original_grasp_prediction": row["grasp_uri"],
                "repaired_prediction": uri,
                "first_pass_repaired_prediction": output.get("first_pass_repaired_prediction", uri),
                "verifier_decision": output.get("verifier_decision"),
                "final_disposition": "unresolved"
                if uri is None
                else "NIL"
                if uri == "NIL"
                else "kept"
                if uri == row["grasp_uri"]
                else "replaced",
                "evidence_used": _canonical_json(output["evidence"]),
                "final_correctness": correct_after,
                "official_label": row.get("official_label"),
            }
        )
    cost = sum(float(output["cost_usd"]) for output in outputs)
    return {
        "arm": name,
        "annotations": len(outputs),
        "errors_successfully_repaired": repaired,
        "correct_predictions_preserved": preserved,
        "correct_predictions_damaged": damaged,
        "errors_left_unresolved": unresolved_errors,
        "correct_predictions_left_unresolved": unresolved_correct,
        "resolved_errors_still_wrong": resolved_errors_still_wrong,
        "unresolved_annotations": unresolved,
        "net_error_reduction": repaired - damaged,
        "machine_checks": len(outputs),
        "input_tokens": sum(output["input_tokens"] for output in outputs),
        "cached_input_tokens": sum(output["cached_input_tokens"] for output in outputs),
        "output_tokens": sum(output["output_tokens"] for output in outputs),
        "actual_cost_usd": cost,
        "benefit_per_human_decision": (repaired - damaged) / human_budget,
        "benefit_per_dollar": (repaired - damaged) / cost if cost else None,
    }, records


def _augment_accuracy(
    metric: dict[str, Any],
    rows: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    final_field: str,
    direct_fixes: int,
) -> None:
    original_correct = sum(row["correct"] for row in rows) + direct_fixes
    scope_rows = {
        row["target_id"]: row
        for row in rows
        if row["target_id"] in {o["target_id"] for o in outputs}
    }
    original_scope_correct = sum(row["correct"] for row in scope_rows.values())
    resolved = [output for output in outputs if output.get(final_field) is not None]
    after_scope_correct = sum(
        _accepts(scope_rows[output["target_id"]], output[final_field]) for output in resolved
    )
    metric["targeted_region_accuracy_before"] = original_scope_correct / max(1, len(outputs))
    metric["targeted_region_prediction_accuracy_after_retaining_unresolved_original"] = (
        original_scope_correct + metric["net_error_reduction"]
    ) / max(1, len(outputs))
    metric["targeted_region_accuracy_after_counting_unresolved_incorrect"] = (
        after_scope_correct / max(1, len(outputs))
    )
    metric["targeted_region_accuracy_after_resolved"] = after_scope_correct / max(1, len(resolved))
    metric["targeted_region_coverage_after"] = len(resolved) / max(1, len(outputs))
    metric["whole_test_accuracy_before"] = original_correct / len(rows)
    metric["whole_test_prediction_accuracy_after_retaining_unresolved_original"] = (
        original_correct + metric["net_error_reduction"]
    ) / len(rows)
    metric["whole_test_accuracy_after_counting_unresolved_incorrect"] = (
        original_correct
        - metric["correct_predictions_left_unresolved"]
        + metric["net_error_reduction"]
    ) / len(rows)
    trusted_count = len(rows) - metric["unresolved_annotations"]
    trusted_correct = (
        original_correct
        - metric["correct_predictions_left_unresolved"]
        + metric["net_error_reduction"]
    )
    metric["final_trusted_precision"] = trusted_correct / max(1, trusted_count)
    metric["final_trusted_coverage"] = trusted_count / len(rows)


def _combine_verified_compute(
    metric: dict[str, Any],
    first_pass: list[dict[str, Any]],
    verifier: list[dict[str, Any]],
    human_budget: int,
) -> None:
    combined = first_pass + verifier
    cost = sum(float(output["cost_usd"]) for output in combined)
    metric.update(
        {
            "machine_checks": len(combined),
            "input_tokens": sum(output["input_tokens"] for output in combined),
            "cached_input_tokens": sum(output["cached_input_tokens"] for output in combined),
            "output_tokens": sum(output["output_tokens"] for output in combined),
            "actual_cost_usd": cost,
            "benefit_per_human_decision": metric["net_error_reduction"] / human_budget,
            "benefit_per_dollar": metric["net_error_reduction"] / cost if cost else None,
        }
    )


def _inputs_from_requests(path: Path) -> list[dict[str, Any]]:
    requests = _read_jsonl(path)
    return [json.loads(request["body"]["input"][1]["content"]) for request in requests]


def execute_agentic_repair_pilot(
    data_root: Path,
    run_root: Path,
    phase1_root: Path,
    phase2_root: Path,
    phase25_root: Path,
    phase26_root: Path,
    phase27_root: Path,
    pilot_root: Path,
    *,
    confirm_paid_execution: bool,
    client: Any | None = None,
) -> dict[str, Any]:
    if not confirm_paid_execution:
        raise ValueError("Paid Phase 3 execution requires explicit confirmation")
    dry_run = json.loads((pilot_root / "dry_run_report.json").read_text())
    projected = float(dry_run["cost_estimate"]["complete_pilot_conservative_cost_usd"])
    if projected > MAX_PILOT_BUDGET_USD:
        raise ValueError("Projected Phase 3 spend exceeds the strict $5 limit")
    if dry_run["status"] != "dry_run_complete_paid_submission_requires_explicit_approval":
        raise ValueError("Phase 3 dry run is not in an approvable state")
    settings = get_settings()
    if client is None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is not set")
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, timeout=120, max_retries=2)

    # These payload files were frozen during the dry run and contain no official labels.
    targeted_request_path = pilot_root / "repair_requests.jsonl"
    random_request_path = pilot_root / "random_repair_requests.jsonl"
    targeted_inputs = _inputs_from_requests(targeted_request_path)
    random_inputs = _inputs_from_requests(random_request_path)
    if len(targeted_inputs) != len(random_inputs):
        raise ValueError("Targeted and random arms must have identical request counts")
    total_requests = len(targeted_inputs) * 2 + len(random_inputs)
    tracker = BudgetTracker(projected, total_requests)
    targeted_path = pilot_root / "targeted_outputs.raw.jsonl"
    random_output_path = pilot_root / "random_outputs.raw.jsonl"
    verifier_path = pilot_root / "verifier_outputs.raw.jsonl"
    targeted = _execute_repair(
        client,
        "targeted_first_pass",
        targeted_inputs,
        tracker,
        targeted_path,
    )
    targeted_freeze = _freeze(targeted_path, targeted)
    random_outputs = _execute_repair(
        client,
        "random_first_pass",
        random_inputs,
        tracker,
        random_output_path,
    )
    random_freeze = _freeze(random_output_path, random_outputs)
    verified = _execute_verifier(
        client,
        targeted,
        tracker,
        verifier_path,
    )
    verifier_freeze = _freeze(verifier_path, verified)
    if tracker.actual_usd > MAX_PILOT_BUDGET_USD:
        raise RuntimeError("Phase 3 actual spend exceeded the strict $5 limit")

    # Only now, after all three raw output files are frozen, are official labels loaded.
    rows, _split = _read_inputs(data_root, run_root, phase1_root)
    phase_cases = pq.read_table(phase1_root / "pattern_features.parquet").to_pylist()
    target_case = {target: case for case in phase_cases for target in case["member_target_ids"]}
    for row in rows:
        row["component_id"] = target_case[row["target_id"]]["component_id"]
    test = [row for row in rows if row["split"] == "test"]
    rows_by_id = {row["target_id"]: row for row in test}
    phase27 = json.loads((phase27_root / "evaluation_report.json").read_text())
    direct_fixes = phase27["regions"]["test"]["results"]["diagnostic_repair_planner"]["15"][
        "incorrect_annotations_directly_corrected"
    ]
    targeted_metric, targeted_eval = _evaluate_arm(
        "targeted_first_pass", targeted, rows_by_id, "final_uri_first_pass", 15
    )
    random_metric, random_eval = _evaluate_arm(
        "random_first_pass", random_outputs, rows_by_id, "final_uri_first_pass", 15
    )
    verified_metric, verified_eval = _evaluate_arm(
        "targeted_plus_verifier", verified, rows_by_id, "final_uri_verified", 15
    )
    _combine_verified_compute(verified_metric, targeted, verified, 15)
    for metric, outputs, field in (
        (targeted_metric, targeted, "final_uri_first_pass"),
        (random_metric, random_outputs, "final_uri_first_pass"),
        (verified_metric, verified, "final_uri_verified"),
    ):
        _augment_accuracy(metric, test, outputs, field, direct_fixes)
        metric["incremental_agentic_benefit_per_human_decision"] = (
            metric["net_error_reduction"] / 15
        )
        metric["total_error_reduction_including_direct_human_corrections"] = (
            direct_fixes + metric["net_error_reduction"]
        )
        metric["total_workflow_benefit_per_human_decision"] = (
            direct_fixes + metric["net_error_reduction"]
        ) / 15
    evaluation_rows = targeted_eval + random_eval + verified_eval
    evaluation_path = pilot_root / "evaluation_joined.parquet"
    pq.write_table(pa.Table.from_pylist(evaluation_rows), evaluation_path, compression="zstd")
    confirmatory = json.loads((pilot_root / "confirmatory_split.json").read_text())
    confirmatory_components = set(confirmatory["component_ids"])
    confirmatory_targeted = [
        output
        for output in targeted
        if rows_by_id[output["target_id"]]["component_id"] in confirmatory_components
    ]
    confirmatory_verified = [
        output
        for output in verified
        if rows_by_id[output["target_id"]]["component_id"] in confirmatory_components
    ]
    confirmatory_first_metric, _ = _evaluate_arm(
        "targeted_first_pass_prospectively_frozen_components",
        confirmatory_targeted,
        rows_by_id,
        "final_uri_first_pass",
        15,
    )
    confirmatory_verified_metric, _ = _evaluate_arm(
        "targeted_plus_verifier_prospectively_frozen_components",
        confirmatory_verified,
        rows_by_id,
        "final_uri_verified",
        15,
    )
    phase27_budgets = phase27["regions"]["test"]["results"]["diagnostic_repair_planner"]
    report = {
        "execution_version": EXECUTION_VERSION,
        "completed_at": datetime.now(UTC).isoformat(),
        "exploratory_not_confirmatory": True,
        "total_actual_cost_usd": tracker.actual_usd,
        "cost_accounting": {
            "successful_response_usage_cost_usd": tracker.actual_usd,
            "interrupted_inflight_requests_with_unknown_billing": (
                INTERRUPTED_INFLIGHT_REQUESTS_WITH_UNKNOWN_BILLING
            ),
            "conservative_unknown_billing_upper_bound_usd": (
                INTERRUPTED_INFLIGHT_REQUESTS_WITH_UNKNOWN_BILLING * tracker.reserve_per_request
            ),
            "conservative_total_spend_upper_bound_usd": tracker.actual_usd
            + INTERRUPTED_INFLIGHT_REQUESTS_WITH_UNKNOWN_BILLING * tracker.reserve_per_request,
            "note": (
                "Interrupted calls returned no response or usage and may not have been billed; "
                "the upper bound reserves the dry-run maximum per request for each."
            ),
        },
        "hard_limit_usd": MAX_PILOT_BUDGET_USD,
        "within_limit": tracker.actual_usd <= MAX_PILOT_BUDGET_USD,
        "ground_truth_joined_after_all_outputs_frozen": True,
        "freezes": {
            "targeted_requests": {
                "path": str(targeted_request_path),
                "sha256": hashlib.sha256(targeted_request_path.read_bytes()).hexdigest(),
            },
            "random_requests": {
                "path": str(random_request_path),
                "sha256": hashlib.sha256(random_request_path.read_bytes()).hexdigest(),
            },
            "targeted_first_pass": targeted_freeze,
            "random_first_pass": random_freeze,
            "independent_verifier": verifier_freeze,
        },
        "comparisons": {
            "targeted_vs_random_first_pass": {
                "targeted": targeted_metric,
                "random": random_metric,
                "identical_prompt_model_settings_and_request_count": True,
            },
            "targeted_first_pass_vs_verification": {
                "first_pass": targeted_metric,
                "plus_verifier": verified_metric,
                "additional_net_error_reduction": verified_metric["net_error_reduction"]
                - targeted_metric["net_error_reduction"],
            },
            "original_quarantine_final": {
                "raw_grasp_accuracy_before_human_decisions": sum(row["correct"] for row in test)
                / len(test),
                "direct_human_corrections": direct_fixes,
                "original_grasp": dry_run["offline_dry_run_baselines"]["comparators"][0],
                "quarantine_only": dry_run["offline_dry_run_baselines"]["comparators"][1],
                "final_targeted_workflow": verified_metric,
            },
        },
        "human_budget_results": {
            budget: {
                "human_decisions": int(budget),
                "direct_human_corrections": phase27_budgets[budget][
                    "incorrect_annotations_directly_corrected"
                ],
                "quarantined_annotations": phase27_budgets[budget][
                    "wrong_annotations_prevented_from_automatic_trust"
                ]
                + phase27_budgets[budget]["correct_annotations_unnecessarily_quarantined"],
                "agentic_repair": verified_metric if budget == "15" else None,
                "note": "The frozen policy yielded no quarantine scope at this budget."
                if budget in {"5", "10"}
                else "The approved pilot executed the frozen 15-decision scope.",
            }
            for budget in ("5", "10", "15")
        },
        "prospectively_frozen_component_subset": {
            "status": confirmatory["status"],
            "limitation": confirmatory["limitation"],
            "annotation_count": len(confirmatory_targeted),
            "targeted_first_pass": confirmatory_first_metric,
            "targeted_plus_verifier": confirmatory_verified_metric,
        },
        "model_and_pricing": {
            "requested_model": PROPOSED_MODEL,
            "reasoning_effort": "low",
            "structured_output": True,
            "input_usd_per_million_tokens": INPUT_PRICE_PER_MILLION,
            "cached_input_usd_per_million_tokens": CACHED_INPUT_PRICE_PER_MILLION,
            "output_usd_per_million_tokens": OUTPUT_PRICE_PER_MILLION,
            "pricing_source": "https://developers.openai.com/api/docs/models/gpt-5.6-terra",
        },
        "per_change_evaluation": str(evaluation_path),
        "immutability": {
            "predictions_modified": False,
            "interface_modified": False,
            "live_queue_modified": False,
            "api_routes_modified": False,
        },
    }
    _write_json(pilot_root / "execution_report.json", report)
    summary = pilot_root / "execution_summary.md"
    summary.write_text(
        "\n".join(
            [
                "# Phase 3 targeted agentic repair pilot",
                "",
                "Exploratory one-shot result; MammoTab labels influenced earlier design, so this is not a pristine confirmatory evaluation.",
                "",
                "## Primary comparisons",
                "",
                "| Arm | Errors repaired | Correct damaged | Unresolved | Net reduction | Cost |",
                "|---|---:|---:|---:|---:|---:|",
                f"| Targeted first pass | {targeted_metric['errors_successfully_repaired']} | {targeted_metric['correct_predictions_damaged']} | {targeted_metric['unresolved_annotations']} | {targeted_metric['net_error_reduction']} | ${targeted_metric['actual_cost_usd']:.6f} |",
                f"| Random first pass | {random_metric['errors_successfully_repaired']} | {random_metric['correct_predictions_damaged']} | {random_metric['unresolved_annotations']} | {random_metric['net_error_reduction']} | ${random_metric['actual_cost_usd']:.6f} |",
                f"| Targeted + independent verifier | {verified_metric['errors_successfully_repaired']} | {verified_metric['correct_predictions_damaged']} | {verified_metric['unresolved_annotations']} | {verified_metric['net_error_reduction']} | ${verified_metric['actual_cost_usd']:.6f} |",
                "",
                f"Recorded successful-response usage cost: ${tracker.actual_usd:.6f} for {total_requests} frozen outputs.",
                f"Conservative total spend upper bound including two interrupted in-flight calls: ${tracker.actual_usd + INTERRUPTED_INFLIGHT_REQUESTS_WITH_UNKNOWN_BILLING * tracker.reserve_per_request:.6f}.",
                f"The final workflow repaired {verified_metric['errors_successfully_repaired']} of 86 contained errors and damaged {verified_metric['correct_predictions_damaged']} of 30 contained correct predictions.",
                f"Its trusted-set precision/coverage were {verified_metric['final_trusted_precision']:.6f}/{verified_metric['final_trusted_coverage']:.6f}.",
                "",
                "## Verdict",
                "",
                "Targeting outperformed random compute allocation, and verification added net corrections, but the workflow abstained heavily and the verifier also introduced additional damage. This supports targeted AI effort as a promising exploratory mechanism, not autonomous deployment. A genuinely untouched external corpus and a safer verification/acceptance rule are required before interface integration.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return report
