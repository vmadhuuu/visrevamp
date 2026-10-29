"""Phase 2.5 offline audit of constrained semantic correction patches."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_risk_audit import AUDIT_VERSION as PHASE1_VERSION
from app.evaluation.mammotab_offline import _sha256, _write_json

AUDIT_VERSION = "grasp-semantic-patch-v1"
BUDGETS = (5, 10, 15, 20)
PRECISION_TARGETS = (0.95, 0.98, 0.99)
MIN_TRAIN_APPLICATIONS = 5
MIN_TRAIN_FIXES = 2

ROLE_PATTERNS = (
    (
        "event_or_edition",
        r"event|edition|season|tournament|election|championship|games|cup|festival|race",
    ),
    ("year_or_date", r"calendar year|\byear\b|date|century|decade"),
    ("political_organization", r"political party|electoral|parliament|legislature"),
    (
        "organization",
        r"company|organi[sz]ation|club|team|university|school|agency|association|publisher|record label",
    ),
    (
        "administrative_place",
        r"district|county|province|municipality|borough|constituency|electorate|administrative",
    ),
    (
        "place",
        r"city|town|village|state|suburb|country|island|river|mountain|settlement|geographic",
    ),
    (
        "person",
        r"person|politician|player|actor|singer|writer|director|artist|athlete|footballer|composer|born \d",
    ),
    ("role_or_profession", r"profession|occupation|office|position|role|title"),
    ("creative_series", r"television series|book series|film series|album series|franchise"),
    (
        "creative_work",
        r"film|book|novel|album|song|episode|painting|publication|video game|creative work",
    ),
    ("biological_taxon", r"species|genus|family|taxon|plant|animal|organism"),
    (
        "generic_concept",
        r"concept|class|type of|general term|disambiguation page|Wikimedia category",
    ),
)

CONDITION_SETS = (
    ("mechanism_hint",),
    ("mechanism_hint", "predicted_role"),
    ("mechanism_hint", "mention_shape", "grasp_is_nil"),
    ("expected_role", "predicted_role"),
    ("expected_role", "mention_shape", "predicted_role"),
    ("mechanism_hint", "expected_role", "predicted_role"),
    ("mechanism_hint", "header_role", "ambiguity_band"),
    ("mechanism_hint", "structure", "predicted_role"),
)

ACTIONS = (
    "assign_nil",
    "select_context_compatible_candidate",
    "resolve_alias_under_domain",
    "replace_generic_with_specific_instance",
    "select_top_alternative",
)


@dataclass(frozen=True)
class Patch:
    patch_id: str
    conditions: tuple[tuple[str, str], ...]
    action: str
    mechanism: str
    train_applications: int
    train_correct_actions: int
    train_errors_fixed: int
    train_harmful: int
    train_precision: float
    train_distinct_mentions: int
    train_distinct_tables: int
    before_rule: str
    after_rule: str


def _normalize(value: str | None) -> str:
    return " ".join(re.findall(r"[\w]+", str(value or "").casefold(), flags=re.UNICODE))


def _role(text: str | None) -> str:
    value = str(text or "").casefold()
    for role, pattern in ROLE_PATTERNS:
        if re.search(pattern, value):
            return role
    return "other_or_unknown"


def _mention_shape(value: str | None) -> str:
    raw = str(value or "").strip()
    if re.fullmatch(r"(?:18|19|20)\d{2}", raw):
        return "year"
    if re.fullmatch(r"[A-Z][A-Z0-9.&/-]{1,11}", raw):
        return "acronym"
    if raw and any(ord(character) > 127 for character in raw):
        return "non_ascii"
    if raw and re.fullmatch(r"[\d\W]+", raw):
        return "numeric"
    if len(raw) <= 4:
        return "short_text"
    return "text"


def _structure(row: dict[str, Any]) -> str:
    text = " ".join(
        str(row.get(field) or "")
        for field in (
            "column_name",
            "normalized_header",
            "schema_context",
            "row_context",
            "caption",
        )
    ).casefold()
    if re.search(r"year|date|season|event|edition|election|championship|tournament", text):
        return "temporal_or_event"
    if re.search(r"country|city|state|district|county|province|municipality|electorate", text):
        return "geographic_or_administrative"
    if re.search(r"party|club|team|company|organi[sz]ation|agency", text):
        return "organizational"
    if re.search(r"film|book|album|song|series|episode|work", text):
        return "creative"
    if re.search(r"person|player|author|artist|director|actor|profession|role", text):
        return "person_or_role"
    return "other"


def _mechanism_hint(row: dict[str, Any]) -> str:
    if row["grasp_is_nil"]:
        return "incorrect_nil_candidate"
    shape = row["mention_shape"]
    structure = row["structure"]
    predicted_role = row["predicted_role"]
    expected = row["expected_role"]
    if shape == "year" and structure == "temporal_or_event":
        return "generic_year_vs_event_or_edition"
    if shape == "acronym":
        return "acronym_or_alias_resolution"
    if expected in {"place", "administrative_place"} or structure == "geographic_or_administrative":
        return "administrative_or_geographic_confusion"
    if expected in {"organization", "political_organization"} or structure == "organizational":
        return "organization_or_party_confusion"
    if expected in {"creative_work", "creative_series"} or structure == "creative":
        return "series_work_or_instance_confusion"
    if expected in {"person", "role_or_profession"} or structure == "person_or_role":
        return "person_role_or_profession_confusion"
    if predicted_role == "generic_concept":
        return "generic_concept_vs_specific_instance"
    return "candidate_ambiguity_or_other"


def _candidate_text(candidate: dict[str, Any]) -> str:
    return " ".join(
        [
            str(candidate.get("label") or ""),
            str(candidate.get("description") or ""),
            " ".join(candidate.get("aliases") or []),
        ]
    )


def _candidate_role(candidate: dict[str, Any] | None) -> str:
    return _role(_candidate_text(candidate or {}))


def _candidate_score(candidate: dict[str, Any], row: dict[str, Any]) -> float:
    score = float(candidate.get("ranker_score") or 0.0)
    signals = candidate.get("ranker_signals") or {}
    score += 0.05 * float(signals.get("semantic_similarity") or 0.0)
    context_tokens = set(_normalize(row.get("row_context")).split())
    description_tokens = set(_normalize(candidate.get("description")).split())
    if context_tokens and description_tokens:
        score += 0.05 * len(context_tokens & description_tokens) / len(context_tokens)
    return score


def _action(row: dict[str, Any], action: str) -> str | None:
    current = row["grasp_uri"]
    if action == "assign_nil":
        return "NIL" if current != "NIL" else None
    candidates = list(row.get("candidates") or [])
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-_candidate_score(item, row), str(item.get("uri"))))
    expected = row["expected_role"]
    if action == "select_top_alternative":
        eligible = [candidate for candidate in candidates if candidate.get("uri") != current]
    elif action == "resolve_alias_under_domain":
        mention = _normalize(row["raw_value"])
        eligible = [
            candidate
            for candidate in candidates
            if candidate.get("uri") != current
            and mention in {_normalize(alias) for alias in candidate.get("aliases") or []}
            and (_candidate_role(candidate) == expected or expected == "other_or_unknown")
        ]
    elif action == "replace_generic_with_specific_instance":
        eligible = [
            candidate
            for candidate in candidates
            if candidate.get("uri") != current
            and _candidate_role(candidate) not in {"generic_concept", "other_or_unknown"}
            and "disambiguation" not in _candidate_text(candidate).casefold()
        ]
    else:
        eligible = [
            candidate
            for candidate in candidates
            if candidate.get("uri") != current
            and (
                _candidate_role(candidate) == expected
                or (
                    expected == "numeric_or_temporal"
                    and _candidate_role(candidate) in {"year_or_date", "event_or_edition"}
                )
                or (expected == "place" and _candidate_role(candidate) == "administrative_place")
                or (
                    expected == "organization"
                    and _candidate_role(candidate) == "political_organization"
                )
                or (expected == "creative_work" and _candidate_role(candidate) == "creative_series")
            )
        ]
    return str(eligible[0]["uri"]) if eligible else None


def _truth(row: dict[str, Any]) -> str:
    if row["label_state"] == "NIL":
        return "NIL"
    accepted = row.get("accepted_uris") or []
    return str(accepted[0] if accepted else row.get("official_label"))


def _accepts(row: dict[str, Any], uri: str | None) -> bool:
    if uri is None:
        return False
    if row["label_state"] == "NIL":
        return uri == "NIL"
    return uri in set(row.get("accepted_uris") or [])


def _read_inputs(
    data_root: Path, run_root: Path, phase1_root: Path
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    feature_path = phase1_root / "pattern_features.parquet"
    split_path = phase1_root / "split_definitions.json"
    evaluated_path = (
        data_root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
    )
    ranker_path = run_root / "predictions/part-ranker.parquet"
    for path in (feature_path, split_path, evaluated_path, ranker_path):
        if not path.exists():
            raise ValueError(f"Required immutable artifact is missing: {path}")
    split_definition = json.loads(split_path.read_text(encoding="utf-8"))
    if split_definition.get("version") != PHASE1_VERSION:
        raise ValueError("Phase 2.5 requires the frozen Phase 1 split version")
    phase_cases = pq.read_table(feature_path).to_pylist()
    table_splits: dict[str, str] = {}
    target_case: dict[str, dict[str, Any]] = {}
    for case in phase_cases:
        for table_id in case["member_table_ids"]:
            previous = table_splits.setdefault(table_id, case["split"])
            if previous != case["split"]:
                raise ValueError("A table appears in multiple frozen splits")
        for target_id in case["member_target_ids"]:
            target_case[target_id] = case
    candidate_rows = pq.read_table(ranker_path, columns=["target_id", "candidate_list"]).to_pylist()
    candidate_map = {
        row["target_id"]: json.loads(row["candidate_list"] or "[]") for row in candidate_rows
    }
    rows = pq.read_table(evaluated_path).to_pylist()
    for row in rows:
        case = target_case[row["target_id"]]
        row["split"] = table_splits[row["table_id"]]
        row["grasp_uri"] = row["predicted_entity_uri"]
        row["grasp_is_nil"] = row["predicted_entity_uri"] == "NIL"
        row["candidates"] = candidate_map.get(row["target_id"], [])
        predicted = next(
            (
                candidate
                for candidate in row["candidates"]
                if candidate.get("uri") == row["grasp_uri"]
            ),
            None,
        )
        row["predicted_role"] = _candidate_role(predicted)
        row["expected_role"] = str(row.get("inferred_semantic_type") or "other_or_unknown")
        row["header_role"] = _role(
            " ".join([str(row.get("column_name") or ""), str(row.get("normalized_header") or "")])
        )
        row["mention_shape"] = _mention_shape(row["raw_value"])
        row["structure"] = _structure(row)
        row["mechanism_hint"] = _mechanism_hint(row)
        margin = float(case.get("predicted_candidate_margin") or 0.0)
        row["ambiguity_band"] = (
            "missing"
            if case.get("predicted_candidate_missing")
            else "high"
            if margin < 0.03
            else "medium"
            if margin < 0.12
            else "low"
        )
        row["risk_score"] = float(
            case.get("learned_risk_score") or case.get("heuristic_risk_score") or 0.0
        )
        row["phase1_case_id"] = case["case_id"]
        row["phase1_boundary"] = list(case["boundary_target_ids"])
    if len(rows) != len(target_case):
        raise ValueError("Phase 2.5 target universe does not match the frozen Phase 1 universe")
    return rows, split_definition


def _patch_matches(row: dict[str, Any], patch: Patch) -> bool:
    return all(str(row.get(field)) == value for field, value in patch.conditions)


def _patch_id(conditions: tuple[tuple[str, str], ...], action: str) -> str:
    payload = json.dumps([conditions, action], sort_keys=True)
    return "sp-" + hashlib.sha256(payload.encode()).hexdigest()[:20]


def _rule_text(conditions: tuple[tuple[str, str], ...], action: str, *, before: bool) -> str:
    condition_text = " AND ".join(f"{field}={value}" for field, value in conditions)
    if before:
        return f"IF {condition_text} THEN keep GRASP prediction or review one cell"
    return f"IF {condition_text} THEN {action}; ABSTAIN when action evidence is unavailable"


def mine_patches(training: list[dict[str, Any]]) -> list[Patch]:
    buckets: dict[tuple[str, tuple[tuple[str, str], ...]], list[tuple[dict[str, Any], str]]] = (
        defaultdict(list)
    )
    for row in training:
        for action in ACTIONS:
            proposed = _action(row, action)
            if proposed is None or proposed == row["grasp_uri"]:
                continue
            for fields in CONDITION_SETS:
                conditions = tuple((field, str(row[field])) for field in fields)
                buckets[(action, conditions)].append((row, proposed))
    patches = []
    for (action, conditions), applications in buckets.items():
        if len(applications) < MIN_TRAIN_APPLICATIONS:
            continue
        correct = sum(_accepts(row, proposed) for row, proposed in applications)
        fixed = sum(
            not row["correct"] and _accepts(row, proposed) for row, proposed in applications
        )
        harmful = sum(
            row["correct"] and not _accepts(row, proposed) for row, proposed in applications
        )
        if fixed < MIN_TRAIN_FIXES:
            continue
        precision = correct / len(applications)
        mechanism = dict(conditions).get("mechanism_hint", "cross_mechanism")
        patches.append(
            Patch(
                patch_id=_patch_id(conditions, action),
                conditions=conditions,
                action=action,
                mechanism=mechanism,
                train_applications=len(applications),
                train_correct_actions=correct,
                train_errors_fixed=fixed,
                train_harmful=harmful,
                train_precision=precision,
                train_distinct_mentions=len({row["normalized_value"] for row, _ in applications}),
                train_distinct_tables=len({row["table_id"] for row, _ in applications}),
                before_rule=_rule_text(conditions, action, before=True),
                after_rule=_rule_text(conditions, action, before=False),
            )
        )
    # Remove exact duplicates and rules dominated on precision, fixes, and complexity.
    unique = {patch.patch_id: patch for patch in patches}
    ordered = sorted(
        unique.values(),
        key=lambda patch: (
            -patch.train_precision,
            -patch.train_errors_fixed,
            len(patch.conditions),
            patch.patch_id,
        ),
    )
    kept: list[Patch] = []
    signatures: set[tuple[str, str, int, int]] = set()
    for patch in ordered:
        signature = (
            patch.mechanism,
            patch.action,
            round(patch.train_precision, 3),
            patch.train_errors_fixed,
        )
        if signature in signatures:
            continue
        signatures.add(signature)
        kept.append(patch)
    return kept


def _archetypes(training: list[dict[str, Any]]) -> dict[str, Any]:
    errors = [row for row in training if not row["correct"]]
    transition_counts: Counter[tuple[str, str]] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    correct_role_available = 0
    mechanisms: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in errors:
        correct_candidate = next(
            (
                candidate
                for candidate in row["candidates"]
                if candidate.get("uri") in set(row.get("accepted_uris") or [])
            ),
            None,
        )
        correct_role = _candidate_role(correct_candidate) if correct_candidate else "unavailable"
        correct_role_available += int(correct_candidate is not None)
        transition_counts[(row["predicted_role"], correct_role)] += 1
        pair_counts[(row["grasp_uri"], _truth(row))] += 1
        mechanisms[row["mechanism_hint"]].append(row)
    supported = []
    for mechanism, members in mechanisms.items():
        supported.append(
            {
                "mechanism": mechanism,
                "training_errors": len(members),
                "distinct_mentions": len({row["normalized_value"] for row in members}),
                "distinct_tables": len({row["table_id"] for row in members}),
                "nil_to_entity": sum(
                    row["grasp_is_nil"] and row["label_state"] != "NIL" for row in members
                ),
                "entity_to_nil": sum(
                    not row["grasp_is_nil"] and row["label_state"] == "NIL" for row in members
                ),
                "examples": [
                    {
                        "mention": row["raw_value"],
                        "header": row.get("column_name") or row["normalized_header"],
                        "grasp": row["grasp_uri"],
                        "correct": _truth(row),
                    }
                    for row in members[:3]
                ],
            }
        )
    supported.sort(key=lambda item: (-item["training_errors"], item["mechanism"]))
    return {
        "training_errors": len(errors),
        "correct_entity_role_observable_from_cached_candidates": correct_role_available,
        "correct_entity_role_observability_rate": correct_role_available / max(1, len(errors)),
        "nil_to_entity_errors": sum(
            row["grasp_is_nil"] and row["label_state"] != "NIL" for row in errors
        ),
        "entity_to_nil_errors": sum(
            not row["grasp_is_nil"] and row["label_state"] == "NIL" for row in errors
        ),
        "supported_mechanisms": supported,
        "top_predicted_to_correct_role_transitions": [
            {"predicted_role": left, "correct_role": right, "count": count}
            for (left, right), count in transition_counts.most_common(25)
        ],
        "top_qid_correction_pairs": [
            {"predicted_qid": left, "correct_qid": right, "count": count}
            for (left, right), count in pair_counts.most_common(25)
        ],
        "kg_relation_limitation": (
            "No cached P31/P279 or general Wikidata edge snapshot exists. QID relationships are "
            "reported as observed correction pairs; entity roles are inferred from cached candidate "
            "descriptions and label-free schema/context."
        ),
    }


def _metrics(
    policy: str,
    budget: int,
    reviewed: set[str],
    direct_fixed: set[str],
    propagated: dict[str, str],
    rows_by_id: dict[str, dict[str, Any]],
    refinements: int = 0,
) -> dict[str, Any]:
    correct_actions = {
        target for target, uri in propagated.items() if _accepts(rows_by_id[target], uri)
    }
    propagated_fixed = {
        target
        for target in correct_actions
        if not rows_by_id[target]["correct"] and target not in reviewed
    }
    harmful = {
        target
        for target, uri in propagated.items()
        if rows_by_id[target]["correct"] and not _accepts(rows_by_id[target], uri)
    }
    changed = set(propagated)
    affected = reviewed | changed
    return {
        "policy": policy,
        "human_budget": budget,
        "human_decisions_used": len(reviewed),
        "direct_errors_fixed": len(direct_fixed),
        "propagated_errors_fixed": len(propagated_fixed),
        "total_errors_fixed": len(direct_fixed | propagated_fixed),
        "harmful_corrections": len(harmful),
        "annotations_changed_by_patches": len(changed),
        "patch_precision": len(correct_actions) / len(changed) if changed else None,
        "patch_coverage": len(changed) / len(rows_by_id),
        "abstention_rate": 1 - len(changed) / max(1, len(rows_by_id) - len(reviewed)),
        "errors_fixed_per_human_decision": len(direct_fixed | propagated_fixed)
        / max(1, len(reviewed)),
        "distinct_mentions_affected": len(
            {rows_by_id[target]["normalized_value"] for target in affected}
        ),
        "distinct_tables_affected": len({rows_by_id[target]["table_id"] for target in affected}),
        "distinct_semantic_patterns_affected": len(
            {rows_by_id[target]["mechanism_hint"] for target in affected}
        ),
        "counterexamples_used_for_refinement": refinements,
    }


def _cell_only(
    test: list[dict[str, Any]], budget: int
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    selected = sorted(test, key=lambda row: (-row["risk_score"], row["target_id"]))[:budget]
    reviewed = {row["target_id"] for row in selected}
    direct = {row["target_id"] for row in selected if not row["correct"]}
    trace = [
        {
            "policy": "cell_only",
            "decision": index + 1,
            "target_id": row["target_id"],
            "decision_role": "seed",
            "revealed_correct": bool(row["correct"]),
        }
        for index, row in enumerate(selected)
    ]
    return _metrics(
        "cell_only", budget, reviewed, direct, {}, {row["target_id"]: row for row in test}
    ), trace


def _group_policy(
    test: list[dict[str, Any]], budget: int, policy: str, group_key: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows_by_id = {row["target_id"]: row for row in test}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if group_key == "phase1_boundary":
        for row in test:
            groups[row["phase1_case_id"]].append(row)
    else:
        for row in test:
            key = json.dumps(
                [row["normalized_value"], row["normalized_header"], row["schema_context"]]
            )
            groups[key].append(row)
    candidates = []
    for key, members in groups.items():
        representative = sorted(members, key=lambda row: (-row["risk_score"], row["target_id"]))[0]
        if group_key == "phase1_boundary":
            allowed = set(representative["phase1_boundary"])
            members = [row for row in members if row["target_id"] in allowed]
        leverage = len(members) * (0.5 + representative["risk_score"])
        candidates.append((leverage, key, representative, members))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    reviewed: set[str] = set()
    direct: set[str] = set()
    propagated: dict[str, str] = {}
    trace = []
    for _score, key, seed, members in candidates:
        if len(reviewed) >= budget:
            break
        if seed["target_id"] in reviewed:
            continue
        reviewed.add(seed["target_id"])
        if not seed["correct"]:
            direct.add(seed["target_id"])
        correction = _truth(seed)
        for member in members:
            if member["target_id"] != seed["target_id"]:
                propagated[member["target_id"]] = correction
        trace.append(
            {
                "policy": policy,
                "decision": len(reviewed),
                "target_id": seed["target_id"],
                "decision_role": "seed",
                "group_key": key,
                "proposed_members": len(members),
                "revealed_correct": bool(seed["correct"]),
            }
        )
    return _metrics(policy, budget, reviewed, direct, propagated, rows_by_id), trace


def _boundary_priority(row: dict[str, Any], seed: dict[str, Any]) -> tuple[float, str]:
    score = 0.45 * (1 - row["risk_score"])
    score += 0.25 * float(row["ambiguity_band"] in {"high", "missing"})
    score += 0.15 * float(row["normalized_value"] != seed["normalized_value"])
    score += 0.15 * float(row["table_id"] != seed["table_id"])
    return score, row["target_id"]


def _refine_patch(
    patch: Patch,
    seed: dict[str, Any],
    revealed: list[tuple[dict[str, Any], bool]],
    training: list[dict[str, Any]],
) -> Patch | None:
    used = {field for field, _value in patch.conditions}
    candidates = []
    for field in (
        "mention_shape",
        "expected_role",
        "predicted_role",
        "header_role",
        "structure",
        "ambiguity_band",
        "grasp_is_nil",
    ):
        if field in used:
            continue
        value = str(seed[field])
        if any(str(row[field]) != value and correct for row, correct in revealed):
            continue
        conditions = patch.conditions + ((field, value),)
        applications = []
        for row in training:
            if all(str(row.get(name)) == expected for name, expected in conditions):
                proposed = _action(row, patch.action)
                if proposed is not None and proposed != row["grasp_uri"]:
                    applications.append((row, proposed))
        if len(applications) < MIN_TRAIN_APPLICATIONS:
            continue
        correct = sum(_accepts(row, proposed) for row, proposed in applications)
        fixed = sum(
            not row["correct"] and _accepts(row, proposed) for row, proposed in applications
        )
        precision = correct / len(applications)
        candidates.append((precision, fixed, -len(applications), conditions, applications))
    if not candidates:
        return None
    _precision, _fixed, _neg_count, conditions, applications = max(candidates)
    correct = sum(_accepts(row, proposed) for row, proposed in applications)
    harmful = sum(row["correct"] and not _accepts(row, proposed) for row, proposed in applications)
    return replace(
        patch,
        patch_id=_patch_id(conditions, patch.action),
        conditions=conditions,
        train_applications=len(applications),
        train_correct_actions=correct,
        train_errors_fixed=sum(
            not row["correct"] and _accepts(row, proposed) for row, proposed in applications
        ),
        train_harmful=harmful,
        train_precision=correct / len(applications),
        train_distinct_mentions=len({row["normalized_value"] for row, _ in applications}),
        train_distinct_tables=len({row["table_id"] for row, _ in applications}),
        before_rule=patch.after_rule,
        after_rule=_rule_text(conditions, patch.action, before=False),
    )


def simulate_feasible(
    training: list[dict[str, Any]],
    test: list[dict[str, Any]],
    patches: list[Patch],
    budget: int,
    precision_target: float,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    rows_by_id = {row["target_id"]: row for row in test}
    # Promising training templates may begin below the deployment gate; a revealed
    # seed can trigger a training-supported split before any held-out propagation.
    eligible = [patch for patch in patches if patch.train_precision >= 0.50]
    memberships: dict[str, list[dict[str, Any]]] = {
        patch.patch_id: [
            row
            for row in test
            if _patch_matches(row, patch)
            and _action(row, patch.action) not in {None, row["grasp_uri"]}
        ]
        for patch in eligible
    }
    reviewed: set[str] = set()
    direct: set[str] = set()
    propagated: dict[str, str] = {}
    used_patches: set[str] = set()
    trace: list[dict[str, Any]] = []
    membership_trace: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    counterexamples = 0
    while len(reviewed) < budget:
        seeds = []
        for patch in eligible:
            if patch.patch_id in used_patches:
                continue
            members = [
                row
                for row in memberships.get(patch.patch_id, [])
                if row["target_id"] not in reviewed
            ]
            for row in members:
                leverage = math.log1p(len(members)) * patch.train_precision
                score = 0.55 * row["risk_score"] + 0.45 * leverage
                seeds.append((score, patch.patch_id, row["target_id"], patch, row, members))
        if not seeds:
            # Fill unused decisions with cell-only checks so budgets remain comparable.
            remaining = [row for row in test if row["target_id"] not in reviewed]
            if not remaining:
                break
            row = max(
                remaining,
                key=lambda item: (
                    item["risk_score"],
                    -int(item["target_id"].replace("m25-", "")[:4], 16),
                ),
            )
            reviewed.add(row["target_id"])
            if not row["correct"]:
                direct.add(row["target_id"])
            trace.append(
                {
                    "policy": "feasible_semantic_patch",
                    "precision_target": precision_target,
                    "decision": len(reviewed),
                    "decision_role": "cell_fallback",
                    "target_id": row["target_id"],
                    "revealed_correct": bool(row["correct"]),
                }
            )
            continue
        _score, _pid, _tid, patch, seed, members = max(
            seeds, key=lambda item: (item[0], item[1], item[2])
        )
        reviewed.add(seed["target_id"])
        if not seed["correct"]:
            direct.add(seed["target_id"])
        seed_action = _action(seed, patch.action)
        trace.append(
            {
                "policy": "feasible_semantic_patch",
                "precision_target": precision_target,
                "decision": len(reviewed),
                "decision_role": "seed",
                "target_id": seed["target_id"],
                "patch_id": patch.patch_id,
                "revealed_correction": _truth(seed),
                "proposed_action": seed_action,
                "proposed_boundary_size": len(members),
                "before_rule": patch.before_rule,
                "after_rule": patch.after_rule,
            }
        )
        used_patches.add(patch.patch_id)
        if not _accepts(seed, seed_action):
            rejected.append(
                {
                    "patch_id": patch.patch_id,
                    "reason": "seed correction contradicts patch action",
                    "seed_target_id": seed["target_id"],
                    "before_rule": patch.before_rule,
                    "after_rule": patch.after_rule,
                }
            )
            continue
        revealed_boundary: list[tuple[dict[str, Any], bool]] = []
        current = patch
        active_members = members
        if current.train_precision < precision_target:
            refined = _refine_patch(current, seed, [(seed, True)], training)
            if refined is None or refined.train_precision < precision_target:
                rejected.append(
                    {
                        "patch_id": current.patch_id,
                        "reason": "seed-supported split did not reach the precision gate",
                        "seed_target_id": seed["target_id"],
                        "before_rule": current.after_rule,
                        "after_rule": "REJECT / ABSTAIN",
                    }
                )
                continue
            trace.append(
                {
                    "policy": "feasible_semantic_patch",
                    "precision_target": precision_target,
                    "decision": len(reviewed),
                    "decision_role": "seed_refinement",
                    "target_id": seed["target_id"],
                    "patch_id": refined.patch_id,
                    "parent_patch_id": current.patch_id,
                    "before_rule": current.after_rule,
                    "after_rule": refined.after_rule,
                }
            )
            current = refined
            active_members = [
                row
                for row in test
                if _patch_matches(row, current)
                and _action(row, current.action) not in {None, row["grasp_uri"]}
            ]
        required_checks = 1 if precision_target <= 0.95 else 2
        while len(reviewed) < budget and len(revealed_boundary) < required_checks:
            boundary = [row for row in active_members if row["target_id"] not in reviewed]
            if not boundary:
                break
            boundary.sort(key=lambda row: (-_boundary_priority(row, seed)[0], row["target_id"]))
            probe = boundary[0]
            reviewed.add(probe["target_id"])
            if not probe["correct"]:
                direct.add(probe["target_id"])
            proposed = _action(probe, current.action)
            action_correct = _accepts(probe, proposed)
            revealed_boundary.append((probe, action_correct))
            trace.append(
                {
                    "policy": "feasible_semantic_patch",
                    "precision_target": precision_target,
                    "decision": len(reviewed),
                    "decision_role": "boundary_probe",
                    "target_id": probe["target_id"],
                    "patch_id": current.patch_id,
                    "selection_reason": "label-blind high ambiguity, cross-mention/table boundary case",
                    "proposed_action": proposed,
                    "action_correct_after_reveal": action_correct,
                }
            )
            if not action_correct:
                counterexamples += 1
                refined = _refine_patch(current, seed, revealed_boundary, training)
                if refined is None or refined.train_precision < precision_target:
                    rejected.append(
                        {
                            "patch_id": current.patch_id,
                            "reason": "counterexample left no qualifying refinement",
                            "seed_target_id": seed["target_id"],
                            "counterexample_target_id": probe["target_id"],
                            "before_rule": current.after_rule,
                            "after_rule": "REJECT / ABSTAIN",
                        }
                    )
                    current = None
                    break
                trace.append(
                    {
                        "policy": "feasible_semantic_patch",
                        "precision_target": precision_target,
                        "decision": len(reviewed),
                        "decision_role": "refinement",
                        "target_id": probe["target_id"],
                        "patch_id": refined.patch_id,
                        "parent_patch_id": current.patch_id,
                        "before_rule": current.after_rule,
                        "after_rule": refined.after_rule,
                    }
                )
                current = refined
                active_members = [
                    row
                    for row in test
                    if _patch_matches(row, current)
                    and _action(row, current.action) not in {None, row["grasp_uri"]}
                ]
        if current is None or len(revealed_boundary) < required_checks:
            continue
        for member in active_members:
            if member["target_id"] in reviewed or member["target_id"] in propagated:
                continue
            proposed = _action(member, current.action)
            if proposed is None or proposed == member["grasp_uri"]:
                continue
            propagated[member["target_id"]] = proposed
            membership_trace.append(
                {
                    "precision_target": precision_target,
                    "patch_id": current.patch_id,
                    "seed_target_id": seed["target_id"],
                    "target_id": member["target_id"],
                    "mention": member["raw_value"],
                    "table_id": member["table_id"],
                    "mechanism": current.mechanism,
                    "action": current.action,
                    "proposed_uri": proposed,
                    "evaluation_correct_afterward": _accepts(member, proposed),
                }
            )
    result = _metrics(
        "feasible_semantic_patch", budget, reviewed, direct, propagated, rows_by_id, counterexamples
    )
    result["precision_target"] = precision_target
    result["patches_applied"] = len({row["patch_id"] for row in membership_trace})
    result["patches_rejected"] = len(rejected)
    return result, trace, membership_trace, rejected


def _oracle(test: list[dict[str, Any]], patches: list[Patch], budget: int) -> dict[str, Any]:
    rows_by_id = {row["target_id"]: row for row in test}
    candidates = []
    for patch in patches:
        members = [row for row in test if _patch_matches(row, patch)]
        correct = [(row, _action(row, patch.action)) for row in members]
        correct = [
            (row, uri)
            for row, uri in correct
            if uri and uri != row["grasp_uri"] and _accepts(row, uri)
        ]
        fixes = [row for row, _uri in correct if not row["correct"]]
        if fixes:
            candidates.append((len(fixes), patch.patch_id, patch, correct))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    reviewed: set[str] = set()
    direct: set[str] = set()
    propagated: dict[str, str] = {}
    for _count, _pid, _patch, correct in candidates[:budget]:
        seed = correct[0][0]
        reviewed.add(seed["target_id"])
        if not seed["correct"]:
            direct.add(seed["target_id"])
        for row, uri in correct:
            if row["target_id"] != seed["target_id"]:
                propagated[row["target_id"]] = uri
    result = _metrics(
        "oracle_semantic_patch_upper_bound", budget, reviewed, direct, propagated, rows_by_id
    )
    result["non_deployable"] = True
    result["oracle_privilege"] = (
        "uses all held-out labels to rank patches and exclude every harmful member"
    )
    return result


def _pareto(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    frontier = []
    for point in points:
        precision = point["patch_precision"] if point["patch_precision"] is not None else 1.0
        dominated = any(
            (other["patch_precision"] if other["patch_precision"] is not None else 1.0) >= precision
            and other["patch_coverage"] >= point["patch_coverage"]
            and other["total_errors_fixed"] >= point["total_errors_fixed"]
            and (
                (other["patch_precision"] if other["patch_precision"] is not None else 1.0)
                > precision
                or other["patch_coverage"] > point["patch_coverage"]
                or other["total_errors_fixed"] > point["total_errors_fixed"]
            )
            for other in points
        )
        if not dominated:
            frontier.append(point)
    return sorted(
        frontier, key=lambda point: (point["human_budget"], point.get("precision_target", 1.0))
    )


def _diagnose_promising_patches(
    patches: list[Patch], test: list[dict[str, Any]], limit: int = 10
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Trace promising proposals even when the deployable policy must abstain."""
    memberships = []
    rejected = []
    candidates = [
        patch for patch in patches if 0.50 <= patch.train_precision < min(PRECISION_TARGETS)
    ]
    candidates.sort(
        key=lambda patch: (
            -(patch.train_errors_fixed * patch.train_precision),
            -patch.train_precision,
            patch.patch_id,
        )
    )
    for patch in candidates[:limit]:
        members = [
            row
            for row in test
            if _patch_matches(row, patch)
            and _action(row, patch.action) not in {None, row["grasp_uri"]}
        ]
        for row in members:
            proposed = _action(row, patch.action)
            memberships.append(
                {
                    "trace_kind": "diagnostic_rejected_proposal",
                    "precision_target": 0.95,
                    "patch_id": patch.patch_id,
                    "seed_target_id": None,
                    "target_id": row["target_id"],
                    "mention": row["raw_value"],
                    "table_id": row["table_id"],
                    "mechanism": patch.mechanism,
                    "action": patch.action,
                    "proposed_uri": proposed,
                    "evaluation_correct_afterward": _accepts(row, proposed),
                }
            )
        counterexample = (
            next(
                (
                    row
                    for row in sorted(
                        members,
                        key=lambda item: (
                            -_boundary_priority(item, members[0])[0],
                            item["target_id"],
                        ),
                    )
                    if not _accepts(row, _action(row, patch.action))
                ),
                None,
            )
            if members
            else None
        )
        rejected.append(
            {
                "patch_id": patch.patch_id,
                "reason": (
                    "training precision below the 95% deployment gate"
                    if counterexample is None
                    else "label-blind boundary probe would reveal a held-out counterexample"
                ),
                "seed_target_id": members[0]["target_id"] if members else None,
                "counterexample_target_id": counterexample["target_id"] if counterexample else None,
                "before_rule": patch.before_rule,
                "after_rule": "REJECT / ABSTAIN",
                "training_precision": patch.train_precision,
                "training_errors_fixed": patch.train_errors_fixed,
                "held_out_members": len(members),
            }
        )
    return memberships, rejected


def _case_studies(
    patches: list[Patch],
    membership: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    training: list[dict[str, Any]],
    test: list[dict[str, Any]],
) -> dict[str, Any]:
    by_id = {row["target_id"]: row for row in test}
    patch_by_id = {patch.patch_id: patch for patch in patches}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in membership:
        if item.get("trace_kind", "applied_feasible_patch") == "applied_feasible_patch":
            grouped[item["patch_id"]].append(item)
    high = []
    for patch_id, members in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0]))[:5]:
        patch = patch_by_id.get(patch_id)
        if patch is None:
            continue
        high.append(
            {
                "patch": asdict(patch),
                "held_out_members": len(members),
                "held_out_distinct_mentions": len({item["mention"] for item in members}),
                "held_out_distinct_tables": len({item["table_id"] for item in members}),
                "supporting_cases": [
                    {
                        "target_id": item["target_id"],
                        "mention": item["mention"],
                        "table_id": item["table_id"],
                        "proposed_uri": item["proposed_uri"],
                        "correct_afterward": item["evaluation_correct_afterward"],
                    }
                    for item in members
                    if item["evaluation_correct_afterward"]
                ][:3],
                "counterexamples": [
                    {
                        "target_id": item["target_id"],
                        "mention": item["mention"],
                        "table_id": item["table_id"],
                        "proposed_uri": item["proposed_uri"],
                    }
                    for item in members
                    if not item["evaluation_correct_afterward"]
                ][:3],
            }
        )
    rejected_unique = []
    seen = set()
    for item in rejected:
        key = (item["patch_id"], item["reason"])
        if key in seen:
            continue
        seen.add(key)
        enriched = dict(item)
        for name in ("seed_target_id", "counterexample_target_id"):
            target = by_id.get(str(item.get(name) or ""))
            if target:
                enriched[name.replace("_id", "_case")] = {
                    "target_id": target["target_id"],
                    "mention": target["raw_value"],
                    "table_id": target["table_id"],
                    "grasp_uri": target["grasp_uri"],
                    "correct_uri": _truth(target),
                }
        rejected_unique.append(enriched)
        if len(rejected_unique) >= 5:
            break
    # Always provide five data-supported highest-leverage templates and five rejected candidates.
    if len(high) < 5:
        used = {item["patch"]["patch_id"] for item in high}
        high_precision = [patch for patch in patches if patch.train_precision >= 0.80]
        for patch in sorted(
            high_precision,
            key=lambda item: (
                -(item.train_errors_fixed * item.train_precision),
                -item.train_precision,
            ),
        ):
            if patch.patch_id in used:
                continue
            training_members = [row for row in training if _patch_matches(row, patch)]
            supporting = [
                row for row in training_members if _accepts(row, _action(row, patch.action))
            ][:3]
            counterexamples = [
                row for row in training_members if not _accepts(row, _action(row, patch.action))
            ][:3]
            high.append(
                {
                    "patch": asdict(patch),
                    "held_out_members": 0,
                    "held_out_distinct_mentions": 0,
                    "held_out_distinct_tables": 0,
                    "supporting_cases": [
                        {
                            "target_id": row["target_id"],
                            "mention": row["raw_value"],
                            "table_id": row["table_id"],
                            "proposed_uri": _action(row, patch.action),
                            "correct_uri": _truth(row),
                        }
                        for row in supporting
                    ],
                    "counterexamples": [
                        {
                            "target_id": row["target_id"],
                            "mention": row["raw_value"],
                            "table_id": row["table_id"],
                            "proposed_uri": _action(row, patch.action),
                            "correct_uri": _truth(row),
                        }
                        for row in counterexamples
                    ],
                    "qualification": "high-leverage on training; abstained or not activated on held-out test",
                }
            )
            if len(high) >= 5:
                break
    if len(rejected_unique) < 5:
        rejected_ids = {item["patch_id"] for item in rejected_unique}
        for patch in sorted(
            patches, key=lambda item: (-item.train_errors_fixed, item.train_precision)
        ):
            if patch.patch_id in rejected_ids or patch.train_precision >= 0.95:
                continue
            rejected_unique.append(
                {
                    "patch_id": patch.patch_id,
                    "reason": "promising training leverage failed the 95% safety gate",
                    "before_rule": patch.before_rule,
                    "after_rule": "REJECT / ABSTAIN",
                    "training_precision": patch.train_precision,
                    "training_errors_fixed": patch.train_errors_fixed,
                }
            )
            if len(rejected_unique) >= 5:
                break
    return {"high_leverage_patches": high[:5], "rejected_promising_patches": rejected_unique[:5]}


def _write_summary(path: Path, report: dict[str, Any]) -> None:
    results = report["held_out_results"]
    lines = [
        "# Phase 2.5: Semantic patch leverage and feasibility",
        "",
        f"Generated: {report['created_at']}",
        "",
        report["verdict"]["answer"],
        "",
        "## Held-out budget comparison",
        "",
    ]
    for budget in BUDGETS:
        cell = results["cell_only"][str(budget)]
        similarity = results["current_similarity_boundary"][str(budget)]
        feasible = results["feasible_semantic_patch_95"][str(budget)]
        oracle = results["oracle_semantic_patch_upper_bound"][str(budget)]
        lines.append(
            f"- {budget} decisions: cell {cell['total_errors_fixed']} fixes; current similarity {similarity['total_errors_fixed']}; feasible patch {feasible['total_errors_fixed']} (precision {feasible['patch_precision']}); oracle {oracle['total_errors_fixed']}."
        )
    lines.extend(
        [
            "",
            "The oracle uses held-out labels and is non-deployable. Entity roles are inferred from cached descriptions; no Wikidata relationship graph was available.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def run_semantic_patch_audit(
    data_root: Path, run_root: Path, phase1_root: Path, output_root: Path
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    rows, split_definition = _read_inputs(data_root, run_root, phase1_root)
    training = [row for row in rows if row["split"] == "train"]
    validation = [row for row in rows if row["split"] == "validation"]
    test = [row for row in rows if row["split"] == "test"]
    patches = mine_patches(training)
    archetypes = _archetypes(training)
    results: dict[str, dict[str, Any]] = {
        "cell_only": {},
        "current_similarity_boundary": {},
        "mention_header_schema_context": {},
        "oracle_semantic_patch_upper_bound": {},
        **{f"feasible_semantic_patch_{int(target * 100)}": {} for target in PRECISION_TARGETS},
    }
    all_decisions = []
    all_membership = []
    all_rejected = []
    for budget in BUDGETS:
        results["cell_only"][str(budget)], trace = _cell_only(test, budget)
        all_decisions.extend(trace)
        results["current_similarity_boundary"][str(budget)], trace = _group_policy(
            test, budget, "current_similarity_boundary", "phase1_boundary"
        )
        all_decisions.extend(trace)
        results["mention_header_schema_context"][str(budget)], trace = _group_policy(
            test, budget, "mention_header_schema_context", "semantic_context"
        )
        all_decisions.extend(trace)
        results["oracle_semantic_patch_upper_bound"][str(budget)] = _oracle(test, patches, budget)
        for target in PRECISION_TARGETS:
            result, decisions, membership, rejected = simulate_feasible(
                training, test, patches, budget, target
            )
            results[f"feasible_semantic_patch_{int(target * 100)}"][str(budget)] = result
            all_decisions.extend(decisions)
            all_membership.extend(membership)
            all_rejected.extend(rejected)
    diagnostic_membership, diagnostic_rejected = _diagnose_promising_patches(patches, test)
    all_membership.extend(diagnostic_membership)
    all_rejected.extend(diagnostic_rejected)
    pareto_points = [
        result
        for policy, budget_results in results.items()
        if policy.startswith("feasible_semantic_patch")
        for result in budget_results.values()
    ]
    feasible_15 = results["feasible_semantic_patch_95"]["15"]
    similarity_15 = results["current_similarity_boundary"]["15"]
    oracle_15 = results["oracle_semantic_patch_upper_bound"]["15"]
    substantial = feasible_15["total_errors_fixed"] >= max(
        similarity_15["total_errors_fixed"] + 3, 1.5 * similarity_15["total_errors_fixed"]
    )
    if substantial:
        answer = (
            "Yes. Training-derived semantic patches substantially outperform the current similarity boundary at 15 decisions, "
            f"fixing {feasible_15['total_errors_fixed']} versus {similarity_15['total_errors_fixed']}; the non-deployable oracle ceiling is {oracle_15['total_errors_fixed']}."
        )
        recommendation = "Retain semantic patch leverage as a candidate contribution, with explicit abstention and counterexample checks."
    else:
        answer = (
            "No. The feasible semantic-patch method does not substantially outperform current similarity propagation at 15 decisions: "
            f"{feasible_15['total_errors_fixed']} versus {similarity_15['total_errors_fixed']}, while the non-deployable oracle reaches {oracle_15['total_errors_fixed']}."
        )
        recommendation = "Abandon broad correction leverage as a primary contribution; retain semantic patches only as an exploratory or diagnostic result."
    catalog_path = output_root / "semantic_patch_catalog.parquet"
    decisions_path = output_root / "refinement_traces.parquet"
    membership_path = output_root / "patch_membership.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [{**asdict(patch), "conditions": json.dumps(patch.conditions)} for patch in patches]
        ),
        catalog_path,
        compression="zstd",
    )
    decision_columns = sorted({key for row in all_decisions for key in row})
    normalized_decisions = [
        {column: row.get(column) for column in decision_columns} for row in all_decisions
    ]
    pq.write_table(
        pa.Table.from_pylist(normalized_decisions),
        decisions_path,
        compression="zstd",
    )
    membership_schema = pa.schema(
        [
            ("trace_kind", pa.string()),
            ("precision_target", pa.float64()),
            ("patch_id", pa.string()),
            ("seed_target_id", pa.string()),
            ("target_id", pa.string()),
            ("mention", pa.string()),
            ("table_id", pa.string()),
            ("mechanism", pa.string()),
            ("action", pa.string()),
            ("proposed_uri", pa.string()),
            ("evaluation_correct_afterward", pa.bool_()),
        ]
    )
    normalized_membership = [
        {
            **item,
            "trace_kind": item.get("trace_kind", "applied_feasible_patch"),
        }
        for item in all_membership
    ]
    pq.write_table(
        pa.Table.from_pylist(normalized_membership, schema=membership_schema),
        membership_path,
        compression="zstd",
    )
    cases = _case_studies(patches, all_membership, all_rejected, training, test)
    _write_json(output_root / "case_studies.json", cases)
    _write_json(output_root / "training_archetypes.json", archetypes)
    report = {
        "audit_version": AUDIT_VERSION,
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "train_targets": len(training),
            "validation_targets": len(validation),
            "test_targets": len(test),
            "human_budgets": list(BUDGETS),
            "precision_targets": list(PRECISION_TARGETS),
        },
        "immutability": {
            "predictions_modified": False,
            "api_calls": 0,
            "live_queue_modified": False,
            "interface_components_built": False,
        },
        "isolation": {
            "phase1_version": split_definition["version"],
            "phase1_split_sha256": _sha256(phase1_root / "split_definitions.json"),
            "patch_templates_mined_on_training_only": True,
            "test_labels_used_for_patch_construction": False,
            "boundary_selection_uses_unrevealed_test_labels": False,
            "test_labels_used_afterward_for_evaluation": True,
        },
        "patch_dsl": {
            "allowed_conditions": [
                "mention_shape",
                "expected_role",
                "predicted_role",
                "header_role",
                "structure",
                "candidate ambiguity",
                "GRASP NIL status",
                "mechanism hint",
            ],
            "forbidden_conditions": [
                "table ID",
                "cell coordinate",
                "normalized mention",
                "gold QID mapping",
            ],
            "actions": list(ACTIONS),
            "mandatory_abstention": "An action abstains if the required cached candidate or role evidence is unavailable.",
        },
        "archetype_summary": archetypes,
        "patch_catalog_summary": {
            "patches_mined": len(patches),
            "patches_at_95": sum(patch.train_precision >= 0.95 for patch in patches),
            "patches_at_98": sum(patch.train_precision >= 0.98 for patch in patches),
            "patches_at_99": sum(patch.train_precision >= 0.99 for patch in patches),
        },
        "held_out_results": results,
        "safety_coverage_pareto_frontier": _pareto(pareto_points),
        "verdict": {
            "answer": answer,
            "recommendation": recommendation,
            "realistic_gain_at_15": feasible_15["total_errors_fixed"]
            - similarity_15["total_errors_fixed"],
            "oracle_gap_at_15": oracle_15["total_errors_fixed"] - feasible_15["total_errors_fixed"],
        },
        "artifacts": {
            "semantic_patch_catalog": str(catalog_path),
            "refinement_traces": str(decisions_path),
            "patch_membership": str(membership_path),
            "case_studies": str(output_root / "case_studies.json"),
            "training_archetypes": str(output_root / "training_archetypes.json"),
        },
    }
    _write_json(output_root / "evaluation_report.json", report)
    _write_summary(output_root / "summary.md", report)
    return report
