"""Leakage-safe cross-table pattern analysis for the frozen MammoTab25 baselines."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.mammotab_offline import _sql_path, _write_json

TOTAL_TARGETS = 84_907
TOTAL_TABLES = 870
TARGET_TABLES = 826
THRESHOLDS = (2, 5, 10, 20, 50, 100, 500)
BUDGETS = (0, 1, 5, 10, 25, 50, 100, 250, 500, 1_000, 2_500, 5_000)
GENERIC = {"x", "q1", "q2", "q3", "q4", "na", "n/a", "nil", "-", "–", "—", "?"}


def _safe_mention(value: str) -> bool:
    compact = re.sub(r"[^\w]+", "", value, flags=re.UNICODE)
    return (
        len(compact) > 2
        and value not in GENERIC
        and not re.fullmatch(r"[+-]?[0-9][0-9._:/-]*", value)
    )


def _truth_key(row: dict[str, Any]) -> tuple[str, ...]:
    if row["label_state"] == "NIL":
        return ("NIL",)
    return tuple(sorted(row["accepted_uris"] or [row["official_label"]]))


def _oracle(row: dict[str, Any]) -> str:
    return (
        "NIL"
        if row["label_state"] == "NIL"
        else str((row["accepted_uris"] or [row["official_label"]])[0])
    )


def _accepts(row: dict[str, Any], entity: str) -> bool:
    return (
        entity == "NIL"
        if row["label_state"] == "NIL"
        else entity in set(row["accepted_uris"] or [])
    )


def _quantiles(values: list[int]) -> dict[str, int | None]:
    if not values:
        return {key: None for key in ("min", "p25", "median", "p75", "p90", "p95", "p99", "max")}
    ordered = sorted(values)

    def at(fraction: float) -> int:
        return ordered[min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1)]

    return {
        "min": ordered[0],
        "p25": at(0.25),
        "median": at(0.50),
        "p75": at(0.75),
        "p90": at(0.90),
        "p95": at(0.95),
        "p99": at(0.99),
        "max": ordered[-1],
    }


def _bins(values: list[int]) -> dict[str, int]:
    bins = {"2": 0, "3-4": 0, "5-9": 0, "10-24": 0, "25-49": 0, "50+": 0}
    for value in values:
        if value == 2:
            bins["2"] += 1
        elif value <= 4:
            bins["3-4"] += 1
        elif value <= 9:
            bins["5-9"] += 1
        elif value <= 24:
            bins["10-24"] += 1
        elif value <= 49:
            bins["25-49"] += 1
        else:
            bins["50+"] += 1
    return bins


def _records(cursor: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _load_rows(root: Path) -> list[dict[str, Any]]:
    evaluated = root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
    corpus = root / "mammotab.duckdb"
    with duckdb.connect() as connection:
        connection.execute(f"ATTACH '{_sql_path(corpus)}' AS corpus (READ_ONLY)")
        return _records(
            connection.execute(
                f"""
                SELECT e.target_id,e.table_id,e.row_index,e.column_index,e.raw_value,
                  e.normalized_value,e.normalized_header,e.row_context,e.schema_context,
                  coalesce(i.caption,'') caption,e.group_id,e.representative_target_id,
                  e.safe_to_propagate,e.context_homogeneity,e.prediction_agreement,
                  e.predicted_entity_uri grasp_uri,e.predicted_entity_label grasp_label,e.correct grasp_correct,
                  e.luna_predicted_entity_uri luna_uri,e.luna_predicted_entity_label luna_label,
                  coalesce(e.luna_correct,false) luna_correct,e.luna_status,e.system_disagreement,
                  e.label_state,e.official_label,e.accepted_uris,e.challenge_tags,e.inferred_semantic_type
                FROM read_parquet('{_sql_path(evaluated)}') e
                LEFT JOIN corpus.table_index i USING(table_id)
                ORDER BY e.target_id
                """
            )
        )


def _make_groups(
    rows: list[dict[str, Any]], key: Callable[[dict[str, Any]], tuple[Any, ...]]
) -> dict[tuple[Any, ...], list[dict[str, Any]]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return groups


def _group_record(
    pattern: str, key: tuple[Any, ...], members: list[dict[str, Any]]
) -> dict[str, Any]:
    truths = Counter(_truth_key(row) for row in members)
    grasp = Counter(row["grasp_uri"] for row in members)
    luna = Counter(row["luna_uri"] for row in members)
    representative = next(
        (row for row in members if row["target_id"] == row["representative_target_id"]),
        sorted(members, key=lambda row: row["target_id"])[0],
    )
    oracle = _oracle(representative)
    transfer_correct = sum(_accepts(row, oracle) for row in members)
    tables = {row["table_id"] for row in members}
    return {
        "pattern": pattern,
        "pattern_key": json.dumps(key, ensure_ascii=False, default=str),
        "mention": members[0]["normalized_value"],
        "header": members[0]["normalized_header"],
        "schema_context": members[0]["schema_context"],
        "example_context": members[0]["row_context"],
        "targets": len(members),
        "tables": len(tables),
        "truth_variants": len(truths),
        "truth_purity": truths.most_common(1)[0][1] / len(members),
        "grasp_prediction_variants": len(grasp),
        "grasp_agreement": grasp.most_common(1)[0][1] / len(members),
        "luna_prediction_variants": len(luna),
        "luna_agreement": luna.most_common(1)[0][1] / len(members),
        "grasp_errors": sum(not row["grasp_correct"] for row in members),
        "luna_errors": sum(not row["luna_correct"] for row in members),
        "disagreements": sum(row["system_disagreement"] for row in members),
        "representative_target_id": representative["target_id"],
        "representative_oracle": oracle,
        "transfer_correct": transfer_correct,
        "transfer_precision": transfer_correct / len(members),
        "runtime_safe_gate": bool(any(row["safe_to_propagate"] for row in members))
        if pattern == "context"
        else (_safe_mention(str(members[0]["normalized_value"])) and len(grasp) == 1),
        "context_homogeneity": sum(float(row["context_homogeneity"] or 0) for row in members)
        / len(members),
    }


def _pattern_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    recurring = [record for record in records if record["tables"] >= 2]
    total_recurring_targets = sum(record["targets"] for record in recurring)
    return {
        "group_count": len(records),
        "cross_table_group_count": len(recurring),
        "cross_table_targets": total_recurring_targets,
        "cross_table_target_fraction": total_recurring_targets / TOTAL_TARGETS,
        "thresholds": {
            str(threshold): {
                "groups": sum(record["tables"] >= threshold for record in records),
                "targets": sum(
                    record["targets"] for record in records if record["tables"] >= threshold
                ),
                "target_fraction": sum(
                    record["targets"] for record in records if record["tables"] >= threshold
                )
                / TOTAL_TARGETS,
            }
            for threshold in THRESHOLDS
        },
        "group_size_quantiles": _quantiles([record["targets"] for record in recurring]),
        "table_span_quantiles": _quantiles([record["tables"] for record in recurring]),
        "group_size_bins": _bins([record["targets"] for record in recurring]),
        "table_span_bins": _bins([record["tables"] for record in recurring]),
        "weighted_truth_purity": (
            sum(record["truth_purity"] * record["targets"] for record in recurring)
            / total_recurring_targets
            if total_recurring_targets
            else 0.0
        ),
        "weighted_grasp_agreement": (
            sum(record["grasp_agreement"] * record["targets"] for record in recurring)
            / total_recurring_targets
            if total_recurring_targets
            else 0.0
        ),
        "weighted_luna_agreement": (
            sum(record["luna_agreement"] * record["targets"] for record in recurring)
            / total_recurring_targets
            if total_recurring_targets
            else 0.0
        ),
        "pure_cross_table_groups": sum(record["truth_purity"] == 1 for record in recurring),
    }


def _recurring_error_stats(
    rows: list[dict[str, Any]],
    groups: dict[tuple[Any, ...], list[dict[str, Any]]],
    uri_field: str,
    correct_field: str,
) -> tuple[dict[str, Any], list[tuple[tuple[Any, ...], str | None, list[dict[str, Any]]]]]:
    all_errors = [row for row in rows if not row[correct_field]]
    repeated_ids: set[str] = set()
    patterns = []
    for key, members in groups.items():
        errors_by_prediction: dict[str | None, list[dict[str, Any]]] = defaultdict(list)
        for member in members:
            if not member[correct_field] and member[uri_field] is not None:
                errors_by_prediction[member[uri_field]].append(member)
        for prediction, errors in errors_by_prediction.items():
            if len({row["table_id"] for row in errors}) >= 2:
                repeated_ids.update(row["target_id"] for row in errors)
                patterns.append((key, prediction, errors))
    patterns.sort(key=lambda item: (-len(item[2]), -len({row["table_id"] for row in item[2]})))
    unresolved = sum(row[uri_field] is None for row in all_errors)
    return {
        "total_errors": len(all_errors),
        "unresolved_or_missing_prediction_errors": unresolved,
        "errors_in_repeated_resolved_cross_table_patterns": len(repeated_ids),
        "repeated_error_fraction_all": len(repeated_ids) / len(all_errors),
        "repeated_error_fraction_resolved": len(repeated_ids)
        / max(1, len(all_errors) - unresolved),
        "repeated_error_pattern_count": len(patterns),
    }, patterns


def _example_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "target_id": row["target_id"],
        "table_id": row["table_id"],
        "row_index": row["row_index"],
        "column_index": row["column_index"],
        "mention": row["raw_value"],
        "header": row["normalized_header"],
        "row_context": row["row_context"],
        "schema_context": row["schema_context"],
        "grasp_prediction": {"label": row["grasp_label"], "uri": row["grasp_uri"]},
        "luna_prediction": {"label": row["luna_label"], "uri": row["luna_uri"]},
        "ground_truth_evaluation_only": {
            "label": row["official_label"],
            "accepted_uris": row["accepted_uris"],
            "state": row["label_state"],
        },
    }


def _pattern_examples(
    patterns: list[tuple[tuple[Any, ...], str | None, list[dict[str, Any]]]], limit: int = 4
) -> list[dict[str, Any]]:
    examples = []
    for key, prediction, errors in patterns:
        truth_counts = Counter(_truth_key(row) for row in errors)
        if len(truth_counts) != 1:
            continue
        examples.append(
            {
                "pattern_key": list(key),
                "repeated_wrong_prediction": prediction,
                "error_targets": len(errors),
                "tables": len({row["table_id"] for row in errors}),
                "cells": [_example_row(row) for row in errors[:5]],
            }
        )
        if len(examples) >= limit:
            break
    return examples


def _simulate(
    groups: dict[tuple[Any, ...], list[dict[str, Any]]],
    eligible: Callable[[list[dict[str, Any]]], bool],
) -> dict[str, Any]:
    cases = []
    for key, members in groups.items():
        tables = {row["table_id"] for row in members}
        if len(tables) < 2 or not eligible(members):
            continue
        representative = next(
            (row for row in members if row["target_id"] == row["representative_target_id"]),
            sorted(members, key=lambda row: row["target_id"])[0],
        )
        oracle = _oracle(representative)
        transfer = [row for row in members if _accepts(row, oracle)]
        cases.append((key, members, transfer, tables))
    cases.sort(key=lambda item: (-len(item[1]), -len(item[3]), str(item[0])))
    covered: set[str] = set()
    safely_covered: set[str] = set()
    safe_tables: set[str] = set()
    curve = []
    requested = sorted({budget for budget in BUDGETS if budget <= len(cases)} | {len(cases)})
    for budget in requested:
        selected = cases[: min(budget, len(cases))]
        covered = {
            row["target_id"] for _key, members, _transfer, _tables in selected for row in members
        }
        safely_covered = {
            row["target_id"] for _key, _members, transfer, _tables in selected for row in transfer
        }
        safe_tables = {
            row["table_id"] for _key, _members, transfer, _tables in selected for row in transfer
        }
        curve.append(
            {
                "corrections": min(budget, len(cases)),
                "eligible_groups": len(cases),
                "annotations_reached": len(covered),
                "annotation_coverage": len(covered) / TOTAL_TARGETS,
                "safely_covered_annotations": len(safely_covered),
                "safe_coverage": len(safely_covered) / TOTAL_TARGETS,
                "harmful_transfers": len(covered - safely_covered),
                "realized_transfer_precision": len(safely_covered) / max(1, len(covered)),
                "distinct_tables_safely_covered": len(safe_tables),
                "table_coverage": len(safe_tables) / TOTAL_TABLES,
            }
        )
    return {"eligible_groups": len(cases), "curve": curve}


def _disagreement_analysis(
    rows: list[dict[str, Any]], context_records: list[dict[str, Any]]
) -> dict[str, Any]:
    total_disagreements = sum(row["system_disagreement"] for row in rows)
    grasp_errors = [row for row in rows if not row["grasp_correct"]]
    luna_errors = [row for row in rows if not row["luna_correct"]]

    def slices(field: str) -> list[dict[str, Any]]:
        values: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            raw = row[field]
            for value in raw if isinstance(raw, list) else [raw]:
                values[str(value)].append(row)
        return sorted(
            (
                {
                    "value": value,
                    "targets": len(members),
                    "disagreements": sum(row["system_disagreement"] for row in members),
                    "disagreement_rate": sum(row["system_disagreement"] for row in members)
                    / len(members),
                    "grasp_errors": sum(not row["grasp_correct"] for row in members),
                    "luna_errors": sum(not row["luna_correct"] for row in members),
                }
                for value, members in values.items()
            ),
            key=lambda item: (-item["disagreement_rate"], -item["targets"]),
        )

    cross_context_ids = {
        record["pattern_key"] for record in context_records if record["tables"] >= 2
    }
    recurring_disagreements = sum(
        row["system_disagreement"]
        and json.dumps((row["group_id"],), ensure_ascii=False, default=str) in cross_context_ids
        for row in rows
    )
    return {
        "total_disagreements": total_disagreements,
        "disagreement_fraction": total_disagreements / TOTAL_TARGETS,
        "grasp_errors_in_disagreement": sum(row["system_disagreement"] for row in grasp_errors),
        "grasp_error_concentration": sum(row["system_disagreement"] for row in grasp_errors)
        / len(grasp_errors),
        "luna_errors_in_disagreement": sum(row["system_disagreement"] for row in luna_errors),
        "luna_error_concentration": sum(row["system_disagreement"] for row in luna_errors)
        / len(luna_errors),
        "disagreements_in_recurring_strict_context_groups": recurring_disagreements,
        "recurring_strict_disagreement_fraction": recurring_disagreements
        / max(1, total_disagreements),
        "by_nil_state": slices("label_state"),
        "by_semantic_type": slices("inferred_semantic_type"),
        "by_challenge": slices("challenge_tags"),
    }


def _full_corpus_analysis(root: Path, benchmark_rows: list[dict[str, Any]]) -> dict[str, Any]:
    hybrid = root / "annotation_runs/mcr-51a1629c-6f0e-41ec-af03-90d2925531cb/hybrid"
    memberships = hybrid / "memberships.parquet"
    groups = hybrid / "groups.parquet"
    if not memberships.exists() or not groups.exists():
        return {"available": False}
    with duckdb.connect() as connection:
        connection.execute("SET threads=4")
        connection.execute("SET memory_limit='8GB'")
        span_query = f"""
        WITH per_table AS (
          SELECT group_id,table_id,count(*) n FROM read_parquet('{_sql_path(memberships)}')
          GROUP BY ALL
        ), spans AS (
          SELECT group_id,count(*) table_count,sum(n) target_count FROM per_table GROUP BY group_id
        )
        SELECT count(*) group_count,sum(target_count) target_count,
          max(target_count) largest_group,max(table_count) maximum_table_span,
          {",".join(f"count(*) FILTER(WHERE table_count>={threshold}) groups_{threshold},sum(target_count) FILTER(WHERE table_count>={threshold}) targets_{threshold}" for threshold in THRESHOLDS)}
        FROM spans
        """
        cursor = connection.execute(span_query)
        span_names = [column[0] for column in cursor.description]
        span = dict(zip(span_names, cursor.fetchone(), strict=True))
        target_path = root / "benchmark/semtab-2025-round-1/targets.parquet"
        connection.execute(
            f"""CREATE TEMP TABLE relevant AS
            SELECT t.target_id,m.group_id FROM read_parquet('{_sql_path(target_path)}') t
            JOIN read_parquet('{_sql_path(memberships)}') m USING(table_id,row_index,column_index)"""
        )
        relevant_cursor = connection.execute(
            f"""
            WITH ids AS (SELECT DISTINCT group_id FROM relevant),
            per_table AS (
              SELECT m.group_id,m.table_id,count(*) n FROM read_parquet('{_sql_path(memberships)}') m
              SEMI JOIN ids USING(group_id) GROUP BY ALL
            ), spans AS (
              SELECT group_id,count(*) table_count,sum(n) target_count FROM per_table GROUP BY group_id
            ), mapped AS (SELECT r.target_id,s.* FROM relevant r JOIN spans s USING(group_id))
            SELECT count(*) mapped_targets,count(DISTINCT group_id) mapped_groups,
              max(target_count) largest_global_group,max(table_count) maximum_global_table_span,
              {",".join(f"count(*) FILTER(WHERE table_count>={threshold}) targets_{threshold}" for threshold in THRESHOLDS)}
            FROM mapped
            """
        )
        relevant_names = [column[0] for column in relevant_cursor.description]
        relevant = dict(zip(relevant_names, relevant_cursor.fetchone(), strict=True))
        evaluated_path = root / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
        consistency_cursor = connection.execute(
            f"""
            WITH base AS (
              SELECT e.target_id,e.table_id,m.group_id,
                CASE WHEN e.label_state='NIL' THEN 'NIL'
                  ELSE array_to_string(list_sort(e.accepted_uris),'|') END truth_key
              FROM read_parquet('{_sql_path(evaluated_path)}') e
              JOIN read_parquet('{_sql_path(memberships)}') m USING(table_id,row_index,column_index)
            ), frequencies AS (
              SELECT group_id,truth_key,count(*) n FROM base GROUP BY ALL
            ), purity AS (
              SELECT group_id,sum(n) targets,max(n)::DOUBLE/sum(n) truth_purity
              FROM frequencies GROUP BY group_id
            ), spans AS (
              SELECT group_id,count(DISTINCT table_id) table_count FROM base GROUP BY group_id
            )
            SELECT count(*) group_count,sum(targets) targets,
              count(*) FILTER(WHERE table_count>=2) cross_table_groups,
              sum(targets) FILTER(WHERE table_count>=2) cross_table_targets,
              sum(targets*truth_purity) FILTER(WHERE table_count>=2)/
                sum(targets) FILTER(WHERE table_count>=2) weighted_truth_purity,
              max(targets) largest_subset_group,max(table_count) maximum_subset_table_span
            FROM purity JOIN spans USING(group_id)
            """
        )
        consistency_names = [column[0] for column in consistency_cursor.description]
        consistency = dict(zip(consistency_names, consistency_cursor.fetchone(), strict=True))
        consistency["cross_table_target_fraction"] = consistency["cross_table_targets"] / len(
            benchmark_rows
        )
    return {
        "available": True,
        "grouping_version": "mammotab_context_v2",
        "grouping_features": [
            "normalized mention",
            "normalized header",
            "table caption",
            "schema context",
            "neighboring-value context signature",
        ],
        "reference_annotations_used": False,
        "full_corpus": {
            **span,
            "thresholds": {
                str(threshold): {
                    "groups": span[f"groups_{threshold}"],
                    "targets": span[f"targets_{threshold}"],
                    "target_fraction": span[f"targets_{threshold}"] / span["target_count"],
                }
                for threshold in THRESHOLDS
            },
        },
        "curated_targets_in_global_groups": {
            **relevant,
            "thresholds": {
                str(threshold): {
                    "targets": relevant[f"targets_{threshold}"],
                    "target_fraction": relevant[f"targets_{threshold}"] / len(benchmark_rows),
                }
                for threshold in THRESHOLDS
            },
        },
        "curated_internal_consistency_under_global_grouping": consistency,
    }


def run_cross_table_analysis(root: Path, output_root: Path) -> dict[str, Any]:
    rows = _load_rows(root)
    if len(rows) != TOTAL_TARGETS or len({row["table_id"] for row in rows}) != TARGET_TABLES:
        raise ValueError("Cross-table analysis requires the complete 870-table MammoTab25 subset")
    definitions: dict[str, Callable[[dict[str, Any]], tuple[Any, ...]]] = {
        "mention": lambda row: (row["normalized_value"],),
        "mention_header": lambda row: (row["normalized_value"], row["normalized_header"]),
        "mention_header_schema": lambda row: (
            row["normalized_value"],
            row["normalized_header"],
            row["schema_context"],
        ),
        "context": lambda row: (row["group_id"],),
    }
    groups = {name: _make_groups(rows, key) for name, key in definitions.items()}
    group_records = {
        name: [_group_record(name, key, members) for key, members in pattern_groups.items()]
        for name, pattern_groups in groups.items()
    }
    summaries = {name: _pattern_summary(records) for name, records in group_records.items()}
    recurring_rows = [
        record for records in group_records.values() for record in records if record["tables"] >= 2
    ]
    output_root.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        pa.Table.from_pylist(recurring_rows),
        output_root / "recurring-pattern-groups.parquet",
        compression="zstd",
    )

    error_recurrence: dict[str, Any] = {}
    repeated_patterns: dict[str, Any] = {}
    for system, uri, correct in (
        ("grasp", "grasp_uri", "grasp_correct"),
        ("luna", "luna_uri", "luna_correct"),
    ):
        error_recurrence[system] = {}
        repeated_patterns[system] = {}
        for pattern in ("mention_header_schema", "context"):
            stats, patterns = _recurring_error_stats(rows, groups[pattern], uri, correct)
            error_recurrence[system][pattern] = stats
            repeated_patterns[system][pattern] = _pattern_examples(patterns)

    context_cross = [record for record in group_records["context"] if record["tables"] >= 2]
    context_safe = [record for record in context_cross if record["runtime_safe_gate"]]
    schema_consistent = [
        record
        for record in group_records["mention_header_schema"]
        if record["tables"] >= 2 and record["runtime_safe_gate"]
    ]
    blast_radius = {
        "strict_context_all": {
            "groups": len(context_cross),
            "target_size": _quantiles([record["targets"] for record in context_cross]),
            "table_span": _quantiles([record["tables"] for record in context_cross]),
            "target_bins": _bins([record["targets"] for record in context_cross]),
            "table_bins": _bins([record["tables"] for record in context_cross]),
            "realized_transfer_precision": sum(
                record["transfer_correct"] for record in context_cross
            )
            / sum(record["targets"] for record in context_cross),
        },
        "strict_context_runtime_safe": {
            "groups": len(context_safe),
            "target_size": _quantiles([record["targets"] for record in context_safe]),
            "table_span": _quantiles([record["tables"] for record in context_safe]),
            "target_bins": _bins([record["targets"] for record in context_safe]),
            "table_bins": _bins([record["tables"] for record in context_safe]),
            "realized_transfer_precision": sum(
                record["transfer_correct"] for record in context_safe
            )
            / max(1, sum(record["targets"] for record in context_safe)),
        },
        "header_schema_candidate_consistent": {
            "groups": len(schema_consistent),
            "target_size": _quantiles([record["targets"] for record in schema_consistent]),
            "table_span": _quantiles([record["tables"] for record in schema_consistent]),
            "target_bins": _bins([record["targets"] for record in schema_consistent]),
            "table_bins": _bins([record["tables"] for record in schema_consistent]),
            "realized_transfer_precision": sum(
                record["transfer_correct"] for record in schema_consistent
            )
            / max(1, sum(record["targets"] for record in schema_consistent)),
        },
    }
    simulations = {
        "strict_context_all": _simulate(groups["context"], lambda _members: True),
        "strict_context_runtime_safe": _simulate(
            groups["context"], lambda members: any(row["safe_to_propagate"] for row in members)
        ),
        "header_schema_candidate_consistent": _simulate(
            groups["mention_header_schema"],
            lambda members: (
                _safe_mention(str(members[0]["normalized_value"]))
                and len({row["grasp_uri"] for row in members}) == 1
            ),
        ),
    }

    safe_success = sorted(
        (
            record
            for record in context_safe
            if record["transfer_precision"] == 1 and record["grasp_errors"] > 0
        ),
        key=lambda record: (-record["targets"], -record["tables"]),
    )[:5]
    safe_failures = sorted(
        (record for record in context_safe if record["transfer_precision"] < 1),
        key=lambda record: (record["transfer_precision"], -record["targets"]),
    )[:5]
    superficial = sorted(
        (
            record
            for record in group_records["mention_header"]
            if record["tables"] >= 2 and record["truth_variants"] > 1
        ),
        key=lambda record: (-record["targets"], record["truth_purity"]),
    )[:5]

    def cells_for(record: dict[str, Any], pattern: str, limit: int = 8) -> list[dict[str, Any]]:
        key = tuple(json.loads(record["pattern_key"]))
        candidates = groups[pattern][key]
        chosen = []
        seen_truths = set()
        ordered = sorted(candidates, key=lambda item: (str(_truth_key(item)), item["table_id"]))
        for row in ordered:
            truth = _truth_key(row)
            if truth not in seen_truths:
                chosen.append(_example_row(row))
                seen_truths.add(truth)
            if len(chosen) >= limit:
                break
        chosen_ids = {item["target_id"] for item in chosen}
        for row in ordered:
            if row["target_id"] not in chosen_ids:
                chosen.append(_example_row(row))
                chosen_ids.add(row["target_id"])
            if len(chosen) >= min(limit, len(ordered)):
                break
        return chosen

    examples = {
        "repeated_errors": repeated_patterns,
        "successful_cross_table_transfer": [
            {**record, "cells": cells_for(record, "context")} for record in safe_success
        ],
        "runtime_gate_counterexamples": [
            {**record, "cells": cells_for(record, "context")} for record in safe_failures
        ],
        "superficially_similar_but_different": [
            {**record, "cells": cells_for(record, "mention_header")} for record in superficial
        ],
    }
    report = {
        "analysis_version": "mammotab-cross-table-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "scope": {
            "published_subset_tables": TOTAL_TABLES,
            "tables_with_cea_targets": TARGET_TABLES,
            "targets": TOTAL_TARGETS,
        },
        "immutability": {
            "llm_or_api_calls": 0,
            "luna_annotations_modified": False,
            "grasp_annotations_modified": False,
            "ground_truth_grouping_use": False,
            "ground_truth_use": "Post-group evaluation and simulated-human oracle only",
        },
        "group_definitions": {
            "mention": ["normalized mention"],
            "mention_header": ["normalized mention", "normalized header"],
            "mention_header_schema": [
                "normalized mention",
                "normalized header",
                "schema context",
            ],
            "context": [
                "normalized mention",
                "normalized header",
                "schema context",
                "neighboring values using token similarity",
                "table/column context",
            ],
        },
        "cross_table_repetition": summaries,
        "error_recurrence": error_recurrence,
        "blast_radius": blast_radius,
        "disagreement": _disagreement_analysis(rows, group_records["context"]),
        "verification_coverage": simulations,
        "isolated_regions": {
            "strict_context_targets_without_cross_table_benefit": TOTAL_TARGETS
            - summaries["context"]["cross_table_targets"],
            "strict_context_isolated_fraction": 1
            - summaries["context"]["cross_table_target_fraction"],
            "mention_header_schema_targets_without_cross_table_benefit": TOTAL_TARGETS
            - summaries["mention_header_schema"]["cross_table_targets"],
            "mention_header_schema_isolated_fraction": 1
            - summaries["mention_header_schema"]["cross_table_target_fraction"],
        },
        "full_corpus_structural": _full_corpus_analysis(root, rows),
        "examples": examples,
    }
    _write_json(output_root / "report.json", report)
    _write_json(output_root / "examples.json", examples)
    _write_json(output_root / "coverage-curves.json", simulations)
    return report


if __name__ == "__main__":
    backend_root = Path(__file__).resolve().parents[2]
    data_root = backend_root / "data/mammotab25"
    result = run_cross_table_analysis(data_root, data_root / "analysis/cross-table-v1")
    print(json.dumps(result, indent=2, default=str))
