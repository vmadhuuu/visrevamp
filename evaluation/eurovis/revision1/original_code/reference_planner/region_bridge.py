"""Open a reference-planner case in the existing review workspace as an ordinary risk region.

Each occurrence becomes one `AnnotationCase` laid out by its source container (sources.py): a
table cell keeps its real table (rows, headers, caption, coordinates); a text mention becomes a
row of its document's "table" of mentions in reading order (Before / Mention / After). The
entity-correction workflow (Views 1-4, Keep / Replace / NIL, saved repair boundaries) then works
unchanged. Reference decisions stay in their own ledger; this module writes only the review
population (dataset, region, cases) and never a repair boundary or a decision.

Terminology (TECHNICAL_DESIGN.md, "What current means"): `current_predicted_entity` carries the
case's working annotation, from the `working_reference` source, which may be a human reference or
an AI prediction source; `dataset_metadata.working_annotation_source` says which. Other
predictions and references appear as candidates with their sources in `evidence.sources`.

Each dataset's workspace identity (dataset id, name, what a document is, licence note) comes from
its manifest (fixtures/datasets/*.json), not from this module.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AnnotationCaseRecord, Dataset, RepairBoundary, RiskRegion
from app.repair_boundaries.service import BoundaryConflictError, _case_payload, create_risk_region
from app.schemas import AnnotationCase

from .cases import dataset_manifest
from .schemas import Case, Occurrence
from .sources import candidates, container, entity, prediction_sources

PREFIX = "reference-plan:"  # annotation and table ids; also marks cases the Enquiry Lens must not send out


class BridgeDriftError(ValueError):
    """The stored region was built from different fixture content."""


def region_id(case_id: str) -> str:
    return f"reference-plan-{case_id}"


def _manifest(case: Case) -> dict[str, Any]:
    return dataset_manifest(case.id) or {"id": "cases", "name": "Reference-planner cases"}


def workspace_dataset_id(case: Case) -> str:
    """The workspace dataset a case's region belongs to; a manifest may pin it (AIDA keeps the id
    its regions were created with)."""
    manifest = _manifest(case)
    return manifest.get("workspace_dataset_id") or f"reference-planner-{manifest['id']}"


def _source_name(case: Case, source: str) -> str:
    versions = _manifest(case).get("annotation_versions", [])
    return next((v["label"] for v in versions if v.get("source") == source), source)


def case_digest(case: Case) -> str:
    return hashlib.sha256(case.model_dump_json().encode()).hexdigest()[:16]


def working_source(case: Case) -> str:
    """`prediction:<source>` when the label under repair is an AI run's output, else `reference:<name>`."""
    kind = "prediction" if case.working_reference in prediction_sources(case) else "reference"
    return f"{kind}:{case.working_reference}"


def working_label(case: Case) -> str:
    name = _source_name(case, case.working_reference)
    return f"Working (AI: {name})" if working_source(case).startswith("prediction:") else f"Working ({name})"


def _reading_order(occurrence: Occurrence) -> tuple[int, str]:
    """A mention's position in its document (ids end in their index), then its id."""
    tail = occurrence.id.rsplit(":", 1)[-1]
    return (int(tail) if tail.isdigit() else 0, occurrence.id)


def annotation_cases(case: Case) -> list[AnnotationCase]:
    dataset_id = workspace_dataset_id(case)
    source = container(case)
    document_source = _manifest(case).get("document_source", f"source {source.unit}; one row per mention")
    by_document: dict[str, list[Occurrence]] = {}
    for occurrence in case.occurrences:
        by_document.setdefault(occurrence.document_id, []).append(occurrence)
    for items in by_document.values():
        items.sort(key=_reading_order)
    out = []
    for occurrence in case.occurrences:
        native = source.native(occurrence, by_document[occurrence.document_id])
        current = case.current(occurrence)
        disputing = sorted({name for name, label in occurrence.references.items() if label.key() != current.key()}
                           | {p.source for p in occurrence.predictions if p.label.key() != current.key()})
        out.append(AnnotationCase(
            annotation_id=f"{PREFIX}{occurrence.id}",
            dataset_id=dataset_id,
            table_id=f"{PREFIX}{occurrence.document_id}",
            row_index=native["row_index"],
            column_index=native["column_index"],
            surface_value=occurrence.surface,
            current_predicted_entity=entity(current),
            candidate_entities=candidates(case, occurrence),
            row_context=native["row_context"],
            column_context=native["column_context"],
            table_context={**native["table_context"], "source": document_source},
            risk_signals={"reference_disagreement": bool(disputing), "disputing_sources": disputing},
            review_status="flagged" if disputing else "unreviewed",
            dataset_metadata={
                "task": _manifest(case).get("task", "entity linking in text"),
                "reference_plan_case": case.id,
                "occurrence_id": occurrence.id,
                "medium": case.medium,
                "working_annotation_source": working_source(case),
                "working_annotation_label": working_label(case),
                "split": occurrence.features.get("split", ""),
            },
        ))
    return out


def _ensure_dataset(db: Session, case: Case) -> None:
    dataset_id = workspace_dataset_id(case)
    if db.get(Dataset, dataset_id):
        return
    manifest = _manifest(case)
    db.add(Dataset(
        id=dataset_id, name=f"{manifest['name']} · reference-planner cases", version="fixtures",
        source="backend/app/reference_planner/fixtures", manifest_path=None, raw_parquet_location=None,
        metadata_json={"reference_planner": True, "evaluation_labels_used": False, "split": manifest.get("split", ""),
                       "licence_note": manifest.get("license_note", "")}))
    try:
        db.commit()
    except IntegrityError:  # created concurrently
        db.rollback()


def ensure_region(db: Session, case: Case) -> RiskRegion:
    """Create the case's review region once; later calls return it. Writes no boundary or decision."""
    rid = region_id(case.id)
    existing = db.get(RiskRegion, rid)
    if existing is None:
        _ensure_dataset(db, case)
        cases = annotation_cases(case)
        first_disputed = next((c.annotation_id for c in cases if c.risk_signals["reference_disagreement"]),
                              cases[0].annotation_id)
        try:
            return create_risk_region(
                db, region_id=rid, dataset_id=workspace_dataset_id(case), name=case.title, description=case.description,
                cases=cases, risk_signals={"source": "reference_planner",
                                           "disputed_mentions": sum(c.risk_signals["reference_disagreement"] for c in cases)},
                related_region_ids=[],
                metadata={"reference_plan_case": case.id, "case_digest": case_digest(case),
                          "working_reference": case.working_reference,
                          "working_annotation_source": working_source(case),
                          "primary_case_id": first_disputed})
        except (BoundaryConflictError, IntegrityError):  # a concurrent request created it first
            db.rollback()
            existing = db.get(RiskRegion, rid)
            if existing is None:
                raise
    if (existing.metadata_json or {}).get("case_digest") != case_digest(case):
        raise BridgeDriftError(
            f"Region {rid} was built from different {case.id} fixture content; it must be rebuilt explicitly")
    return existing


def refresh_region(db: Session, case: Case, force: bool = False) -> RiskRegion:
    """Explicitly rebuild a drifted region's cases from the current fixture, in place.

    For fixture changes that keep the population (the same occurrences, so the same annotation
    ids), such as withholding evaluation gold. Refused when a saved repair boundary was authored
    on the region (its provenance refers to the old content) or when the population changed. The
    previous digests stay in the region's metadata. One transaction; nothing else is written.
    `force` rewrites an undrifted region too (after a change to how a source container lays out
    its cases, which the case digest does not cover)."""
    region = db.get(RiskRegion, region_id(case.id))
    if region is None:
        return ensure_region(db, case)
    digest = case_digest(case)
    metadata = region.metadata_json or {}
    if metadata.get("case_digest") == digest and not force:
        return region
    if db.query(RepairBoundary).filter(RepairBoundary.source_risk_region_id == region.id).count():
        raise BridgeDriftError(f"Region {region.id} has saved repair boundaries; it cannot be rebuilt in place")
    fresh = annotation_cases(case)
    if [c.annotation_id for c in fresh] != list(region.case_ids):
        raise BridgeDriftError(f"Region {region.id}: the fixture's population changed; it cannot be rebuilt in place")
    for item in fresh:
        record = db.get(AnnotationCaseRecord, item.annotation_id)
        if record is None:
            raise BridgeDriftError(f"Region {region.id} is missing case {item.annotation_id}")
        for key, value in _case_payload(item).items():
            setattr(record, key, value)
    region.name, region.description = case.title, case.description
    region.risk_signals = {**(region.risk_signals or {}), "disputed_mentions": sum(c.risk_signals["reference_disagreement"] for c in fresh)}
    region.metadata_json = {**metadata, "case_digest": digest, "working_annotation_source": working_source(case),
                            "previous_case_digests": [*metadata.get("previous_case_digests", []), metadata.get("case_digest")]}
    db.commit()
    return region
