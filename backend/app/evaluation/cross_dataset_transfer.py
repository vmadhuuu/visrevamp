from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq

TAXONOMY_VERSION = "visrevamp-cross-dataset-risk-taxonomy-v1"

RUNTIME_FEATURE_FREEZE: dict[str, Any] = {
    "schema_version": "visrevamp-r2-targeting-runtime-features-v1",
    "status": "frozen_before_r2_outcomes",
    "features": [
        {"name": "mention_is_generic", "source": "raw target value", "missing": "false"},
        {"name": "mention_is_numeric", "source": "raw target value", "missing": "false"},
        {"name": "mention_is_acronym", "source": "raw target value", "missing": "false"},
        {"name": "mention_punctuation_ratio", "source": "raw target value", "missing": "zero"},
        {
            "name": "grasp_is_nil",
            "source": "frozen Luna initial prediction",
            "missing": "false; missing prediction is a failed request, not NIL",
        },
        {
            "name": "surface_entity_similarity",
            "source": "frozen candidate evidence and Luna prediction",
            "missing": "zero plus explicit missing indicator",
        },
        {
            "name": "surface_entity_similarity_missing",
            "source": "frozen candidate evidence",
            "missing": "true",
        },
        {
            "name": "predicted_candidate_rank_fraction",
            "source": "frozen candidate rank and count",
            "missing": "one plus explicit missing indicator",
        },
        {
            "name": "predicted_candidate_margin",
            "source": "frozen top candidate scores",
            "missing": "zero plus explicit missing indicator",
        },
        {
            "name": "predicted_candidate_missing",
            "source": "frozen candidate evidence and Luna prediction",
            "missing": "true",
        },
        {
            "name": "predicted_context_agreement",
            "source": "frozen table context and candidate metadata",
            "missing": "zero plus explicit missing indicator",
        },
        {
            "name": "predicted_context_agreement_missing",
            "source": "frozen candidate/context evidence",
            "missing": "true",
        },
        {
            "name": "contextual_heterogeneity",
            "source": "label-blind recurrence component",
            "missing": "zero",
        },
        {
            "name": "candidate_consistency",
            "source": "Luna predictions within label-blind recurrence component",
            "missing": "one",
        },
        {"name": "neighbor_context_completeness", "source": "raw table context", "missing": "zero"},
        {
            "name": "excluded_boundary_fraction",
            "source": "label-blind recurrence boundary",
            "missing": "zero",
        },
    ],
    "identifier_fields": ["target_id", "table_id", "component_id", "row_index", "column_index"],
    "prohibited_features": [
        "official_label",
        "original_correctness",
        "repair_correctness",
        "repair_or_damage_outcome",
        "gold_candidate_rank",
        "retrospective_frontier_membership",
        "R2-outcome-selected threshold",
    ],
}

TARGETING_AND_METRICS_FREEZE: dict[str, Any] = {
    "schema_version": "visrevamp-r2-targeting-and-metrics-v1",
    "targeting": {
        "function": "backend/app/evaluation/grasp_risk_audit.py::_heuristic_risk",
        "base_score": 0.05,
        "terms": {
            "mention_is_generic": "0.16*x",
            "mention_is_numeric": "0.08*x",
            "mention_is_acronym": "0.04*x",
            "mention_punctuation_ratio": "0.04*min(1,3*x)",
            "grasp_is_nil": "0.10*x",
            "surface_entity_similarity_missing": "0.10 if true; else 0.18*(1-similarity)",
            "predicted_candidate_missing": "0.08 if true; else 0.14*rank_fraction + 0.08*max(0,-margin)",
            "predicted_context_agreement_missing": "0.05 if true; else 0.12*(1-agreement)",
            "contextual_heterogeneity": "0.10*x",
            "candidate_consistency": "0.10*(1-x)",
            "neighbor_context_completeness": "0.06*(1-x)",
            "excluded_boundary_fraction": "0.05*x",
        },
        "clamp": "min(1.0, score)",
        "rank": "descending score then stable target_id",
        "targeted_allocation": 1000,
        "random_control": {
            "allocation": 1000,
            "eligible_corpus": "same as targeted",
            "without_replacement": True,
        },
    },
    "action_mapping": {
        "initial": "preserve Luna prediction",
        "targeted": "one Terra repair request for each of the 1,000 highest-risk eligible targets",
        "random_evaluation_only": "one identical Terra repair request for each of 1,000 seeded random eligible targets",
        "verifier": "excluded",
        "propagation": "excluded",
    },
    "primary_metrics": [
        "repairs",
        "damages",
        "wrong_to_wrong",
        "correct_to_correct",
        "net_error_reduction",
        "repair_precision",
        "cost_per_net_correction",
        "targeted_minus_random_equal_compute",
    ],
}

PATTERNS: dict[str, dict[str, Any]] = {
    "ambiguous_or_homonymous_surface": {
        "definition": "Surface and frozen candidates leave multiple plausible entities or a very small score margin.",
        "runtime_evidence": ["candidate_count", "top_two_score_margin", "surface_shape"],
        "actions": [
            "inspect additional context",
            "abstain or defer",
            "approve or reject a proposed repair",
        ],
        "interface": [
            "side-by-side candidates",
            "row/column/table context",
            "uncertainty and abstention",
        ],
    },
    "noisy_incomplete_misspelled_or_abbreviated_value": {
        "definition": "Surface contains truncation, spelling/transliteration variation, mixed script, punctuation, or weak lexical support.",
        "runtime_evidence": ["raw_value", "surface_shape", "surface_entity_similarity", "aliases"],
        "actions": [
            "request stronger candidate evidence",
            "targeted reannotation",
            "abstain or defer",
        ],
        "interface": [
            "raw and normalized surface",
            "alias/transliteration evidence",
            "candidate provenance",
        ],
    },
    "conflicting_context": {
        "definition": "Row, column, table, candidate type, or predicted role supplies mutually inconsistent signals.",
        "runtime_evidence": [
            "row_context",
            "column_header",
            "schema_context",
            "candidate_types",
            "context_agreement",
        ],
        "actions": [
            "inspect additional context",
            "split a heterogeneous group",
            "targeted reannotation",
        ],
        "interface": ["multi-level context", "conflict markers", "editable case grouping"],
    },
    "recurring_pattern_with_contextual_exceptions": {
        "definition": "A recurring surface or schema pattern has observable context dispersion or excluded boundary members.",
        "runtime_evidence": [
            "surface_recurrence_count",
            "component_table_count",
            "contextual_heterogeneity",
            "excluded_boundary_fraction",
        ],
        "actions": [
            "include or exclude from a repair boundary",
            "split a heterogeneous group",
            "preserve",
        ],
        "interface": [
            "recurrence overview",
            "visible exceptions",
            "explicit inclusion/exclusion boundary",
        ],
    },
    "missing_unsuitable_or_outdated_candidate": {
        "definition": "The original entity is absent from the frozen candidate set or no suitable candidate is supplied.",
        "runtime_evidence": [
            "candidate_count",
            "original_in_candidate_set",
            "candidate_rank",
            "candidate_snapshot",
        ],
        "actions": ["request stronger candidate evidence", "abstain or defer", "preserve"],
        "interface": [
            "candidate-set completeness warning",
            "snapshot/provenance",
            "evidence request action",
        ],
    },
    "nil_or_insufficient_evidence": {
        "definition": "The base prediction is NIL or available evidence is insufficient to support a positive entity decision.",
        "runtime_evidence": [
            "original_is_nil",
            "candidate_count",
            "context_completeness",
            "structured_abstention",
        ],
        "actions": ["preserve", "request stronger candidate evidence", "abstain or defer"],
        "interface": ["NIL as first-class outcome", "missing-evidence explanation", "defer queue"],
    },
    "structurally_heterogeneous_or_metadata_poor_table": {
        "definition": "Generic headers, sparse neighbors, mixed semantic roles, or compound cells weaken table-level assumptions.",
        "runtime_evidence": [
            "header_quality",
            "context_completeness",
            "column_count",
            "neighbor_completeness",
        ],
        "actions": [
            "inspect additional context",
            "split a heterogeneous group",
            "abstain or defer",
        ],
        "interface": [
            "table structure/context view",
            "metadata completeness",
            "heterogeneity warning",
        ],
    },
    "locally_inconsistent_annotation": {
        "definition": "Comparable local occurrences have inconsistent frozen predictions or candidate support.",
        "runtime_evidence": [
            "local_prediction_agreement",
            "candidate_consistency",
            "same-table recurrence",
        ],
        "actions": [
            "inspect additional context",
            "targeted reannotation",
            "approve or reject a proposed repair",
        ],
        "interface": ["local comparison", "difference highlighting", "individual approval"],
    },
}


def _normalize_uri(value: str | None) -> str:
    if not value or value.strip().upper() == "NIL":
        return "NIL"
    match = re.search(r"Q\d+", value)
    return f"http://www.wikidata.org/entity/{match.group(0)}" if match else value.strip()


def _accepted(value: str) -> list[str]:
    return sorted({_normalize_uri(item) for item in re.findall(r"Q\d+|NIL", value)})


def _pattern_flags(case: dict[str, Any]) -> list[str]:
    raw = str(case.get("cell_value") or "")
    normalized = raw.casefold().strip()
    candidate_count = case.get("candidate_count")
    margin = case.get("candidate_margin")
    context_agreement = case.get("context_agreement")
    flags = []
    if (candidate_count or 0) >= 2 and margin is not None and float(margin) < 0.05:
        flags.append("ambiguous_or_homonymous_surface")
    noisy = (
        any(ord(character) > 127 for character in raw)
        or "  " in raw
        or bool(re.search(r"\w-\w", raw))
        or (len(normalized) <= 4 and bool(normalized))
        or (
            not case.get("surface_similarity_missing")
            and case.get("surface_similarity") is not None
            and float(case["surface_similarity"]) < 0.55
        )
    )
    if noisy:
        flags.append("noisy_incomplete_misspelled_or_abbreviated_value")
    if (
        case.get("role_conflict")
        or (context_agreement is not None and float(context_agreement) < 0.35)
        or bool(case.get("compound_semantic_cell"))
    ):
        flags.append("conflicting_context")
    if float(case.get("excluded_boundary_fraction") or 0) > 0 or (
        int(case.get("recurrence_table_count") or 0) >= 2
        and float(case.get("contextual_heterogeneity") or 0) >= 0.35
    ):
        flags.append("recurring_pattern_with_contextual_exceptions")
    if candidate_count == 0:
        flags.append("missing_unsuitable_or_outdated_candidate")
    if case.get("original_prediction") == "NIL" or candidate_count == 0:
        flags.append("nil_or_insufficient_evidence")
    if (
        case.get("generic_headers")
        or float(case.get("neighbor_context_completeness") or 1) < 0.5
        or case.get("compound_semantic_cell")
    ):
        flags.append("structurally_heterogeneous_or_metadata_poor_table")
    if (
        case.get("candidate_consistency") is not None
        and float(case["candidate_consistency"]) < 1
        and int(case.get("group_size") or 1) > 1
    ):
        flags.append("locally_inconsistent_annotation")
    return sorted(set(flags))


def _mammotab_cases(root: Path) -> list[dict[str, Any]]:
    canonical_path = root / "grasp-acceptance-policy-v1" / "canonical_annotations.parquet"
    features_path = root / "grasp-verification-risk-v1" / "pattern_features.parquet"
    features = pq.read_table(
        features_path,
        columns=[
            "member_target_ids",
            "group_size",
            "group_table_count",
            "excluded_boundary_fraction",
            "contextual_heterogeneity",
            "candidate_consistency",
            "neighbor_context_completeness",
            "predicted_candidate_missing",
            "surface_entity_similarity",
            "surface_entity_similarity_missing",
            "predicted_context_agreement",
        ],
    ).to_pylist()
    feature_by_target: dict[str, dict[str, Any]] = {}
    for feature in features:
        for target_id in feature["member_target_ids"]:
            feature_by_target.setdefault(target_id, feature)
    rows = pq.read_table(canonical_path).to_pylist()
    cases = []
    for row in rows:
        context = json.loads(row["context_json"] or "{}")
        quarantine = json.loads(row["quarantine_reason_json"] or "{}")
        feature = feature_by_target.get(row["target_id"], {})
        mechanisms = dict(quarantine.get("conditions") or [])
        case = {
            "case_id": row["target_id"],
            "dataset": "MAmmoTab25",
            "table_id": row["table_id"],
            "component_id": row["component_id"],
            "row_index": row["row_index"],
            "column_index": row["column_index"],
            "cell_value": row["cell_value"],
            "initial_prediction": _normalize_uri(row["original_grasp_prediction"]),
            "original_prediction": _normalize_uri(row["original_grasp_prediction"]),
            "official_label": row["official_label"],
            "accepted_official_labels": json.loads(row["accepted_official_uris_json"]),
            "original_correct": bool(row["original_correct"]),
            "row_context": context.get("row_context", ""),
            "column_context": row["column_header"],
            "table_context": context.get("page_topic", ""),
            "candidate_condition": f"{row['candidate_count']} frozen candidates; original/proposal support stored",
            "candidate_count": row["candidate_count"],
            "candidate_margin": row["candidate_ranker_score_margin"],
            "surface_similarity": feature.get("surface_entity_similarity"),
            "surface_similarity_missing": feature.get("surface_entity_similarity_missing"),
            "context_agreement": feature.get("predicted_context_agreement"),
            "predicted_candidate_missing": feature.get("predicted_candidate_missing"),
            "role_conflict": mechanisms.get("expected_role") != mechanisms.get("predicted_role")
            if mechanisms.get("expected_role") and mechanisms.get("predicted_role")
            else False,
            "compound_semantic_cell": False,
            "generic_headers": bool(re.fullmatch(r"col\d+", str(row["column_header"] or "")))
            or all(
                re.fullmatch(r"col\d+", str(header or "")) for header in context.get("headers", [])
            ),
            "group_size": feature.get("group_size", 1),
            "recurrence_table_count": feature.get("group_table_count", 1),
            "excluded_boundary_fraction": feature.get("excluded_boundary_fraction", 0),
            "contextual_heterogeneity": feature.get("contextual_heterogeneity", 0),
            "candidate_consistency": feature.get("candidate_consistency", 1),
            "neighbor_context_completeness": feature.get("neighbor_context_completeness", 1),
            "prediction_provenance": "frozen GRASP prediction; official label joined retrospectively",
            "coding_status": "automatic_rule_based_requires_researcher_confirmation",
        }
        cases.append(case)
    return cases


def _biodiv_cases(db_path: Path, data_root: Path) -> list[dict[str, Any]]:
    table_source = "11a0fb6a86ba4fef9dbb904fa851066b"
    parquet_path = data_root / "backend/data/processed/tbl_2e86ca443ff124.parquet"
    rows = {row["__row_id"]: row for row in pq.read_table(parquet_path).to_pylist()}
    ground_truth_path = (
        data_root
        / "data/manifests/external/BiodivTab/biodivtab_benchmark/gt/CEA_biodivtab_2021_gt.csv"
    )
    ground_truth: dict[tuple[int, int], list[str]] = {}
    with ground_truth_path.open(newline="") as handle:
        for values in csv.reader(handle):
            if values[0] == table_source:
                external_column, external_row = int(values[1]), int(values[2])
                ground_truth[(external_row - 1, external_column)] = _accepted(values[3])
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    annotations = connection.execute(
        """
        SELECT a.*, c.position
        FROM annotations a JOIN semantic_columns c ON c.id = a.column_id
        WHERE a.table_id = 'tbl_2e86ca443ff124' AND a.task_type = 'CEA' AND c.position = 1
        ORDER BY a.created_at
        """
    ).fetchall()
    connection.close()
    latest = {row["row_id"]: row for row in annotations}
    cases = []
    for row_id, annotation in latest.items():
        source = rows[row_id]
        row_index = int(source["__source_row_index"])
        accepted = ground_truth[(row_index, 1)]
        prediction = _normalize_uri(annotation["label_uri"])
        evidence = json.loads(annotation["evidence"] or "{}")
        candidates = evidence.get("candidate_retrieval") or []
        raw_value = source["taxon_class"]
        case = {
            "case_id": f"biodiv-{table_source}-{row_index}-1",
            "dataset": "BioDivTab",
            "table_id": table_source,
            "component_id": f"biodiv-source-{table_source}",
            "row_index": row_index,
            "column_index": 1,
            "cell_value": raw_value,
            "initial_prediction": prediction,
            "original_prediction": prediction,
            "official_label": " ".join(accepted),
            "accepted_official_labels": accepted,
            "original_correct": prediction in accepted,
            "row_context": source["species_common_name"],
            "column_context": "taxon_class",
            "table_context": "biodiversity table mixing compound taxon cells and numeric measurements",
            "candidate_condition": f"{len(candidates)} stored candidates from interactive-session evidence",
            "candidate_count": len(candidates),
            "candidate_margin": None,
            "surface_similarity": None,
            "surface_similarity_missing": not bool(candidates),
            "context_agreement": None,
            "predicted_candidate_missing": prediction != "NIL"
            and prediction not in {_normalize_uri(item.get("uri")) for item in candidates},
            "role_conflict": False,
            "compound_semantic_cell": "," in raw_value,
            "generic_headers": False,
            "group_size": 1,
            "recurrence_table_count": 1,
            "excluded_boundary_fraction": 0,
            "contextual_heterogeneity": 0,
            "candidate_consistency": 1,
            "neighbor_context_completeness": 1,
            "prediction_provenance": "latest local Codex interactive-session annotation; no external API; not a standardized frozen benchmark model",
            "coding_status": "automatic_rule_based_requires_researcher_confirmation",
        }
        if not (prediction == "NIL" or prediction.startswith("http://www.wikidata.org/entity/Q")):
            case["coding_status"] = (
                "exclude_from_prevalence_intentional_test_value_researcher_review"
            )
        cases.append(case)
    return cases


def _tough_cases(data_root: Path) -> list[dict[str, Any]]:
    root = data_root / "data/manifests/external/ToughTables-WD_v3/DataSets/ToughTablesR2-WD"
    submission_path = root / "Submissions/cea/cea_sub1_dreamteam.csv"
    submissions = list(csv.reader(submission_path.open(newline="")))
    gold: dict[tuple[str, int, int], list[str]] = {}
    for split in ("Valid", "Test"):
        with (root / split / "gt/cea_gt.csv").open(newline="") as handle:
            for values in csv.reader(handle):
                gold[(values[0], int(values[1]), int(values[2]))] = _accepted(values[3])
    cases = []
    table_cache: dict[str, tuple[list[str], list[list[str]], str]] = {}
    for table_id, external_row, column, raw_prediction in submissions:
        key = (table_id, int(external_row), int(column))
        split = "Valid" if (root / "Valid/tables" / f"{table_id}.csv").exists() else "Test"
        if table_id not in table_cache:
            path = root / split / "tables" / f"{table_id}.csv"
            with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
                records = list(csv.reader(handle))
            table_cache[table_id] = (records[0], records[1:], split)
        headers, rows, split = table_cache[table_id]
        row_index = int(external_row) - 1
        column_index = int(column)
        raw_value = rows[row_index][column_index]
        prediction = _normalize_uri(raw_prediction)
        accepted = gold[key]
        cases.append(
            {
                "case_id": f"tough-{table_id}-{row_index}-{column_index}",
                "dataset": "Tough Tables",
                "table_id": table_id,
                "component_id": f"tough-{split.casefold()}-{table_id}",
                "row_index": row_index,
                "column_index": column_index,
                "cell_value": raw_value,
                "initial_prediction": prediction,
                "original_prediction": prediction,
                "official_label": " ".join(accepted),
                "accepted_official_labels": accepted,
                "original_correct": prediction in accepted,
                "row_context": " | ".join(rows[row_index]),
                "column_context": headers[column_index],
                "table_context": f"Tough Tables {split} table",
                "candidate_condition": "not stored with the frozen submission",
                "candidate_count": None,
                "candidate_margin": None,
                "surface_similarity": None,
                "surface_similarity_missing": False,
                "context_agreement": None,
                "predicted_candidate_missing": False,
                "role_conflict": False,
                "compound_semantic_cell": False,
                "generic_headers": all(re.fullmatch(r"col\d+", header) for header in headers),
                "group_size": 1,
                "recurrence_table_count": 1,
                "excluded_boundary_fraction": 0,
                "contextual_heterogeneity": 0,
                "candidate_consistency": 1,
                "neighbor_context_completeness": 1,
                "prediction_provenance": "partial frozen DreamTeam submission; candidate evidence and model provenance unavailable",
                "coding_status": "automatic_rule_based_requires_researcher_confirmation",
            }
        )
    return cases


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                    if isinstance(value, (list, dict))
                    else value
                    for key, value in row.items()
                }
            )


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_transfer_artifacts(data_root: Path, output_root: Path) -> dict[str, Any]:
    cases = [
        *_mammotab_cases(data_root / "backend/data/mammotab25/analysis"),
        *_biodiv_cases(data_root / "backend/data/visrevamp.db", data_root),
        *_tough_cases(data_root),
    ]
    for case in cases:
        patterns = _pattern_flags(case)
        case["risk_archetypes"] = patterns
        case["primary_archetype"] = patterns[0] if patterns else "no_frozen_archetype_triggered"
        actions = sorted(
            {action for pattern in patterns for action in PATTERNS[pattern]["actions"]}
        )
        case["observable_evidence_summary"] = "; ".join(
            [
                f"candidates={case.get('candidate_count')}",
                f"margin={case.get('candidate_margin')}",
                f"recurrence_tables={case.get('recurrence_table_count')}",
                f"context_agreement={case.get('context_agreement')}",
            ]
        )
        case["recurrence_across_tables"] = int(case.get("recurrence_table_count") or 0)
        case["correct_counterexample_present"] = False
        case["appropriate_repair_action"] = " | ".join(actions) if actions else "preserve"
        case["shared_correction_unsafe"] = bool(
            "recurring_pattern_with_contextual_exceptions" in patterns
            or "conflicting_context" in patterns
            or len(patterns) > 1
        )
        case["interface_support_required"] = " | ".join(
            sorted({item for pattern in patterns for item in PATTERNS[pattern]["interface"]})
        )
    correct_by_pattern_dataset: dict[tuple[str, str], bool] = defaultdict(bool)
    for case in cases:
        if case["original_correct"]:
            for pattern in case["risk_archetypes"]:
                correct_by_pattern_dataset[(pattern, case["dataset"])] = True
    for case in cases:
        case["correct_counterexample_present"] = any(
            correct_by_pattern_dataset[(pattern, case["dataset"])]
            for pattern in case["risk_archetypes"]
        )

    prevalence = []
    for pattern in PATTERNS:
        for dataset in ("MAmmoTab25", "BioDivTab", "Tough Tables"):
            eligible = [
                case
                for case in cases
                if case["dataset"] == dataset
                and not case["coding_status"].startswith("exclude_from_prevalence")
            ]
            matched = [case for case in eligible if pattern in case["risk_archetypes"]]
            prevalence.append(
                {
                    "pattern_id": pattern,
                    "dataset": dataset,
                    "coded_cases": len(matched),
                    "available_evaluated_cases": len(eligible),
                    "prevalence": len(matched) / len(eligible) if eligible else None,
                    "independent_components": len({case["component_id"] for case in matched}),
                    "correct_counterexamples": sum(case["original_correct"] for case in matched),
                    "scope": "available frozen evaluated prediction cases only; not benchmark-wide prevalence",
                }
            )

    taxonomy = {
        "taxonomy_version": TAXONOMY_VERSION,
        "status": "frozen_development_taxonomy_automatic_coding_not_human_validated",
        "r2_labels_or_outcomes_used": False,
        "patterns": [],
        "action_vocabulary": [
            "preserve",
            "inspect additional context",
            "request stronger candidate evidence",
            "targeted reannotation",
            "include or exclude from a repair boundary",
            "split a heterogeneous group",
            "abstain or defer",
            "approve or reject a proposed repair",
        ],
    }
    for pattern, definition in PATTERNS.items():
        observed = {
            row["dataset"]
            for row in prevalence
            if row["pattern_id"] == pattern and row["coded_cases"] > 0
        }
        independent = {
            case["dataset"]
            for case in cases
            if pattern in case["risk_archetypes"]
            and not case["coding_status"].startswith("exclude_from_prevalence")
        }
        status = (
            "observed_all_three_development_datasets"
            if len(independent) == 3
            else "cross_dataset_observed_two_development_datasets"
            if len(independent) == 2
            else "development_dataset_specific_not_generalized"
        )
        taxonomy["patterns"].append(
            {
                "pattern_id": pattern,
                **definition,
                "observed_datasets": sorted(observed),
                "transfer_status": status,
            }
        )

    case_fields = [
        "case_id",
        "dataset",
        "table_id",
        "component_id",
        "row_index",
        "column_index",
        "cell_value",
        "initial_prediction",
        "official_label",
        "accepted_official_labels",
        "original_correct",
        "risk_archetypes",
        "primary_archetype",
        "observable_evidence_summary",
        "row_context",
        "column_context",
        "table_context",
        "candidate_condition",
        "recurrence_across_tables",
        "correct_counterexample_present",
        "appropriate_repair_action",
        "shared_correction_unsafe",
        "interface_support_required",
        "prediction_provenance",
        "coding_status",
    ]
    case_rows = [{field: case.get(field) for field in case_fields} for case in cases]
    review_rows = [
        {
            "case_id": case["case_id"],
            "dataset": case["dataset"],
            "reason": "multiple automatic archetypes; researcher must confirm primary code"
            if len(case["risk_archetypes"]) > 1
            else case["coding_status"],
            "proposed_archetypes": case["risk_archetypes"],
            "resolution_status": "pending",
        }
        for case in cases
        if len(case["risk_archetypes"]) > 1
        or case["coding_status"] != "automatic_rule_based_requires_researcher_confirmation"
    ]
    matrices = {
        "pattern_to_runtime_feature.csv": [
            {"pattern_id": pattern, "runtime_feature": feature}
            for pattern, definition in PATTERNS.items()
            for feature in definition["runtime_evidence"]
        ],
        "pattern_to_repair_action.csv": [
            {"pattern_id": pattern, "repair_action": action}
            for pattern, definition in PATTERNS.items()
            for action in definition["actions"]
        ],
        "pattern_to_interface_requirement.csv": [
            {"pattern_id": pattern, "interface_requirement": item}
            for pattern, definition in PATTERNS.items()
            for item in definition["interface"]
        ],
    }
    output_root.mkdir(parents=True, exist_ok=True)
    taxonomy_path = output_root / "risk_and_repair_taxonomy.json"
    taxonomy_path.write_text(json.dumps(taxonomy, indent=2, sort_keys=True) + "\n")
    _write_csv(output_root / "case_level_coding.csv", case_rows)
    _write_csv(output_root / "pattern_prevalence.csv", prevalence)
    _write_csv(output_root / "researcher_review_queue.csv", review_rows)
    for name, rows in matrices.items():
        _write_csv(output_root / name, rows)
    (output_root / "runtime_feature_freeze.json").write_text(
        json.dumps(RUNTIME_FEATURE_FREEZE, indent=2, sort_keys=True) + "\n"
    )
    (output_root / "targeting_and_metrics_freeze.json").write_text(
        json.dumps(TARGETING_AND_METRICS_FREEZE, indent=2, sort_keys=True) + "\n"
    )

    freeze = {
        "freeze_version": TAXONOMY_VERSION,
        "r2_labels_or_outcomes_used": False,
        "targeting_method": {
            "source": "backend/app/evaluation/grasp_risk_audit.py::_heuristic_risk",
            "type": "transparent label-blind audit priority score, not calibrated confidence",
            "tie_break": "descending score then stable target_id",
            "primary_allocation": 1000,
            "prohibited_inputs": [
                "official label",
                "correctness",
                "R2 outcome",
                "learned held-out score",
            ],
        },
        "evaluation_metrics": [
            "repairs",
            "damages",
            "wrong_to_wrong",
            "correct_to_correct",
            "net_error_reduction",
            "repair_precision",
            "cost_per_net_correction",
            "targeted_minus_random_equal_compute",
        ],
        "source_files": {
            "taxonomy_generator": {
                "path": "backend/app/evaluation/cross_dataset_transfer.py",
                "sha256": _hash(Path(__file__)),
            },
            "targeting_implementation": {
                "path": "backend/app/evaluation/grasp_risk_audit.py",
                "sha256": _hash(Path(__file__).with_name("grasp_risk_audit.py")),
            },
        },
        "artifacts": {},
    }
    for path in sorted(output_root.iterdir()):
        if path.name != "freeze_manifest.json" and path.is_file():
            freeze["artifacts"][path.name] = _hash(path)
    freeze_path = output_root / "freeze_manifest.json"
    freeze_path.write_text(json.dumps(freeze, indent=2, sort_keys=True) + "\n")
    return {
        "case_count": len(cases),
        "dataset_counts": dict(Counter(case["dataset"] for case in cases)),
        "review_queue_count": len(review_rows),
        "taxonomy_sha256": _hash(taxonomy_path),
        "freeze_manifest_sha256": _hash(freeze_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Freeze cross-dataset CEA risk taxonomy")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build_transfer_artifacts(args.data_root, args.output_root), indent=2))


if __name__ == "__main__":
    main()
