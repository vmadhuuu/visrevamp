"""Conservative acceptance-policy analysis for frozen Phase 3 repair outputs.

Policy decisions are constructed from label-free runtime artifacts before the official
evaluation table is opened. Official labels are used only for retrospective outcome
classification, bootstrap intervals, and the empirical benefit--damage frontier.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ANALYSIS_VERSION = "grasp-acceptance-policy-v1"
BOOTSTRAP_SEED = 20260815
BOOTSTRAP_SAMPLES = 5_000
EXPECTED_TEST_ANNOTATIONS = 5_635
EXPECTED_REGION_ANNOTATIONS = 116
EXPECTED_REGION_ERRORS = 86
EXPECTED_REGION_CORRECT = 30
EXPECTED_DIRECT_HUMAN_FIXES = 7
EXPECTED_FIRST_REPAIRS = 9
EXPECTED_FIRST_DAMAGES = 1
EXPECTED_RANDOM_REPAIRS = 4
EXPECTED_RANDOM_DAMAGES = 2
EXPECTED_VERIFIED_REPAIRS = 18
EXPECTED_VERIFIED_DAMAGES = 5


@dataclass(frozen=True)
class RuntimeRecord:
    target_id: str
    table_id: str
    component_id: str
    original_uri: str
    first_uri: str | None
    verified_uri: str | None
    first_confidence: float
    verifier_confidence: float
    allowed_candidate_uris: tuple[str, ...]
    first_cost: float
    verifier_cost: float
    raw_first: dict[str, Any]
    raw_verifier: dict[str, Any]


@dataclass(frozen=True)
class PolicyDecision:
    final_uri: str
    disposition: str
    deferred: bool
    proposed_change: bool
    accepted_change: bool
    ai_calls: int
    cost_usd: float


@dataclass(frozen=True)
class Policy:
    policy_id: str
    name: str
    rule: str
    decision: Callable[[RuntimeRecord], PolicyDecision]
    policy_status: str = "deployable rule; observed performance is retrospective"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _assert_unique(rows: list[dict[str, Any]], name: str) -> dict[str, dict[str, Any]]:
    indexed = {str(row["target_id"]): row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"{name} contains duplicate target_id values")
    return indexed


def _runtime_records(pilot_root: Path) -> tuple[list[RuntimeRecord], dict[str, Any]]:
    """Load only label-free frozen artifacts and generate the runtime record set."""
    execution = _read_json(pilot_root / "execution_report.json")
    dry_run = _read_json(pilot_root / "dry_run_report.json")
    paths = {
        "targeted_requests": pilot_root / "repair_requests.jsonl",
        "random_requests": pilot_root / "random_repair_requests.jsonl",
        "targeted_first_pass": pilot_root / "targeted_outputs.raw.jsonl",
        "random_first_pass": pilot_root / "random_outputs.raw.jsonl",
        "independent_verifier": pilot_root / "verifier_outputs.raw.jsonl",
    }
    for key, path in paths.items():
        expected = execution["freezes"][key]["sha256"]
        actual = _sha256(path)
        if actual != expected:
            raise ValueError(f"Frozen artifact hash mismatch for {key}: {actual} != {expected}")

    targeted_requests = _read_jsonl(paths["targeted_requests"])
    random_requests = _read_jsonl(paths["random_requests"])
    targeted = _read_jsonl(paths["targeted_first_pass"])
    random_outputs = _read_jsonl(paths["random_first_pass"])
    verifier = _read_jsonl(paths["independent_verifier"])
    targeted_by_id = _assert_unique(targeted, "targeted first-pass outputs")
    verifier_by_id = _assert_unique(verifier, "verifier outputs")
    random_by_id = _assert_unique(random_outputs, "random outputs")
    manifest_rows = pq.read_table(pilot_root / "repair_inputs.parquet").to_pylist()
    manifest_by_id = _assert_unique(manifest_rows, "targeted repair input manifest")

    request_inputs = [json.loads(row["body"]["input"][1]["content"]) for row in targeted_requests]
    random_inputs = [json.loads(row["body"]["input"][1]["content"]) for row in random_requests]
    request_by_id = _assert_unique(request_inputs, "targeted requests")
    random_request_by_id = _assert_unique(random_inputs, "random requests")
    target_ids = set(targeted_by_id)
    if not (
        len(target_ids) == EXPECTED_REGION_ANNOTATIONS
        and target_ids == set(verifier_by_id)
        and target_ids == set(request_by_id)
        and target_ids == set(manifest_by_id)
    ):
        raise ValueError("Targeted request, first-pass, and verifier identifiers do not reconcile")
    if len(random_by_id) != EXPECTED_REGION_ANNOTATIONS or set(random_by_id) != set(
        random_request_by_id
    ):
        raise ValueError("Random request and output identifiers do not reconcile")
    if target_ids & set(random_by_id):
        raise ValueError("Targeted and random control identifiers unexpectedly overlap")

    expected_scope_hash = dry_run["frozen_quarantine"]["target_ids_sha256"]
    actual_scope_hash = hashlib.sha256("\n".join(sorted(target_ids)).encode()).hexdigest()
    if actual_scope_hash != expected_scope_hash:
        raise ValueError("Frozen 116-item quarantine identifier hash does not reconcile")

    records = []
    for target_id in sorted(target_ids):
        first = targeted_by_id[target_id]
        verified = verifier_by_id[target_id]
        request = request_by_id[target_id]
        manifest = manifest_by_id[target_id]
        if first["evidence"] != request:
            raise ValueError(f"First-pass evidence differs from frozen request for {target_id}")
        if verified["first_pass_repaired_prediction"] != first["final_uri_first_pass"]:
            raise ValueError(f"Verifier proposal linkage mismatch for {target_id}")
        if verified["evidence"]["target_id"] != target_id:
            raise ValueError(f"Verifier evidence identifier mismatch for {target_id}")
        records.append(
            RuntimeRecord(
                target_id=target_id,
                table_id=str(manifest["table_id"]),
                component_id=str(manifest["component_id"]),
                original_uri=str(request["current_grasp_prediction"]["uri"]),
                first_uri=first.get("final_uri_first_pass"),
                verified_uri=verified.get("final_uri_verified"),
                first_confidence=float(first["parsed_output"]["confidence"]),
                verifier_confidence=float(verified["parsed_output"]["confidence"]),
                allowed_candidate_uris=tuple(request["allowed_candidate_uris"]),
                first_cost=float(first["cost_usd"]),
                verifier_cost=float(verified["cost_usd"]),
                raw_first=first,
                raw_verifier=verified,
            )
        )
    validation = {
        "runtime_decisions_generated_before_labels_loaded": True,
        "targeted_rows": len(records),
        "targeted_unique_ids": len(target_ids),
        "verifier_unique_ids": len(verifier_by_id),
        "random_unique_ids": len(random_by_id),
        "targeted_verifier_missing_or_mismatched_ids": 0,
        "targeted_manifest_missing_or_mismatched_ids": 0,
        "targeted_random_overlap": 0,
        "target_ids_sha256": actual_scope_hash,
        "frozen_hashes_verified": {key: _sha256(path) for key, path in paths.items()},
        "repair_input_manifest_sha256": _sha256(pilot_root / "repair_inputs.parquet"),
        "full_experiment_successful_calls": len(targeted) + len(verifier) + len(random_outputs),
        "full_experiment_recorded_cost_usd": sum(
            float(row["cost_usd"]) for row in targeted + verifier + random_outputs
        ),
    }
    return records, validation


def _make_decision(
    record: RuntimeRecord,
    uri: str | None,
    *,
    deferred: bool,
    proposed_change: bool,
    verifier_called: bool,
) -> PolicyDecision:
    final_uri = record.original_uri if uri is None else uri
    accepted = final_uri != record.original_uri and not deferred
    if deferred:
        disposition = "defer_human_review_retain_original_for_evaluation"
        final_uri = record.original_uri
    elif accepted:
        disposition = "accept_ai_change"
    else:
        disposition = "preserve_original"
    return PolicyDecision(
        final_uri=final_uri,
        disposition=disposition,
        deferred=deferred,
        proposed_change=proposed_change,
        accepted_change=accepted,
        ai_calls=1 + int(verifier_called),
        cost_usd=record.first_cost + (record.verifier_cost if verifier_called else 0.0),
    )


def _policies() -> list[Policy]:
    def preserve(record: RuntimeRecord) -> PolicyDecision:
        return PolicyDecision(record.original_uri, "preserve_original", False, False, False, 0, 0.0)

    def first(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.first_uri is not None and record.first_uri != record.original_uri
        return _make_decision(
            record,
            record.first_uri,
            deferred=record.first_uri is None,
            proposed_change=proposed,
            verifier_called=False,
        )

    def complete_verifier(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.verified_uri is not None and record.verified_uri != record.original_uri
        return _make_decision(
            record,
            record.verified_uri,
            deferred=record.verified_uri is None,
            proposed_change=proposed,
            verifier_called=True,
        )

    def agreement_preserve(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.first_uri is not None and record.first_uri != record.original_uri
        verifier_called = proposed
        agreed_change = proposed and record.first_uri == record.verified_uri
        uri = record.first_uri if agreed_change else record.original_uri
        return _make_decision(
            record,
            uri,
            deferred=False,
            proposed_change=proposed,
            verifier_called=verifier_called,
        )

    def agreement_defer(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.first_uri is not None and record.first_uri != record.original_uri
        agreed = record.first_uri == record.verified_uri and record.first_uri is not None
        uri = record.first_uri if agreed else None
        return _make_decision(
            record,
            uri,
            deferred=not agreed,
            proposed_change=proposed,
            verifier_called=True,
        )

    def high_confidence_agreement(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.first_uri is not None and record.first_uri != record.original_uri
        first_gate = proposed and record.first_confidence >= 0.90
        verifier_called = first_gate
        accepted = (
            first_gate
            and record.first_uri == record.verified_uri
            and record.verifier_confidence >= 0.90
        )
        if record.first_uri == record.original_uri:
            return _make_decision(
                record,
                record.original_uri,
                deferred=False,
                proposed_change=False,
                verifier_called=False,
            )
        return _make_decision(
            record,
            record.first_uri if accepted else None,
            deferred=not accepted,
            proposed_change=proposed,
            verifier_called=verifier_called,
        )

    def candidate_supported_agreement(record: RuntimeRecord) -> PolicyDecision:
        proposed = record.first_uri is not None and record.first_uri != record.original_uri
        first_gate = proposed and record.first_uri in set(record.allowed_candidate_uris)
        verifier_called = first_gate
        accepted = first_gate and record.first_uri == record.verified_uri
        if record.first_uri == record.original_uri:
            return _make_decision(
                record,
                record.original_uri,
                deferred=False,
                proposed_change=False,
                verifier_called=False,
            )
        return _make_decision(
            record,
            record.first_uri if accepted else None,
            deferred=not accepted,
            proposed_change=proposed,
            verifier_called=verifier_called,
        )

    return [
        Policy(
            "preserve_original",
            "Preserve all originals",
            "Make no repair calls and preserve every original GRASP prediction.",
            preserve,
        ),
        Policy(
            "accept_first_pass",
            "Accept first pass",
            "Accept every resolved non-original first-pass result; defer first-pass abstentions.",
            first,
        ),
        Policy(
            "accept_complete_verifier",
            "Accept complete verifier",
            "Run both calls for every item and accept each resolved verifier result.",
            complete_verifier,
        ),
        Policy(
            "agreement_preserve",
            "Agreement; otherwise preserve",
            "Verify first-pass changes and accept only identical non-original URIs; otherwise preserve GRASP.",
            agreement_preserve,
        ),
        Policy(
            "agreement_defer",
            "Agreement; otherwise defer",
            "Accept identical resolved results; defer every disagreement or joint abstention.",
            agreement_defer,
        ),
        Policy(
            "high_confidence_agreement",
            "High-confidence agreement",
            "Accept an agreed change only when both self-reported confidences are at least 0.90; otherwise defer.",
            high_confidence_agreement,
        ),
        Policy(
            "candidate_supported_agreement",
            "Candidate-supported agreement",
            "Accept only an agreed non-original URI present in the supplied candidate whitelist; otherwise defer.",
            candidate_supported_agreement,
        ),
    ]


def _outcome(original_correct: bool, final_correct: bool, changed: bool) -> str:
    if changed and not original_correct and final_correct:
        return "repaired error"
    if changed and original_correct and not final_correct:
        return "damaged correct annotation"
    if changed and not original_correct and not final_correct:
        return "changed incorrect annotation but still incorrect"
    if changed and original_correct and final_correct:
        return "changed correct annotation but remained correct"
    return "unchanged correct annotation" if original_correct else "unchanged incorrect annotation"


def _accepts(label: dict[str, Any], uri: str) -> bool:
    if label["label_state"] == "NIL":
        return uri == "NIL"
    return uri in set(label.get("accepted_uris") or [])


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _bootstrap(
    row_metrics: list[dict[str, int]], samples: int, seed: int
) -> dict[str, float | None]:
    rng = random.Random(seed)
    repairs: list[float] = []
    damages: list[float] = []
    nets: list[float] = []
    precisions: list[float] = []
    for _ in range(samples):
        sampled = [row_metrics[rng.randrange(len(row_metrics))] for _ in row_metrics]
        repaired = sum(row["repair"] for row in sampled)
        damaged = sum(row["damage"] for row in sampled)
        wrong_to_wrong = sum(row["wrong_to_wrong"] for row in sampled)
        denominator = repaired + damaged + wrong_to_wrong
        repairs.append(float(repaired))
        damages.append(float(damaged))
        nets.append(float(repaired - damaged))
        if denominator:
            precisions.append(repaired / denominator)
    result: dict[str, float | None] = {}
    for name, values in (("repairs", repairs), ("damages", damages), ("net", nets)):
        result[f"{name}_ci95_low"] = _quantile(values, 0.025)
        result[f"{name}_ci95_high"] = _quantile(values, 0.975)
    result["precision_ci95_low"] = _quantile(precisions, 0.025) if precisions else None
    result["precision_ci95_high"] = _quantile(precisions, 0.975) if precisions else None
    return result


def _candidate_metrics(
    candidates: list[dict[str, Any]],
) -> tuple[float | None, float | None, float | None]:
    scores = sorted((float(item["ranker_score"]) for item in candidates), reverse=True)
    top = scores[0] if scores else None
    second = scores[1] if len(scores) > 1 else None
    margin = top - second if top is not None and second is not None else None
    return top, second, margin


def _is_pareto(summary: dict[str, Any], all_summaries: list[dict[str, Any]]) -> bool:
    maximize = ("errors_repaired", "net_error_reduction", "retained_or_trusted_coverage")
    minimize = (
        "correct_annotations_damaged",
        "annotations_deferred_for_human_review",
        "estimated_cost_usd",
        "changes_accepted",
    )
    for other in all_summaries:
        if other["policy_id"] == summary["policy_id"]:
            continue
        no_worse = all(other[key] >= summary[key] for key in maximize) and all(
            other[key] <= summary[key] for key in minimize
        )
        strictly_better = any(other[key] > summary[key] for key in maximize) or any(
            other[key] < summary[key] for key in minimize
        )
        if no_worse and strictly_better:
            return False
    return True


def _frontier_svg(summaries: list[dict[str, Any]], path: Path) -> None:
    width, height = 760, 450
    left, right, top, bottom = 70, 30, 38, 65
    plot_w, plot_h = width - left - right, height - top - bottom
    max_damage = max(row["correct_annotations_damaged"] for row in summaries) or 1
    max_repairs = max(row["errors_repaired"] for row in summaries) or 1
    abbreviations = {
        "preserve_original": "Preserve",
        "accept_first_pass": "First",
        "accept_complete_verifier": "Verifier",
        "agreement_preserve": "Agree/preserve",
        "agreement_defer": "Agree/defer",
        "high_confidence_agreement": "High-conf",
        "candidate_supported_agreement": "Candidate",
    }
    colors = {True: "#0b6e4f", False: "#8b95a1"}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        "<style>text{font-family:system-ui,sans-serif;fill:#20262e}.axis{stroke:#4b5563;stroke-width:1}.grid{stroke:#d9dee5;stroke-width:1}.label{font-size:12px}.title{font-size:17px;font-weight:600}</style>",
        f'<text x="{width / 2}" y="23" text-anchor="middle" class="title">Retrospective benefit–damage frontier (116-item enriched region)</text>',
    ]
    for damage in range(max_damage + 1):
        x = left + damage / max_damage * plot_w
        parts.append(f'<line x1="{x}" y1="{top}" x2="{x}" y2="{top + plot_h}" class="grid"/>')
        parts.append(
            f'<text x="{x}" y="{top + plot_h + 20}" text-anchor="middle" class="label">{damage}</text>'
        )
    for repairs in range(0, max_repairs + 1, 3):
        y = top + plot_h - repairs / max_repairs * plot_h
        parts.append(f'<line x1="{left}" y1="{y}" x2="{left + plot_w}" y2="{y}" class="grid"/>')
        parts.append(
            f'<text x="{left - 10}" y="{y + 4}" text-anchor="end" class="label">{repairs}</text>'
        )
    parts.extend(
        [
            f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" class="axis"/>',
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" class="axis"/>',
            f'<text x="{left + plot_w / 2}" y="{height - 15}" text-anchor="middle">Correct annotations damaged (minimize)</text>',
            f'<text x="18" y="{top + plot_h / 2}" text-anchor="middle" transform="rotate(-90 18 {top + plot_h / 2})">Errors repaired (maximize)</text>',
        ]
    )
    offsets: dict[tuple[int, int], int] = {}
    for row in summaries:
        damage = row["correct_annotations_damaged"]
        repairs = row["errors_repaired"]
        x = left + damage / max_damage * plot_w
        y = top + plot_h - repairs / max_repairs * plot_h
        key = (damage, repairs)
        offset = offsets.get(key, 0)
        offsets[key] = offset + 1
        dy = -10 - offset * 15
        color = colors[bool(row["retrospective_pareto_optimal"])]
        parts.append(
            f'<circle cx="{x}" cy="{y}" r="7" fill="{color}" stroke="white" stroke-width="2"/>'
        )
        label = html.escape(abbreviations[row["policy_id"]])
        parts.append(f'<text x="{x + 10}" y="{y + dy}" class="label">{label}</text>')
    parts.append(
        '<text x="560" y="420" class="label" fill="#0b6e4f">Green = Pareto-optimal in evaluated set</text>'
    )
    parts.append("</svg>\n")
    path.write_text("\n".join(parts), encoding="utf-8")


def run_acceptance_policy_analysis(
    data_root: Path,
    pilot_root: Path,
    phase1_root: Path,
    output_root: Path,
    *,
    bootstrap_samples: int = BOOTSTRAP_SAMPLES,
    bootstrap_seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)

    # The isolation boundary is intentional: no official labels are loaded above this line.
    runtime_records, validation = _runtime_records(pilot_root)
    policies = _policies()
    decisions = {
        policy.policy_id: {record.target_id: policy.decision(record) for record in runtime_records}
        for policy in policies
    }

    # Evaluation-only inputs are opened only after every policy decision is frozen in memory.
    evaluated_path = (
        data_root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
    )
    phase1_path = phase1_root / "pattern_features.parquet"
    evaluated_rows = pq.read_table(evaluated_path).to_pylist()
    evaluated_by_id = _assert_unique(evaluated_rows, "official evaluation targets")
    phase_cases = pq.read_table(
        phase1_path, columns=["member_target_ids", "component_id", "split"]
    ).to_pylist()
    target_components: dict[str, str] = {}
    target_splits: dict[str, str] = {}
    for case in phase_cases:
        for target_id in case["member_target_ids"]:
            if target_id in target_splits:
                raise ValueError(f"Phase 1 target appears more than once: {target_id}")
            target_splits[target_id] = case["split"]
            target_components[target_id] = case["component_id"]
    test_ids = {target_id for target_id, split in target_splits.items() if split == "test"}
    if len(test_ids) != EXPECTED_TEST_ANNOTATIONS:
        raise ValueError(
            f"Frozen test denominator mismatch: {len(test_ids)} != {EXPECTED_TEST_ANNOTATIONS}"
        )
    missing_labels = {record.target_id for record in runtime_records} - set(evaluated_by_id)
    if missing_labels:
        raise ValueError(
            f"Targeted identifiers missing official evaluation rows: {sorted(missing_labels)}"
        )
    if not {record.target_id for record in runtime_records} <= test_ids:
        raise ValueError("A targeted annotation falls outside the frozen test split")

    region_labels = [evaluated_by_id[record.target_id] for record in runtime_records]
    original_errors = sum(not row["correct"] for row in region_labels)
    original_correct = sum(row["correct"] for row in region_labels)
    if (original_errors, original_correct) != (EXPECTED_REGION_ERRORS, EXPECTED_REGION_CORRECT):
        raise ValueError(
            "Frozen risky-region composition mismatch: "
            f"{original_errors} errors/{original_correct} correct != "
            f"{EXPECTED_REGION_ERRORS}/{EXPECTED_REGION_CORRECT}"
        )
    raw_test_correct = sum(bool(evaluated_by_id[target_id]["correct"]) for target_id in test_ids)
    post_human_correct = raw_test_correct + EXPECTED_DIRECT_HUMAN_FIXES

    canonical_rows: list[dict[str, Any]] = []
    per_policy_rows: dict[str, list[dict[str, int]]] = {policy.policy_id: [] for policy in policies}
    for record in runtime_records:
        first = record.raw_first
        verifier = record.raw_verifier
        evidence = first["evidence"]
        label = evaluated_by_id[record.target_id]
        if str(label["predicted_entity_uri"]) != record.original_uri:
            raise ValueError(f"Original GRASP prediction mismatch for {record.target_id}")
        cell = evidence["cell"]
        if (
            str(label["table_id"]) != record.table_id
            or int(label["row_index"]) != int(cell["row_index"])
            or int(label["column_index"]) != int(cell["column_index"])
        ):
            raise ValueError(f"Coordinate mismatch for {record.target_id}")
        if target_components[record.target_id] != record.component_id:
            raise ValueError(f"Component identifier mismatch for {record.target_id}")
        candidates = list(evidence["retrieved_candidates"])
        top_score, second_score, score_margin = _candidate_metrics(candidates)
        row: dict[str, Any] = {
            "target_id": record.target_id,
            "table_id": record.table_id,
            "row_index": int(cell["row_index"]),
            "column_index": int(cell["column_index"]),
            "cell_id": None,
            "cell_identifier_status": (
                "no separate cell ID is stored; target_id is the stable annotation identifier"
            ),
            "component_id": record.component_id,
            "cell_value": str(cell["value"]),
            "column_header": str(cell["column_header"]),
            "original_grasp_prediction": record.original_uri,
            "original_grasp_label": str(evidence["current_grasp_prediction"]["label"]),
            "original_grasp_is_nil": bool(evidence["current_grasp_prediction"]["is_nil"]),
            "original_grasp_predicted_role": str(
                evidence["current_grasp_prediction"]["predicted_role"]
            ),
            "first_pass_prediction": record.first_uri,
            "verifier_prediction": record.verified_uri,
            "first_pass_decision": str(first["validated_output"]["decision"]),
            "verifier_decision": str(verifier["verifier_decision"]),
            "first_pass_changed_original": (
                record.first_uri is not None and record.first_uri != record.original_uri
            ),
            "verifier_relation_to_first_pass": (
                "confirmed_joint_abstention"
                if record.first_uri is None and record.verified_uri is None
                else "confirmed_first_pass"
                if record.first_uri == record.verified_uri
                else "changed_first_pass"
            ),
            "candidate_entities_json": _canonical_json(candidates),
            "allowed_candidate_uris_json": _canonical_json(list(record.allowed_candidate_uris)),
            "context_json": _canonical_json(evidence["context"]),
            "quarantine_reason_json": _canonical_json(evidence["quarantine"]),
            "candidate_count": len(candidates),
            "top_candidate_ranker_score": top_score,
            "second_candidate_ranker_score": second_score,
            "candidate_ranker_score_margin": score_margin,
            "first_pass_prediction_in_candidate_set": (
                record.first_uri in set(record.allowed_candidate_uris)
                if record.first_uri is not None
                else False
            ),
            "first_pass_self_reported_confidence": record.first_confidence,
            "first_pass_rationale": str(first["parsed_output"]["reason"]),
            "verifier_self_reported_confidence": record.verifier_confidence,
            "verifier_rationale": str(verifier["parsed_output"]["reason"]),
            "first_pass_input_tokens": int(first["input_tokens"]),
            "first_pass_cached_input_tokens": int(first["cached_input_tokens"]),
            "first_pass_output_tokens": int(first["output_tokens"]),
            "first_pass_cost_usd": record.first_cost,
            "first_pass_requested_model": str(first["requested_model"]),
            "first_pass_returned_model": str(first["returned_model"]),
            "first_pass_response_id": str(first["response_id"]),
            "first_pass_latency_ms": float(first["latency_ms"]),
            "verifier_input_tokens": int(verifier["input_tokens"]),
            "verifier_cached_input_tokens": int(verifier["cached_input_tokens"]),
            "verifier_output_tokens": int(verifier["output_tokens"]),
            "verifier_cost_usd": record.verifier_cost,
            "verifier_requested_model": str(verifier["requested_model"]),
            "verifier_returned_model": str(verifier["returned_model"]),
            "verifier_response_id": str(verifier["response_id"]),
            "verifier_latency_ms": float(verifier["latency_ms"]),
            "official_label": str(label["official_label"]),
            "accepted_official_uris_json": _canonical_json(label.get("accepted_uris") or []),
            "official_label_state": str(label["label_state"]),
            "original_correct": bool(label["correct"]),
        }
        for policy in policies:
            decision = decisions[policy.policy_id][record.target_id]
            final_correct = _accepts(label, decision.final_uri)
            changed = decision.final_uri != record.original_uri
            outcome = _outcome(bool(label["correct"]), final_correct, changed)
            prefix = policy.policy_id
            row[f"{prefix}__final_prediction"] = decision.final_uri
            row[f"{prefix}__disposition"] = decision.disposition
            row[f"{prefix}__deferred"] = decision.deferred
            row[f"{prefix}__final_correct"] = final_correct
            row[f"{prefix}__outcome_category"] = outcome
            per_policy_rows[prefix].append(
                {
                    "repair": int(outcome == "repaired error"),
                    "damage": int(outcome == "damaged correct annotation"),
                    "wrong_to_wrong": int(
                        outcome == "changed incorrect annotation but still incorrect"
                    ),
                    "correct_to_correct": int(
                        outcome == "changed correct annotation but remained correct"
                    ),
                }
            )
        canonical_rows.append(row)

    summaries: list[dict[str, Any]] = []
    for policy in policies:
        policy_decisions = list(decisions[policy.policy_id].values())
        outcomes = per_policy_rows[policy.policy_id]
        repaired = sum(row["repair"] for row in outcomes)
        damaged = sum(row["damage"] for row in outcomes)
        wrong_to_wrong = sum(row["wrong_to_wrong"] for row in outcomes)
        correct_to_correct = sum(row["correct_to_correct"] for row in outcomes)
        consequential = repaired + damaged + wrong_to_wrong
        net = repaired - damaged
        deferred = sum(decision.deferred for decision in policy_decisions)
        summary: dict[str, Any] = {
            "policy_id": policy.policy_id,
            "policy_name": policy.name,
            "policy_status": policy.policy_status,
            "rule": policy.rule,
            "ai_calls_required": sum(decision.ai_calls for decision in policy_decisions),
            "estimated_cost_usd": sum(decision.cost_usd for decision in policy_decisions),
            "annotations_examined": EXPECTED_REGION_ANNOTATIONS,
            "changes_proposed": sum(decision.proposed_change for decision in policy_decisions),
            "changes_accepted": sum(decision.accepted_change for decision in policy_decisions),
            "errors_repaired": repaired,
            "correct_annotations_damaged": damaged,
            "incorrect_to_different_incorrect": wrong_to_wrong,
            "correct_to_different_correct": correct_to_correct,
            "net_error_reduction": net,
            "accepted_consequential_change_precision": repaired / consequential
            if consequential
            else None,
            "proportion_of_13_net_retained": net / 13,
            "remaining_errors_in_risky_region": EXPECTED_REGION_ERRORS - net,
            "resulting_whole_test_accuracy": (post_human_correct + net) / EXPECTED_TEST_ANNOTATIONS,
            "annotations_deferred_for_human_review": deferred,
            "risky_region_nondeferred_coverage": (EXPECTED_REGION_ANNOTATIONS - deferred)
            / EXPECTED_REGION_ANNOTATIONS,
            "retained_or_trusted_coverage": (EXPECTED_TEST_ANNOTATIONS - deferred)
            / EXPECTED_TEST_ANNOTATIONS,
        }
        summary.update(
            _bootstrap(
                outcomes,
                bootstrap_samples,
                bootstrap_seed
                + sum((index + 1) * ord(char) for index, char in enumerate(policy.policy_id)),
            )
        )
        summaries.append(summary)
    for summary in summaries:
        summary["retrospective_pareto_optimal"] = _is_pareto(summary, summaries)

    by_id = {row["policy_id"]: row for row in summaries}
    if (
        by_id["accept_first_pass"]["errors_repaired"],
        by_id["accept_first_pass"]["correct_annotations_damaged"],
    ) != (EXPECTED_FIRST_REPAIRS, EXPECTED_FIRST_DAMAGES):
        raise ValueError("Targeted first-pass aggregate findings do not reproduce")
    if (
        by_id["accept_complete_verifier"]["errors_repaired"],
        by_id["accept_complete_verifier"]["correct_annotations_damaged"],
    ) != (EXPECTED_VERIFIED_REPAIRS, EXPECTED_VERIFIED_DAMAGES):
        raise ValueError("Targeted-plus-verifier aggregate findings do not reproduce")

    random_rows = _read_jsonl(pilot_root / "random_outputs.raw.jsonl")
    random_metrics = {
        "repairs": 0,
        "damages": 0,
        "wrong_to_wrong": 0,
        "original_errors": 0,
        "original_correct": 0,
        "proposed_changes": 0,
        "deferred": 0,
    }
    for output in random_rows:
        label = evaluated_by_id[output["target_id"]]
        random_metrics["original_errors"] += int(not label["correct"])
        random_metrics["original_correct"] += int(label["correct"])
        uri = output.get("final_uri_first_pass")
        if uri is None:
            random_metrics["deferred"] += 1
            continue
        changed = uri != label["predicted_entity_uri"]
        random_metrics["proposed_changes"] += int(changed)
        final_correct = _accepts(label, uri)
        outcome = _outcome(bool(label["correct"]), final_correct, changed)
        random_metrics["repairs"] += int(outcome == "repaired error")
        random_metrics["damages"] += int(outcome == "damaged correct annotation")
        random_metrics["wrong_to_wrong"] += int(
            outcome == "changed incorrect annotation but still incorrect"
        )
    if (random_metrics["repairs"], random_metrics["damages"]) != (
        EXPECTED_RANDOM_REPAIRS,
        EXPECTED_RANDOM_DAMAGES,
    ):
        raise ValueError("Random first-pass aggregate findings do not reproduce")
    random_consequential = (
        random_metrics["repairs"] + random_metrics["damages"] + random_metrics["wrong_to_wrong"]
    )
    random_metrics["net"] = random_metrics["repairs"] - random_metrics["damages"]
    random_metrics["accepted_consequential_change_precision"] = (
        random_metrics["repairs"] / random_consequential
    )
    random_metrics["remaining_errors"] = random_metrics["original_errors"] - random_metrics["net"]
    random_metrics["resulting_whole_test_accuracy"] = (
        post_human_correct + random_metrics["net"]
    ) / EXPECTED_TEST_ANNOTATIONS

    validation.update(
        {
            "official_evaluation_rows": len(evaluated_by_id),
            "frozen_test_annotations": len(test_ids),
            "targeted_ids_missing_official_labels": 0,
            "targeted_ids_outside_test_split": 0,
            "risky_region_original_errors": original_errors,
            "risky_region_original_correct": original_correct,
            "raw_test_correct_before_human_decisions": raw_test_correct,
            "direct_human_fixes": EXPECTED_DIRECT_HUMAN_FIXES,
            "post_human_baseline_correct": post_human_correct,
            "post_human_baseline_accuracy": post_human_correct / EXPECTED_TEST_ANNOTATIONS,
            "targeted_first_pass_repairs": EXPECTED_FIRST_REPAIRS,
            "targeted_first_pass_damages": EXPECTED_FIRST_DAMAGES,
            "random_first_pass_repairs": random_metrics["repairs"],
            "random_first_pass_damages": random_metrics["damages"],
            "random_first_pass_original_errors": random_metrics["original_errors"],
            "random_first_pass_original_correct": random_metrics["original_correct"],
            "random_first_pass_proposed_changes": random_metrics["proposed_changes"],
            "random_first_pass_deferred": random_metrics["deferred"],
            "random_first_pass_accepted_consequential_change_precision": random_metrics[
                "accepted_consequential_change_precision"
            ],
            "targeted_plus_verifier_repairs": EXPECTED_VERIFIED_REPAIRS,
            "targeted_plus_verifier_damages": EXPECTED_VERIFIED_DAMAGES,
            "evaluated_targets_sha256": _sha256(evaluated_path),
            "phase1_features_sha256": _sha256(phase1_path),
            "all_immutable_findings_reproduced": True,
        }
    )

    damage_constraints = []
    for maximum in (0, 1, 2, None):
        eligible = [
            row
            for row in summaries
            if maximum is None or row["correct_annotations_damaged"] <= maximum
        ]
        best_net = max(row["net_error_reduction"] for row in eligible)
        best = [row for row in eligible if row["net_error_reduction"] == best_net]
        best.sort(
            key=lambda row: (
                -row["errors_repaired"],
                row["changes_accepted"],
                row["annotations_deferred_for_human_review"],
                row["estimated_cost_usd"],
                row["policy_id"],
            )
        )
        damage_constraints.append(
            {
                "maximum_damage": maximum,
                "selection_status": "retrospective observed-outcome constraint",
                "best_policy_id": best[0]["policy_id"],
                "co_best_net_policy_ids": sorted(row["policy_id"] for row in best),
                "net_error_reduction": best_net,
                "errors_repaired": best[0]["errors_repaired"],
                "correct_annotations_damaged": best[0]["correct_annotations_damaged"],
            }
        )

    provenance = {
        "stable_join_identifier": "target_id (m25-...); unique in every joined artifact",
        "separate_cell_identifier": "not stored",
        "field_dictionary": {
            "target_id": "stable annotation ID copied through request/output/evaluation artifacts",
            "table_id": "stable table ID from repair_inputs.parquet; checked against evaluation row",
            "row_index,column_index": "zero-based cell coordinates from frozen request evidence",
            "cell_id": "null because no separate cell identifier is stored",
            "component_id": "Phase 1 leakage-safe split component ID, checked against repair manifest",
            "cell_value,column_header,context_json": "label-free request context shown to both models",
            "original_grasp_*": "published GRASP prediction snapshot in the frozen request",
            "first_pass_prediction": "validator-derived final_uri_first_pass; null means abstention",
            "verifier_prediction": "validator-derived final_uri_verified; null means abstention",
            "*_decision": "validated structured model action, not an official-label judgment",
            "verifier_relation_to_first_pass": "derived URI equality/change relation, labels unused",
            "candidate_entities_json": (
                "cached candidates supplied in the request: URI, label, description, aliases, types, "
                "retrieval_score, semantic_similarity, ranker_score, and component ranker_signals"
            ),
            "allowed_candidate_uris_json": "frozen URI whitelist enforced by the response validator",
            "top/second_candidate_ranker_score,margin": "derived from frozen ranker_score values",
            "quarantine_reason_json": "observable Phase 2.7 quarantine rule and validation rate snapshot",
            "*_self_reported_confidence": "uncalibrated 0--1 value emitted by the corresponding model",
            "*_rationale": "model-generated reason stored before official labels were joined",
            "*_tokens,*_cost_usd": "provider-recorded response usage and price reconstruction",
            "*_model,*_response_id,*_latency_ms": "frozen response provenance and timing",
            "official_label,accepted_official_uris,label_state": (
                "evaluation-only MammoTab25 answer fields loaded after all policy decisions"
            ),
            "original_correct,*__final_correct,*__outcome_category": (
                "retrospective official-label classifications; never runtime policy inputs"
            ),
            "*__final_prediction,*__disposition,*__deferred": (
                "policy decision trace; deferred rows retain GRASP only for evaluation accounting"
            ),
        },
        "unavailable_runtime_fields": [
            "GRASP confidence",
            "GRASP uncertainty",
            "calibrated probability of repair",
            "calibrated probability of damage",
            "a separate stable cell_id",
        ],
        "confidence_warning": (
            "Phase 3 confidence is self-reported and uncalibrated; it is not a calibrated estimate "
            "of expected benefit or damage."
        ),
    }

    pq.write_table(
        pa.Table.from_pylist(canonical_rows),
        output_root / "canonical_annotations.parquet",
        compression="zstd",
    )
    summary_path = output_root / "policy_summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    (output_root / "policy_summary.json").write_text(
        json.dumps(summaries, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    frontier = {
        "status": "retrospective empirical frontier; unavailable to a deployed interface",
        "objectives": {
            "maximize": ["repairs", "net error reduction", "retained or trusted coverage"],
            "minimize": ["damage", "human deferrals", "AI cost", "accepted changes"],
        },
        "pareto_policy_ids": [
            row["policy_id"] for row in summaries if row["retrospective_pareto_optimal"]
        ],
        "damage_constraints": damage_constraints,
    }
    (output_root / "frontier.json").write_text(
        json.dumps(frontier, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_root / "validation.json").write_text(
        json.dumps(validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_root / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _frontier_svg(summaries, output_root / "benefit_damage_frontier.svg")

    def fmt_precision(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.3f}"

    table_lines = []
    for row in summaries:
        table_lines.append(
            "| {name} | {calls} | ${cost:.3f} | {proposed} | {accepted} | {repairs} | "
            "{damage} | {wrong} | {net} | {precision} | {retained:.1%} | {remaining} | "
            "{accuracy:.2%} | {deferred} |".format(
                name=row["policy_name"],
                calls=row["ai_calls_required"],
                cost=row["estimated_cost_usd"],
                proposed=row["changes_proposed"],
                accepted=row["changes_accepted"],
                repairs=row["errors_repaired"],
                damage=row["correct_annotations_damaged"],
                wrong=row["incorrect_to_different_incorrect"],
                net=row["net_error_reduction"],
                precision=fmt_precision(row["accepted_consequential_change_precision"]),
                retained=row["proportion_of_13_net_retained"],
                remaining=row["remaining_errors_in_risky_region"],
                accuracy=row["resulting_whole_test_accuracy"],
                deferred=row["annotations_deferred_for_human_review"],
            )
        )

    agreement = by_id["agreement_preserve"]
    verified = by_id["accept_complete_verifier"]
    first_summary = by_id["accept_first_pass"]
    high_conf = by_id["high_confidence_agreement"]
    candidate = by_id["candidate_supported_agreement"]
    full_cost = validation["full_experiment_recorded_cost_usd"]
    execution = _read_json(pilot_root / "execution_report.json")
    upper_cost = execution["cost_accounting"]["conservative_total_spend_upper_bound_usd"]
    report = "\n".join(
        [
            "# Frozen Phase 3 conservative acceptance-policy analysis",
            "",
            "This is an exploratory retrospective analysis of already frozen outputs. It makes no "
            "provider calls and changes no annotations or interface state. All policy decisions are "
            "generated from runtime-available fields before official labels are loaded.",
            "",
            "## Data inventory and provenance",
            "",
            "| Artifact | Role | Validation |",
            "|---|---|---|",
            "| `repair_requests.jsonl` | 116 label-free targeted requests; cell/context, original GRASP, cached candidates, quarantine reason | SHA-256 matches execution freeze |",
            "| `targeted_outputs.raw.jsonl` | First-pass prediction, validated action, self-reported confidence/rationale, tokens, cost | 116 unique IDs; frozen SHA-256 matches |",
            "| `verifier_outputs.raw.jsonl` | Independent verifier result over the first-pass proposal and same evidence | Same 116 IDs; frozen SHA-256 matches |",
            "| `random_outputs.raw.jsonl` | Same-compute random first-pass control | 116 unique, disjoint IDs; frozen SHA-256 matches |",
            "| published GRASP source/evaluation | Immutable original predictions and post-decision official outcome labels | 84,907 unique IDs; source manifest says imported unchanged |",
            "| Phase 1 pattern features | Frozen component and test-split membership | 5,635 test annotations |",
            "| annotation-run ranker output | Origin of cached candidate lists used to build requests | Request snapshots, not the mutable run file, are policy inputs |",
            "",
            "`target_id` is the stable one-to-one join key. Table ID plus zero-based row and column "
            "coordinates are stored, but no separate stable `cell_id` exists. Candidate ranker and "
            "retrieval scores are available. GRASP confidence/uncertainty is unavailable. Phase 3 "
            "confidence and rationale are genuine frozen fields, but confidence is self-reported and "
            "uncalibrated—not an expected-benefit or expected-damage probability.",
            "",
            "Usable runtime fields have these exact meanings: `final_uri_first_pass` and "
            "`final_uri_verified` are validator-derived predictions (null means abstention); structured "
            "decisions are validated actions; confidences and reasons are uncalibrated model outputs; "
            "candidate URI/label/description/aliases/types and retrieval, semantic, ranker, and component "
            "signals are cached request evidence; the allowed-URI list is the enforced whitelist; "
            "quarantine fields are the observable Phase 2.7 rule snapshot; token, response, model, latency, "
            "and cost fields are frozen call provenance. Official label, accepted URI set, label state, "
            "correctness, outcomes, and frontier membership are evaluation-only. `provenance.json` gives "
            "the canonical column-level dictionary.",
            "",
            "## Aggregate reconciliation",
            "",
            f"The frozen test split has **{EXPECTED_TEST_ANNOTATIONS:,}** annotations. After 15 "
            f"simulated decisions, seven direct human fixes yield {post_human_correct:,}/"
            f"{EXPECTED_TEST_ANNOTATIONS:,} = **{post_human_correct / EXPECTED_TEST_ANNOTATIONS:.4%}**. "
            f"The risky region is exactly **116 = 86 originally incorrect + 30 originally correct**.",
            "",
            "| Frozen arm | Calls | Examined | Proposed/accepted | Repairs | Damages | Wrong→wrong | Conseq. precision | Deferred | Errors left in arm | Whole-test acc. | Net | Cost |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            f"| Targeted first pass | 116 | 116 | {first_summary['changes_proposed']}/{first_summary['changes_accepted']} | 9 | 1 | {first_summary['incorrect_to_different_incorrect']} | {first_summary['accepted_consequential_change_precision']:.3f} (9/25) | {first_summary['annotations_deferred_for_human_review']} | {first_summary['remaining_errors_in_risky_region']} | {first_summary['resulting_whole_test_accuracy']:.4%} | 8 | ${first_summary['estimated_cost_usd']:.6f} |",
            f"| Random first pass | 116 | 116 | {random_metrics['proposed_changes']}/{random_metrics['proposed_changes']} | 4 | 2 | {random_metrics['wrong_to_wrong']} | {random_metrics['accepted_consequential_change_precision']:.3f} (4/7) | {random_metrics['deferred']} | {random_metrics['remaining_errors']} of {random_metrics['original_errors']} | {random_metrics['resulting_whole_test_accuracy']:.4%} | 2 | ${sum(float(row['cost_usd']) for row in random_rows):.6f} |",
            f"| Targeted + verifier | 232 | 116 | {verified['changes_proposed']}/{verified['changes_accepted']} | 18 | 5 | {verified['incorrect_to_different_incorrect']} | {verified['accepted_consequential_change_precision']:.3f} (18/36) | {verified['annotations_deferred_for_human_review']} | {verified['remaining_errors_in_risky_region']} | {verified['resulting_whole_test_accuracy']:.4%} | 13 | ${verified['estimated_cost_usd']:.6f} |",
            "",
            f"The full 348-response experiment cost is **${full_cost:.6f}**; including the recorded "
            f"upper bound for two interrupted calls gives **${upper_cost:.6f}**. The final workflow "
            f"changes whole-test accuracy from {post_human_correct / EXPECTED_TEST_ANNOTATIONS:.4%} "
            f"to {verified['resulting_whole_test_accuracy']:.4%}. Formulas: net = repairs − damages; "
            "accepted consequential precision = repairs / (repairs + damages + changed-wrong→wrong); "
            "remaining risky-region errors = 86 − net; whole-test accuracy = (3,323 + net) / 5,635. "
            "A model request, an examined annotation, a proposed non-original URI, an accepted change, "
            "a repair, and a damage are counted separately.",
            "",
            "## Policy definitions",
            "",
            *[f"- **{policy.name}:** {policy.rule}" for policy in policies],
            "",
            "The 0.90 confidence gate is illustrative and not outcome-tuned, but it is also not "
            "calibrated. Conditional policies count only verifier calls their rule requires; costs "
            "reconstruct those calls from the frozen per-response usage. Deferred items retain the "
            "original solely for retrospective accuracy accounting and remain assigned to human review.",
            "",
            "## Policy comparison",
            "",
            "| Policy | AI calls | Est. cost | Proposed | Accepted | Repairs | Damage | Wrong→wrong | Net | Conseq. precision | 13-net retained | Errors left | Whole-test acc. | Human defer |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            *table_lines,
            "",
            "Deterministic annotation-level bootstrap intervals are stored in `policy_summary.csv/json` "
            f"({bootstrap_samples:,} resamples; seed {bootstrap_seed}). They quantify sampling variation "
            "inside this error-enriched 116-item region only and must not be generalized to the corpus. "
            f"For agreement-with-preservation, net reduction is "
            f"[{agreement['net_ci95_low']:.0f}, {agreement['net_ci95_high']:.0f}] and consequential "
            f"precision is [{agreement['precision_ci95_low']:.3f}, "
            f"{agreement['precision_ci95_high']:.3f}]; for the complete verifier they are "
            f"[{verified['net_ci95_low']:.0f}, {verified['net_ci95_high']:.0f}] and "
            f"[{verified['precision_ci95_low']:.3f}, {verified['precision_ci95_high']:.3f}].",
            "",
            "## Retrospective benefit–damage frontier",
            "",
            "![Benefit–damage frontier](benefit_damage_frontier.svg)",
            "",
            "The official-outcome-constrained best policies are retrospective empirical selections, "
            "not deployable predictions:",
            "",
            "| Damage constraint | Best observed policy | Repairs | Damage | Net |",
            "|---|---|---:|---:|---:|",
            *[
                f"| {'unrestricted' if row['maximum_damage'] is None else '≤ ' + str(row['maximum_damage'])} | `{row['best_policy_id']}` | {row['errors_repaired']} | {row['correct_annotations_damaged']} | {row['net_error_reduction']} |"
                for row in damage_constraints
            ],
            "",
            f"At zero observed damage, no evaluated policy repairs an error. At one damaged correct "
            f"annotation, agreement-with-preservation retains **{agreement['net_error_reduction']}/13 "
            f"= {agreement['proportion_of_13_net_retained']:.1%}** of the full net improvement: "
            f"{agreement['errors_repaired']} repairs, {agreement['correct_annotations_damaged']} damage, "
            f"and {agreement['incorrect_to_different_incorrect']} wrong-to-different-wrong changes. "
            f"First-pass acceptance has the same observed repair/damage/net counts at lower cost, but "
            f"accepts {first_summary['changes_accepted'] - agreement['changes_accepted']} additional "
            "non-beneficial changes. The unrestricted verifier reaches net 13 by accepting five damages.",
            "",
            "## Conservative-policy interpretation",
            "",
            "Among the prespecified runtime rules, **agreement; otherwise preserve** is the clearest "
            "conservative candidate: it reduces accepted changes while retaining the first pass's "
            "9 repairs / 1 damage / net 8. This is not evidence that its future damage will be one. "
            f"The high-confidence gate falls to {high_conf['errors_repaired']} repairs / "
            f"{high_conf['correct_annotations_damaged']} damage / net {high_conf['net_error_reduction']}; "
            f"the candidate-supported gate yields {candidate['errors_repaired']} repairs and "
            f"{candidate['incorrect_to_different_incorrect']} wrong-to-wrong changes. Reducing accepted "
            "changes therefore does not automatically reduce observed damage or preserve benefit.",
            "",
            "## Runtime-available estimates versus retrospective outcomes",
            "",
            "Runtime-available inputs are model agreement, structured decisions, self-reported confidence, "
            "candidate membership/scores, cached retrieval evidence, context, tokens, and recorded cost. "
            "Repairs, damages, net improvement, accepted-change precision, the plotted frontier, damage-"
            "constrained selections, remaining errors, and accuracy are retrospective official-label "
            "outcomes. The frozen fields are insufficient to estimate expected benefit or expected damage "
            "prospectively: neither model confidence nor candidate score is calibrated to repair outcomes. "
            "A future interface must not present any retrospective quantity here as a pre-execution forecast.",
            "",
            "The smallest next estimator study is to freeze this feature/rule set, collect outcomes on a "
            "genuinely untouched component-disjoint external corpus, and calibrate repair and damage "
            "probabilities with uncertainty bounds. That study must precede simulator or interface use.",
            "",
            "## Limitations, leakage risks, and simulator implications",
            "",
            "MAmmoTab25 labels influenced Phases 1–2.7 before these outputs were frozen, so this is not an "
            "unbiased final evaluation. The region's 74.1% original error rate is intentionally enriched. "
            "The confidence threshold and all observed frontiers remain exploratory; official labels were "
            "never passed to the policies, but they determine every reported outcome and constraint winner. "
            "There is no prospective expected-damage estimator, and bootstrap intervals do not repair "
            "design leakage or component dependence.",
            "",
            "A later repair-campaign simulator should ingest separate runtime estimates and observed "
            "evaluation outcomes, preserve repair/damage/wrong→wrong counts, model conditional verifier "
            "cost and human deferrals, and never treat retained originals as automatically trusted. No "
            "simulator or interface implementation is part of this milestone.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "cd backend",
            ".venv/bin/python -m app.evaluation.grasp_acceptance_policy",
            "```",
            "",
        ]
    )
    (output_root / "report.md").write_text(report, encoding="utf-8")
    return {
        "analysis_version": ANALYSIS_VERSION,
        "output_root": str(output_root),
        "known_findings_reproduced": True,
        "recommended_policy": "agreement_preserve",
        "recommended_policy_observed_net": agreement["net_error_reduction"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("data/mammotab25"))
    parser.add_argument("--pilot-root", type=Path)
    parser.add_argument("--phase1-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--bootstrap-samples", type=int, default=BOOTSTRAP_SAMPLES)
    parser.add_argument("--bootstrap-seed", type=int, default=BOOTSTRAP_SEED)
    args = parser.parse_args()
    result = run_acceptance_policy_analysis(
        args.data_root,
        args.pilot_root or args.data_root / "analysis" / "grasp-agentic-repair-pilot-v1",
        args.phase1_root or args.data_root / "analysis" / "grasp-verification-risk-v1",
        args.output or args.data_root / "analysis" / ANALYSIS_VERSION,
        bootstrap_samples=args.bootstrap_samples,
        bootstrap_seed=args.bootstrap_seed,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
