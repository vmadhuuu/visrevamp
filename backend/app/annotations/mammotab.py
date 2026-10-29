from __future__ import annotations

import hashlib
import json
import math
import os
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface, selected_context
from app.annotations.kg import CombinedKGCandidateSearch
from app.annotations.providers import OpenAIResponsesAnnotationClient
from app.annotations.schemas import MammoCEABatchResponse
from app.core.config import get_settings
from app.datasets.corpus_store import CorpusStore, corpus_run_dict
from app.db.models import (
    CorpusAnnotationRun,
    CorpusBatchShard,
    Dataset,
    ModelRequestCache,
)

PROMPT_VERSION = "mammotab_cea_batched_v1"
TERMINAL_BATCH_STATUSES = {"completed", "failed", "expired", "cancelled"}
MODEL_PRICES = {
    "gpt-5.6-sol": (5.0, 0.5, 30.0),
    "gpt-5.6": (5.0, 0.5, 30.0),
    "gpt-5.6-terra": (2.5, 0.25, 15.0),
    "gpt-5.6-luna": (1.0, 0.1, 6.0),
}

TARGET_MAP_SCHEMA = pa.schema(
    [
        ("custom_id", pa.string()),
        ("group_id", pa.string()),
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("raw_value", pa.string()),
        ("candidate_uris", pa.list_(pa.string())),
        ("candidate_list", pa.string()),
        ("group_size", pa.int64()),
        ("representative_target_id", pa.string()),
        ("is_representative", pa.bool_()),
        ("group_propagation_status", pa.string()),
        ("propagation_confidence", pa.float64()),
        ("decision_cache_key", pa.string()),
        ("request_cache_key", pa.string()),
        ("embedding_model", pa.string()),
        ("embedding_tokens", pa.int64()),
        ("embedding_cost", pa.float64()),
    ]
)
PREDICTION_SCHEMA = pa.schema(
    [
        ("target_id", pa.string()),
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("raw_value", pa.string()),
        ("status", pa.string()),
        ("predicted_entity_uri", pa.string()),
        ("predicted_entity_label", pa.string()),
        ("kg_source", pa.string()),
        ("model_confidence", pa.float64()),
        ("uncertainty", pa.string()),
        ("explanation", pa.string()),
        ("evidence", pa.string()),
        ("conflicting_evidence", pa.string()),
        ("alternatives", pa.string()),
        ("requires_review", pa.bool_()),
        ("model_identifier", pa.string()),
        ("prompt_version", pa.string()),
        ("prompt_hash", pa.string()),
        ("predicted_at", pa.timestamp("us", tz="UTC")),
        ("input_tokens", pa.int64()),
        ("cached_input_tokens", pa.int64()),
        ("output_tokens", pa.int64()),
        ("cost", pa.float64()),
        ("response_id", pa.string()),
        ("shard_id", pa.string()),
        ("error", pa.string()),
        ("annotation_source", pa.string()),
        ("candidate_list", pa.string()),
        ("group_id", pa.string()),
        ("group_size", pa.int64()),
        ("representative_target_id", pa.string()),
        ("is_representative", pa.bool_()),
        ("propagation_status", pa.string()),
        ("propagation_confidence", pa.float64()),
        ("expected_blast_radius", pa.int64()),
        ("verification_status", pa.string()),
        ("decision_cache_key", pa.string()),
        ("embedding_model", pa.string()),
        ("embedding_tokens", pa.int64()),
        ("embedding_cost", pa.float64()),
    ]
)
SUMMARY_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("predicted_count", pa.int64()),
        ("failed_count", pa.int64()),
        ("unresolved_count", pa.int64()),
    ]
)


def _now() -> datetime:
    return datetime.now(UTC)


def _prompt_text() -> str:
    return OpenAIResponsesAnnotationClient.prompt_text(PROMPT_VERSION)


def _prompt_hash() -> str:
    return hashlib.sha256(_prompt_text().encode()).hexdigest()


def _run_root(run: CorpusAnnotationRun) -> Path:
    root = Path(run.prediction_path)
    for child in ("shards", "predictions", "summaries"):
        (root / child).mkdir(parents=True, exist_ok=True)
    prompt_path = root / f"{PROMPT_VERSION}.txt"
    if not prompt_path.exists():
        prompt_path.write_text(_prompt_text(), encoding="utf-8")
    return root


def _price(model: str) -> tuple[float, float, float]:
    if model in MODEL_PRICES:
        return MODEL_PRICES[model]
    settings = get_settings()
    return (
        settings.annotation_input_price_per_million,
        settings.annotation_cached_input_price_per_million,
        settings.annotation_output_price_per_million,
    )


def _cost(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    input_price, cached_price, output_price = _price(model)
    uncached = max(0, input_tokens - cached_tokens)
    synchronous = (
        uncached * input_price + cached_tokens * cached_price + output_tokens * output_price
    ) / 1_000_000
    return synchronous * 0.5


def create_corpus_run(
    db: Session,
    dataset_source: str = "mammotab25",
    *,
    model: str | None = None,
    reasoning_effort: str | None = None,
    force_new_run: bool = False,
) -> CorpusAnnotationRun:
    settings = get_settings()
    dataset = db.scalar(select(Dataset).where(Dataset.source == dataset_source))
    if not dataset or dataset.metadata_json.get("status") != "ready":
        raise ValueError("The full MammoTab corpus must be ingested before annotation")
    requested_model = model or settings.mammotab_annotation_model
    effort = reasoning_effort or settings.openai_reasoning_effort
    if not force_new_run:
        existing = db.scalar(
            select(CorpusAnnotationRun)
            .where(
                CorpusAnnotationRun.dataset_id == dataset.id,
                CorpusAnnotationRun.requested_model == requested_model,
                CorpusAnnotationRun.prompt_version == PROMPT_VERSION,
                CorpusAnnotationRun.reasoning_effort == effort,
                CorpusAnnotationRun.status.notin_(["completed", "failed", "cancelled"]),
            )
            .order_by(CorpusAnnotationRun.created_at.desc())
        )
        if existing:
            return existing
    prediction_root = Path(dataset.metadata_json["root"]) / "annotation_runs"
    run_id = f"mcr-{uuid.uuid4()}"
    run = CorpusAnnotationRun(
        id=run_id,
        dataset_id=dataset.id,
        task_type="CEA",
        provider="openai",
        requested_model=requested_model,
        returned_model_identifier=None,
        prompt_version=PROMPT_VERSION,
        reasoning_effort=effort,
        status="created",
        total_targets=int(dataset.metadata_json["cea_target_count"]),
        grouped_targets=0,
        total_requests=0,
        completed_targets=0,
        failed_targets=0,
        completed_requests=0,
        failed_requests=0,
        input_tokens=0,
        cached_input_tokens=0,
        output_tokens=0,
        actual_cost=0.0,
        cursor_table_id=None,
        cursor_group_offset=0,
        next_shard_index=0,
        prediction_path=str((prediction_root / run_id).resolve()),
        configuration_snapshot={
            "groups_per_request": settings.mammotab_groups_per_request,
            "candidate_limit": settings.mammotab_candidate_limit,
            "batch_max_requests": settings.mammotab_batch_max_requests,
            "batch_max_bytes": settings.mammotab_batch_max_bytes,
            "pricing_per_million": {
                "input": _price(requested_model)[0],
                "cached_input": _price(requested_model)[1],
                "output": _price(requested_model)[2],
                "batch_discount": 0.5,
            },
            "ground_truth_sent_to_model": False,
            "prompt_hash": _prompt_hash(),
            "all_targets_prepared": False,
        },
        started_at=None,
        completed_at=None,
        error_summary=None,
    )
    db.add(run)
    db.commit()
    _run_root(run)
    return run


def _next_table_id(store: CorpusStore, after: str | None) -> str | None:
    with store.connect() as connection:
        if after is None:
            row = connection.execute(
                "SELECT table_id FROM table_index WHERE cea_target_count > 0 ORDER BY table_id LIMIT 1"
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT table_id FROM table_index
                WHERE cea_target_count > 0 AND table_id > ? ORDER BY table_id LIMIT 1
                """,
                [after],
            ).fetchone()
    return row[0] if row else None


def _table_groups(store: CorpusStore, table_id: str) -> list[dict[str, Any]]:
    with store.connect() as connection:
        columns = connection.execute(
            """
            SELECT column_index, display_name FROM columns
            WHERE table_id = ? ORDER BY column_index
            """,
            [table_id],
        ).fetchall()
        table = connection.execute(
            "SELECT caption FROM table_index WHERE table_id = ?", [table_id]
        ).fetchone()
        targets = connection.execute(
            """
            SELECT t.target_id, t.row_index, t.column_index, r.values
            FROM cea_targets t JOIN rows r
              ON t.table_id = r.table_id AND t.row_index = r.row_index
            WHERE t.table_id = ? ORDER BY t.column_index, t.row_index, t.target_id
            """,
            [table_id],
        ).fetchall()
    headers = {int(index): name for index, name in columns}
    caption = table[0] if table else ""
    grouped: dict[str, dict[str, Any]] = {}
    for target_id, row_index, column_index, values in targets:
        row = {
            headers.get(index, f"col{index}"): str(value or "")
            for index, value in enumerate(values)
        }
        source_name = headers.get(column_index, f"col{column_index}")
        raw_value = str(values[column_index] or "") if column_index < len(values) else ""
        context = selected_context(row, source_name)
        signature_payload = {
            "column": int(column_index),
            "surface": normalize_surface(raw_value),
            "context": context,
        }
        signature = hashlib.sha256(
            json.dumps(signature_payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        group = grouped.setdefault(
            signature,
            {
                "group_id": f"g-{signature[:20]}",
                "table_id": table_id,
                "column_index": int(column_index),
                "column_header": source_name,
                "caption": caption,
                "surface_form": raw_value,
                "row_context": context,
                "targets": [],
            },
        )
        group["targets"].append(
            {
                "target_id": target_id,
                "row_index": int(row_index),
                "column_index": int(column_index),
                "raw_value": raw_value,
            }
        )
    return list(grouped.values())


def _candidate_payload(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "uri": candidate["uri"],
            "label": candidate.get("label", ""),
            "description": candidate.get("description", ""),
            "aliases": candidate.get("aliases", [])[:8],
            "types": candidate.get("types", [])[:8],
            "kg_source": str(candidate.get("kg_source", "wikidata")).casefold(),
            "retrieval_score": candidate.get("retrieval_score", 0.0),
            "retrieval_method": candidate.get("retrieval_method", "unknown"),
        }
        for candidate in candidates
        if candidate.get("uri")
    ]


def _batch_body(run: CorpusAnnotationRun, payload: dict[str, Any]) -> dict[str, Any]:
    from openai.lib._pydantic import to_strict_json_schema

    return {
        "model": run.requested_model,
        "reasoning": {"effort": run.reasoning_effort},
        "max_output_tokens": max(1_200, len(payload["groups"]) * 420),
        "input": [
            {"role": "system", "content": _prompt_text()},
            {
                "role": "user",
                "content": json.dumps(payload, sort_keys=True, separators=(",", ":")),
            },
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": MammoCEABatchResponse.__name__,
                "strict": True,
                "schema": to_strict_json_schema(MammoCEABatchResponse),
            }
        },
    }


def _write_target_map(path: Path, records: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(".parquet.tmp")
    pq.write_table(
        pa.Table.from_pylist(records, schema=TARGET_MAP_SCHEMA),
        temporary,
        compression="zstd",
        compression_level=7,
    )
    os.replace(temporary, path)


def prepare_corpus_shard(
    db: Session,
    run_id: str,
    *,
    candidate_search: CombinedKGCandidateSearch | Any | None = None,
    max_requests: int | None = None,
    max_bytes: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    if run.configuration_snapshot.get("official_benchmark"):
        raise ValueError(
            "This run is reserved for the cross-corpus hybrid workflow; "
            "the legacy per-table shard builder is disabled"
        )
    active = db.scalar(
        select(CorpusBatchShard).where(
            CorpusBatchShard.corpus_run_id == run.id,
            CorpusBatchShard.status.in_(["prepared", "submitted", "in_progress", "finalizing"]),
        )
    )
    if active:
        return {**corpus_run_dict(run), "active_shard": corpus_shard_dict(active)}
    if run.configuration_snapshot.get("all_targets_prepared"):
        return corpus_run_dict(run)
    dataset = db.get(Dataset, run.dataset_id)
    store = CorpusStore(dataset)
    own_search = candidate_search is None
    search = candidate_search or CombinedKGCandidateSearch(db)
    request_limit = min(max_requests or settings.mammotab_batch_max_requests, 50_000)
    byte_limit = min(max_bytes or settings.mammotab_batch_max_bytes, 200_000_000)
    groups_per_request = int(run.configuration_snapshot["groups_per_request"])
    candidate_limit = int(run.configuration_snapshot["candidate_limit"])
    root = _run_root(run)
    shard_index = run.next_shard_index
    input_path = root / "shards" / f"shard-{shard_index:06d}.jsonl"
    target_map_path = root / "shards" / f"shard-{shard_index:06d}-targets.parquet"
    temporary_input = input_path.with_suffix(".jsonl.tmp")
    target_records: list[dict[str, Any]] = []
    request_count = 0
    group_count = 0
    byte_count = 0
    cursor_table = run.cursor_table_id
    cursor_offset = run.cursor_group_offset
    start_cursor = {"table_id": cursor_table, "group_offset": cursor_offset}
    all_prepared = False

    if run.status == "created":
        run.status = "preparing"
        run.started_at = run.started_at or _now()
        db.commit()

    try:
        with temporary_input.open("w", encoding="utf-8") as handle:
            while request_count < request_limit:
                table_id = cursor_table or _next_table_id(store, None)
                if table_id is None:
                    all_prepared = True
                    break
                groups = _table_groups(store, table_id)
                if cursor_offset >= len(groups):
                    next_table = _next_table_id(store, table_id)
                    if next_table is None:
                        all_prepared = True
                        cursor_table, cursor_offset = table_id, len(groups)
                        break
                    cursor_table, cursor_offset = next_table, 0
                    continue

                request_groups: list[dict[str, Any]] = []
                request_maps: list[dict[str, Any]] = []
                while cursor_offset < len(groups) and len(request_groups) < groups_per_request:
                    group = groups[cursor_offset]
                    candidates = _candidate_payload(
                        search.search(group["surface_form"], {}, limit=candidate_limit)
                    )
                    request_groups.append(
                        {
                            key: value
                            for key, value in group.items()
                            if key not in {"targets", "table_id", "column_index"}
                        }
                        | {"candidates": candidates}
                    )
                    for target in group["targets"]:
                        request_maps.append(
                            {
                                "group_id": group["group_id"],
                                **target,
                                "table_id": table_id,
                                "candidate_uris": [candidate["uri"] for candidate in candidates],
                            }
                        )
                    cursor_offset += 1

                custom_id = f"{run.id}:{shard_index:06d}:{request_count:05d}"
                payload = {
                    "task_type": "CEA",
                    "table_id": table_id,
                    "groups": request_groups,
                }
                line = json.dumps(
                    {
                        "custom_id": custom_id,
                        "method": "POST",
                        "url": "/v1/responses",
                        "body": _batch_body(run, payload),
                    },
                    separators=(",", ":"),
                )
                line_bytes = len(line.encode()) + 1
                if request_count and byte_count + line_bytes > byte_limit:
                    cursor_offset -= len(request_groups)
                    break
                if line_bytes > byte_limit:
                    raise ValueError(
                        f"One batched table-context request is {line_bytes} bytes, above the shard limit"
                    )
                handle.write(line + "\n")
                for record in request_maps:
                    target_records.append({"custom_id": custom_id, **record})
                request_count += 1
                group_count += len(request_groups)
                byte_count += line_bytes
                if cursor_offset >= len(groups):
                    next_table = _next_table_id(store, table_id)
                    if next_table is None:
                        all_prepared = True
                        cursor_table, cursor_offset = table_id, len(groups)
                        break
                    cursor_table, cursor_offset = next_table, 0
        if not request_count:
            temporary_input.unlink(missing_ok=True)
            snapshot = {**run.configuration_snapshot, "all_targets_prepared": all_prepared}
            run.configuration_snapshot = snapshot
            run.status = "awaiting_results" if all_prepared else run.status
            db.commit()
            return corpus_run_dict(run)
        os.replace(temporary_input, input_path)
        _write_target_map(target_map_path, target_records)
        shard = CorpusBatchShard(
            id=f"mcbs-{uuid.uuid4()}",
            corpus_run_id=run.id,
            shard_index=shard_index,
            status="prepared",
            input_path=str(input_path),
            target_map_path=str(target_map_path),
            output_path=None,
            error_path=None,
            prediction_path=None,
            summary_path=None,
            input_file_id=None,
            batch_id=None,
            output_file_id=None,
            error_file_id=None,
            request_count=request_count,
            target_count=len(target_records),
            completed_requests=0,
            failed_requests=0,
            completed_targets=0,
            failed_targets=0,
            input_tokens=0,
            cached_input_tokens=0,
            output_tokens=0,
            actual_cost=0.0,
            cursor_start=start_cursor,
            cursor_end={"table_id": cursor_table, "group_offset": cursor_offset},
            submitted_at=None,
            completed_at=None,
            error_summary=None,
        )
        run.cursor_table_id = cursor_table
        run.cursor_group_offset = cursor_offset
        run.next_shard_index += 1
        run.total_requests += request_count
        run.grouped_targets += group_count
        run.status = "ready_to_submit"
        run.configuration_snapshot = {
            **run.configuration_snapshot,
            "all_targets_prepared": all_prepared,
            "last_prepared_shard_bytes": byte_count,
            "last_prepared_shard_targets": len(target_records),
        }
        db.add_all([shard, run])
        db.commit()
        average_input_tokens = math.ceil(byte_count / 4 / max(1, len(target_records)))
        estimated_output_tokens = 140
        estimated_full_cost = _cost(
            run.requested_model,
            average_input_tokens * run.total_targets,
            0,
            estimated_output_tokens * run.total_targets,
        )
        return {
            **corpus_run_dict(run),
            "prepared_shard": corpus_shard_dict(shard),
            "estimate": {
                "basis": "prepared shard bytes and bounded output budget",
                "estimated_input_tokens_per_target": average_input_tokens,
                "estimated_output_tokens_per_target": estimated_output_tokens,
                "estimated_full_batch_cost": round(estimated_full_cost, 2),
                "ground_truth_sent_to_model": False,
            },
        }
    finally:
        if own_search:
            search.close()


def corpus_shard_dict(shard: CorpusBatchShard) -> dict[str, Any]:
    return {
        "id": shard.id,
        "run_id": shard.corpus_run_id,
        "shard_index": shard.shard_index,
        "status": shard.status,
        "request_count": shard.request_count,
        "target_count": shard.target_count,
        "completed_requests": shard.completed_requests,
        "failed_requests": shard.failed_requests,
        "completed_targets": shard.completed_targets,
        "failed_targets": shard.failed_targets,
        "input_tokens": shard.input_tokens,
        "cached_input_tokens": shard.cached_input_tokens,
        "output_tokens": shard.output_tokens,
        "actual_cost": shard.actual_cost,
        "batch_id": shard.batch_id,
        "input_path": shard.input_path,
        "output_path": shard.output_path,
        "prediction_path": shard.prediction_path,
        "submitted_at": shard.submitted_at.isoformat() if shard.submitted_at else None,
        "completed_at": shard.completed_at.isoformat() if shard.completed_at else None,
        "error_summary": shard.error_summary,
    }


def submit_corpus_shard(
    db: Session,
    run_id: str,
    *,
    confirm_submit: bool,
    client: Any | None = None,
) -> dict[str, Any]:
    if not confirm_submit:
        raise ValueError("Paid Batch API submission requires explicit --confirm-submit")
    settings = get_settings()
    if not settings.openai_api_key and client is None:
        raise ValueError("OPENAI_API_KEY (or legacy OPEN_API_KEY) is not set")
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    shard = db.scalar(
        select(CorpusBatchShard)
        .where(
            CorpusBatchShard.corpus_run_id == run.id,
            CorpusBatchShard.status == "prepared",
        )
        .order_by(CorpusBatchShard.shard_index)
    )
    if not shard:
        raise ValueError("No prepared corpus shard is waiting for submission")
    execution_scope = run.configuration_snapshot.get("execution_scope")
    shard_scope = (shard.cursor_start or {}).get("scope")
    if execution_scope == "official_benchmark" and shard_scope != "official_benchmark":
        raise ValueError("Scope guard rejected a non-curated Luna shard")
    # This guard is intentionally evaluated immediately before the external
    # mutation. Prepared JSONL files are free and may be inspected without
    # authorizing any API expenditure.
    from app.annotations.mammotab_hybrid import assert_budget_allows_submission

    target_map = pq.read_table(shard.target_map_path, columns=["group_id"])
    projected_groups = len(set(target_map.column("group_id").to_pylist()))
    projected_input_tokens = math.ceil(Path(shard.input_path).stat().st_size / 4)
    projected_output_tokens = projected_groups * 140
    assert_budget_allows_submission(
        run,
        projected_incremental_cost=_cost(
            run.requested_model,
            projected_input_tokens,
            0,
            projected_output_tokens,
        ),
    )
    if client is None:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    with Path(shard.input_path).open("rb") as handle:
        uploaded = client.files.create(file=handle, purpose="batch")
    batch = client.batches.create(
        input_file_id=uploaded.id,
        endpoint="/v1/responses",
        completion_window="24h",
        metadata={"corpus_run_id": run.id, "corpus_shard_id": shard.id},
    )
    shard.input_file_id = uploaded.id
    shard.batch_id = batch.id
    shard.status = "submitted"
    shard.submitted_at = _now()
    run.status = "submitted"
    db.add_all([shard, run])
    db.commit()
    return {**corpus_run_dict(run), "shard": corpus_shard_dict(shard)}


def _file_text(client: Any, file_id: str) -> str:
    response = client.files.content(file_id)
    text_value = getattr(response, "text", None)
    return text_value() if callable(text_value) else str(text_value or "")


def sync_corpus_shard(
    db: Session,
    run_id: str,
    *,
    client: Any | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    shard = db.scalar(
        select(CorpusBatchShard)
        .where(
            CorpusBatchShard.corpus_run_id == run.id,
            CorpusBatchShard.status.in_(["submitted", "validating", "in_progress", "finalizing"]),
        )
        .order_by(CorpusBatchShard.shard_index)
    )
    if not shard or not shard.batch_id:
        raise ValueError("No submitted corpus shard was found")
    if not settings.openai_api_key and client is None:
        raise ValueError("OPENAI_API_KEY (or legacy OPEN_API_KEY) is not set")
    if client is None:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    batch = client.batches.retrieve(shard.batch_id)
    status = batch.status
    shard.output_file_id = getattr(batch, "output_file_id", None)
    shard.error_file_id = getattr(batch, "error_file_id", None)
    counts = getattr(batch, "request_counts", None)
    if counts:
        shard.completed_requests = int(getattr(counts, "completed", 0) or 0)
        shard.failed_requests = int(getattr(counts, "failed", 0) or 0)
    shard.status = status
    run.status = status if status not in {"validating", "finalizing"} else "in_progress"
    if status in TERMINAL_BATCH_STATUSES:
        root = _run_root(run)
        if shard.output_file_id:
            output_path = root / "shards" / f"shard-{shard.shard_index:06d}-output.jsonl"
            output_path.write_text(_file_text(client, shard.output_file_id), encoding="utf-8")
            shard.output_path = str(output_path)
        if shard.error_file_id:
            error_path = root / "shards" / f"shard-{shard.shard_index:06d}-errors.jsonl"
            error_path.write_text(_file_text(client, shard.error_file_id), encoding="utf-8")
            shard.error_path = str(error_path)
        db.add_all([shard, run])
        db.commit()
        return import_corpus_shard(db, shard.id)
    db.add_all([shard, run])
    db.commit()
    return {**corpus_run_dict(run), "shard": corpus_shard_dict(shard)}


def _response_text(body: dict[str, Any]) -> str:
    if isinstance(body.get("output_text"), str):
        return body["output_text"]
    for item in body.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") == "output_text" and isinstance(content.get("text"), str):
                return content["text"]
    raise ValueError("Responses API result did not contain output text")


def _usage(body: dict[str, Any]) -> tuple[int, int, int]:
    usage = body.get("usage") or {}
    details = usage.get("input_tokens_details") or {}
    return (
        int(usage.get("input_tokens", 0) or 0),
        int(details.get("cached_tokens", 0) or 0),
        int(usage.get("output_tokens", 0) or 0),
    )


def _prediction_failure(
    target: dict[str, Any],
    run: CorpusAnnotationRun,
    shard: CorpusBatchShard,
    error: str,
) -> dict[str, Any]:
    return {
        "target_id": target["target_id"],
        "table_id": target["table_id"],
        "row_index": target["row_index"],
        "column_index": target["column_index"],
        "raw_value": target["raw_value"],
        "status": "failed",
        "predicted_entity_uri": None,
        "predicted_entity_label": None,
        "kg_source": None,
        "model_confidence": None,
        "uncertainty": None,
        "explanation": None,
        "evidence": "[]",
        "conflicting_evidence": "[]",
        "alternatives": "[]",
        "requires_review": True,
        "model_identifier": run.requested_model,
        "prompt_version": run.prompt_version,
        "prompt_hash": run.configuration_snapshot["prompt_hash"],
        "predicted_at": _now(),
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "cost": 0.0,
        "response_id": None,
        "shard_id": shard.id,
        "error": error[:4_000],
        "annotation_source": "luna",
        "candidate_list": target.get("candidate_list", "[]"),
        "group_id": target.get("group_id"),
        "group_size": target.get("group_size"),
        "representative_target_id": target.get("representative_target_id"),
        "is_representative": target.get("is_representative"),
        "propagation_status": (
            target.get("group_propagation_status")
            or ("representative" if target.get("is_representative") else "propagated_exact_context")
        ),
        "propagation_confidence": target.get("propagation_confidence"),
        "expected_blast_radius": target.get("group_size"),
        "verification_status": "unreviewed",
        "decision_cache_key": target.get("decision_cache_key"),
        "embedding_model": target.get("embedding_model"),
        "embedding_tokens": target.get("embedding_tokens", 0),
        "embedding_cost": target.get("embedding_cost", 0.0),
    }


def import_corpus_shard(db: Session, shard_id: str) -> dict[str, Any]:
    shard = db.get(CorpusBatchShard, shard_id)
    if not shard:
        raise ValueError("Corpus shard not found")
    if shard.status == "imported":
        run = db.get(CorpusAnnotationRun, shard.corpus_run_id)
        return {**corpus_run_dict(run), "shard": corpus_shard_dict(shard)}
    run = db.get(CorpusAnnotationRun, shard.corpus_run_id)
    target_rows = pq.read_table(shard.target_map_path).to_pylist()
    by_request: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for target in target_rows:
        by_request[target["custom_id"]].append(target)

    result_lines: dict[str, dict[str, Any]] = {}
    for path_value in (shard.output_path, shard.error_path):
        if not path_value or not Path(path_value).exists():
            continue
        for line in Path(path_value).read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                result_lines[item["custom_id"]] = item

    predictions: list[dict[str, Any]] = []
    shard_input = shard_cached = shard_output = 0
    shard_cost = 0.0
    returned_models: set[str] = set()
    successful_requests = failed_requests = 0
    for custom_id, targets in by_request.items():
        line = result_lines.get(custom_id)
        if not line or line.get("error") or not line.get("response"):
            error = json.dumps((line or {}).get("error") or {"code": "missing_batch_result"})
            predictions.extend(_prediction_failure(target, run, shard, error) for target in targets)
            failed_requests += 1
            continue
        response = line["response"]
        if int(response.get("status_code", 0)) != 200:
            error = f"HTTP {response.get('status_code')}: {response.get('body')}"
            predictions.extend(_prediction_failure(target, run, shard, error) for target in targets)
            failed_requests += 1
            continue
        body = response.get("body") or {}
        try:
            parsed = MammoCEABatchResponse.model_validate_json(_response_text(body))
            parsed_by_group = {item.group_id: item for item in parsed.predictions}
            expected_groups = {target["group_id"] for target in targets}
            if set(parsed_by_group) != expected_groups:
                raise ValueError("Structured output group IDs did not exactly match the request")
            input_tokens, cached_tokens, output_tokens = _usage(body)
            request_cost = _cost(run.requested_model, input_tokens, cached_tokens, output_tokens)
            shard_input += input_tokens
            shard_cached += cached_tokens
            shard_output += output_tokens
            shard_cost += request_cost
            returned_model = str(body.get("model") or run.requested_model)
            returned_models.add(returned_model)
            response_id = str(body.get("id") or response.get("request_id") or "")
            request_cache_key = targets[0].get("request_cache_key")
            if request_cache_key and not db.get(ModelRequestCache, request_cache_key):
                db.add(
                    ModelRequestCache(
                        cache_key=request_cache_key,
                        requested_model=run.requested_model,
                        returned_model_identifier=returned_model,
                        prompt_version=run.prompt_version,
                        input_payload_hash=request_cache_key,
                        response_json=body,
                        input_tokens=input_tokens,
                        cached_input_tokens=cached_tokens,
                        output_tokens=output_tokens,
                    )
                )
            per_target = len(targets)
            for target in targets:
                result = parsed_by_group[target["group_id"]]
                selected = result.selected_candidate
                if selected and selected.uri not in set(target["candidate_uris"]):
                    raise ValueError(
                        f"Model selected an unprovided candidate for group {target['group_id']}"
                    )
                predictions.append(
                    {
                        "target_id": target["target_id"],
                        "table_id": target["table_id"],
                        "row_index": target["row_index"],
                        "column_index": target["column_index"],
                        "raw_value": target["raw_value"],
                        "status": ("unresolved" if result.decision == "ambiguous" else "predicted"),
                        "predicted_entity_uri": selected.uri if selected else "NIL",
                        "predicted_entity_label": selected.label
                        if selected
                        else "No valid candidate",
                        "kg_source": selected.kg_source if selected else "system",
                        "model_confidence": result.model_confidence,
                        "uncertainty": result.uncertainty,
                        "explanation": result.explanation,
                        "evidence": json.dumps([item.model_dump() for item in result.evidence]),
                        "conflicting_evidence": json.dumps(
                            [item.model_dump() for item in result.conflicting_evidence]
                        ),
                        "alternatives": json.dumps(
                            [item.model_dump() for item in result.alternative_candidates]
                        ),
                        "requires_review": result.requires_review,
                        "model_identifier": returned_model,
                        "prompt_version": run.prompt_version,
                        "prompt_hash": run.configuration_snapshot["prompt_hash"],
                        "predicted_at": _now(),
                        "input_tokens": round(input_tokens / per_target),
                        "cached_input_tokens": round(cached_tokens / per_target),
                        "output_tokens": round(output_tokens / per_target),
                        "cost": request_cost / per_target,
                        "response_id": response_id,
                        "shard_id": shard.id,
                        "error": None,
                        "annotation_source": "luna",
                        "candidate_list": target.get("candidate_list", "[]"),
                        "group_id": target["group_id"],
                        "group_size": target.get("group_size"),
                        "representative_target_id": target.get("representative_target_id"),
                        "is_representative": target.get("is_representative"),
                        "propagation_status": (
                            target.get("group_propagation_status")
                            or (
                                "representative"
                                if target.get("is_representative")
                                else "propagated_exact_context"
                            )
                        ),
                        "propagation_confidence": target.get(
                            "propagation_confidence", result.model_confidence
                        ),
                        "expected_blast_radius": target.get("group_size"),
                        "verification_status": "unreviewed",
                        "decision_cache_key": target.get("decision_cache_key"),
                        "embedding_model": target.get("embedding_model"),
                        "embedding_tokens": target.get("embedding_tokens", 0),
                        "embedding_cost": target.get("embedding_cost", 0.0),
                    }
                )
            successful_requests += 1
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            predictions.extend(
                _prediction_failure(target, run, shard, str(exc)) for target in targets
            )
            failed_requests += 1

    root = _run_root(run)
    prediction_path = root / "predictions" / f"part-{shard.shard_index:06d}.parquet"
    temporary = prediction_path.with_suffix(".parquet.tmp")
    pq.write_table(
        pa.Table.from_pylist(predictions, schema=PREDICTION_SCHEMA),
        temporary,
        compression="zstd",
        compression_level=7,
    )
    os.replace(temporary, prediction_path)
    summaries: dict[str, dict[str, Any]] = {}
    for prediction in predictions:
        item = summaries.setdefault(
            prediction["table_id"],
            {
                "table_id": prediction["table_id"],
                "predicted_count": 0,
                "failed_count": 0,
                "unresolved_count": 0,
            },
        )
        if prediction["status"] == "predicted":
            item["predicted_count"] += 1
        elif prediction["status"] == "unresolved":
            item["unresolved_count"] += 1
        else:
            item["failed_count"] += 1
    summary_path = root / "summaries" / f"part-{shard.shard_index:06d}.parquet"
    summary_temporary = summary_path.with_suffix(".parquet.tmp")
    pq.write_table(
        pa.Table.from_pylist(list(summaries.values()), schema=SUMMARY_SCHEMA),
        summary_temporary,
        compression="zstd",
    )
    os.replace(summary_temporary, summary_path)

    shard.status = "imported"
    shard.prediction_path = str(prediction_path)
    shard.summary_path = str(summary_path)
    shard.completed_requests = successful_requests
    shard.failed_requests = failed_requests
    shard.completed_targets = sum(item["status"] == "predicted" for item in predictions)
    shard.failed_targets = sum(item["status"] == "failed" for item in predictions)
    shard.input_tokens = shard_input
    shard.cached_input_tokens = shard_cached
    shard.output_tokens = shard_output
    shard.actual_cost = shard_cost
    shard.completed_at = _now()
    shard.error_summary = (
        f"{shard.failed_targets} target predictions failed validation or execution"
        if shard.failed_targets
        else None
    )
    if returned_models:
        run.returned_model_identifier = ",".join(sorted(returned_models))
    db.add_all([shard, run])
    db.commit()
    refresh_corpus_run(db, run.id)
    return {**corpus_run_dict(run), "shard": corpus_shard_dict(shard)}


def refresh_corpus_run(db: Session, run_id: str) -> CorpusAnnotationRun:
    run = db.get(CorpusAnnotationRun, run_id)
    shards = db.scalars(
        select(CorpusBatchShard).where(CorpusBatchShard.corpus_run_id == run.id)
    ).all()
    imported = [shard for shard in shards if shard.status == "imported"]
    run.completed_targets = sum(shard.completed_targets for shard in imported)
    run.failed_targets = sum(shard.failed_targets for shard in imported)
    run.completed_requests = sum(shard.completed_requests for shard in imported)
    run.failed_requests = sum(shard.failed_requests for shard in imported)
    run.input_tokens = sum(shard.input_tokens for shard in imported)
    run.cached_input_tokens = sum(shard.cached_input_tokens for shard in imported)
    run.output_tokens = sum(shard.output_tokens for shard in imported)
    luna_cost = sum(shard.actual_cost for shard in imported)
    embedding_cost = float(run.configuration_snapshot.get("curated_embedding_actual_cost", 0.0))
    run.actual_cost = embedding_cost + luna_cost
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "curated_luna_actual_cost": luna_cost,
    }
    active = any(
        shard.status in {"prepared", "submitted", "validating", "in_progress", "finalizing"}
        for shard in shards
    )
    accounted = run.completed_targets + run.failed_targets
    preserved_stages = {
        "awaiting_cost_approval",
        "approved_for_paid_execution",
        "curated_candidates_in_progress",
        "curated_candidates_ready",
        "curated_embeddings_prepared",
        "curated_embeddings_submitted",
        "curated_embeddings_in_progress",
        "curated_embeddings_ready",
        "curated_semantic_candidates_ready",
    }
    if run.status in preserved_stages and not active:
        pass
    elif run.configuration_snapshot.get("all_targets_prepared") and not active:
        if accounted >= run.total_targets:
            run.status = "completed" if not run.failed_targets else "partially_completed"
            run.completed_at = _now()
        else:
            run.status = "awaiting_results"
    elif not active:
        run.status = "ready_for_next_shard"
    db.add(run)
    db.commit()
    return run


def corpus_status(db: Session, run_id: str) -> dict[str, Any]:
    run = refresh_corpus_run(db, run_id)
    shards = db.scalars(
        select(CorpusBatchShard)
        .where(CorpusBatchShard.corpus_run_id == run.id)
        .order_by(CorpusBatchShard.shard_index)
    ).all()
    return {**corpus_run_dict(run), "shards": [corpus_shard_dict(shard) for shard in shards]}


def run_corpus_worker(
    db: Session,
    run_id: str,
    *,
    confirm_submit: bool,
    max_shards: int | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    processed = 0
    while max_shards is None or processed < max_shards:
        run = refresh_corpus_run(db, run_id)
        if run.status in {"completed", "partially_completed", "failed", "cancelled"}:
            return corpus_status(db, run.id)
        submitted = db.scalar(
            select(CorpusBatchShard).where(
                CorpusBatchShard.corpus_run_id == run.id,
                CorpusBatchShard.status.in_(["submitted", "in_progress", "finalizing"]),
            )
        )
        if submitted:
            result = sync_corpus_shard(db, run.id, client=client)
            if result.get("shard", {}).get("status") not in {"imported"}:
                time.sleep(min(get_settings().mammotab_batch_poll_seconds, 60.0))
            else:
                processed += 1
            continue
        prepared = db.scalar(
            select(CorpusBatchShard).where(
                CorpusBatchShard.corpus_run_id == run.id,
                CorpusBatchShard.status == "prepared",
            )
        )
        if not prepared:
            prepare_corpus_shard(db, run.id)
            prepared = db.scalar(
                select(CorpusBatchShard).where(
                    CorpusBatchShard.corpus_run_id == run.id,
                    CorpusBatchShard.status == "prepared",
                )
            )
            if not prepared:
                return corpus_status(db, run.id)
        if not confirm_submit:
            return corpus_status(db, run.id)
        submit_corpus_shard(db, run.id, confirm_submit=True, client=client)
    return corpus_status(db, run_id)
