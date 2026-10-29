"""Lightweight discovery; opening a task materializes its full, unfiltered context."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnnotationCaseRecord, RepairOpportunity, RiskRegion
from app.real_data.discovery import (
    REAL_REGION_BUILD_LOCK,
    _create_real_region,
    _ensure_real_regions_unlocked,
    _mammo_definition,
    _mammo_specs,
    _select_mammo_review_specs,
    real_region_cache,
)
from app.real_data.opportunities import (
    OPPORTUNITY_VERSION,
    build_repair_opportunity,
    opportunity_dict,
    opportunity_summaries,
)


def _region_id(prefix: str, source_key: str) -> str:
    return prefix + hashlib.sha1(source_key.encode(), usedforsecurity=False).hexdigest()[:14]


def _task_id(region_id: str) -> str:
    return (
        "opportunity:"
        + hashlib.sha256(f"{region_id}:{OPPORTUNITY_VERSION}".encode()).hexdigest()[:24]
    )


def exploration_summaries(db: Session, key: str) -> dict[str, Any]:
    _, _, prefix = real_region_cache(db, key)
    if key != "mammotab25":
        summaries = opportunity_summaries(db, key)
        case_ids = {case_id for task in summaries for case_id in task["case_ids"]}
        records = {case.id: case for case in db.scalars(select(AnnotationCaseRecord).where(AnnotationCaseRecord.id.in_(case_ids)))} if case_ids else {}
        return {
            "scope": "available_tasks",
            "scope_description": "Available review tasks; this dataset adapter does not expose a larger discovery pool.",
            "tasks": [
                {
                    name: task[name]
                    for name in (
                        "source_risk_region_id",
                        "review_task_id",
                        "surface_mention",
                        "review_type",
                        "occurrence_count",
                        "table_count",
                        "priority_score",
                        "priority_components",
                        "why_surfaced",
                        "review_evidence",
                        "readiness",
                    )
                } | {"context_preview": _context_preview([records[case_id] for case_id in task["case_ids"] if case_id in records])}
                for task in summaries
            ],
        }
    # No source-row reads, clustering, region inserts, provider calls, or gold labels here.
    tasks = []
    for spec in _mammo_specs(db, curated=False):
        region_id = _region_id(prefix, spec["group_id"])
        tasks.append(
            {
                "source_risk_region_id": region_id,
                "review_task_id": _task_id(region_id),
                "surface_mention": spec["raw_mention"],
                "review_type": spec["review_situation"],
                "occurrence_count": len(spec["member_target_ids"]),
                "table_count": len(spec["member_table_ids"]),
                "priority_score": spec["priority_score"],
                "priority_components": spec["priority_components"],
                "why_surfaced": spec["why_surfaced"],
                "review_evidence": spec["review_evidence"],
                "readiness": "not_assessed",
            }
        )
    return {
        "scope": "eligible_mentions",
        "scope_description": "Eligible recurring mentions before the curated category cap. Context and repair readiness are checked when opened.",
        "tasks": tasks,
    }


def _context_preview(cases: list[AnnotationCaseRecord]) -> list[dict[str, Any]]:
    """Small observed header summary for the unopened task; never predicts or ranks repairs."""
    groups: dict[str, dict[str, Any]] = {}
    for case in cases:
        headers = (case.table_context or {}).get("headers") or []
        column = case.column_index
        label = str(headers[column] or "").strip() if column < len(headers) else ""
        if not label or label.lower() == f"col{column}" or label.lower() == f"column {column}":
            label = "Header unavailable"
        group = groups.setdefault(label, {"label": label, "count": 0, "links": set()})
        group["count"] += 1
        prediction = case.current_prediction or {}
        group["links"].add(str(prediction.get("uri") or prediction.get("entity_id") or "NIL"))
    return [
        {"label": group["label"], "count": group["count"], "link_count": len(group["links"])}
        for group in sorted(groups.values(), key=lambda value: (-value["count"], value["label"]))[:3]
    ]


def open_exploration_task(db: Session, key: str, region_id: str) -> dict[str, Any]:
    summary, cache_key, prefix = real_region_cache(db, key)
    if key != "mammotab25":
        task = next(
            (
                task
                for task in opportunity_summaries(db, key)
                if task["source_risk_region_id"] == region_id
            ),
            None,
        )
        if task is None:
            raise ValueError("Review task is not in this dataset's exploration pool")
        return task
    specs = _mammo_specs(db, curated=False)
    spec = next((spec for spec in specs if _region_id(prefix, spec["group_id"]) == region_id), None)
    if spec is None:
        raise ValueError("Review task is not in this dataset's exploration pool")
    curated = {spec["group_id"] for spec in _select_mammo_review_specs(specs)}
    # Use the same creation lock as Recommended to avoid duplicate canonical regions.
    with REAL_REGION_BUILD_LOCK:
        # Opening a curated bookmark before the queue loads must not leave a partial shortlist.
        if spec["group_id"] in curated:
            _ensure_real_regions_unlocked(db, key)
        region = db.get(RiskRegion, region_id)
        if region is None:
            definition = _mammo_definition(db, spec)
            definition[-1]["explore_only"] = spec["group_id"] not in curated
            region = _create_real_region(db, key, summary, cache_key, prefix, definition)
        if region is None:
            raise ValueError("Source context is unavailable for this review task")
        opportunity = db.get(RepairOpportunity, _task_id(region.id))
        if opportunity is None:
            opportunity = build_repair_opportunity(db, region)
            db.add(opportunity)
            db.commit()
        return opportunity_dict(db, opportunity)
