from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AnnotationCaseRecord, ProvisionalPattern, RepairOpportunity, RiskRegion
from app.real_data.discovery import MAMMO_QUEUE_CANDIDATE_LIMIT, ensure_real_regions
from app.real_data.review_evidence import _review_evidence

OPPORTUNITY_VERSION = "cea-review-task-v6"
REVIEW_TYPES = {
    "Ambiguous Entity",
    "Conflicting Recurring Link",
    "Missing Candidate / NIL",
}


def _ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 3) if denominator else 0.0


def _definition(
    region: RiskRegion,
    cases: list[AnnotationCaseRecord],
) -> tuple[str, str, str, str]:
    situation = str((region.metadata_json or {}).get("review_situation", region.name))
    surface = str((region.metadata_json or {}).get("surface_value") or "the selected mention")
    if situation == "Conflicting Recurring Link":
        return (
            situation,
            f"“{surface}” has different entity links across recurring table occurrences.",
            "Select the intended entity for one case before teaching where that correction applies.",
            "Inspect the contextual groups, resolve one occurrence, then identify exceptions.",
        )
    if situation == "Ambiguous Entity":
        return (
            situation,
            f"“{surface}” has multiple plausible entity interpretations.",
            "Select the intended entity using the source-table context.",
            "Choose the entity intended by the selected cell and its table context.",
        )
    if situation == "Missing Candidate / NIL":
        return (
            situation,
            f"“{surface}” may require another entity candidate or a NIL decision.",
            "Search for another entity, select NIL, or defer the case.",
            "Resolve the selected cell with search, NIL, or Defer.",
        )
    annotation_types = {
        str((case.dataset_metadata or {}).get("annotation_type", "CEA")).upper() for case in cases
    }
    category = str((region.metadata_json or {}).get("review_region_category", region.name))
    secondary = set((region.metadata_json or {}).get("secondary_categories", []))
    sparse_candidates = sum(not (case.candidate_entities or []) for case in cases) >= len(cases) / 2

    if annotation_types & {"CTA", "CPA"}:
        return (
            "Type/property inconsistency",
            "Related type or property annotations vary across otherwise comparable schema context.",
            "Reconsider related type/property annotations using shared schema context.",
            "Determine where schema-aware type/property reconsideration should apply.",
        )
    if sparse_candidates:
        return (
            "Missing Candidate / NIL",
            f"“{surface}” may require another entity candidate or a NIL decision.",
            "Search for another entity, select NIL, or defer the case.",
            "Resolve the selected cell with search, NIL, or Defer.",
        )
    if category == "Inconsistent Recurrence" or "Inconsistent Recurrence" in secondary:
        return (
            "Conflicting Recurring Link",
            f"“{surface}” has different entity links across recurring table occurrences.",
            "Select the intended entity for one case before teaching where that correction applies.",
            "Inspect the contextual groups, resolve one occurrence, then identify exceptions.",
        )
    return (
        "Ambiguous Entity",
        f"“{surface}” has multiple plausible entity interpretations.",
        "Select the intended entity using the source-table context.",
        "Choose the entity intended by the selected cell and its table context.",
    )


def build_repair_opportunity(db: Session, region: RiskRegion) -> RepairOpportunity:
    cases = [db.get(AnnotationCaseRecord, case_id) for case_id in region.case_ids]
    resolved_cases = [case for case in cases if case is not None]
    patterns = list(
        db.scalars(
            select(ProvisionalPattern)
            .where(ProvisionalPattern.region_id == region.id)
            .order_by(ProvisionalPattern.id)
        ).all()
    )
    title, problem, action, prompt = _definition(region, resolved_cases)
    total = len(resolved_cases)
    contextual = sum(
        bool((case.row_context or {}).get("values"))
        and bool((case.table_context or {}).get("headers"))
        for case in resolved_cases
    )
    predictions = sum(bool(case.current_prediction) for case in resolved_cases)
    candidates = sum(bool(case.candidate_entities) for case in resolved_cases)
    table_ids = sorted({case.table_identifier for case in resolved_cases})
    current_entities = {
        str(
            (case.current_prediction or {}).get("uri")
            or (case.current_prediction or {}).get("entity_id")
            or ""
        )
        for case in resolved_cases
        if case.current_prediction
        and str(
            (case.current_prediction or {}).get("uri")
            or (case.current_prediction or {}).get("entity_id")
            or ""
        )
        not in {"", "NIL"}
    }
    candidate_entities = {
        str(candidate.get("uri") or candidate.get("entity_id") or "")
        for case in resolved_cases
        for candidate in (case.candidate_entities or [])
        if candidate.get("uri") or candidate.get("entity_id")
    }
    reasons: list[str] = []
    if total < 2:
        reasons.append("Multiple related real cases are required.")
    if _ratio(contextual, total) < 0.8:
        reasons.append("Sufficient row and table context is not available.")
    concrete_surface = str((region.metadata_json or {}).get("surface_value") or "").strip()
    # For a concrete Missing Candidate / NIL task, absence of stored prediction/candidate evidence
    # is the phenomenon the reviewer can resolve through Search, NIL, or Defer. It is only a blocker
    # when the region lacks a concrete mention, or when another review type claims evidence that is
    # not actually available.
    if (
        predictions == 0
        and candidates == 0
        and (title != "Missing Candidate / NIL" or not concrete_surface)
    ):
        reasons.append("Current prediction and candidate evidence are both unavailable.")
    if len(patterns) < 2:
        reasons.append("No contextual contrast is available for teaching action scope.")
    if title == "Conflicting Recurring Link" and (len(table_ids) < 2 or len(current_entities) < 2):
        reasons.append(
            "Recurring-link review requires multiple tables and different current entity links."
        )
    if title == "Ambiguous Entity" and len(candidate_entities) < 2:
        reasons.append("Ambiguity review requires at least two available entity candidates.")
    readiness = "not_repair_ready" if reasons else "repair_ready"
    timestamp = datetime.now(UTC)
    opportunity_id = (
        "opportunity:"
        + hashlib.sha256(f"{region.id}:{OPPORTUNITY_VERSION}".encode()).hexdigest()[:24]
    )
    return RepairOpportunity(
        id=opportunity_id,
        source_risk_region_id=region.id,
        dataset_id=region.dataset_id,
        title=title,
        problem_statement=problem,
        proposed_repair_action=action,
        assessment_prompt=prompt,
        readiness=readiness,
        readiness_reasons=reasons,
        evidence_summary={
            "case_count": total,
            "pattern_count": len(patterns),
            "context_coverage": _ratio(contextual, total),
            "prediction_coverage": _ratio(predictions, total),
            "candidate_coverage": _ratio(candidates, total),
            "label_blind": True,
            "ground_truth_used": False,
        },
        metadata_json={
            "opportunity_version": OPPORTUNITY_VERSION,
            "source_review_category": (region.metadata_json or {}).get(
                "review_region_category", region.name
            ),
            "source_detail": (region.metadata_json or {}).get("source_detail"),
            "surface_value": (region.metadata_json or {}).get("surface_value"),
            "review_situation": (region.metadata_json or {}).get("review_situation"),
            "why_surfaced": (region.metadata_json or {}).get("why_surfaced"),
            "priority_components": (region.metadata_json or {}).get("priority_components", {}),
            "priority_weights": (region.metadata_json or {}).get("priority_weights", {}),
            "authorizes_repair": False,
        },
        created_at=timestamp,
        updated_at=timestamp,
    )


def ensure_repair_opportunities(db: Session, dataset_key: str) -> list[RepairOpportunity]:
    regions = ensure_real_regions(db, dataset_key)
    result: list[RepairOpportunity] = []
    for region in regions:
        opportunity_id = (
            "opportunity:"
            + hashlib.sha256(f"{region.id}:{OPPORTUNITY_VERSION}".encode()).hexdigest()[:24]
        )
        opportunity = db.get(RepairOpportunity, opportunity_id)
        if not opportunity:
            opportunity = build_repair_opportunity(db, region)
            db.add(opportunity)
            db.commit()
        result.append(opportunity)
    return result


def opportunity_dict(db: Session, opportunity: RepairOpportunity) -> dict[str, Any]:
    region = db.get(RiskRegion, opportunity.source_risk_region_id)
    if not region:
        raise RuntimeError(f"Repair opportunity {opportunity.id} has no source region")
    cases = [db.get(AnnotationCaseRecord, case_id) for case_id in region.case_ids]
    resolved_cases = [case for case in cases if case]
    pattern_count = len(
        list(
            db.scalars(
                select(ProvisionalPattern).where(ProvisionalPattern.region_id == region.id)
            ).all()
        )
    )
    metadata = opportunity.metadata_json or {}
    review_type = str(metadata.get("review_situation") or opportunity.title)
    if review_type not in REVIEW_TYPES:
        review_type = "Ambiguous Entity"
    surface_mention = str(
        metadata.get("surface_value") or metadata.get("surface_mention") or "Unresolved mention"
    )
    region_table_ids = sorted({case.table_identifier for case in resolved_cases})
    task_case_ids = list(
        dict.fromkeys((region.metadata_json or {}).get("occurrence_case_ids") or region.case_ids)
    )
    # Related context cases can include other mentions. Queue evidence must describe only the
    # same occurrence population as occurrence_count, including explicitly unavailable records.
    occurrence_cases = list(
        db.scalars(
            select(AnnotationCaseRecord).where(AnnotationCaseRecord.id.in_(task_case_ids))
        ).all()
    )
    table_ids = list((region.metadata_json or {}).get("occurrence_table_ids") or region_table_ids)
    priority_score = float((region.risk_signals or {}).get("review_priority", 0))
    why_surfaced = str(metadata.get("why_surfaced") or opportunity.problem_statement)
    priority_components = {
        str(name): float(value)
        for name, value in dict(metadata.get("priority_components") or {}).items()
    }
    return {
        "id": opportunity.id,
        "source_risk_region_id": opportunity.source_risk_region_id,
        "dataset_id": opportunity.dataset_id,
        "title": opportunity.title,
        "problem_statement": opportunity.problem_statement,
        "proposed_repair_action": opportunity.proposed_repair_action,
        "assessment_prompt": opportunity.assessment_prompt,
        "readiness": opportunity.readiness,
        "readiness_reasons": opportunity.readiness_reasons or [],
        "evidence_summary": opportunity.evidence_summary or {},
        "review_evidence": _review_evidence(
            occurrence_cases,
            len(task_case_ids),
            candidate_limit=MAMMO_QUEUE_CANDIDATE_LIMIT
            if (region.metadata_json or {}).get("dataset_key") == "mammotab25"
            else None,
        ),
        "metadata": metadata,
        "case_count": len(region.case_ids),
        "table_count": len(table_ids),
        "annotation_types": sorted(
            {
                str((case.dataset_metadata or {}).get("annotation_type", "CEA"))
                for case in resolved_cases
            }
        ),
        "pattern_count": pattern_count,
        "review_priority": priority_score,
        "review_task_id": opportunity.id,
        "surface_mention": surface_mention,
        "review_type": review_type,
        "case_ids": task_case_ids,
        "table_ids": table_ids,
        "occurrence_count": len(task_case_ids),
        "context_group_count": pattern_count,
        "priority_score": priority_score,
        "priority_components": priority_components,
        "why_surfaced": why_surfaced,
        "created_at": opportunity.created_at.isoformat(),
        "updated_at": opportunity.updated_at.isoformat(),
    }


def opportunity_summaries(db: Session, dataset_key: str) -> list[dict[str, Any]]:
    rows = [opportunity_dict(db, item) for item in ensure_repair_opportunities(db, dataset_key)]
    return sorted(
        rows,
        key=lambda item: (
            item["readiness"] != "repair_ready",
            -item["review_priority"],
            item["id"],
        ),
    )
