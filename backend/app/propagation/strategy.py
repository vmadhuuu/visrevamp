from __future__ import annotations

import time
import uuid
from collections import Counter
from difflib import SequenceMatcher
from typing import Any

import pyarrow.parquet as pq
import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Annotation,
    CorrectionEvent,
    ExceptionRule,
    PropagationCandidate,
    PropagationRun,
    ProvenanceEvent,
    SemanticTable,
)
from app.schemas import CorrectionPreviewRequest

STRATEGY = "hybrid_evidence_v1"
VERSION = "1.0.0"


def load_config() -> dict[str, Any]:
    path = get_settings().propagation_config
    if not path.exists():
        path = __import__("pathlib").Path(__file__).parent / "config/hybrid_evidence_v1.yaml"
    return yaml.safe_load(path.read_text())


def normalized_weighted_score(
    feature_values: dict[str, float | None],
    weights: dict[str, float],
    penalties: float = 0.0,
) -> tuple[float, dict[str, float], list[str]]:
    available = {name: value for name, value in feature_values.items() if value is not None}
    missing = [name for name, value in feature_values.items() if value is None]
    denominator = sum(weights[name] for name in available if name in weights)
    contributions = {
        name: weights[name] * float(value) / denominator
        for name, value in available.items()
        if name in weights and denominator
    }
    score = max(0.0, min(1.0, sum(contributions.values()) - penalties))
    return score, contributions, missing


def context_similarity(a: dict[str, Any], b: dict[str, Any], ignored: set[str]) -> float:
    left = {str(v).casefold() for k, v in a.items() if k not in ignored and v not in (None, "")}
    right = {str(v).casefold() for k, v in b.items() if k not in ignored and v not in (None, "")}
    return len(left & right) / len(left | right) if left | right else 0.0


def _evidence(kind: str, label: str, value: float) -> dict[str, Any]:
    return {"type": kind, "label": label, "strength": round(value, 3)}


class HybridEvidenceStrategy:
    name = STRATEGY
    version = VERSION

    def preview(self, db: Session, request: CorrectionPreviewRequest) -> PropagationRun:
        start = time.perf_counter()
        target = db.get(Annotation, request.target_annotation_id)
        if not target:
            raise ValueError("Target annotation does not exist")
        table = db.get(SemanticTable, target.table_id)
        if not table or table.current_version != request.table_version:
            raise RuntimeError("stale_table_version")
        rows = pq.read_table(table.parquet_path).to_pylist()
        rows_by_id = {row["__row_id"]: row for row in rows}
        generation_start = time.perf_counter()
        query = select(Annotation).where(Annotation.table_id == table.id)
        if target.task_type == "CEA":
            query = query.where(
                Annotation.task_type == "CEA", Annotation.column_id == target.column_id
            )
        else:
            query = query.where(
                Annotation.task_type == "CEA", Annotation.column_id == target.column_id
            )
        annotations = list(db.scalars(query).all())[: get_settings().max_propagation_candidates]
        if target.task_type == "CTA":
            annotations.insert(0, target)
        generation_ms = (time.perf_counter() - generation_start) * 1000
        correction_id, run_id = f"cor_{uuid.uuid4().hex}", f"run_{uuid.uuid4().hex}"
        previous = {"uri": target.label_uri, "text": target.label_text, "status": target.status}
        db.add(
            CorrectionEvent(
                id=correction_id,
                session_id=request.session_id,
                table_id=table.id,
                table_version_before=table.current_version,
                target_annotation_id=target.id,
                previous_annotation=previous,
                corrected_annotation=request.proposed_label.model_dump(),
                modality=request.modality,
                scope=request.scope.model_dump(),
            )
        )
        cfg = load_config()
        target_row = rows_by_id.get(target.row_id or "", {})
        entity_type = _label_type(request.proposed_label.text)
        candidates: list[PropagationCandidate] = []
        scoring_start = time.perf_counter()
        exceptions = {
            item.target_annotation_id
            for item in db.scalars(
                select(ExceptionRule).where(
                    ExceptionRule.table_id == table.id, ExceptionRule.active
                )
            ).all()
        }
        for ann in annotations:
            row = rows_by_id.get(ann.row_id or "", {})
            raw = str(row.get(_column_name(db, ann.column_id), ann.evidence.get("raw_value", "")))
            target_raw = str(
                target_row.get(
                    _column_name(db, target.column_id), target.evidence.get("raw_value", "")
                )
            )
            value_similarity = SequenceMatcher(None, raw.casefold(), target_raw.casefold()).ratio()
            row_similarity = context_similarity(
                row, target_row, {"__row_id", _column_name(db, ann.column_id)}
            )
            alt_uris = {item.get("uri") for item in ann.alternatives}
            candidate_overlap = 1.0 if request.proposed_label.uri in alt_uris else 0.0
            current_type = _label_type(ann.label_text)
            type_compatibility = (
                1.0 if current_type == entity_type or current_type == "unknown" else 0.0
            )
            features: dict[str, float | None] = {
                "value_match": value_similarity,
                "row_context_similarity": row_similarity,
                "same_column": 1.0,
                "candidate_overlap": candidate_overlap if ann.alternatives else None,
                "type_compatibility": type_compatibility,
                "prior_repair": None,
            }
            penalties = 0.0
            conflicts = []
            hard_reason = None
            if row_similarity < 0.2 and ann.id != target.id:
                penalties += cfg["penalties"]["row_context_conflict"]
                conflicts.append(
                    _evidence(
                        "row_context_conflict",
                        "Neighboring fields indicate a different context",
                        1 - row_similarity,
                    )
                )
            if ann.id in exceptions:
                hard_reason = "active_user_exception"
                conflicts.append(
                    _evidence("user_exception", "Previously marked as an exception", 1)
                )
            if (
                ann.status in {"accepted", "corrected"}
                and ann.label_uri != request.proposed_label.uri
            ):
                hard_reason = "protected_accepted_annotation"
                conflicts.append(
                    _evidence("accepted_conflict", "A protected accepted annotation differs", 1)
                )
            if target.task_type == "CTA" and type_compatibility == 0:
                conflicts.append(
                    _evidence(
                        "type_incompatibility",
                        "Current CEA conflicts with corrected column type",
                        1,
                    )
                )
                penalties += 0.22
            score, contributions, missing = normalized_weighted_score(
                features, cfg["weights"], penalties
            )
            if ann.id == target.id:
                score = 1.0
            if hard_reason:
                category = "excluded"
            elif score >= cfg["thresholds"]["recommended"] and not conflicts:
                category = "recommended"
            elif score >= cfg["thresholds"]["review"] or conflicts:
                category = "review"
            else:
                category = "excluded"
            support = []
            if value_similarity >= 0.85:
                support.append(
                    _evidence(
                        "value_match", "Same or closely matching normalized value", value_similarity
                    )
                )
            if row_similarity >= 0.4:
                support.append(
                    _evidence("row_context", "Similar neighboring fields", row_similarity)
                )
            support.append(_evidence("same_column", "Same semantic column", 1))
            if candidate_overlap:
                support.append(
                    _evidence("candidate_overlap", "Corrected entity appears in candidate set", 1)
                )
            explanation = _explain(category, support, conflicts, hard_reason)
            candidates.append(
                PropagationCandidate(
                    id=f"pc_{uuid.uuid4().hex}",
                    run_id=run_id,
                    target_annotation_id=ann.id,
                    raw_value=raw,
                    row_context={k: v for k, v in row.items() if k != "__row_id"},
                    current_label={"uri": ann.label_uri, "text": ann.label_text},
                    proposed_label=request.proposed_label.model_dump(),
                    propagation_score=round(score, 4),
                    category=category,
                    supporting_evidence=support,
                    conflicting_evidence=conflicts,
                    missing_evidence=missing,
                    contributions={k: round(v, 4) for k, v in contributions.items()},
                    explanation=explanation,
                    hard_exclusion_reason=hard_reason,
                    representative_group_id=_group(category, support, conflicts),
                    user_decision="accept" if ann.id == target.id else "pending",
                )
            )
        # CEA corrections can raise an inspectable CTA review suggestion; it never applies silently.
        if target.task_type == "CEA":
            cta = db.scalar(
                select(Annotation).where(
                    Annotation.column_id == target.column_id, Annotation.task_type == "CTA"
                )
            )
            if cta and _label_type(cta.label_text) != entity_type:
                candidates.append(
                    PropagationCandidate(
                        id=f"pc_{uuid.uuid4().hex}",
                        run_id=run_id,
                        target_annotation_id=cta.id,
                        raw_value=f"Column: {_column_name(db, target.column_id)}",
                        row_context={"suggestion": "Review column type; no automatic CTA update"},
                        current_label={"uri": cta.label_uri, "text": cta.label_text},
                        proposed_label={
                            "uri": cta.label_uri,
                            "text": cta.label_text,
                            "kg_source": "Wikidata",
                        },
                        propagation_score=0.52,
                        category="review",
                        supporting_evidence=[
                            _evidence("cea_supports_cta", "Corrected CEA adds type evidence", 0.7)
                        ],
                        conflicting_evidence=[],
                        missing_evidence=["accepted_cea_majority"],
                        contributions={"type_compatibility": 0.52},
                        explanation="The corrected cell adds evidence that the current column type may need review; it will not be changed automatically.",
                        hard_exclusion_reason=None,
                        representative_group_id="column-type-review",
                        user_decision="reject",
                    )
                )
        scoring_ms = (time.perf_counter() - scoring_start) * 1000
        counts = dict(Counter(item.category for item in candidates))
        run = PropagationRun(
            id=run_id,
            correction_id=correction_id,
            strategy_name=self.name,
            strategy_version=self.version,
            table_id=table.id,
            table_version=table.current_version,
            candidate_counts={k: counts.get(k, 0) for k in ("recommended", "review", "excluded")},
            latency_metrics={
                "candidate_generation_ms": round(generation_ms, 3),
                "scoring_ms": round(scoring_ms, 3),
                "total_ms": round((time.perf_counter() - start) * 1000, 3),
            },
            truncated=len(annotations) >= get_settings().max_propagation_candidates,
        )
        db.add(run)
        db.add_all(candidates)
        db.add(
            ProvenanceEvent(
                id=f"prov_{uuid.uuid4().hex}",
                table_id=table.id,
                event_type="propagation_preview_generated",
                actor=request.session_id,
                input_modality=request.modality,
                before_state=previous,
                after_state=request.proposed_label.model_dump(),
                correction_id=correction_id,
                propagation_id=run_id,
                strategy_version=self.version,
                latency_ms=run.latency_metrics["total_ms"],
                metadata_json={"counts": run.candidate_counts},
            )
        )
        db.commit()
        return run


def _column_name(db: Session, column_id: str) -> str:
    from app.db.models import SemanticColumn

    column = db.get(SemanticColumn, column_id)
    return column.source_name if column else ""


def _label_type(label: str) -> str:
    value = label.casefold()
    if any(word in value for word in ("company", "motor", "organization", "maker")):
        return "organization"
    if any(word in value for word in ("city", "place", "location")):
        return "place"
    if "newspaper" in value:
        return "creative_work"
    if "planet" in value:
        return "celestial"
    return "unknown"


def _group(category: str, support: list[dict[str, Any]], conflicts: list[dict[str, Any]]) -> str:
    if any(item["type"] == "user_exception" for item in conflicts):
        return "user-marked-exception"
    if conflicts:
        return "same-value-conflicting-context"
    if any(item["type"] == "value_match" for item in support):
        return "same-value-same-context"
    return f"{category}-related"


def _explain(
    category: str,
    support: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    hard_reason: str | None,
) -> str:
    if hard_reason == "active_user_exception":
        return "Excluded because this record was previously marked as an exception."
    if hard_reason == "protected_accepted_annotation":
        return "Excluded because a protected accepted annotation conflicts with the proposal."
    if conflicts:
        return (
            "Requires review because matching evidence exists, but row or type context conflicts."
        )
    labels = [item["label"] for item in support[:3]]
    return f"{category.title()}: " + ", ".join(labels).lower() + "."
