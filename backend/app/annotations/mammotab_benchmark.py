from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import time
import zipfile
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.annotations.kg import CombinedKGCandidateSearch, WikidataCandidateProvider
from app.annotations.mammotab import (
    TARGET_MAP_SCHEMA,
    _batch_body,
    _cost,
    _prompt_text,
)
from app.annotations.mammotab_hybrid import (
    DECISION_SCHEMA,
    _candidate_projection,
    _ranker_decision,
    _tokens,
    _write_prediction_join,
    rank_candidates,
)
from app.core.config import get_settings
from app.datasets.mammotab import _target_id
from app.db.models import CorpusAnnotationRun, CorpusBatchShard, Dataset

BENCHMARK_VERSION = "semtab-2025-round-1"
BENCHMARK_SOURCE_URL = "https://drive.google.com/file/d/1_mWC4UEtj0zsbuxcPs2ovihwKZoSrXMa/view"

BENCHMARK_TABLE_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("display_name", pa.string()),
        ("row_count", pa.int64()),
        ("column_count", pa.int32()),
        ("target_count", pa.int64()),
    ]
)
BENCHMARK_COLUMN_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("column_index", pa.int32()),
        ("display_name", pa.string()),
    ]
)
BENCHMARK_ROW_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("challenge_row_index", pa.int64()),
        ("values", pa.list_(pa.string())),
    ]
)
BENCHMARK_TARGET_SCHEMA = pa.schema(
    [
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("challenge_row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("raw_value", pa.string()),
        ("normalized_value", pa.string()),
        ("normalized_header", pa.string()),
        ("row_context", pa.string()),
        ("schema_context", pa.string()),
    ]
)
BENCHMARK_GROUP_SCHEMA = pa.schema(
    [
        ("group_id", pa.string()),
        ("normalized_value", pa.string()),
        ("normalized_header", pa.string()),
        ("caption", pa.string()),
        ("schema_context", pa.string()),
        ("context_signature", pa.string()),
        ("row_context", pa.string()),
        ("representative_target_id", pa.string()),
        ("representative_table_id", pa.string()),
        ("representative_row_index", pa.int64()),
        ("representative_column_index", pa.int32()),
        ("group_size", pa.int64()),
        ("mean_context_similarity", pa.float64()),
    ]
)
BENCHMARK_MEMBERSHIP_SCHEMA = pa.schema(
    [
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("group_id", pa.string()),
        ("is_representative", pa.bool_()),
        ("context_similarity", pa.float64()),
        ("propagation_status", pa.string()),
    ]
)
BENCHMARK_EMBEDDING_MAP_SCHEMA = pa.schema(
    [
        ("custom_id", pa.string()),
        ("group_id", pa.string()),
        ("candidate_uris", pa.list_(pa.string())),
    ]
)
BENCHMARK_EMBEDDING_SCHEMA = pa.schema(
    [
        ("group_id", pa.string()),
        ("context_embedding", pa.list_(pa.float32())),
        ("candidate_uris", pa.list_(pa.string())),
        ("candidate_embeddings", pa.list_(pa.list_(pa.float32()))),
        ("semantic_scores", pa.list_(pa.float64())),
        ("model_identifier", pa.string()),
        ("dimensions", pa.int32()),
        ("input_tokens", pa.int64()),
        ("cost", pa.float64()),
        ("response_id", pa.string()),
        ("embedded_at", pa.timestamp("us", tz="UTC")),
    ]
)


def _json_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _parquet_write(path: Path, records: list[dict[str, Any]], schema: pa.Schema) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    pq.write_table(
        pa.Table.from_pylist(records, schema=schema),
        temporary,
        compression="zstd",
        compression_level=7,
    )
    os.replace(temporary, path)


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def _archive_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _normal(value: str) -> str:
    return normalize_surface(value.replace("_", " "))


def _feature_tokens(record: dict[str, Any]) -> set[str]:
    text = " ".join([record["normalized_header"], record["row_context"], record["schema_context"]])
    return set(re.findall(r"[\w]+", text.casefold()))


def _context_similarity(left: dict[str, Any], right: dict[str, Any]) -> float:
    left_tokens, right_tokens = _feature_tokens(left), _feature_tokens(right)
    union = left_tokens | right_tokens
    jaccard = len(left_tokens & right_tokens) / len(union) if union else 1.0
    header = float(left["normalized_header"] == right["normalized_header"])
    same_table = float(left["table_id"] == right["table_id"])
    same_position = float(
        left["column_index"] == right["column_index"]
        and left["schema_context"] == right["schema_context"]
    )
    return min(1.0, 0.35 * jaccard + 0.15 * header + 0.35 * same_table + 0.15 * same_position)


def ingest_official_benchmark(
    db: Session,
    *,
    archive_path: Path | None = None,
) -> dict[str, Any]:
    """Index the official 870-file SemTab subset without exposing reference labels."""
    settings = get_settings()
    dataset = db.get(Dataset, "mammotab25-full")
    if not dataset or dataset.metadata_json.get("status") != "ready":
        raise ValueError("The full MammoTab corpus must be indexed first")
    archive = (archive_path or settings.mammotab_official_subset_archive).resolve()
    if not archive.exists():
        raise ValueError(f"Official MammoTab25 subset archive not found: {archive}")
    root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        return json.loads(manifest_path.read_text(encoding="utf-8")) | {"resumed": True}

    started = time.monotonic()
    with zipfile.ZipFile(archive) as source:
        prefix = "mammotab_semtab_2025/tables/"
        table_members = sorted(
            name for name in source.namelist() if name.startswith(prefix) and name.endswith(".csv")
        )
        target_member = "mammotab_semtab_2025/target_mammotab_2025.csv"
        target_rows = list(
            csv.reader(
                io.TextIOWrapper(source.open(target_member), encoding="utf-8-sig", newline="")
            )
        )
        targets_by_table: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for table_id, challenge_row, column_index in target_rows:
            targets_by_table[table_id].append((int(challenge_row), int(column_index)))

        tables: list[dict[str, Any]] = []
        columns: list[dict[str, Any]] = []
        rows: list[dict[str, Any]] = []
        targets: list[dict[str, Any]] = []
        for member in table_members:
            table_id = Path(member).stem
            csv_rows = list(
                csv.reader(io.TextIOWrapper(source.open(member), encoding="utf-8-sig", newline=""))
            )
            headers = [str(value or "").strip() for value in (csv_rows[0] if csv_rows else [])]
            width = len(headers)
            data_rows = [
                ([str(value or "") for value in row[:width]] + [""] * max(0, width - len(row)))[
                    :width
                ]
                for row in csv_rows[1:]
            ]
            schema_context = " | ".join(
                _normal(header or f"col{index}") for index, header in enumerate(headers)
            )
            tables.append(
                {
                    "table_id": table_id,
                    "display_name": " · ".join(
                        header or f"col{index}" for index, header in enumerate(headers[:3])
                    ),
                    "row_count": len(data_rows),
                    "column_count": width,
                    "target_count": len(targets_by_table.get(table_id, [])),
                }
            )
            columns.extend(
                {
                    "table_id": table_id,
                    "column_index": index,
                    "display_name": header or f"col{index}",
                }
                for index, header in enumerate(headers)
            )
            rows.extend(
                {
                    "table_id": table_id,
                    "row_index": index,
                    "challenge_row_index": index + 1,
                    "values": values,
                }
                for index, values in enumerate(data_rows)
            )
            for challenge_row, column_index in targets_by_table.get(table_id, []):
                row_index = challenge_row - 1
                if row_index < 0 or row_index >= len(data_rows):
                    raise ValueError(f"Invalid challenge row {challenge_row} for {table_id}")
                values = data_rows[row_index]
                if column_index < 0 or column_index >= len(values):
                    raise ValueError(f"Invalid challenge column {column_index} for {table_id}")
                raw_value = values[column_index]
                row_context = " | ".join(
                    _normal(value)
                    for index, value in enumerate(values)
                    if index != column_index and value.strip()
                )
                targets.append(
                    {
                        "target_id": _target_id("CEA", table_id, row_index, column_index),
                        "table_id": table_id,
                        "row_index": row_index,
                        "challenge_row_index": challenge_row,
                        "column_index": column_index,
                        "raw_value": raw_value,
                        "normalized_value": _normal(raw_value),
                        "normalized_header": _normal(headers[column_index]),
                        "row_context": row_context,
                        "schema_context": schema_context,
                    }
                )

    _parquet_write(root / "tables.parquet", tables, BENCHMARK_TABLE_SCHEMA)
    _parquet_write(root / "columns.parquet", columns, BENCHMARK_COLUMN_SCHEMA)
    _parquet_write(root / "rows.parquet", rows, BENCHMARK_ROW_SCHEMA)
    targets_path = root / "targets.parquet"
    _parquet_write(targets_path, targets, BENCHMARK_TARGET_SCHEMA)

    # Reference labels are materialized in a physically separate directory and are read only by
    # the evaluator. Candidate generation, grouping, prompts, and UI prediction queries never join it.
    ground_truth_path = root / "ground_truth" / "cea.parquet"
    ground_truth_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_gt = ground_truth_path.with_suffix(".parquet.tmp")
    connection = duckdb.connect(dataset.metadata_json["duckdb_path"], read_only=True)
    try:
        connection.execute(
            f"""
            COPY (
                SELECT b.target_id, b.table_id, b.row_index, b.column_index,
                       g.official_label, g.accepted_uris, g.label_state
                FROM read_parquet('{_sql_path(targets_path)}') b
                JOIN cea_ground_truth g USING (target_id, table_id, row_index, column_index)
            ) TO '{_sql_path(temporary_gt)}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        ground_truth_count = int(
            connection.execute(
                f"SELECT count(*) FROM read_parquet('{_sql_path(temporary_gt)}')"
            ).fetchone()[0]
        )
    finally:
        connection.close()
    os.replace(temporary_gt, ground_truth_path)
    if ground_truth_count != len(targets):
        raise ValueError(
            f"Official subset/reference join is incomplete: {ground_truth_count}/{len(targets)}"
        )

    manifest = {
        "version": BENCHMARK_VERSION,
        "source_url": BENCHMARK_SOURCE_URL,
        "archive_path": str(archive),
        "archive_sha256": _archive_hash(archive),
        "table_file_count": len(tables),
        "target_table_count": len(targets_by_table),
        "target_count": len(targets),
        "ground_truth_count": ground_truth_count,
        "challenge_row_index_basis": "CSV header is row 0; internal Parquet row is challenge row - 1",
        "ground_truth_path": str(ground_truth_path),
        "ground_truth_visible_to_model": False,
        "runtime_seconds": round(time.monotonic() - started, 3),
        "created_at": datetime.now(UTC).isoformat(),
        "resumed": False,
    }
    _json_write(manifest_path, manifest)
    metadata = dict(dataset.metadata_json)
    metadata["official_benchmark"] = manifest | {"root": str(root)}
    dataset.metadata_json = metadata
    db.add(dataset)
    db.commit()
    return manifest


def build_benchmark_groups(db: Session) -> dict[str, Any]:
    """Create deterministic mention + similar-context groups for the official subset."""
    dataset = db.get(Dataset, "mammotab25-full")
    if not dataset:
        raise ValueError("MammoTab dataset not found")
    ingest_official_benchmark(db)
    root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    stats_path = root / "grouping-stats.json"
    if stats_path.exists():
        return json.loads(stats_path.read_text(encoding="utf-8")) | {"resumed": True}
    targets = pq.read_table(root / "targets.parquet").to_pylist()
    connection = duckdb.connect(dataset.metadata_json["duckdb_path"], read_only=True)
    try:
        caption_rows = connection.execute(
            f"""
            SELECT table_id, caption FROM table_index
            WHERE table_id IN (
                SELECT table_id FROM read_parquet('{_sql_path(root / "tables.parquet")}')
            )
            """
        ).fetchall()
    finally:
        connection.close()
    captions = dict(caption_rows)
    by_mention: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for target in targets:
        by_mention[target["normalized_value"]].append(target)

    groups: list[dict[str, Any]] = []
    memberships: list[dict[str, Any]] = []
    threshold = 0.55
    for normalized_value in sorted(by_mention):
        mention_targets = sorted(by_mention[normalized_value], key=lambda item: item["target_id"])
        clusters: list[dict[str, Any]] = []
        for target in mention_targets:
            best_index, best_score = -1, -1.0
            for index, cluster in enumerate(clusters):
                score = _context_similarity(target, cluster["representative"])
                if score > best_score:
                    best_index, best_score = index, score
            if best_index < 0 or best_score < threshold:
                clusters.append({"representative": target, "members": [(target, 1.0)]})
            else:
                clusters[best_index]["members"].append((target, best_score))

        for cluster_index, cluster in enumerate(clusters):
            representative = cluster["representative"]
            payload = json.dumps(
                {
                    "mention": normalized_value,
                    "representative": representative["target_id"],
                    "cluster": cluster_index,
                    "version": get_settings().mammotab_semantic_grouping_version,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            group_id = f"m25g-{hashlib.sha256(payload.encode()).hexdigest()[:32]}"
            similarities = [score for _, score in cluster["members"]]
            groups.append(
                {
                    "group_id": group_id,
                    "normalized_value": normalized_value,
                    "normalized_header": representative["normalized_header"],
                    "caption": captions.get(representative["table_id"], ""),
                    "schema_context": representative["schema_context"],
                    "context_signature": hashlib.sha256(
                        representative["row_context"].encode()
                    ).hexdigest(),
                    "row_context": representative["row_context"],
                    "representative_target_id": representative["target_id"],
                    "representative_table_id": representative["table_id"],
                    "representative_row_index": representative["row_index"],
                    "representative_column_index": representative["column_index"],
                    "group_size": len(cluster["members"]),
                    "mean_context_similarity": sum(similarities) / len(similarities),
                }
            )
            for member, similarity in cluster["members"]:
                is_representative = member["target_id"] == representative["target_id"]
                memberships.append(
                    {
                        "target_id": member["target_id"],
                        "table_id": member["table_id"],
                        "row_index": member["row_index"],
                        "column_index": member["column_index"],
                        "group_id": group_id,
                        "is_representative": is_representative,
                        "context_similarity": similarity,
                        "propagation_status": "direct" if is_representative else "propagated",
                    }
                )

    groups_path, memberships_path = root / "groups.parquet", root / "memberships.parquet"
    _parquet_write(groups_path, groups, BENCHMARK_GROUP_SCHEMA)
    _parquet_write(memberships_path, memberships, BENCHMARK_MEMBERSHIP_SCHEMA)
    multi_target = sum(group["group_size"] for group in groups if group["group_size"] > 1)
    stats = {
        "version": get_settings().mammotab_semantic_grouping_version,
        "target_count": len(targets),
        "unique_normalized_mentions": len(by_mention),
        "group_count": len(groups),
        "compression_ratio": round(len(targets) / max(1, len(groups)), 6),
        "propagated_member_count": len(targets) - len(groups),
        "targets_in_multi_member_groups": multi_target,
        "largest_group": max(group["group_size"] for group in groups),
        "similarity_threshold": threshold,
        "semantic_embedding_refinement_pending_paid_approval": True,
        "ground_truth_used": False,
        "groups_path": str(groups_path),
        "memberships_path": str(memberships_path),
        "resumed": False,
    }
    _json_write(stats_path, stats)
    return stats


def _full_grouping_stats(dataset: Dataset) -> dict[str, Any]:
    candidates = sorted(
        (Path(dataset.metadata_json["root"]) / "annotation_runs").glob(
            "*/hybrid/grouping-stats.json"
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for path in candidates:
        value = json.loads(path.read_text(encoding="utf-8"))
        if value.get("target_count") == dataset.metadata_json.get("cea_target_count"):
            return value
    raise ValueError("Build the full-corpus base group index before calibration")


def calibrate_benchmark(
    db: Session,
    run_id: str,
    *,
    sample_groups: int | None = None,
    candidate_search: Any | None = None,
) -> dict[str, Any]:
    """Measure a no-LLM calibration and project benchmark plus full-corpus spend."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.requested_model != settings.mammotab_annotation_model:
        raise ValueError(
            f"MammoTab paid model must be the configured {settings.mammotab_annotation_model}"
        )
    if run.actual_cost:
        raise ValueError("Dry-run calibration requires a zero-spend run")
    dataset = db.get(Dataset, run.dataset_id)
    benchmark = build_benchmark_groups(db)
    benchmark_manifest = dataset.metadata_json["official_benchmark"]
    root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    calibration_root = Path(run.prediction_path) / "hybrid" / "benchmark-calibration"
    report_path = calibration_root / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        run.configuration_snapshot = {
            **run.configuration_snapshot,
            "calibration_report": report,
        }
        if not run.configuration_snapshot.get("paid_execution_approved"):
            run.status = "awaiting_cost_approval"
        db.add(run)
        db.commit()
        return report | {"resumed": True}
    calibration_root.mkdir(parents=True, exist_ok=True)

    count = int(sample_groups or settings.mammotab_calibration_groups)
    connection = duckdb.connect()
    cursor = connection.execute(
        f"""
        WITH population AS (
            SELECT *, CASE WHEN group_size = 1 THEN 'singleton'
                           WHEN group_size < 10 THEN 'small_group' ELSE 'large_group' END group_band,
                      CASE WHEN length(normalized_value) <= 3 THEN 'short'
                           WHEN regexp_matches(normalized_value, '^[-+]?\\d+(?:[.,]\\d+)?$')
                           THEN 'numeric' ELSE 'text' END mention_band
            FROM read_parquet('{_sql_path(root / "groups.parquet")}')
        ), ranked AS (
            SELECT *, row_number() OVER (
                PARTITION BY group_band, mention_band ORDER BY hash(group_id)
            ) stratum_rank
            FROM population
        )
        SELECT * EXCLUDE (stratum_rank) FROM ranked
        WHERE stratum_rank <= greatest(3, ceil({count} / 9.0))
        ORDER BY hash(group_id) LIMIT {count}
        """
    )
    names = [item[0] for item in cursor.description]
    sample = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    connection.close()
    own_search = candidate_search is None
    if own_search:
        search = CombinedKGCandidateSearch(db, providers=[])
        search.providers = [WikidataCandidateProvider(search.client)]
    else:
        search = candidate_search

    started = time.monotonic()
    decisions: list[dict[str, Any]] = []
    llm_groups: list[dict[str, Any]] = []
    strata: Counter[str] = Counter()
    candidate_counts: list[int] = []
    embedding_tokens = 0
    try:
        for group in sample:
            strata[f"{group['group_band']}/{group['mention_band']}"] += 1
            candidates = search.search(
                group["normalized_value"], {}, limit=settings.mammotab_candidate_limit
            )
            candidates = [item for item in candidates if item.get("kg_source") == "wikidata"]
            ranked = rank_candidates(group, candidates)
            decisions.append(_ranker_decision(group, ranked))
            candidate_counts.append(len(candidates))
            embedding_texts = [
                " | ".join(
                    [
                        group["normalized_value"],
                        group["normalized_header"],
                        group["caption"],
                        group["schema_context"],
                        group["row_context"],
                    ]
                ),
                *[
                    " | ".join(
                        [
                            item.get("label", ""),
                            item.get("description", ""),
                            *(item.get("aliases") or [])[:8],
                        ]
                    )
                    for item in candidates
                ],
            ]
            embedding_tokens += sum(
                _tokens(text, settings.mammotab_embedding_model) for text in embedding_texts
            )
            if ranked["requires_sol"]:
                llm_groups.append(
                    {
                        "group_id": group["group_id"],
                        "column_header": group["normalized_header"],
                        "caption": group["caption"],
                        "surface_form": group["normalized_value"],
                        "row_context": {
                            "neighbor_values": group["row_context"],
                            "table_schema": group["schema_context"],
                        },
                        "candidates": [_candidate_projection(item) for item in ranked["ranked"]],
                    }
                )
    finally:
        if own_search:
            search.close()

    measured_input = measured_output_envelope = 0
    for start in range(0, len(llm_groups), settings.mammotab_groups_per_request):
        request_groups = llm_groups[start : start + settings.mammotab_groups_per_request]
        body = _batch_body(
            run,
            {"task_type": "CEA", "table_id": "official-benchmark", "groups": request_groups},
        )
        measured_input += _tokens(
            _prompt_text() + json.dumps(body, sort_keys=True, separators=(",", ":")),
            run.requested_model,
        )
        envelope = {
            "task_type": "CEA",
            "predictions": [
                {
                    "group_id": item["group_id"],
                    "selected_candidate": None,
                    "decision": "ambiguous",
                    "alternative_candidates": [],
                    "model_confidence": 0.5,
                    "uncertainty": "high",
                    "evidence": [],
                    "conflicting_evidence": [],
                    "requires_review": True,
                    "explanation": "Candidate and table-context evidence adjudication.",
                }
                for item in request_groups
            ],
        }
        measured_output_envelope += _tokens(
            json.dumps(envelope, separators=(",", ":")), run.requested_model
        )

    _parquet_write(calibration_root / "decisions.parquet", decisions, DECISION_SCHEMA)
    connection = duckdb.connect()
    try:
        sample_tables = int(
            connection.execute(
                f"""
                SELECT count(DISTINCT m.table_id)
                FROM read_parquet('{_sql_path(root / "memberships.parquet")}') m
                JOIN read_parquet('{_sql_path(calibration_root / "decisions.parquet")}') d
                  USING (group_id)
                """
            ).fetchone()[0]
        )
    finally:
        connection.close()
    ambiguous = len(llm_groups)
    direct = len(sample) - ambiguous
    input_per_ambiguous = measured_input / max(1, ambiguous)
    output_per_ambiguous = measured_output_envelope / max(1, ambiguous)
    embedding_per_group = embedding_tokens / max(1, len(sample))
    ambiguous_rate = ambiguous / max(1, len(sample))
    benchmark_ambiguous = math.ceil(benchmark["group_count"] * ambiguous_rate)
    full = _full_grouping_stats(dataset)
    full_ambiguous = math.ceil(full["group_count"] * ambiguous_rate)
    projected_embedding_tokens = math.ceil(full["group_count"] * embedding_per_group)
    embedding_cost = (
        projected_embedding_tokens * settings.mammotab_embedding_price_per_million * 0.5 / 1_000_000
    )
    benchmark_input = math.ceil(benchmark_ambiguous * input_per_ambiguous)
    benchmark_output = math.ceil(benchmark_ambiguous * output_per_ambiguous)
    benchmark_llm_cost = _cost(run.requested_model, benchmark_input, 0, benchmark_output)
    operational_cap = min(
        settings.mammotab_target_spend_max_usd,
        settings.mammotab_hard_api_cap_usd - settings.mammotab_budget_safety_margin_usd,
    )
    remaining = max(0.0, operational_cap - embedding_cost - benchmark_llm_cost)
    per_group_cost = _cost(
        run.requested_model,
        math.ceil(input_per_ambiguous),
        0,
        math.ceil(output_per_ambiguous),
    )
    scale_llm_groups = min(
        max(0, full_ambiguous - benchmark_ambiguous),
        math.floor(remaining / max(per_group_cost, 0.0000001)),
    )
    scale_input = math.ceil(scale_llm_groups * input_per_ambiguous)
    scale_output = math.ceil(scale_llm_groups * output_per_ambiguous)
    scale_llm_cost = _cost(run.requested_model, scale_input, 0, scale_output)
    subtotal = embedding_cost + benchmark_llm_cost + scale_llm_cost
    benchmark_llm_target_rate = sum(
        int(group["group_size"])
        for group, decision in zip(sample, decisions, strict=True)
        if decision["status"] == "unresolved"
    ) / max(1, sum(int(group["group_size"]) for group in sample))
    report = {
        "run_id": run.id,
        "model": run.requested_model,
        "model_price_per_million": {"input": 1.0, "cached_input": 0.1, "output": 6.0},
        "batch_discount": 0.5,
        "official_benchmark": {
            "table_files": benchmark_manifest["table_file_count"],
            "target_bearing_tables": benchmark_manifest["target_table_count"],
            "target_cells": benchmark_manifest["target_count"],
            "unique_normalized_mentions": benchmark["unique_normalized_mentions"],
            "annotation_groups": benchmark["group_count"],
            "grouping_compression_ratio": benchmark["compression_ratio"],
            "projected_luna_groups": benchmark_ambiguous,
            "projected_luna_requests": math.ceil(
                benchmark_ambiguous / settings.mammotab_groups_per_request
            ),
            "expected_prediction_coverage_percent": 100.0,
            "expected_luna_adjudicated_target_percent": round(100 * benchmark_llm_target_rate, 2),
        },
        "full_corpus_scalability": {
            "tables": dataset.metadata_json["table_count"],
            "target_cells": full["target_count"],
            "base_context_groups": full["group_count"],
            "base_grouping_compression_ratio": round(
                full["target_count"] / max(1, full["group_count"]), 6
            ),
            "projected_ambiguous_groups": full_ambiguous,
            "budgeted_luna_scale_groups": scale_llm_groups,
            "budgeted_luna_scale_requests": math.ceil(
                scale_llm_groups / settings.mammotab_groups_per_request
            ),
            "expected_system_prediction_coverage_percent": 100.0,
            "expected_direct_representative_percent": round(
                100 * full["group_count"] / max(1, full["target_count"]), 2
            ),
            "expected_group_propagation_percent": round(
                100 * (full["target_count"] - full["group_count"]) / max(1, full["target_count"]),
                2,
            ),
        },
        "calibration": {
            "sample_groups": len(sample),
            "sample_tables": sample_tables,
            "sample_targets": sum(int(group["group_size"]) for group in sample),
            "strata": dict(sorted(strata.items())),
            "resolved_without_luna": direct,
            "resolved_without_luna_percent": round(100 * direct / max(1, len(sample)), 2),
            "ambiguous_groups": ambiguous,
            "mean_candidate_count": round(sum(candidate_counts) / max(1, len(sample)), 3),
            "measured_embedding_input_tokens": embedding_tokens,
            "measured_luna_input_tokens": measured_input,
            "measured_luna_output_envelope_tokens": measured_output_envelope,
            "output_measurement_basis": (
                "tokenized strict-schema response envelope for estimation only; no prediction was fabricated"
            ),
            "runtime_seconds": round(time.monotonic() - started, 3),
        },
        "projection": {
            "projected_embedding_input_tokens": projected_embedding_tokens,
            "projected_luna_input_tokens": benchmark_input + scale_input,
            "projected_luna_output_tokens": benchmark_output + scale_output,
            "projected_luna_requests": math.ceil(
                (benchmark_ambiguous + scale_llm_groups) / settings.mammotab_groups_per_request
            ),
            "projected_embedding_batch_cost": round(embedding_cost, 4),
            "projected_benchmark_luna_batch_cost": round(benchmark_llm_cost, 4),
            "projected_scale_luna_batch_cost": round(scale_llm_cost, 4),
            "projected_total_batch_cost": round(subtotal, 4),
            "operational_submission_cap": operational_cap,
            "safety_margin": settings.mammotab_budget_safety_margin_usd,
            "hard_cap": settings.mammotab_hard_api_cap_usd,
            "projected_total_with_safety_margin": round(
                subtotal + settings.mammotab_budget_safety_margin_usd, 4
            ),
        },
        "paid_calls_submitted": False,
        "actual_api_cost": 0.0,
        "ground_truth_used_for_grouping_candidates_or_prompts": False,
        "approval_required": True,
        "resumed": False,
    }
    _json_write(report_path, report)
    run.status = "awaiting_cost_approval"
    run.grouped_targets = benchmark["group_count"]
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "official_benchmark": benchmark,
        "calibration_report": report,
        "hard_api_cap_usd": settings.mammotab_hard_api_cap_usd,
        "operational_submission_cap_usd": operational_cap,
        "budget_safety_margin_usd": settings.mammotab_budget_safety_margin_usd,
        "paid_execution_approved": False,
        "ground_truth_sent_to_model": False,
    }
    db.add(run)
    db.commit()
    return report


def rank_benchmark_groups(
    db: Session,
    run_id: str,
    *,
    max_groups: int | None = None,
    candidate_search: Any | None = None,
) -> dict[str, Any]:
    """Retrieve cached Wikidata candidates and rank curated groups resumably."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("execution_scope") != "official_benchmark":
        raise ValueError("This command is restricted to an approved official-benchmark run")
    dataset = db.get(Dataset, run.dataset_id)
    benchmark = build_benchmark_groups(db)
    root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    ranking_root = Path(run.prediction_path) / "hybrid" / "benchmark-ranking"
    decisions_root = ranking_root / "decisions"
    decisions_root.mkdir(parents=True, exist_ok=True)
    checkpoint_path = ranking_root / "checkpoint.json"
    checkpoint = (
        json.loads(checkpoint_path.read_text(encoding="utf-8"))
        if checkpoint_path.exists()
        else {
            "processed_groups": 0,
            "last_group_id": "",
            "next_part": 0,
            "zero_candidate_groups": 0,
            "ranker_resolved_groups": 0,
            "ambiguous_groups": 0,
            "started_at": datetime.now(UTC).isoformat(),
        }
    )
    remaining = benchmark["group_count"] - int(checkpoint["processed_groups"])
    limit = min(remaining, int(max_groups or remaining))
    if limit <= 0:
        return {**checkpoint, "total_groups": benchmark["group_count"], "complete": True}

    connection = duckdb.connect()
    try:
        cursor = connection.execute(
            f"""
            SELECT * FROM read_parquet('{_sql_path(root / "groups.parquet")}')
            WHERE group_id > ? ORDER BY group_id LIMIT ?
            """,
            [str(checkpoint["last_group_id"]), limit],
        )
        names = [item[0] for item in cursor.description]
        groups = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    finally:
        connection.close()

    own_search = candidate_search is None
    if own_search:
        search = CombinedKGCandidateSearch(db, providers=[])
        search.providers = [WikidataCandidateProvider(search.client)]
        search.throttle = max(
            search.throttle,
            1.0 / max(0.01, settings.mammotab_candidate_requests_per_second),
        )
    else:
        search = candidate_search

    decisions: list[dict[str, Any]] = []
    decision_groups: list[dict[str, Any]] = []
    started = time.monotonic()

    def checkpoint_decisions() -> None:
        nonlocal checkpoint, decisions, decision_groups, started
        if not decisions:
            return
        part_path = decisions_root / f"part-{int(checkpoint['next_part']):06d}.parquet"
        _parquet_write(part_path, decisions, DECISION_SCHEMA)
        zero_candidates = sum(not json.loads(item["candidate_list"] or "[]") for item in decisions)
        ranker_resolved = sum(item["status"] == "predicted" for item in decisions)
        ambiguous = len(decisions) - ranker_resolved
        checkpoint = {
            **checkpoint,
            "processed_groups": int(checkpoint["processed_groups"]) + len(decisions),
            "last_group_id": decision_groups[-1]["group_id"],
            "next_part": int(checkpoint["next_part"]) + 1,
            "zero_candidate_groups": int(checkpoint["zero_candidate_groups"]) + zero_candidates,
            "ranker_resolved_groups": int(checkpoint["ranker_resolved_groups"]) + ranker_resolved,
            "ambiguous_groups": int(checkpoint["ambiguous_groups"]) + ambiguous,
            "last_part_runtime_seconds": round(time.monotonic() - started, 3),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        _json_write(checkpoint_path, checkpoint)
        run.status = "curated_candidates_in_progress"
        run.configuration_snapshot = {
            **run.configuration_snapshot,
            "curated_candidate_ranking": {
                **checkpoint,
                "total_groups": benchmark["group_count"],
                "complete": False,
                "ground_truth_used": False,
                "decisions_path": str(decisions_root),
            },
        }
        db.add(run)
        db.commit()
        decisions = []
        decision_groups = []
        started = time.monotonic()

    try:
        for group in groups:
            candidates = search.search(
                group["normalized_value"], {}, limit=settings.mammotab_candidate_limit
            )
            candidates = [item for item in candidates if item.get("kg_source") == "wikidata"]
            decision = _ranker_decision(group, rank_candidates(group, candidates))
            decisions.append(decision)
            decision_groups.append(group)
            if len(decisions) >= 250:
                checkpoint_decisions()
    except BaseException:
        checkpoint_decisions()
        raise
    finally:
        if own_search:
            search.close()
    checkpoint_decisions()

    complete = int(checkpoint["processed_groups"]) >= benchmark["group_count"]
    run.status = "curated_candidates_ready" if complete else "retrieving_curated_candidates"
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_candidate_ranking": {
            **checkpoint,
            "total_groups": benchmark["group_count"],
            "complete": complete,
            "ground_truth_used": False,
            "decisions_path": str(decisions_root),
        },
    }
    db.add(run)
    db.commit()
    return {
        **checkpoint,
        "total_groups": benchmark["group_count"],
        "complete": complete,
        "ground_truth_used": False,
    }


def _embedding_text(group: dict[str, Any]) -> str:
    return " | ".join(
        value
        for value in (
            group["normalized_value"],
            group["normalized_header"],
            group["caption"],
            group["schema_context"],
            group["row_context"],
        )
        if value
    )


def _candidate_embedding_text(candidate: dict[str, Any]) -> str:
    return " | ".join(
        value
        for value in (
            candidate.get("label", ""),
            candidate.get("description", ""),
            " ; ".join(candidate.get("aliases") or []),
            " ; ".join(candidate.get("types") or []),
        )
        if value
    )


def prepare_benchmark_embeddings(db: Session, run_id: str) -> dict[str, Any]:
    """Prepare curated semantic-embedding Batch files without making a paid call."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("execution_scope") != "official_benchmark":
        raise ValueError("Embedding preparation is restricted to the official benchmark")
    ranking = run.configuration_snapshot.get("curated_candidate_ranking") or {}
    if not ranking.get("complete"):
        raise ValueError("Complete curated Wikidata candidate ranking before embeddings")
    existing = run.configuration_snapshot.get("curated_embedding_batches")
    if existing:
        return {"batches": existing, "resumed": True}

    dataset = db.get(Dataset, run.dataset_id)
    benchmark_root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    embedding_root = Path(run.prediction_path) / "hybrid" / "benchmark-embeddings"
    embedding_root.mkdir(parents=True, exist_ok=True)
    decision_glob = str((Path(ranking["decisions_path"]) / "part-*.parquet").resolve()).replace(
        "'", "''"
    )
    connection = duckdb.connect()
    cursor = connection.execute(
        f"""
        SELECT g.*, d.candidate_list
        FROM read_parquet('{_sql_path(benchmark_root / "groups.parquet")}') g
        JOIN read_parquet('{decision_glob}', union_by_name=true) d USING (group_id)
        ORDER BY g.group_id
        """
    )
    names = [item[0] for item in cursor.description]
    manifests: list[dict[str, Any]] = []
    part_index = 0
    lines: list[str] = []
    maps: list[dict[str, Any]] = []
    input_count = token_count = 0

    def flush() -> None:
        nonlocal part_index, lines, maps, input_count, token_count
        if not lines:
            return
        input_path = embedding_root / f"batch-{part_index:06d}.jsonl"
        map_path = embedding_root / f"batch-{part_index:06d}-map.parquet"
        temporary = input_path.with_suffix(".jsonl.tmp")
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temporary, input_path)
        _parquet_write(map_path, maps, BENCHMARK_EMBEDDING_MAP_SCHEMA)
        estimated_cost = (
            token_count * settings.mammotab_embedding_price_per_million * 0.5 / 1_000_000
        )
        manifests.append(
            {
                "part_index": part_index,
                "status": "prepared",
                "input_path": str(input_path),
                "map_path": str(map_path),
                "request_count": len(lines),
                "embedding_input_count": input_count,
                "estimated_input_tokens": token_count,
                "estimated_cost": estimated_cost,
                "input_file_id": None,
                "batch_id": None,
                "output_file_id": None,
                "error_file_id": None,
                "output_path": None,
                "prediction_path": None,
                "actual_input_tokens": 0,
                "actual_cost": 0.0,
            }
        )
        part_index += 1
        lines, maps, input_count, token_count = [], [], 0, 0

    try:
        while rows := cursor.fetchmany(500):
            for row in rows:
                group = dict(zip(names, row, strict=True))
                candidates = json.loads(group["candidate_list"] or "[]")
                texts = [_embedding_text(group)] + [
                    _candidate_embedding_text(candidate) for candidate in candidates
                ]
                texts = [text or group["normalized_value"] for text in texts]
                if lines and input_count + len(texts) > 50_000:
                    flush()
                custom_id = f"{run.id}:embedding:{part_index:06d}:{len(lines):05d}"
                lines.append(
                    json.dumps(
                        {
                            "custom_id": custom_id,
                            "method": "POST",
                            "url": "/v1/embeddings",
                            "body": {
                                "model": settings.mammotab_embedding_model,
                                "input": texts,
                                "encoding_format": "float",
                                "dimensions": settings.mammotab_embedding_dimensions,
                            },
                        },
                        separators=(",", ":"),
                    )
                )
                maps.append(
                    {
                        "custom_id": custom_id,
                        "group_id": group["group_id"],
                        "candidate_uris": [item["uri"] for item in candidates],
                    }
                )
                input_count += len(texts)
                token_count += sum(
                    _tokens(text, settings.mammotab_embedding_model) for text in texts
                )
        flush()
    finally:
        connection.close()

    projected_cost = sum(float(item["estimated_cost"]) for item in manifests)
    from app.annotations.mammotab_hybrid import assert_budget_allows_submission

    assert_budget_allows_submission(run, projected_incremental_cost=projected_cost)
    projection = {
        "batch_count": len(manifests),
        "request_count": sum(item["request_count"] for item in manifests),
        "embedding_input_count": sum(item["embedding_input_count"] for item in manifests),
        "estimated_input_tokens": sum(item["estimated_input_tokens"] for item in manifests),
        "estimated_cost": projected_cost,
        "scope": "official_benchmark",
        "ground_truth_used": False,
    }
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_embedding_batches": manifests,
        "curated_embedding_projection": projection,
    }
    run.status = "curated_embeddings_prepared"
    db.add(run)
    db.commit()
    return {"batches": manifests, "projection": projection, "resumed": False}


def submit_benchmark_embeddings(
    db: Session, run_id: str, *, confirm_submit: bool, client: Any | None = None
) -> dict[str, Any]:
    """Upload only prepared curated embedding files and create Batch jobs."""
    if not confirm_submit:
        raise ValueError("Paid embedding submission requires explicit --confirm-submit")
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("execution_scope") != "official_benchmark":
        raise ValueError("Scope guard rejected a non-curated embedding submission")
    manifests = list(run.configuration_snapshot.get("curated_embedding_batches") or [])
    if not manifests:
        raise ValueError("Prepare curated embedding batches first")
    pending = [item for item in manifests if item["status"] == "prepared"]
    projected = sum(float(item["estimated_cost"]) for item in pending)
    from app.annotations.mammotab_hybrid import assert_budget_allows_submission

    assert_budget_allows_submission(run, projected_incremental_cost=projected)
    if client is None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY (or legacy OPEN_API_KEY) is not set")
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    for item in manifests:
        if item["status"] != "prepared":
            continue
        with Path(item["input_path"]).open("rb") as handle:
            uploaded = client.files.create(file=handle, purpose="batch")
        batch = client.batches.create(
            input_file_id=uploaded.id,
            endpoint="/v1/embeddings",
            completion_window="24h",
            metadata={
                "corpus_run_id": run.id,
                "scope": "official_benchmark",
                "stage": "semantic_embeddings",
                "part_index": str(item["part_index"]),
            },
        )
        item.update(
            {
                "status": str(batch.status),
                "input_file_id": uploaded.id,
                "batch_id": batch.id,
                "submitted_at": datetime.now(UTC).isoformat(),
            }
        )
        run.configuration_snapshot = {
            **run.configuration_snapshot,
            "curated_embedding_batches": manifests,
        }
        run.status = "curated_embeddings_submitted"
        db.add(run)
        db.commit()
    return {"batches": manifests, "actual_cost": run.actual_cost}


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def sync_benchmark_embeddings(
    db: Session, run_id: str, *, client: Any | None = None
) -> dict[str, Any]:
    """Poll, download, validate, and persist curated semantic embeddings."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    manifests = list(run.configuration_snapshot.get("curated_embedding_batches") or [])
    if not manifests:
        raise ValueError("No curated embedding batches were prepared")
    if client is None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY (or legacy OPEN_API_KEY) is not set")
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    terminal = {"completed", "failed", "expired", "cancelled"}
    embedding_root = Path(run.prediction_path) / "hybrid" / "benchmark-embeddings"
    for item in manifests:
        if item["status"] == "imported" or not item.get("batch_id"):
            continue
        batch = client.batches.retrieve(item["batch_id"])
        item["status"] = str(batch.status)
        item["output_file_id"] = getattr(batch, "output_file_id", None)
        item["error_file_id"] = getattr(batch, "error_file_id", None)
        if item["status"] not in terminal:
            continue
        if not item["output_file_id"]:
            item["error_summary"] = f"Embedding Batch ended as {item['status']} without output"
            continue
        output_path = embedding_root / f"batch-{int(item['part_index']):06d}-output.jsonl"
        response = client.files.content(item["output_file_id"])
        text_value = getattr(response, "text", None)
        output_path.write_text(
            text_value() if callable(text_value) else str(text_value or ""), encoding="utf-8"
        )
        mappings = {row["custom_id"]: row for row in pq.read_table(item["map_path"]).to_pylist()}
        records: list[dict[str, Any]] = []
        actual_tokens = 0
        for line in output_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            envelope = json.loads(line)
            if envelope.get("error") or not envelope.get("response"):
                continue
            body = envelope["response"].get("body") or {}
            if int(envelope["response"].get("status_code", 0)) != 200:
                continue
            mapping = mappings[envelope["custom_id"]]
            vectors = [
                value["embedding"]
                for value in sorted(body.get("data", []), key=lambda value: value["index"])
            ]
            if len(vectors) != 1 + len(mapping["candidate_uris"]):
                continue
            usage = body.get("usage") or {}
            tokens = int(usage.get("prompt_tokens", usage.get("total_tokens", 0)) or 0)
            actual_tokens += tokens
            request_cost = tokens * settings.mammotab_embedding_price_per_million * 0.5 / 1_000_000
            context_vector = vectors[0]
            candidates = vectors[1:]
            records.append(
                {
                    "group_id": mapping["group_id"],
                    "context_embedding": context_vector,
                    "candidate_uris": mapping["candidate_uris"],
                    "candidate_embeddings": candidates,
                    "semantic_scores": [
                        _cosine(context_vector, candidate) for candidate in candidates
                    ],
                    "model_identifier": str(body.get("model") or settings.mammotab_embedding_model),
                    "dimensions": settings.mammotab_embedding_dimensions,
                    "input_tokens": tokens,
                    "cost": request_cost,
                    "response_id": str(body.get("id") or envelope.get("id") or ""),
                    "embedded_at": datetime.now(UTC),
                }
            )
        prediction_path = embedding_root / f"part-{int(item['part_index']):06d}.parquet"
        _parquet_write(prediction_path, records, BENCHMARK_EMBEDDING_SCHEMA)
        item.update(
            {
                "status": "imported",
                "output_path": str(output_path),
                "prediction_path": str(prediction_path),
                "actual_input_tokens": actual_tokens,
                "actual_cost": sum(record["cost"] for record in records),
                "imported_groups": len(records),
                "completed_at": datetime.now(UTC).isoformat(),
            }
        )
    embedding_cost = sum(float(item.get("actual_cost", 0.0)) for item in manifests)
    imported = all(item["status"] == "imported" for item in manifests)
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_embedding_batches": manifests,
        "curated_embedding_actual_cost": embedding_cost,
    }
    run.actual_cost = embedding_cost + float(
        run.configuration_snapshot.get("curated_luna_actual_cost", 0.0)
    )
    run.status = "curated_embeddings_ready" if imported else "curated_embeddings_in_progress"
    db.add(run)
    db.commit()
    return {"batches": manifests, "complete": imported, "actual_cost": run.actual_cost}


def refine_benchmark_decisions(db: Session, run_id: str) -> dict[str, Any]:
    """Persist embedding-enriched ranker decisions and fan them out as proposals."""
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.status != "curated_embeddings_ready":
        raise ValueError("Curated semantic embeddings must be imported before refinement")
    dataset = db.get(Dataset, run.dataset_id)
    benchmark_root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    ranking = run.configuration_snapshot["curated_candidate_ranking"]
    decision_glob = str((Path(ranking["decisions_path"]) / "part-*.parquet").resolve()).replace(
        "'", "''"
    )
    embedding_glob = str(
        (Path(run.prediction_path) / "hybrid" / "benchmark-embeddings" / "part-*.parquet").resolve()
    ).replace("'", "''")
    output_root = Path(run.prediction_path) / "hybrid" / "benchmark-refined"
    output_root.mkdir(parents=True, exist_ok=True)
    decision_path = output_root / "decisions.parquet"
    if decision_path.exists():
        return run.configuration_snapshot["curated_semantic_refinement"] | {"resumed": True}

    connection = duckdb.connect()
    cursor = connection.execute(
        f"""
        SELECT d.*, e.candidate_uris AS embedded_candidate_uris, e.semantic_scores,
               e.model_identifier AS semantic_model, e.input_tokens AS semantic_tokens,
               e.cost AS semantic_cost
        FROM read_parquet('{decision_glob}', union_by_name=true) d
        JOIN read_parquet('{embedding_glob}', union_by_name=true) e USING (group_id)
        ORDER BY d.group_id
        """
    )
    names = [item[0] for item in cursor.description]
    refined: list[dict[str, Any]] = []
    try:
        while rows := cursor.fetchmany(1_000):
            for row in rows:
                record = dict(zip(names, row, strict=True))
                candidates = json.loads(record["candidate_list"] or "[]")
                semantic_by_uri = dict(
                    zip(
                        record["embedded_candidate_uris"] or [],
                        record["semantic_scores"] or [],
                        strict=True,
                    )
                )
                for candidate in candidates:
                    lexical = float(candidate.get("ranker_score", 0.0) or 0.0)
                    semantic = float(semantic_by_uri.get(candidate["uri"], 0.0))
                    candidate["semantic_similarity"] = semantic
                    candidate.setdefault("ranker_signals", {})["lexical_ranker_score"] = lexical
                    candidate["ranker_signals"]["semantic_similarity"] = semantic
                    candidate["ranker_score"] = min(
                        1.0, 0.7 * lexical + 0.3 * max(0.0, (semantic + 1.0) / 2.0)
                    )
                candidates.sort(
                    key=lambda item: (-float(item.get("ranker_score", 0.0)), item["uri"])
                )
                semantic_resolved = False
                if record["status"] == "unresolved" and candidates:
                    top_score = float(candidates[0].get("ranker_score", 0.0))
                    second_score = (
                        float(candidates[1].get("ranker_score", 0.0))
                        if len(candidates) > 1
                        else 0.0
                    )
                    top_semantic = float(candidates[0].get("semantic_similarity", 0.0))
                    top_signals = candidates[0].get("ranker_signals") or {}
                    semantic_resolved = bool(
                        top_score >= 0.82
                        and top_score - second_score >= 0.12
                        and top_semantic >= 0.45
                        and (
                            float(top_signals.get("exact_label_or_alias", 0.0)) == 1.0
                            or float(top_signals.get("lexical_ranker_score", 0.0)) >= 0.75
                        )
                    )
                    if semantic_resolved:
                        record["status"] = "predicted"
                        record["annotation_source"] = "candidate_ranker"
                        record["confidence"] = min(
                            0.95, 0.66 + 0.2 * top_score + 0.09 * top_semantic
                        )
                        record["uncertainty"] = (
                            "low" if float(record["confidence"]) >= 0.86 else "medium"
                        )
                        record["requires_review"] = False
                        record["evidence"] = json.dumps(
                            [
                                {
                                    "type": "semantic_ranker_margin",
                                    "value": round(top_score - second_score, 6),
                                },
                                {
                                    "type": "context_candidate_cosine",
                                    "value": round(top_semantic, 6),
                                },
                            ],
                            separators=(",", ":"),
                        )
                        record["conflicting_evidence"] = "[]"
                record["candidate_list"] = json.dumps(candidates, separators=(",", ":"))
                record["alternatives"] = json.dumps(candidates[1:4], separators=(",", ":"))
                if record["status"] == "unresolved" and candidates:
                    record["predicted_entity_uri"] = candidates[0]["uri"]
                    record["predicted_entity_label"] = candidates[0].get("label", "")
                    record["kg_source"] = candidates[0].get("kg_source", "wikidata")
                record["explanation"] = (
                    "The leading lexical candidate was independently reinforced by a clear "
                    "context-embedding margin. "
                    if semantic_resolved
                    else f"{record['explanation']} "
                ) + f"Semantic candidate similarity was computed with {record['semantic_model']}."
                record["embedding_model"] = record["semantic_model"]
                record["embedding_tokens"] = int(record["semantic_tokens"] or 0)
                record["embedding_cost"] = float(record["semantic_cost"] or 0.0)
                record["decision_cache_key"] = hashlib.sha256(
                    json.dumps(
                        {
                            "model": record["model_identifier"],
                            "prompt": record["prompt_version"],
                            "group": record["group_id"],
                            "candidates": candidates,
                        },
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest()
                refined.append({name: record.get(name) for name in DECISION_SCHEMA.names})
    finally:
        connection.close()
    _parquet_write(decision_path, refined, DECISION_SCHEMA)

    decisions_root = Path(run.prediction_path) / "hybrid" / "decisions"
    decisions_root.mkdir(parents=True, exist_ok=True)
    visible_decisions = decisions_root / "part-curated.parquet"
    _parquet_write(visible_decisions, refined, DECISION_SCHEMA)
    connection = duckdb.connect()
    try:
        prediction_path, prediction_count = _write_prediction_join(
            connection, benchmark_root / "memberships.parquet", decision_path
        )
    finally:
        connection.close()
    persisted_prediction = Path(run.prediction_path) / "predictions" / "part-ranker.parquet"
    persisted_prediction.parent.mkdir(parents=True, exist_ok=True)
    os.replace(prediction_path, persisted_prediction)
    summary_path = Path(run.prediction_path) / "summaries" / "part-ranker.parquet"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_summary = summary_path.with_suffix(".parquet.tmp")
    connection = duckdb.connect()
    try:
        connection.execute(
            f"""
            COPY (
                SELECT table_id,
                       count(*) FILTER (WHERE status = 'predicted')::BIGINT predicted_count,
                       count(*) FILTER (WHERE status = 'failed')::BIGINT failed_count,
                       count(*) FILTER (WHERE status = 'unresolved')::BIGINT unresolved_count
                FROM read_parquet('{_sql_path(persisted_prediction)}') GROUP BY table_id
            ) TO '{_sql_path(temporary_summary)}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        counts = connection.execute(
            f"""
            SELECT count(*) FILTER (WHERE status = 'predicted'),
                   count(*) FILTER (WHERE status = 'unresolved')
            FROM read_parquet('{_sql_path(persisted_prediction)}')
            """
        ).fetchone()
    finally:
        connection.close()
    os.replace(temporary_summary, summary_path)
    result = {
        "decision_path": str(decision_path),
        "prediction_path": str(persisted_prediction),
        "prediction_count": prediction_count,
        "ranker_resolved_targets": int(counts[0]),
        "ambiguous_targets": int(counts[1]),
        "ground_truth_used": False,
    }
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_semantic_refinement": result,
    }
    run.completed_targets = result["ranker_resolved_targets"]
    run.status = "curated_semantic_candidates_ready"
    db.add(run)
    db.commit()
    return result


def prepare_benchmark_luna_shard(db: Session, run_id: str) -> dict[str, Any]:
    """Prepare one curated-only Luna Responses Batch shard from ambiguous groups."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("execution_scope") != "official_benchmark":
        raise ValueError("Scope guard rejected non-curated Luna preparation")
    refinement = run.configuration_snapshot.get("curated_semantic_refinement") or {}
    if not refinement:
        raise ValueError("Refine curated semantic decisions before Luna preparation")
    existing = db.scalar(select(CorpusBatchShard).where(CorpusBatchShard.corpus_run_id == run.id))
    if existing:
        return {"shard_id": existing.id, "status": existing.status, "resumed": True}

    dataset = db.get(Dataset, run.dataset_id)
    benchmark_root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    decision_path = Path(refinement["decision_path"])
    connection = duckdb.connect()
    cursor = connection.execute(
        f"""
        SELECT g.*, d.candidate_list, d.decision_cache_key, d.embedding_model,
               d.embedding_tokens, d.embedding_cost, d.confidence
        FROM read_parquet('{_sql_path(benchmark_root / "groups.parquet")}') g
        JOIN read_parquet('{_sql_path(decision_path)}') d USING (group_id)
        WHERE d.status = 'unresolved' ORDER BY g.group_id
        """
    )
    names = [item[0] for item in cursor.description]
    groups = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    membership_cursor = connection.execute(
        f"""
        SELECT m.*, t.raw_value
        FROM read_parquet('{_sql_path(benchmark_root / "memberships.parquet")}') m
        JOIN read_parquet('{_sql_path(benchmark_root / "targets.parquet")}') t
          USING (target_id, table_id, row_index, column_index)
        JOIN read_parquet('{_sql_path(decision_path)}') d USING (group_id)
        WHERE d.status = 'unresolved' ORDER BY m.group_id, m.target_id
        """
    )
    membership_names = [item[0] for item in membership_cursor.description]
    members_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in membership_cursor.fetchall():
        member = dict(zip(membership_names, row, strict=True))
        members_by_group[member["group_id"]].append(member)
    connection.close()

    shard_index = run.next_shard_index
    shard_root = Path(run.prediction_path) / "shards"
    shard_root.mkdir(parents=True, exist_ok=True)
    input_path = shard_root / f"curated-{shard_index:06d}.jsonl"
    map_path = shard_root / f"curated-{shard_index:06d}-targets.parquet"
    lines: list[str] = []
    target_maps: list[dict[str, Any]] = []
    measured_input_tokens = 0
    for start in range(0, len(groups), settings.mammotab_groups_per_request):
        request_groups = groups[start : start + settings.mammotab_groups_per_request]
        payload_groups = []
        for group in request_groups:
            payload_groups.append(
                {
                    "group_id": group["group_id"],
                    "column_header": group["normalized_header"],
                    "caption": group["caption"],
                    "surface_form": group["normalized_value"],
                    "row_context": {
                        "neighbor_values": group["row_context"],
                        "table_schema": group["schema_context"],
                    },
                    "candidates": json.loads(group["candidate_list"] or "[]"),
                }
            )
        body = _batch_body(
            run,
            {
                "task_type": "CEA",
                "table_id": "official-benchmark",
                "groups": payload_groups,
            },
        )
        custom_id = f"{run.id}:curated:{shard_index:06d}:{len(lines):05d}"
        request_cache_key = hashlib.sha256(
            json.dumps(
                {
                    "model": run.requested_model,
                    "prompt": run.prompt_version,
                    "body": body,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
        lines.append(
            json.dumps(
                {
                    "custom_id": custom_id,
                    "method": "POST",
                    "url": "/v1/responses",
                    "body": body,
                },
                separators=(",", ":"),
            )
        )
        measured_input_tokens += _tokens(
            _prompt_text() + json.dumps(body, sort_keys=True, separators=(",", ":")),
            run.requested_model,
        )
        for group in request_groups:
            candidates = json.loads(group["candidate_list"] or "[]")
            members = members_by_group[group["group_id"]]
            for member in members:
                target_maps.append(
                    {
                        "custom_id": custom_id,
                        "group_id": group["group_id"],
                        "target_id": member["target_id"],
                        "table_id": member["table_id"],
                        "row_index": member["row_index"],
                        "column_index": member["column_index"],
                        "raw_value": member["raw_value"],
                        "candidate_uris": [item["uri"] for item in candidates],
                        "candidate_list": group["candidate_list"],
                        "group_size": group["group_size"],
                        "representative_target_id": group["representative_target_id"],
                        "is_representative": member["is_representative"],
                        "group_propagation_status": member["propagation_status"],
                        "propagation_confidence": member["context_similarity"],
                        "decision_cache_key": group["decision_cache_key"],
                        "request_cache_key": request_cache_key,
                        "embedding_model": group["embedding_model"],
                        "embedding_tokens": round(
                            int(group["embedding_tokens"] or 0) / max(1, int(group["group_size"]))
                        ),
                        "embedding_cost": float(group["embedding_cost"] or 0.0)
                        / max(1, int(group["group_size"])),
                    }
                )
    temporary_input = input_path.with_suffix(".jsonl.tmp")
    temporary_input.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temporary_input, input_path)
    _parquet_write(map_path, target_maps, TARGET_MAP_SCHEMA)
    calibration = run.configuration_snapshot["calibration_report"]["calibration"]
    output_per_group = int(calibration["measured_luna_output_envelope_tokens"]) / max(
        1, int(calibration["ambiguous_groups"])
    )
    projected_output = math.ceil(len(groups) * output_per_group)
    projected_cost = _cost(run.requested_model, measured_input_tokens, 0, projected_output)
    from app.annotations.mammotab_hybrid import assert_budget_allows_submission

    assert_budget_allows_submission(run, projected_incremental_cost=projected_cost)
    shard = CorpusBatchShard(
        id=f"mcbs-{hashlib.sha256(f'{run.id}:curated:{shard_index}'.encode()).hexdigest()[:32]}",
        corpus_run_id=run.id,
        shard_index=shard_index,
        status="prepared",
        input_path=str(input_path),
        target_map_path=str(map_path),
        output_path=None,
        error_path=None,
        prediction_path=None,
        summary_path=None,
        input_file_id=None,
        batch_id=None,
        output_file_id=None,
        error_file_id=None,
        request_count=len(lines),
        target_count=len(target_maps),
        completed_requests=0,
        failed_requests=0,
        completed_targets=0,
        failed_targets=0,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        actual_cost=0.0,
        cursor_start={"scope": "official_benchmark", "group_offset": 0},
        cursor_end={"scope": "official_benchmark", "group_offset": len(groups)},
        submitted_at=None,
        completed_at=None,
        error_summary=None,
    )
    run.next_shard_index += 1
    run.total_requests = len(lines)
    run.status = "ready_to_submit"
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_luna_projection": {
            "groups": len(groups),
            "targets": len(target_maps),
            "requests": len(lines),
            "input_tokens": measured_input_tokens,
            "output_tokens": projected_output,
            "projected_cost": projected_cost,
            "scope": "official_benchmark",
        },
    }
    db.add_all([shard, run])
    db.commit()
    return {
        "shard_id": shard.id,
        "status": shard.status,
        **run.configuration_snapshot["curated_luna_projection"],
        "input_path": str(input_path),
        "target_map_path": str(map_path),
        "resumed": False,
    }


def run_curated_benchmark_worker(
    db: Session,
    run_id: str,
    *,
    confirm_submit: bool,
    candidate_chunk: int = 1_000,
    poll_seconds: float = 30.0,
    progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Resume every curated stage, including explicitly approved paid Batch jobs."""
    if not confirm_submit:
        raise ValueError("Curated paid execution requires explicit --confirm-submit")
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("execution_scope") != "official_benchmark":
        raise ValueError("Scope guard rejected a non-curated worker run")
    if run.requested_model != "gpt-5.6-luna":
        raise ValueError("The approved curated worker requires configured model gpt-5.6-luna")

    emit = progress or (lambda _event: None)
    while True:
        ranking = rank_benchmark_groups(db, run_id, max_groups=candidate_chunk)
        emit({"stage": "wikidata_candidates", **ranking})
        if ranking["complete"]:
            break

    prepared_embeddings = prepare_benchmark_embeddings(db, run_id)
    emit({"stage": "embedding_prepare", **prepared_embeddings.get("projection", {})})
    manifests = prepared_embeddings["batches"]
    if any(item["status"] == "prepared" for item in manifests):
        submitted_embeddings = submit_benchmark_embeddings(db, run_id, confirm_submit=True)
        emit({"stage": "embedding_submit", "batches": submitted_embeddings["batches"]})
    while True:
        embedding_sync = sync_benchmark_embeddings(db, run_id)
        emit({"stage": "embedding_sync", **embedding_sync})
        if embedding_sync["complete"]:
            break
        terminal_failures = [
            item
            for item in embedding_sync["batches"]
            if item["status"] in {"failed", "expired", "cancelled"}
        ]
        if terminal_failures:
            raise ValueError(f"Embedding Batch failed: {terminal_failures}")
        time.sleep(max(1.0, poll_seconds))

    refinement = refine_benchmark_decisions(db, run_id)
    emit({"stage": "semantic_refinement", **refinement})
    luna = prepare_benchmark_luna_shard(db, run_id)
    emit({"stage": "luna_prepare", **luna})
    shard = db.get(CorpusBatchShard, luna["shard_id"])
    if shard.status == "prepared":
        from app.annotations.mammotab import submit_corpus_shard

        submitted = submit_corpus_shard(db, run_id, confirm_submit=True)
        emit({"stage": "luna_submit", **submitted["shard"]})
        db.refresh(shard)
    while shard.status in {"submitted", "validating", "in_progress", "finalizing"}:
        from app.annotations.mammotab import sync_corpus_shard

        synced = sync_corpus_shard(db, run_id)
        emit({"stage": "luna_sync", **synced["shard"]})
        db.refresh(shard)
        if shard.status not in {"submitted", "validating", "in_progress", "finalizing"}:
            break
        time.sleep(max(1.0, poll_seconds))
    if shard.status != "imported":
        raise ValueError(f"Luna Batch ended without imported predictions: {shard.status}")
    evaluation = evaluate_official_benchmark(db, run_id)
    emit({"stage": "evaluation", **evaluation})
    return {
        "run_id": run_id,
        "status": "completed",
        "evaluation": evaluation,
        "actual_cost": db.get(CorpusAnnotationRun, run_id).actual_cost,
    }


def evaluate_official_benchmark(db: Session, run_id: str) -> dict[str, Any]:
    """Evaluate persisted predictions; this is the only path that reads benchmark references."""
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    root = Path(dataset.metadata_json["root"]) / "benchmark" / BENCHMARK_VERSION
    prediction_paths = sorted((Path(run.prediction_path) / "predictions").glob("part-*.parquet"))
    if not prediction_paths:
        raise ValueError("No persisted predictions are available for evaluation")
    paths = ",".join(f"'{_sql_path(path)}'" for path in prediction_paths)
    connection = duckdb.connect()
    row = connection.execute(
        f"""
        WITH predictions AS (
            SELECT * EXCLUDE (rn) FROM (
                SELECT *, row_number() OVER (
                    PARTITION BY target_id ORDER BY predicted_at DESC
                ) rn
                FROM read_parquet([{paths}], union_by_name=true)
            ) WHERE rn = 1
        ), scored AS (
            SELECT g.target_id, g.label_state, g.accepted_uris,
                   p.predicted_entity_uri, p.annotation_source, p.propagation_status,
                   CASE WHEN g.label_state = 'NIL' THEN p.predicted_entity_uri = 'NIL'
                        ELSE list_contains(g.accepted_uris, p.predicted_entity_uri) END AS correct
            FROM read_parquet('{_sql_path(root / "ground_truth" / "cea.parquet")}') g
            LEFT JOIN predictions p USING (target_id)
        )
        SELECT count(*) total,
               count(predicted_entity_uri) submitted,
               count(*) FILTER (WHERE correct) correct,
               count(*) FILTER (WHERE label_state = 'NIL') nil_total,
               count(*) FILTER (WHERE label_state = 'NIL' AND correct) nil_correct,
               count(*) FILTER (WHERE annotation_source = 'luna') luna_targets,
               count(*) FILTER (WHERE propagation_status LIKE 'propagated%') propagated_targets
        FROM scored
        """
    ).fetchone()
    total, submitted, correct, nil_total, nil_correct, luna_targets, propagated_targets = map(
        int, row
    )
    precision = correct / submitted if submitted else 0.0
    recall = correct / total if total else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    result = {
        "run_id": run.id,
        "total_targets": total,
        "submitted_predictions": submitted,
        "correct_predictions": correct,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "coverage": submitted / total if total else 0.0,
        "nil_accuracy": nil_correct / nil_total if nil_total else 0.0,
        "nil_total": nil_total,
        "luna_targets": luna_targets,
        "propagated_targets": propagated_targets,
        "ground_truth_exposed_to_model": False,
        "evaluated_at": datetime.now(UTC).isoformat(),
    }
    _json_write(Path(run.prediction_path) / "evaluation" / "official-benchmark.json", result)
    return result
