"""Open a reference-planner case in the existing review workspace as an ordinary risk region.

Each occurrence becomes one `AnnotationCase`; each source document becomes one "table" whose rows
are that document's mentions in reading order, with the columns Before / Mention / After. The
entity-correction workflow (Views 1-4, Keep / Replace / NIL, saved repair boundaries) then works
unchanged. Reference decisions stay in their own ledger; this module writes only the review
population (dataset, region, cases) and never a repair boundary or a decision.

Terminology (TECHNICAL_DESIGN.md, "What current means"): `current_predicted_entity` carries the
case's working annotation, the `working_reference` label, which is not an AI prediction here;
`dataset_metadata.working_annotation_source` says so. AI predictions and competing references
appear as candidates with their sources in `evidence.sources`.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Dataset, RiskRegion
from app.repair_boundaries.service import BoundaryConflictError, create_risk_region
from app.schemas import AnnotationCase

from .schemas import Case, Label, Occurrence

DATASET_ID = "reference-planner-aida-dev"
PREFIX = "reference-plan:"  # annotation and table ids; also marks cases the Enquiry Lens must not send out
HEADERS = ["Before", "Mention", "After"]
NEIGHBOURS = 2  # rows shown above and below the selected mention, as for tables


class BridgeDriftError(ValueError):
    """The stored region was built from different fixture content."""


def region_id(case_id: str) -> str:
    return f"reference-plan-{case_id}"


def case_digest(case: Case) -> str:
    return hashlib.sha256(case.model_dump_json().encode()).hexdigest()[:16]


def _entity(label: Label) -> dict[str, Any] | None:
    if label.kind != "entity":
        return None  # the workspace shows a NIL working label as "no link"
    return {"entity_id": label.id, "uri": f"http://www.wikidata.org/entity/{label.id}", "label": label.title or label.id,
            "kg_source": "Wikidata", "description": label.description}


def _prediction_sources(case: Case) -> set[str]:
    return {p.source for o in case.occurrences for p in o.predictions}


def working_source(case: Case) -> str:
    """`prediction:<source>` when the label under repair is an AI run's output, else `reference:<name>`."""
    kind = "prediction" if case.working_reference in _prediction_sources(case) else "reference"
    return f"{kind}:{case.working_reference}"


def working_label(case: Case) -> str:
    working = case.working_reference
    return f"Working (AI: {working})" if working_source(case).startswith("prediction:") else f"Working ({working.upper()})"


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
            dataset_id=DATASET_ID,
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
                           "source": "AIDA CoNLL dev document (Reuters); one row per mention"},
            risk_signals={"reference_disagreement": bool(disputing), "disputing_sources": disputing},
            review_status="flagged" if disputing else "unreviewed",
            dataset_metadata={
                "task": "entity linking in text",
                "reference_plan_case": case.id,
                "occurrence_id": occurrence.id,
                "working_annotation_source": working_source(case),
                "working_annotation_label": working_label(case),
                "split": occurrence.features.get("split", ""),
            },
        ))
    return out


def _ensure_dataset(db: Session) -> None:
    if db.get(Dataset, DATASET_ID):
        return
    db.add(Dataset(
        id=DATASET_ID, name="AIDA CoNLL dev · reference-planner examples", version="fixtures",
        source="backend/app/reference_planner/fixtures (recorded experiment data)", manifest_path=None,
        raw_parquet_location=None,
        metadata_json={"reference_planner": True, "evaluation_labels_used": False, "split": "dev",
                       "licence_note": "contains Reuters text from AIDA CoNLL; do not redistribute"}))
    try:
        db.commit()
    except IntegrityError:  # created concurrently
        db.rollback()


def ensure_region(db: Session, case: Case) -> RiskRegion:
    """Create the case's review region once; later calls return it. Writes no boundary or decision."""
    rid = region_id(case.id)
    existing = db.get(RiskRegion, rid)
    if existing is None:
        _ensure_dataset(db)
        cases = annotation_cases(case)
        first_disputed = next((c.annotation_id for c in cases if c.risk_signals["reference_disagreement"]),
                              cases[0].annotation_id)
        try:
            return create_risk_region(
                db, region_id=rid, dataset_id=DATASET_ID, name=case.title, description=case.description,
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
