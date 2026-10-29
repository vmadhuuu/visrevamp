from __future__ import annotations

import hashlib
import json
import math
import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.annotations.grouping import group_cea_targets, normalize_surface, selected_context
from app.annotations.kg import CombinedKGCandidateSearch
from app.annotations.providers import (
    OpenAIResponsesAnnotationClient,
)
from app.annotations.sampling import sample_cta_rows
from app.annotations.schemas import CEAResponse, CTAResponse
from app.core.config import get_settings
from app.datasets.fixtures import stable_id
from app.db.models import (
    Annotation,
    AnnotationRun,
    AnnotationTask,
    BenchmarkReference,
    Dataset,
    ModelRequestCache,
    ProvenanceEvent,
    SemanticColumn,
    SemanticTable,
)

RUN_PROMPT_VERSION = "cta_v1+cea_candidate_ranking_v1"
ACTIVE_STATUSES = {
    "created",
    "preparing",
    "ready_to_submit",
    "submitted",
    "in_progress",
    "importing",
}
TERMINAL_BATCH_STATUSES = {"completed", "failed", "expired", "cancelled"}


def _hash(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _artifact_dir(run_id: str) -> Path:
    path = get_settings().annotation_artifact_dir / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _dataset(db: Session, source: str) -> Dataset:
    dataset = db.scalar(select(Dataset).where(Dataset.source == source))
    if not dataset:
        raise ValueError(f"Dataset not found: {source}")
    return dataset


def _tables(
    db: Session,
    dataset_id: str,
    *,
    table_id: str | None = None,
    table_limit: int | None = None,
) -> list[SemanticTable]:
    query = (
        select(SemanticTable)
        .where(SemanticTable.dataset_id == dataset_id)
        .order_by(SemanticTable.source_table_identifier)
    )
    if table_id:
        query = query.where(SemanticTable.id == table_id)
    if table_limit is not None:
        query = query.limit(table_limit)
    tables = list(db.scalars(query).all())
    if not tables:
        raise ValueError("No matching tables were found")
    return tables


def create_annotation_run(
    db: Session,
    dataset_source: str,
    *,
    model: str | None = None,
    execution_mode: str | None = None,
    reasoning_effort: str | None = None,
    table_id: str | None = None,
    table_limit: int | None = None,
    force_new_run: bool = False,
) -> AnnotationRun:
    settings = get_settings()
    dataset = _dataset(db, dataset_source)
    requested_model = model or settings.openai_annotation_model
    mode = execution_mode or settings.annotation_execution_mode
    effort = reasoning_effort or settings.openai_reasoning_effort
    if mode not in {"sync", "batch"}:
        raise ValueError("execution_mode must be sync or batch")
    if effort not in {"none", "low", "medium"}:
        raise ValueError("reasoning_effort must be none, low, or medium")
    configuration = {
        "dataset_source": dataset_source,
        "table_id": table_id,
        "table_limit": table_limit,
        "cta_max_sample_rows": settings.cta_max_sample_rows,
        "cea_max_entity_candidates": settings.cea_max_entity_candidates,
        "target_selection": "benchmark_coordinates_only",
        "ground_truth_in_prompts": False,
    }
    if not force_new_run:
        candidates = db.scalars(
            select(AnnotationRun)
            .where(
                AnnotationRun.dataset_id == dataset.id,
                AnnotationRun.requested_model == requested_model,
                AnnotationRun.execution_mode == mode,
                AnnotationRun.reasoning_effort == effort,
                AnnotationRun.status.in_(ACTIVE_STATUSES),
            )
            .order_by(AnnotationRun.created_at.desc())
        ).all()
        for existing in candidates:
            if existing.configuration_snapshot == configuration:
                return existing
    run = AnnotationRun(
        id=f"arun_{uuid.uuid4().hex}",
        dataset_id=dataset.id,
        table_id=table_id,
        provider="openai",
        requested_model=requested_model,
        returned_model_identifier=None,
        execution_mode=mode,
        batch_id=None,
        batch_input_file_id=None,
        batch_output_file_id=None,
        batch_error_file_id=None,
        prompt_version=RUN_PROMPT_VERSION,
        reasoning_effort=effort,
        status="created",
        estimated_cost=None,
        started_at=None,
        submitted_at=None,
        completed_at=None,
        error_summary=None,
        configuration_snapshot=configuration,
    )
    db.add(run)
    db.commit()
    return run


def _columns(db: Session, table_id: str) -> list[SemanticColumn]:
    return list(
        db.scalars(
            select(SemanticColumn)
            .where(SemanticColumn.table_id == table_id)
            .order_by(SemanticColumn.position)
        ).all()
    )


def _rows(table: SemanticTable) -> list[dict[str, Any]]:
    return pq.read_table(table.parquet_path).to_pylist()


def _preliminary_cta(db: Session, column_id: str) -> str | None:
    annotation = db.scalar(
        select(Annotation)
        .where(
            Annotation.column_id == column_id,
            Annotation.task_type == "CTA",
            Annotation.status.not_in(["reference", "failed"]),
        )
        .order_by(Annotation.created_at.desc(), Annotation.updated_at.desc())
    )
    return annotation.label_uri if annotation else None


def _cea_targets(
    db: Session,
    table: SemanticTable,
    columns_by_id: dict[str, SemanticColumn],
    rows_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    # Only target coordinates are selected. accepted_uris are intentionally never queried.
    coordinates = db.execute(
        select(
            BenchmarkReference.cell_id,
            BenchmarkReference.row_id,
            BenchmarkReference.column_id,
        ).where(
            BenchmarkReference.table_id == table.id,
            BenchmarkReference.task_type == "CEA",
        )
    ).all()
    targets = []
    for cell_id, row_id, column_id in coordinates:
        column = columns_by_id.get(column_id)
        row = rows_by_id.get(row_id)
        if not cell_id or not column or not row:
            continue
        surface = row.get(column.source_name, "")
        if not str(surface).strip():
            continue
        targets.append(
            {
                "cell_id": cell_id,
                "row_id": row_id,
                "column_id": column_id,
                "column_name": column.display_name,
                "source_name": column.source_name,
                "surface_form": str(surface),
                "row": row,
                "preliminary_cta": _preliminary_cta(db, column_id),
            }
        )
    return targets


def build_task_plan(
    db: Session,
    dataset_source: str,
    *,
    table_id: str | None = None,
    table_limit: int | None = None,
    retrieve_candidates: bool = False,
    candidate_search: CombinedKGCandidateSearch | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    settings = get_settings()
    dataset = _dataset(db, dataset_source)
    selected_tables = _tables(db, dataset.id, table_id=table_id, table_limit=table_limit)
    tasks: list[dict[str, Any]] = []
    raw_cea_count = 0
    owned_search = retrieve_candidates and candidate_search is None
    search = candidate_search or (CombinedKGCandidateSearch(db) if retrieve_candidates else None)
    try:
        for table in selected_tables:
            columns = _columns(db, table.id)
            columns_by_id = {column.id: column for column in columns}
            rows = _rows(table)
            rows_by_id = {str(row["__row_id"]): row for row in rows}
            headers = [
                {
                    "column_id": column.id,
                    "name": column.display_name,
                    "primitive_type": column.primitive_type,
                }
                for column in columns
            ]
            for column in columns:
                sampled = sample_cta_rows(rows, column.source_name, settings.cta_max_sample_rows)
                payload = {
                    "task_type": "CTA",
                    "dataset_name": dataset.name,
                    "table_name": table.display_name,
                    "table_description": (table.metadata_json or {}).get("description"),
                    "target_column_id": column.id,
                    "target_column_name": column.display_name,
                    "all_columns": headers,
                    "primitive_type": column.primitive_type,
                    "representative_values": [row.get(column.source_name, "") for row in sampled],
                    "representative_row_contexts": [
                        selected_context(row, column.source_name) for row in sampled
                    ],
                    "candidate_kg_types": [],
                    "benchmark_ground_truth": "excluded",
                }
                tasks.append(
                    {
                        "table_id": table.id,
                        "task_type": "CTA",
                        "target_column_id": column.id,
                        "target_cell_ids": [],
                        "target_row_ids": [],
                        "context_signature_hash": None,
                        "prompt_version": "cta_v1",
                        "payload": payload,
                    }
                )

            targets = _cea_targets(db, table, columns_by_id, rows_by_id)
            raw_cea_count += len(targets)
            for group in group_cea_targets(targets):
                exemplar = group["targets"][0]
                context = selected_context(exemplar["row"], exemplar["source_name"])
                candidates = (
                    search.search(exemplar["surface_form"], context) if search is not None else []
                )
                payload = {
                    "task_type": "CEA",
                    "annotation_task_id": "__assigned_during_persistence__",
                    "dataset_name": dataset.name,
                    "table_name": table.display_name,
                    "surface_form": exemplar["surface_form"],
                    "normalized_surface_form": group["normalized_surface_form"],
                    "target_column_id": group["column_id"],
                    "target_column_name": exemplar["column_name"],
                    "preliminary_cta": group["preliminary_cta"],
                    "row_context": context,
                    "candidates": candidates,
                    "covered_cell_count": len(group["targets"]),
                    "benchmark_ground_truth": "excluded",
                }
                tasks.append(
                    {
                        "table_id": table.id,
                        "task_type": "CEA",
                        "target_column_id": group["column_id"],
                        "target_cell_ids": [target["cell_id"] for target in group["targets"]],
                        "target_row_ids": [target["row_id"] for target in group["targets"]],
                        "context_signature_hash": group["context_signature_hash"],
                        "prompt_version": "cea_candidate_ranking_v1",
                        "payload": payload,
                    }
                )
    finally:
        if owned_search and search is not None:
            search.close()
    grouped_cea = sum(task["task_type"] == "CEA" for task in tasks)
    return tasks, {
        "dataset": dataset_source,
        "tables": len(selected_tables),
        "cta_tasks": sum(task["task_type"] == "CTA" for task in tasks),
        "raw_cea_cells": raw_cea_count,
        "grouped_cea_tasks": grouped_cea,
        "llm_requests_avoided": raw_cea_count - grouped_cea,
    }


def _estimate_tokens(payload: dict[str, Any]) -> int:
    return max(1, math.ceil(len(json.dumps(payload, default=str)) / 4))


def estimate_annotations(
    db: Session,
    dataset_source: str,
    *,
    model: str | None = None,
    execution_mode: str | None = None,
    table_id: str | None = None,
    table_limit: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    tasks, counts = build_task_plan(
        db,
        dataset_source,
        table_id=table_id,
        table_limit=table_limit,
        retrieve_candidates=False,
    )
    input_tokens = sum(_estimate_tokens(task["payload"]) for task in tasks)
    max_output_tokens = sum(
        settings.cta_max_output_tokens
        if task["task_type"] == "CTA"
        else settings.cea_max_output_tokens
        for task in tasks
    )
    mode = execution_mode or settings.annotation_execution_mode
    discount = 0.5 if mode == "batch" else 1.0
    estimated_cost = (
        discount
        * (
            input_tokens * settings.annotation_input_price_per_million
            + max_output_tokens * settings.annotation_output_price_per_million
        )
        / 1_000_000
    )
    reduction = (
        counts["llm_requests_avoided"] / counts["raw_cea_cells"] if counts["raw_cea_cells"] else 0.0
    )
    return {
        **counts,
        "model": model or settings.openai_annotation_model,
        "execution_mode": mode,
        "deduplication_reduction": round(reduction, 4),
        "estimated_input_tokens": input_tokens,
        "estimated_maximum_output_tokens": max_output_tokens,
        "estimated_cost": round(estimated_cost, 6),
        "pricing_snapshot": {
            "input_per_million": settings.annotation_input_price_per_million,
            "output_per_million": settings.annotation_output_price_per_million,
            "batch_discount": discount,
        },
        "candidate_payload_note": (
            "Candidate metadata is excluded from this pre-retrieval estimate; actual input may be larger."
        ),
        "ground_truth_sent_to_model": False,
    }


def prepare_run(
    db: Session,
    run_id: str,
    *,
    retry_failed: bool = False,
    candidate_search: CombinedKGCandidateSearch | None = None,
) -> dict[str, Any]:
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    if run.status in {"submitted", "in_progress", "importing", "completed"}:
        return run_dict(run)
    if retry_failed:
        failed = db.scalars(
            select(AnnotationTask).where(
                AnnotationTask.annotation_run_id == run.id,
                AnnotationTask.status == "failed",
            )
        ).all()
        for task in failed:
            task.status = "created"
            task.error = None
            task.retry_count += 1
        db.commit()
    existing = db.scalar(
        select(func.count())
        .select_from(AnnotationTask)
        .where(AnnotationTask.annotation_run_id == run.id)
    )
    if existing:
        run.status = "ready_to_submit" if run.execution_mode == "batch" else "created"
        db.commit()
        return run_dict(run)

    dataset = db.get(Dataset, run.dataset_id)
    run.status = "preparing"
    run.started_at = run.started_at or _now()
    db.commit()
    try:
        tasks, counts = build_task_plan(
            db,
            dataset.source,
            table_id=run.table_id,
            table_limit=run.configuration_snapshot.get("table_limit"),
            retrieve_candidates=True,
            candidate_search=candidate_search,
        )
        selected_table_ids: set[str] = set()
        for descriptor in tasks:
            task_id = stable_id(
                "atask",
                run.id,
                descriptor["task_type"],
                descriptor["table_id"],
                descriptor["target_column_id"],
                descriptor["context_signature_hash"] or "column",
            )
            payload = dict(descriptor["payload"])
            if descriptor["task_type"] == "CEA":
                payload["annotation_task_id"] = task_id
            payload_hash = _hash(payload)
            task = AnnotationTask(
                id=task_id,
                annotation_run_id=run.id,
                dataset_id=run.dataset_id,
                table_id=descriptor["table_id"],
                task_type=descriptor["task_type"],
                target_column_id=descriptor["target_column_id"],
                target_cell_ids=descriptor["target_cell_ids"],
                target_row_ids=descriptor["target_row_ids"],
                context_signature_hash=descriptor["context_signature_hash"],
                input_payload_hash=payload_hash,
                input_payload=payload,
                batch_custom_id=f"{run.id}:{descriptor['task_type']}:{task_id}",
                prompt_version=descriptor["prompt_version"],
                status="created",
                error=None,
                raw_response_location=None,
                raw_response_json=None,
                latency_ms=None,
                completed_at=None,
            )
            db.add(task)
            selected_table_ids.add(task.table_id)
        run.total_tables = len(selected_table_ids)
        run.total_tasks = len(tasks)
        run.llm_requests_avoided = counts["llm_requests_avoided"]
        estimate = estimate_annotations(
            db,
            dataset.source,
            model=run.requested_model,
            execution_mode=run.execution_mode,
            table_id=run.table_id,
            table_limit=run.configuration_snapshot.get("table_limit"),
        )
        run.estimated_cost = estimate["estimated_cost"]
        run.status = "ready_to_submit" if run.execution_mode == "batch" else "created"
        db.commit()
        if run.execution_mode == "batch":
            write_batch_input(db, run.id)
        return run_dict(run)
    except Exception as exc:
        run.status = "failed"
        run.error_summary = str(exc)
        run.completed_at = _now()
        db.commit()
        raise


def _cache_key(task: AnnotationTask, run: AnnotationRun) -> str:
    return _hash(
        {
            "model": run.requested_model,
            "reasoning_effort": run.reasoning_effort,
            "prompt_version": task.prompt_version,
            "payload_hash": task.input_payload_hash,
        }
    )


def _usage(body: dict[str, Any]) -> tuple[int, int, int]:
    usage = body.get("usage") or {}
    details = usage.get("input_tokens_details") or {}
    return (
        int(usage.get("input_tokens", 0) or 0),
        int(details.get("cached_tokens", 0) or 0),
        int(usage.get("output_tokens", 0) or 0),
    )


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


def _alternatives(items: Iterable[Any]) -> list[dict[str, Any]]:
    return [
        {
            "uri": item.uri,
            "text": item.label,
            "label": item.label,
            "kg_source": item.kg_source.title(),
            "model_score": item.model_score,
            "description": "Model-ranked alternative",
            "types": [],
        }
        for item in items
    ]


def _persist_cta(
    db: Session,
    run: AnnotationRun,
    task: AnnotationTask,
    parsed: CTAResponse,
    returned_model: str,
) -> int:
    if parsed.target_column_id != task.target_column_id:
        raise ValueError("CTA response target_column_id does not match its task")
    annotation_id = stable_id("annpred", run.id, task.id, task.target_column_id)
    annotation = db.get(Annotation, annotation_id)
    if not annotation:
        annotation = Annotation(
            id=annotation_id,
            annotation_run_id=run.id,
            annotation_task_id=task.id,
            table_id=task.table_id,
            target_type="column",
            row_id=None,
            cell_id=None,
            column_id=task.target_column_id,
            task_type="CTA",
            label_uri=parsed.predicted_type.uri,
            label_text=parsed.predicted_type.label,
            kg_source=parsed.predicted_type.kg_source.title(),
            model_score=parsed.model_score,
            uncertainty_category=parsed.uncertainty,
            status="proposed",
            alternatives=_alternatives(parsed.alternative_types),
            evidence={
                "items": [item.model_dump(mode="json") for item in parsed.evidence],
                "model_rationale": parsed.rationale,
                "source": "openai_responses_api",
            },
            conflicting_evidence=[
                item.model_dump(mode="json") for item in parsed.conflicting_evidence
            ],
            requires_review=parsed.requires_review,
            prompt_version=task.prompt_version,
            model_identifier=returned_model,
            annotation_version=1,
        )
        db.add(annotation)
        return 1
    return 0


def _persist_cea(
    db: Session,
    run: AnnotationRun,
    task: AnnotationTask,
    parsed: CEAResponse,
    returned_model: str,
) -> int:
    if parsed.annotation_task_id != task.id:
        raise ValueError("CEA response annotation_task_id does not match its task")
    supplied = {
        candidate["uri"]: candidate for candidate in task.input_payload.get("candidates", [])
    }
    selected = parsed.selected_candidate
    if parsed.decision == "selected":
        if selected is None or selected.uri not in supplied:
            raise ValueError("CEA response selected a URI that was not supplied")
    elif selected is not None:
        raise ValueError("Ambiguous/no-valid-candidate response must not select an entity")

    inserted = 0
    raw_value = task.input_payload.get("surface_form", "")
    for cell_id, row_id in zip(task.target_cell_ids, task.target_row_ids, strict=True):
        annotation_id = stable_id("annpred", run.id, task.id, cell_id)
        if db.get(Annotation, annotation_id):
            continue
        status = "proposed" if parsed.decision == "selected" else parsed.decision
        label_uri = selected.uri if selected else ""
        label_text = (
            selected.label
            if selected
            else "Ambiguous entity"
            if parsed.decision == "ambiguous"
            else "No valid KG candidate"
        )
        kg_source = selected.kg_source.title() if selected else "Unresolved"
        annotation = Annotation(
            id=annotation_id,
            annotation_run_id=run.id,
            annotation_task_id=task.id,
            table_id=task.table_id,
            target_type="cell",
            row_id=row_id,
            cell_id=cell_id,
            column_id=task.target_column_id,
            task_type="CEA",
            label_uri=label_uri,
            label_text=label_text,
            kg_source=kg_source,
            model_score=parsed.model_score,
            uncertainty_category=parsed.uncertainty,
            status=status,
            alternatives=_alternatives(parsed.alternative_candidates),
            evidence={
                "items": [item.model_dump(mode="json") for item in parsed.evidence],
                "model_rationale": parsed.rationale,
                "source": "openai_responses_api",
                "raw_value": raw_value,
                "normalized_value": normalize_surface(raw_value),
                "decision": parsed.decision,
                "candidate_retrieval": list(supplied.values()),
                "source_annotation_task_id": task.id,
            },
            conflicting_evidence=[
                item.model_dump(mode="json") for item in parsed.conflicting_evidence
            ],
            requires_review=parsed.requires_review or parsed.decision != "selected",
            prompt_version=task.prompt_version,
            model_identifier=returned_model,
            annotation_version=1,
        )
        db.add(annotation)
        inserted += 1
    return inserted


def persist_task_result(
    db: Session,
    task: AnnotationTask,
    *,
    parsed_json: dict[str, Any],
    raw_response: dict[str, Any],
    returned_model: str,
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: float | None = None,
) -> int:
    run = db.get(AnnotationRun, task.annotation_run_id)
    if task.status == "completed":
        return 0
    try:
        if task.task_type == "CTA":
            parsed = CTAResponse.model_validate(parsed_json)
            inserted = _persist_cta(db, run, task, parsed, returned_model)
        else:
            parsed = CEAResponse.model_validate(parsed_json)
            inserted = _persist_cea(db, run, task, parsed, returned_model)
        task.status = "completed"
        task.error = None
        task.raw_response_json = raw_response
        task.input_tokens = input_tokens
        task.cached_input_tokens = cached_input_tokens
        task.output_tokens = output_tokens
        task.latency_ms = latency_ms
        task.completed_at = _now()
        run.returned_model_identifier = returned_model
        db.commit()
        return inserted
    except (ValidationError, ValueError, TypeError, KeyError) as exc:
        db.rollback()
        task = db.get(AnnotationTask, task.id)
        task.status = "failed"
        task.error = str(exc)
        task.raw_response_json = raw_response
        task.completed_at = _now()
        db.commit()
        return 0


def refresh_run(db: Session, run_id: str, *, finalize: bool = False) -> AnnotationRun:
    run = db.get(AnnotationRun, run_id)
    tasks = list(
        db.scalars(select(AnnotationTask).where(AnnotationTask.annotation_run_id == run_id)).all()
    )
    run.total_tasks = len(tasks)
    run.completed_tasks = sum(task.status == "completed" for task in tasks)
    run.failed_tasks = sum(task.status == "failed" for task in tasks)
    run.input_tokens = sum(task.input_tokens for task in tasks)
    run.cached_input_tokens = sum(task.cached_input_tokens for task in tasks)
    run.output_tokens = sum(task.output_tokens for task in tasks)
    settings = get_settings()
    discount = 0.5 if run.execution_mode == "batch" else 1.0
    uncached_input = max(0, run.input_tokens - run.cached_input_tokens)
    run.estimated_cost = round(
        discount
        * (
            uncached_input * settings.annotation_input_price_per_million
            + run.cached_input_tokens * settings.annotation_cached_input_price_per_million
            + run.output_tokens * settings.annotation_output_price_per_million
        )
        / 1_000_000,
        6,
    )
    tables: dict[str, list[AnnotationTask]] = defaultdict(list)
    for task in tasks:
        tables[task.table_id].append(task)
    run.total_tables = len(tables)
    run.completed_tables = sum(
        all(task.status in {"completed", "failed"} for task in table_tasks)
        for table_tasks in tables.values()
    )
    if finalize:
        unresolved = sum(task.status not in {"completed", "failed"} for task in tasks)
        if run.completed_tasks == run.total_tasks and not run.failed_tasks:
            run.status = "completed"
        elif run.completed_tasks or unresolved:
            run.status = "partially_completed"
        elif run.failed_tasks:
            run.status = "failed"
        else:
            run.status = "completed"
        run.completed_at = _now()
    db.commit()
    return run


def run_sync(
    db: Session,
    run_id: str,
    *,
    client: OpenAIResponsesAnnotationClient | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    if run.execution_mode != "sync":
        raise ValueError("Run execution_mode is not sync")
    prepare_run(db, run_id)
    if not settings.openai_api_key and client is None:
        raise ValueError("OPENAI_API_KEY is not set")
    provider = client or OpenAIResponsesAnnotationClient(
        settings.openai_api_key or "",
        run.requested_model,
        run.reasoning_effort,
    )
    run.status = "in_progress"
    db.commit()
    tasks = list(
        db.scalars(
            select(AnnotationTask)
            .where(
                AnnotationTask.annotation_run_id == run.id,
                AnnotationTask.status.in_(["created", "failed"]),
            )
            .order_by(AnnotationTask.task_type.desc(), AnnotationTask.id)
        ).all()
    )
    for task in tasks:
        cache_key = _cache_key(task, run)
        cached = db.get(ModelRequestCache, cache_key)
        if cached:
            persist_task_result(
                db,
                task,
                parsed_json=cached.response_json,
                raw_response={"cache_key": cache_key},
                returned_model=cached.returned_model_identifier or run.requested_model,
                input_tokens=cached.input_tokens,
                cached_input_tokens=cached.cached_input_tokens,
                output_tokens=cached.output_tokens,
                latency_ms=0,
            )
            continue
        try:
            result = provider.execute(task.task_type, task.prompt_version, task.input_payload)
            db.add(
                ModelRequestCache(
                    cache_key=cache_key,
                    requested_model=run.requested_model,
                    returned_model_identifier=result.returned_model_identifier,
                    prompt_version=task.prompt_version,
                    input_payload_hash=task.input_payload_hash,
                    response_json=result.parsed,
                    input_tokens=result.input_tokens,
                    cached_input_tokens=result.cached_input_tokens,
                    output_tokens=result.output_tokens,
                )
            )
            db.commit()
            persist_task_result(
                db,
                task,
                parsed_json=result.parsed,
                raw_response=result.raw_response,
                returned_model=result.returned_model_identifier,
                input_tokens=result.input_tokens,
                cached_input_tokens=result.cached_input_tokens,
                output_tokens=result.output_tokens,
                latency_ms=result.latency_ms,
            )
        except Exception as exc:
            task.status = "failed"
            task.error = str(exc)
            task.completed_at = _now()
            db.commit()
    return run_dict(refresh_run(db, run.id, finalize=True))


def write_batch_input(db: Session, run_id: str) -> Path:
    run = db.get(AnnotationRun, run_id)
    tasks = db.scalars(
        select(AnnotationTask)
        .where(
            AnnotationTask.annotation_run_id == run_id,
            AnnotationTask.status.in_(["created", "failed"]),
        )
        .order_by(AnnotationTask.batch_custom_id)
    ).all()
    path = _artifact_dir(run_id) / "requests.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for task in tasks:
            line = {
                "custom_id": task.batch_custom_id,
                "method": "POST",
                "url": "/v1/responses",
                "body": OpenAIResponsesAnnotationClient.batch_body(
                    model=run.requested_model,
                    reasoning_effort=run.reasoning_effort,
                    task_type=task.task_type,
                    prompt_version=task.prompt_version,
                    payload=task.input_payload,
                ),
            }
            handle.write(json.dumps(line, separators=(",", ":")) + "\n")
    return path


def submit_batch(
    db: Session,
    run_id: str,
    *,
    confirm_submit: bool = False,
    client: Any | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    if run.batch_id:
        return run_dict(run)
    if run.execution_mode != "batch":
        raise ValueError("Run execution_mode is not batch")
    if run.status == "created":
        prepare_run(db, run.id)
    if not confirm_submit:
        raise ValueError("Batch submission requires explicit --confirm-submit")
    if not settings.openai_api_key and client is None:
        raise ValueError("OPENAI_API_KEY is not set")
    if run.total_tasks <= 0:
        raise ValueError("The batch contains no annotation tasks")
    if client is None:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    path = write_batch_input(db, run.id)
    with path.open("rb") as handle:
        uploaded = client.files.create(file=handle, purpose="batch")
    batch = client.batches.create(
        input_file_id=uploaded.id,
        endpoint="/v1/responses",
        completion_window="24h",
        metadata={"annotation_run_id": run.id},
    )
    run.batch_input_file_id = uploaded.id
    run.batch_id = batch.id
    run.status = "submitted"
    run.submitted_at = _now()
    db.commit()
    return run_dict(run)


def sync_batch_status(
    db: Session,
    run_id: str,
    *,
    client: Any | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(AnnotationRun, run_id)
    if not run or not run.batch_id:
        raise ValueError("Submitted annotation batch not found")
    if not settings.openai_api_key and client is None:
        raise ValueError("OPENAI_API_KEY is not set")
    if client is None:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
    batch = client.batches.retrieve(run.batch_id)
    status = batch.status
    run.batch_output_file_id = getattr(batch, "output_file_id", None)
    run.batch_error_file_id = getattr(batch, "error_file_id", None)
    run.status = (
        status
        if status in {"submitted", "in_progress", "failed", "cancelled"}
        else "in_progress"
        if status in {"validating", "finalizing"}
        else run.status
    )
    counts = getattr(batch, "request_counts", None)
    if counts:
        run.completed_tasks = int(getattr(counts, "completed", 0) or 0)
        run.failed_tasks = int(getattr(counts, "failed", 0) or 0)
    if status in TERMINAL_BATCH_STATUSES and status != "completed":
        run.error_summary = f"OpenAI batch ended with status {status}; partial results may exist."
    db.commit()
    return {**run_dict(run), "provider_batch_status": status}


def _batch_lines(text: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def import_batch_lines(
    db: Session,
    run_id: str,
    lines: Iterable[dict[str, Any]],
    *,
    finalize: bool = True,
) -> dict[str, Any]:
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    run.status = "importing"
    db.commit()
    tasks = {
        task.batch_custom_id: task
        for task in db.scalars(
            select(AnnotationTask).where(AnnotationTask.annotation_run_id == run.id)
        ).all()
    }
    imported = 0
    for line in lines:
        task = tasks.get(line.get("custom_id"))
        if not task or task.status == "completed":
            continue
        error = line.get("error")
        response = line.get("response") or {}
        if error or int(response.get("status_code", 0)) >= 400:
            task.status = "failed"
            task.error = json.dumps(error or response.get("body", {}))
            task.completed_at = _now()
            db.commit()
            continue
        body = response.get("body") or {}
        try:
            parsed_json = json.loads(_response_text(body))
        except (ValueError, json.JSONDecodeError) as exc:
            task.status = "failed"
            task.error = str(exc)
            task.raw_response_json = body
            task.completed_at = _now()
            db.commit()
            continue
        input_tokens, cached_tokens, output_tokens = _usage(body)
        inserted = persist_task_result(
            db,
            task,
            parsed_json=parsed_json,
            raw_response=body,
            returned_model=body.get("model", run.requested_model),
            input_tokens=input_tokens,
            cached_input_tokens=cached_tokens,
            output_tokens=output_tokens,
        )
        imported += inserted
    refreshed = refresh_run(db, run.id, finalize=finalize)
    if finalize and refreshed.status in {"completed", "partially_completed"}:
        for table_id in {
            task.table_id
            for task in db.scalars(
                select(AnnotationTask).where(AnnotationTask.annotation_run_id == run.id)
            ).all()
        }:
            event_id = stable_id("prov", table_id, run.id, "annotations-imported")
            if not db.get(ProvenanceEvent, event_id):
                db.add(
                    ProvenanceEvent(
                        id=event_id,
                        table_id=table_id,
                        event_type="annotations_generated",
                        actor="openai",
                        input_modality=run.execution_mode,
                        before_state=None,
                        after_state={"annotation_run_id": run.id},
                        correction_id=None,
                        propagation_id=None,
                        strategy_version=None,
                        latency_ms=None,
                        metadata_json={
                            "requested_model": run.requested_model,
                            "returned_model": run.returned_model_identifier,
                            "prompt_version": run.prompt_version,
                        },
                    )
                )
        db.commit()
    return {**run_dict(refreshed), "annotations_imported": imported}


def import_batch_results(
    db: Session,
    run_id: str,
    *,
    results_path: Path | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    if results_path:
        text = results_path.read_text(encoding="utf-8")
    else:
        sync_batch_status(db, run.id, client=client)
        if not run.batch_output_file_id:
            raise ValueError("The batch does not have an output file yet")
        if not settings.openai_api_key and client is None:
            raise ValueError("OPENAI_API_KEY is not set")
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key, max_retries=2)
        content = client.files.content(run.batch_output_file_id)
        raw = getattr(content, "content", None)
        text = raw.decode() if isinstance(raw, bytes) else getattr(content, "text", str(content))
        path = _artifact_dir(run.id) / "results.jsonl"
        path.write_text(text, encoding="utf-8")
    return import_batch_lines(db, run.id, _batch_lines(text), finalize=True)


def retry_failed_tasks(db: Session, run_id: str) -> dict[str, Any]:
    run = db.get(AnnotationRun, run_id)
    if not run:
        raise ValueError("Annotation run not found")
    failed = db.scalars(
        select(AnnotationTask).where(
            AnnotationTask.annotation_run_id == run.id,
            AnnotationTask.status == "failed",
        )
    ).all()
    for task in failed:
        task.status = "created"
        task.error = None
        task.completed_at = None
        task.retry_count += 1
    run.status = "ready_to_submit" if run.execution_mode == "batch" else "created"
    run.completed_at = None
    db.commit()
    if run.execution_mode == "batch":
        run.batch_id = None
        run.batch_input_file_id = None
        run.batch_output_file_id = None
        run.batch_error_file_id = None
        db.commit()
        write_batch_input(db, run.id)
    return run_dict(run)


def run_dict(run: AnnotationRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "dataset_id": run.dataset_id,
        "table_id": run.table_id,
        "provider": run.provider,
        "requested_model": run.requested_model,
        "returned_model_identifier": run.returned_model_identifier,
        "execution_mode": run.execution_mode,
        "batch_id": run.batch_id,
        "prompt_version": run.prompt_version,
        "reasoning_effort": run.reasoning_effort,
        "status": run.status,
        "total_tables": run.total_tables,
        "completed_tables": run.completed_tables,
        "total_tasks": run.total_tasks,
        "completed_tasks": run.completed_tasks,
        "failed_tasks": run.failed_tasks,
        "input_tokens": run.input_tokens,
        "cached_input_tokens": run.cached_input_tokens,
        "output_tokens": run.output_tokens,
        "estimated_cost": run.estimated_cost,
        "llm_requests_avoided": run.llm_requests_avoided,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "submitted_at": run.submitted_at.isoformat() if run.submitted_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "error_summary": run.error_summary,
        "configuration_snapshot": run.configuration_snapshot,
    }


def task_dict(task: AnnotationTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "annotation_run_id": task.annotation_run_id,
        "table_id": task.table_id,
        "task_type": task.task_type,
        "target_column_id": task.target_column_id,
        "target_cell_ids": task.target_cell_ids,
        "target_row_ids": task.target_row_ids,
        "status": task.status,
        "retry_count": task.retry_count,
        "error": task.error,
        "prompt_version": task.prompt_version,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
