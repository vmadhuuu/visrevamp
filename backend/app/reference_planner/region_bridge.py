"""Open a reference-planner case in the existing review workspace as an ordinary risk region.

Each occurrence becomes one `AnnotationCase`; each source document becomes one "table" whose rows
are that document's mentions in reading order, with the columns Before / Mention / After. The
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

from app.db.models import Dataset, RiskRegion
from app.repair_boundaries.service import BoundaryConflictError, create_risk_region
from app.schemas import AnnotationCase

from .cases import dataset_manifest
from .schemas import Case, Label, Occurrence

PREFIX = "reference-plan:"  # annotation and table ids; also marks cases the Enquiry Lens must not send out
HEADERS = ["Before", "Mention", "After"]
NEIGHBOURS = 2  # rows shown above and below the selected mention, as for tables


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


def _entity(label: Label) -> dict[str, Any] | None:
    if label.kind != "entity" or not label.id:
        return None  # the workspace shows a NIL working label as "no link"
    wikidata = label.id[:1] == "Q" and label.id[1:].isdigit()
    uri = f"http://www.wikidata.org/entity/{label.id}" if wikidata else f"https://en.wikipedia.org/wiki/{(label.title or label.id).replace(' ', '_')}"
    return {"entity_id": label.id, "uri": uri, "label": label.title or label.id,
            "kg_source": "Wikidata" if wikidata else "Wikipedia", "description": label.description}


def _prediction_sources(case: Case) -> set[str]:
    return {p.source for o in case.occurrences for p in o.predictions}


def working_source(case: Case) -> str:
    """`prediction:<source>` when the label under repair is an AI run's output, else `reference:<name>`."""
    kind = "prediction" if case.working_reference in _prediction_sources(case) else "reference"
    return f"{kind}:{case.working_reference}"


def working_label(case: Case) -> str:
    name = _source_name(case, case.working_reference)
    return f"Working (AI: {name})" if working_source(case).startswith("prediction:") else f"Working ({name})"


def _candidates(case: Case, occurrence: Occurrence) -> list[dict[str, Any]]:
    """Every entity a reference or a prediction gives, once, with the sources that give it."""
    found: dict[str, dict[str, Any]] = {}

    def add(label: Label, source: str, score: float | None = None) -> None:
        entity = _entity(label)
        if entity is None:
            return
        item = found.setdefault(entity["entity_id"], {**entity, "aliases": [], "types": [], "evidence": {
            "sources": [], "source_kinds": {}, "prediction_scores": {}}})
        if source not in item["evidence"]["sources"]:
            item["evidence"]["sources"].append(source)
            item["evidence"]["source_kinds"][source] = "prediction" if source in _prediction_sources(case) else "reference"
        if score is not None:  # model scores as recorded; not calibrated probabilities
            item["evidence"]["prediction_scores"][source] = score

    for name in sorted(occurrence.references):
        add(occurrence.references[name], name)
    for prediction in occurrence.predictions:
        add(prediction.label, prediction.source, prediction.score)
    ordered = sorted(found.values(), key=lambda c: (-len(c["evidence"]["sources"]), c["entity_id"]))
    for rank, item in enumerate(ordered, start=1):
        item["evidence"]["retrieval_rank"] = rank
    return ordered


def _row(occurrence: Occurrence) -> list[str]:
    return [occurrence.context.get("left", ""), occurrence.surface, occurrence.context.get("right", "")]


def annotation_cases(case: Case) -> list[AnnotationCase]:
    dataset_id = workspace_dataset_id(case)
    document_source = _manifest(case).get("document_source", "source document; one row per mention")
    by_document: dict[str, list[Occurrence]] = {}
    for occurrence in case.occurrences:
        by_document.setdefault(occurrence.document_id, []).append(occurrence)
    for items in by_document.values():  # reading order: the mention's position in its document
        items.sort(key=lambda o: (int(o.id.rsplit(":", 1)[-1]) if o.id.rsplit(":", 1)[-1].isdigit() else 0, o.id))
    out = []
    for occurrence in case.occurrences:
        siblings = by_document[occurrence.document_id]
        index = siblings.index(occurrence)
        window = siblings[max(0, index - NEIGHBOURS): index + NEIGHBOURS + 1]
        current = case.current(occurrence)
        disputing = sorted({name for name, label in occurrence.references.items() if label.key() != current.key()}
                           | {p.source for p in occurrence.predictions if p.label.key() != current.key()})
        out.append(AnnotationCase(
            annotation_id=f"{PREFIX}{occurrence.id}",
            dataset_id=dataset_id,
            table_id=f"{PREFIX}{occurrence.document_id}",
            row_index=index,
            column_index=1,
            surface_value=occurrence.surface,
            current_predicted_entity=_entity(current),
            candidate_entities=_candidates(case, occurrence),
            row_context={"values": _row(occurrence), "neighboring_rows": [_row(o) for o in window],
                         "target_row_offset": window.index(occurrence)},
            column_context={"header": "Mention", "position": 1},
            table_context={"headers": HEADERS, "caption": occurrence.document_title,
                           "source": document_source},
            risk_signals={"reference_disagreement": bool(disputing), "disputing_sources": disputing},
            review_status="flagged" if disputing else "unreviewed",
            dataset_metadata={
                "task": _manifest(case).get("task", "entity linking in text"),
                "reference_plan_case": case.id,
                "occurrence_id": occurrence.id,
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
