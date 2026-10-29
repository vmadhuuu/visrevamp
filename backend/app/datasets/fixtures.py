from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from threading import Lock
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Annotation,
    Dataset,
    DependencyEdge,
    EntityCache,
    ExceptionRule,
    ProvenanceEvent,
    RepairBoundary,
    RiskRegion,
    SemanticColumn,
    SemanticTable,
)
from app.repair_boundaries.service import create_boundary, create_risk_region
from app.schemas import (
    AnnotationCase,
    ProvisionalPatternCreate,
    RepairBoundaryCreate,
    RuntimeCandidate,
    RuntimeEntity,
    SemanticMapPoint,
)

_READ_ROWS_LOCK = Lock()


def stable_id(prefix: str, *parts: object) -> str:
    digest = hashlib.sha1("|".join(map(str, parts)).encode(), usedforsecurity=False).hexdigest()[
        :14
    ]
    return f"{prefix}_{digest}"


def normalize(value: str) -> str:
    return re.sub(r"\W+", " ", value.casefold()).strip()


def _fixture_semantic_map_points(
    cases: list[AnnotationCase], patterns: list[ProvisionalPatternCreate]
) -> list[SemanticMapPoint]:
    anchors = ((0.22, 0.27), (0.73, 0.26), (0.3, 0.73), (0.75, 0.72))
    by_id = {case.annotation_id: case for case in cases}
    result: list[SemanticMapPoint] = []
    for pattern_index, pattern in enumerate(patterns):
        center_x, center_y = anchors[pattern_index % len(anchors)]
        terms = [
            token
            for token in re.findall(r"[A-Za-z]{3,}", pattern.label.casefold())
            if token != "context"
        ][:4]
        for case_index, case_id in enumerate(pattern.case_ids):
            case = by_id[case_id]
            result.append(
                SemanticMapPoint(
                    case_id=case_id,
                    x=center_x + ((case_index % 3) - 1) * 0.055,
                    y=center_y + (case_index // 3 - 0.5) * 0.05,
                    surface_value=case.surface_value,
                    current_entity=case.current_predicted_entity,
                    table_id=case.table_id,
                    cluster_id=pattern.pattern_id,
                    cluster_label=pattern.label.replace(" context", ""),
                    cluster_center_x=center_x,
                    cluster_center_y=center_y,
                    context_description=pattern.label,
                    common_context_terms=terms,
                    is_representative=case_id in pattern.representative_case_ids,
                    risk_priority=float(case.risk_signals.get("risk_score", 0)),
                )
            )
    return result


FIXTURES: list[dict[str, Any]] = [
    {
        "source_id": "ambiguous-triumph",
        "name": "Ambiguous Triumph records",
        "columns": ["name", "city", "kind", "country"],
        "rows": [
            {"name": "Triumph", "city": "Coventry", "kind": "motorcycle maker", "country": "UK"},
            {"name": "Triumph", "city": "Coventry", "kind": "motorcycle maker", "country": "UK"},
            {"name": "Triumph", "city": "Detroit", "kind": "automobile marque", "country": "USA"},
            {"name": "Triumph", "city": "Nashville", "kind": "newspaper", "country": "USA"},
            {"name": "Triumf", "city": "Coventry", "kind": "motorcycle maker", "country": "UK"},
            {"name": "Jaguar", "city": "Coventry", "kind": "automobile maker", "country": "UK"},
        ],
    },
    {
        "source_id": "geographic-ambiguity",
        "name": "Geographic ambiguity & type mismatch",
        "columns": ["place", "region", "country", "population"],
        "rows": [
            {
                "place": "Springfield",
                "region": "Illinois",
                "country": "United States",
                "population": 114394,
            },
            {
                "place": "Springfield",
                "region": "Massachusetts",
                "country": "United States",
                "population": 155929,
            },
            {
                "place": "Paris",
                "region": "Île-de-France",
                "country": "France",
                "population": 2102650,
            },
            {
                "place": "Pariss",
                "region": "Île-de-France",
                "country": "France",
                "population": 2102650,
            },
            {"place": "Mercury", "region": "Solar System", "country": "—", "population": 0},
        ],
    },
]

SIMULATED_TRIUMPH_ROW_COUNT = 240
SYNTHETIC_NAME_PARTS = {
    "prefixes": [
        "Aster",
        "Atlas",
        "Aurora",
        "Blue",
        "Cinder",
        "Civic",
        "Clear",
        "Copper",
        "Delta",
        "Ember",
        "Ever",
        "Field",
        "Harbor",
        "Helio",
        "Lumen",
        "North",
        "Nova",
        "Orbit",
        "Pioneer",
        "Vertex",
    ],
    "nouns": [
        ("Mobility", "vehicle technology"),
        ("Press", "publisher"),
        ("Works", "industrial manufacturer"),
        ("Analytics", "research organization"),
        ("Motors", "automobile maker"),
        ("Studio", "design organization"),
        ("Systems", "technology company"),
        ("Collective", "member organization"),
        ("Research", "research institute"),
        ("Journal", "newspaper"),
        ("Dynamics", "engineering company"),
        ("Foundation", "nonprofit organization"),
    ],
}
SYNTHETIC_LOCATIONS = [
    ("Austin", "USA"),
    ("Berlin", "Germany"),
    ("Boston", "USA"),
    ("Chicago", "USA"),
    ("Copenhagen", "Denmark"),
    ("Dublin", "Ireland"),
    ("Helsinki", "Finland"),
    ("London", "UK"),
    ("Melbourne", "Australia"),
    ("Montreal", "Canada"),
    ("Osaka", "Japan"),
    ("Zurich", "Switzerland"),
]

BOUNDARY_TEACHING_REGION_ID = "synthetic-boundary-teaching-region"
BOUNDARY_TEACHING_BOUNDARY_ID = "synthetic-boundary-teaching-boundary"

ENTITIES = {
    "Q190890": {
        "uri": "http://www.wikidata.org/entity/Q190890",
        "label": "Triumph Motorcycles",
        "description": "British motorcycle manufacturer",
        "aliases": ["Triumph"],
        "types": ["Q4830453", "organization"],
    },
    "Q6686": {
        "uri": "http://www.wikidata.org/entity/Q6686",
        "label": "Triumph Motor Company",
        "description": "Former British motor vehicle manufacturer",
        "aliases": ["Triumph"],
        "types": ["Q786820", "organization"],
    },
    "Q214839": {
        "uri": "http://www.wikidata.org/entity/Q214839",
        "label": "The Triumph (newspaper)",
        "description": "A newspaper publication",
        "aliases": ["Triumph"],
        "types": ["newspaper", "creative_work"],
    },
    "Q285732": {
        "uri": "http://www.wikidata.org/entity/Q285732",
        "label": "Springfield, Illinois",
        "description": "Capital city of Illinois, United States",
        "aliases": ["Springfield"],
        "types": ["city", "place"],
    },
    "Q49158": {
        "uri": "http://www.wikidata.org/entity/Q49158",
        "label": "Springfield, Massachusetts",
        "description": "City in Massachusetts, United States",
        "aliases": ["Springfield"],
        "types": ["city", "place"],
    },
    "Q90": {
        "uri": "http://www.wikidata.org/entity/Q90",
        "label": "Paris",
        "description": "Capital and most populous city of France",
        "aliases": ["Paris", "Pariss"],
        "types": ["city", "place"],
    },
    "Q308": {
        "uri": "http://www.wikidata.org/entity/Q308",
        "label": "Mercury",
        "description": "First planet from the Sun",
        "aliases": ["Mercury"],
        "types": ["planet"],
    },
}


def _ann_state(label: dict[str, Any]) -> tuple[str, str]:
    return label["uri"], label["label"]


def _expanded_rows(fixture: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [dict(row) for row in fixture["rows"]]
    if fixture["source_id"] != "ambiguous-triumph":
        return rows
    prefixes = SYNTHETIC_NAME_PARTS["prefixes"]
    nouns = SYNTHETIC_NAME_PARTS["nouns"]
    for index in range(SIMULATED_TRIUMPH_ROW_COUNT - len(rows)):
        prefix = prefixes[index % len(prefixes)]
        noun, kind = nouns[(index // len(prefixes)) % len(nouns)]
        city, country = SYNTHETIC_LOCATIONS[index % len(SYNTHETIC_LOCATIONS)]
        rows.append(
            {
                "name": f"{prefix} {noun}",
                "city": city,
                "kind": kind,
                "country": country,
            }
        )
    return rows


def _fixture_records(dataset_id: str, fixture: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "__row_id": stable_id("row", dataset_id, fixture["source_id"], position),
            **row,
        }
        for position, row in enumerate(_expanded_rows(fixture))
    ]


def _refresh_fixture_rows(
    db: Session,
    dataset: Dataset,
    out_dir: Path,
) -> dict[str, Any]:
    refreshed = 0
    for fixture in FIXTURES:
        table = db.scalar(
            select(SemanticTable).where(
                SemanticTable.dataset_id == dataset.id,
                SemanticTable.source_table_identifier == fixture["source_id"],
            )
        )
        if not table:
            continue
        records = _fixture_records(dataset.id, fixture)
        if table.row_count == len(records) and Path(table.parquet_path).exists():
            continue
        parquet_path = out_dir / f"{table.id}.parquet"
        pq.write_table(pa.Table.from_pylist(records), parquet_path)
        table.parquet_path = str(parquet_path)
        table.row_count = len(records)
        table.metadata_json = {
            **(table.metadata_json or {}),
            "fixture": True,
            "simulated_rows": max(0, len(records) - len(fixture["rows"])),
        }
        refreshed += 1
    if refreshed:
        db.commit()
    return {
        "dataset_id": dataset.id,
        "tables": len(FIXTURES),
        "already_present": True,
        "tables_refreshed": refreshed,
    }


def _ensure_boundary_teaching_fixture(db: Session, dataset: Dataset) -> None:
    if db.get(RiskRegion, BOUNDARY_TEACHING_REGION_ID):
        return
    tables = {
        table.source_table_identifier: table
        for table in db.scalars(
            select(SemanticTable).where(SemanticTable.dataset_id == dataset.id)
        ).all()
    }
    pattern_rows: dict[str, dict[str, Any]] = {
        "pattern-org-context": {
            "label": "Organization-name context",
            "rows": [("ambiguous-triumph", i) for i in [0, 1, 2, 5, 6, 7]],
            "representatives": [0, 2],
            "evidence": {
                "signal": "organization-like row context",
                "source": "stored structural metadata",
            },
        },
        "pattern-publication-context": {
            "label": "Publication context",
            "rows": [("ambiguous-triumph", i) for i in [3, 26, 27, 186, 187, 188]],
            "representatives": [0, 3],
            "evidence": {"signal": "publication-like kind values", "source": "stored row context"},
        },
        "pattern-place-context": {
            "label": "Place and astronomical context",
            "rows": [("geographic-ambiguity", i) for i in range(5)],
            "representatives": [0, 4],
            "evidence": {
                "signal": "place surface recurrence with type variation",
                "source": "stored table context",
            },
        },
        "pattern-weak-evidence": {
            "label": "Weak or mixed retrieval evidence",
            "rows": [("ambiguous-triumph", i) for i in [4, 8, 9, 10, 206, 207, 226]],
            "representatives": [0, 4],
            "evidence": {
                "signal": "sparse candidate evidence",
                "source": "stored retrieval metadata",
            },
        },
    }
    cases: list[AnnotationCase] = []
    cases_by_pattern: dict[str, list[str]] = {}
    for pattern_index, (pattern_id, definition) in enumerate(pattern_rows.items()):
        cases_by_pattern[pattern_id] = []
        for row_offset, (source_identifier, row_index) in enumerate(definition["rows"]):
            table = tables[source_identifier]
            row = read_rows(table, row_index, 1)[0]
            annotation = db.scalar(
                select(Annotation).where(
                    Annotation.table_id == table.id,
                    Annotation.row_id == row["__row_id"],
                    Annotation.task_type == "CEA",
                )
            )
            columns = db.scalars(
                select(SemanticColumn)
                .where(SemanticColumn.table_id == table.id)
                .order_by(SemanticColumn.position)
            ).all()
            value_column = "name" if source_identifier == "ambiguous-triumph" else "place"
            column_position = next(
                column.position for column in columns if column.source_name == value_column
            )
            candidates = [
                RuntimeCandidate(
                    entity_id=item.get("uri") or item.get("text") or f"candidate-{index}",
                    uri=item.get("uri"),
                    label=item.get("text"),
                    kg_source=item.get("kg_source", "Wikidata"),
                    description=item.get("description"),
                    types=item.get("types", []),
                    evidence={
                        "source": "synthetic_stored_alternatives",
                        "retrieval_rank": index + 1,
                    },
                )
                for index, item in enumerate(annotation.alternatives or [] if annotation else [])
            ]
            case_id = (
                annotation.id
                if annotation
                else stable_id("boundary_case", table.id, row_index, value_column)
            )
            surface = str(row.get(value_column, ""))
            prediction_uri = annotation.label_uri if annotation else f"fixture:{normalize(surface)}"
            prediction_label = annotation.label_text if annotation else surface
            if not candidates:
                candidates = [
                    RuntimeCandidate(
                        entity_id=prediction_uri,
                        uri=prediction_uri,
                        label=prediction_label,
                        description="Stored synthetic development candidate",
                        types=[str(row.get("kind") or "context-dependent")],
                        evidence={
                            "source": "stored-development-fixture",
                            "retrieval_rank": 1,
                        },
                    )
                ]
            context_start = max(0, row_index - 1)
            neighboring = read_rows(table, context_start, min(3, table.row_count - context_start))
            risk_score = round(0.96 - pattern_index * 0.08 - row_offset * 0.035, 3)
            cases.append(
                AnnotationCase(
                    annotation_id=case_id,
                    dataset_id=dataset.id,
                    table_id=table.id,
                    row_index=row_index,
                    column_index=column_position,
                    surface_value=surface,
                    current_predicted_entity=RuntimeEntity(
                        entity_id=prediction_uri,
                        uri=prediction_uri,
                        label=prediction_label,
                        kg_source=annotation.kg_source if annotation else "Fixture KG",
                    ),
                    candidate_entities=candidates,
                    row_context={
                        "values": [row.get(column.source_name) for column in columns],
                        "neighboring_rows": [
                            [item.get(column.source_name) for column in columns]
                            for item in neighboring
                        ],
                        "target_row_offset": row_index - context_start,
                    },
                    column_context={
                        "header": columns[column_position].display_name,
                        "primitive_type": columns[column_position].primitive_type,
                    },
                    table_context={
                        "headers": [column.display_name for column in columns],
                        "display_name": table.display_name,
                    },
                    risk_signals={
                        "risk_score": risk_score,
                        "reason": "recurrent_ambiguous_surface_with_context_variation",
                    },
                    review_status="flagged",
                    dataset_metadata={
                        "fixture": True,
                        "annotation_type": "entity linking",
                        "source_table_identifier": source_identifier,
                        "provisional_pattern_id": pattern_id,
                    },
                )
            )
            cases_by_pattern[pattern_id].append(case_id)
    patterns = [
        ProvisionalPatternCreate(
            pattern_id=pattern_id,
            label=str(definition["label"]),
            case_ids=cases_by_pattern[pattern_id],
            representative_case_ids=[
                cases_by_pattern[pattern_id][i] for i in definition["representatives"]
            ],
            grouping_evidence=definition["evidence"],
            metadata={"provisional": True, "authorizes_repair": False},
        )
        for pattern_id, definition in pattern_rows.items()
    ]
    create_risk_region(
        db,
        region_id=BOUNDARY_TEACHING_REGION_ID,
        dataset_id=dataset.id,
        name="Ambiguous names across contextual roles",
        description=(
            "Repeated or short entity surfaces were prioritized for review across organization, "
            "publication, and astronomical contexts."
        ),
        cases=cases,
        risk_signals={
            "recurrence": "repeated_short_surfaces",
            "context_heterogeneity": "organization_publication_place",
            "candidate_evidence": "stored",
        },
        related_region_ids=[],
        metadata={
            "fixture": True,
            "fixture_version": 2,
            "annotation_type": "entity linking",
            "proposed_repair_action": (
                "Rerun entity linking with expanded candidate retrieval for organization-name cells."
            ),
        },
        patterns=patterns,
        semantic_map_points=_fixture_semantic_map_points(cases, patterns),
    )
    if not db.get(RepairBoundary, BOUNDARY_TEACHING_BOUNDARY_ID):
        create_boundary(
            db,
            RepairBoundaryCreate(
                boundary_id=BOUNDARY_TEACHING_BOUNDARY_ID,
                source_risk_region_id=BOUNDARY_TEACHING_REGION_ID,
                natural_language_intent=(
                    "Rerun entity linking with expanded candidate retrieval for organization-name cells."
                ),
                proposed_correction={
                    "target_case_id": cases[0].annotation_id,
                    "task_type": "CEA",
                    "surface_value": cases[0].surface_value,
                    "decision": "keep",
                    "current_entity": cases[0].current_predicted_entity.model_dump(mode="json"),
                    "proposed_entity": cases[0].current_predicted_entity.model_dump(mode="json"),
                    "selection_source": "current",
                },
                positive_example_ids=[cases[0].annotation_id, cases[8].annotation_id],
                explicitly_included_ids=[
                    cases[0].annotation_id,
                    cases[8].annotation_id,
                    cases[1].annotation_id,
                    cases[5].annotation_id,
                    cases[11].annotation_id,
                    cases[13].annotation_id,
                    cases[20].annotation_id,
                ],
                counterexample_ids=[cases[6].annotation_id, cases[16].annotation_id],
                explicitly_excluded_ids=[
                    cases[6].annotation_id,
                    cases[16].annotation_id,
                    cases[2].annotation_id,
                    cases[7].annotation_id,
                    cases[12].annotation_id,
                    cases[17].annotation_id,
                ],
                deferred_ids=[
                    case.annotation_id
                    for case in cases
                    if case.annotation_id
                    not in {
                        cases[0].annotation_id,
                        cases[1].annotation_id,
                        cases[2].annotation_id,
                        cases[5].annotation_id,
                        cases[6].annotation_id,
                        cases[7].annotation_id,
                        cases[8].annotation_id,
                        cases[11].annotation_id,
                        cases[12].annotation_id,
                        cases[13].annotation_id,
                        cases[16].annotation_id,
                        cases[17].annotation_id,
                        cases[20].annotation_id,
                    }
                ],
                actor="synthetic-fixture-seed",
                reason="Seeded mixed-decision boundary-teaching example",
            ),
        )


def ingest_synthetic(db: Session) -> dict[str, Any]:
    settings = get_settings()
    out_dir = settings.parquet_data_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    dataset_id = stable_id("ds", "synthetic", "1.0")
    existing = db.get(Dataset, dataset_id)
    if existing:
        result = _refresh_fixture_rows(db, existing, out_dir)
        _ensure_boundary_teaching_fixture(db, existing)
        return result
    dataset = Dataset(
        id=dataset_id,
        name="Synthetic ambiguity fixtures",
        version="1.0",
        source="synthetic",
        manifest_path="data/manifests/synthetic.yaml",
        raw_parquet_location=str(out_dir),
        metadata_json={"ground_truth": "fixture-only", "license": "CC0"},
    )
    db.add(dataset)
    for fixture in FIXTURES:
        table_id = stable_id("tbl", dataset_id, fixture["source_id"])
        records = _fixture_records(dataset_id, fixture)
        parquet_path = out_dir / f"{table_id}.parquet"
        pq.write_table(pa.Table.from_pylist(records), parquet_path)
        table = SemanticTable(
            id=table_id,
            dataset_id=dataset_id,
            display_name=fixture["name"],
            source_table_identifier=fixture["source_id"],
            row_count=len(records),
            column_count=len(fixture["columns"]),
            parquet_path=str(parquet_path),
            metadata_json={
                "fixture": True,
                "simulated_rows": max(0, len(records) - len(fixture["rows"])),
            },
        )
        db.add(table)
        columns: dict[str, SemanticColumn] = {}
        for position, name in enumerate(fixture["columns"]):
            column = SemanticColumn(
                id=stable_id("col", table_id, name),
                table_id=table_id,
                source_name=name,
                display_name=name.replace("_", " ").title(),
                position=position,
                primitive_type="integer" if name == "population" else "string",
                profile={"null_count": 0},
            )
            db.add(column)
            columns[name] = column
            cta_label = ("Q5", "human") if name == "name" else ("Q17334923", "location")
            if fixture["source_id"] == "ambiguous-triumph" and name == "name":
                cta_label = ("Q43229", "organization")
            elif fixture["source_id"] == "geographic-ambiguity" and name == "place":
                cta_label = ("Q515", "city")
            db.add(
                Annotation(
                    id=stable_id("ann", table_id, "CTA", name),
                    table_id=table_id,
                    target_type="column",
                    column_id=column.id,
                    task_type="CTA",
                    label_uri=f"http://www.wikidata.org/entity/{cta_label[0]}",
                    label_text=cta_label[1],
                    model_score=0.78,
                    uncertainty_category="medium",
                    alternatives=[],
                    evidence={"source": "mock_provider", "column_profile": True},
                )
            )
        for position, record in enumerate(records):
            if position >= len(fixture["rows"]):
                continue
            value_column = "name" if fixture["source_id"] == "ambiguous-triumph" else "place"
            raw_value = str(record[value_column])
            if fixture["source_id"] == "ambiguous-triumph":
                key = "Q190890"
                if record["kind"] == "automobile marque":
                    key = "Q190890"  # deliberately wrong
                elif record["kind"] == "newspaper":
                    key = "Q214839"
                elif raw_value == "Jaguar":
                    key = "Q6686"  # deliberately imperfect
            else:
                key = {"Illinois": "Q49158", "Massachusetts": "Q49158", "Île-de-France": "Q90"}.get(
                    str(record["region"]), "Q308"
                )
            entity = ENTITIES[key]
            ann_id = stable_id("ann", table_id, "CEA", record["__row_id"], value_column)
            alternatives = [
                {
                    "uri": item["uri"],
                    "text": item["label"],
                    "description": item["description"],
                    "kg_source": "Wikidata",
                    "types": item["types"],
                }
                for item in ENTITIES.values()
                if raw_value.casefold() in [a.casefold() for a in item["aliases"]]
            ]
            db.add(
                Annotation(
                    id=ann_id,
                    table_id=table_id,
                    target_type="cell",
                    row_id=record["__row_id"],
                    cell_id=stable_id(
                        "cell", table_id, record["__row_id"], columns[value_column].id
                    ),
                    column_id=columns[value_column].id,
                    task_type="CEA",
                    label_uri=entity["uri"],
                    label_text=entity["label"],
                    model_score=0.58 if position in {2, 3} else 0.84,
                    uncertainty_category="high" if position in {2, 3} else "medium",
                    alternatives=alternatives,
                    evidence={
                        "raw_value": raw_value,
                        "normalized_value": normalize(raw_value),
                        "review_hint": (
                            "Row context conflicts with the selected entity"
                            if (
                                fixture["source_id"] == "ambiguous-triumph"
                                and (record["kind"] == "automobile marque" or raw_value == "Jaguar")
                            )
                            else None
                        ),
                    },
                )
            )
            db.add(
                DependencyEdge(
                    table_id=table_id,
                    source_id=ann_id,
                    target_id=columns[value_column].id,
                    edge_type="cell-in-column",
                    weight=1.0,
                    evidence={},
                )
            )
        # Seed one explicit exception so the demo always shows a visible propagation boundary.
        if fixture["source_id"] == "ambiguous-triumph":
            exception_row = records[4]["__row_id"]
            db.add(
                ExceptionRule(
                    id=stable_id("exc", table_id, exception_row),
                    table_id=table_id,
                    target_annotation_id=stable_id("ann", table_id, "CEA", exception_row, "name"),
                    description="User-marked spelling exception retained for study demo",
                    created_by_correction_id="fixture_seed",
                )
            )
        db.add(
            ProvenanceEvent(
                id=stable_id("prov", table_id, "seed"),
                table_id=table_id,
                event_type="annotations_generated",
                actor="mock-provider",
                input_modality="offline",
                before_state=None,
                after_state={"rows": len(records), "provider": "mock"},
                correction_id=None,
                propagation_id=None,
                strategy_version=None,
                latency_ms=0,
                metadata_json={"fixture": fixture["source_id"]},
            )
        )
    for entity in ENTITIES.values():
        db.add(
            EntityCache(
                uri=entity["uri"],
                kg_source="Wikidata",
                label=entity["label"],
                payload=entity,
            )
        )
    db.commit()
    build_indexes(db, dataset_id)
    _ensure_boundary_teaching_fixture(db, dataset)
    return {"dataset_id": dataset_id, "tables": len(FIXTURES), "already_present": False}


def build_indexes(db: Session, dataset_id: str) -> dict[str, int]:
    tables = db.scalars(select(SemanticTable).where(SemanticTable.dataset_id == dataset_id)).all()
    edges = 0
    for table in tables:
        annotations = db.scalars(
            select(Annotation).where(Annotation.table_id == table.id, Annotation.task_type == "CEA")
        ).all()
        # Rebuild derived relationships idempotently, retaining membership edges.
        db.execute(
            delete(DependencyEdge).where(
                DependencyEdge.table_id == table.id,
                DependencyEdge.edge_type.in_(
                    ["normalized-value-match", "candidate-overlap", "CEA-supports-CTA"]
                ),
            )
        )
        for i, source in enumerate(annotations):
            cta = db.scalar(
                select(Annotation).where(
                    Annotation.column_id == source.column_id, Annotation.task_type == "CTA"
                )
            )
            if cta:
                db.add(
                    DependencyEdge(
                        table_id=table.id,
                        source_id=source.id,
                        target_id=cta.id,
                        edge_type="CEA-supports-CTA",
                        weight=0.7,
                        evidence={"cea_label": source.label_text, "cta_label": cta.label_text},
                    )
                )
                edges += 1
            for target in annotations[i + 1 :]:
                if source.evidence.get("normalized_value") == target.evidence.get(
                    "normalized_value"
                ):
                    for a, b in ((source, target), (target, source)):
                        db.add(
                            DependencyEdge(
                                table_id=table.id,
                                source_id=a.id,
                                target_id=b.id,
                                edge_type="normalized-value-match",
                                weight=1.0,
                                evidence={"value": a.evidence.get("normalized_value")},
                            )
                        )
                        edges += 1
                source_uris = {item["uri"] for item in source.alternatives}
                target_uris = {item["uri"] for item in target.alternatives}
                if source_uris & target_uris:
                    db.add(
                        DependencyEdge(
                            table_id=table.id,
                            source_id=source.id,
                            target_id=target.id,
                            edge_type="candidate-overlap",
                            weight=0.8,
                            evidence={"shared_count": len(source_uris & target_uris)},
                        )
                    )
                    edges += 1
    db.commit()
    return {"dependency_edges": edges}


def read_rows(table: SemanticTable, offset: int, limit: int) -> list[dict[str, Any]]:
    try:
        import duckdb

        # duckdb.sql uses DuckDB's shared default connection. FastAPI can invoke
        # this helper concurrently (for example, the queue and semantic-map
        # requests made when a dataset opens), but that default connection is
        # not safe for overlapping pending results. Keep execution and Arrow
        # materialization together so one request cannot close another's result.
        with _READ_ROWS_LOCK:
            batches = duckdb.sql(
                "SELECT * FROM read_parquet(?) LIMIT ? OFFSET ?",
                params=[table.parquet_path, limit, offset],
            ).arrow()
            return batches.read_all().to_pylist()
    except ImportError:
        return pq.read_table(table.parquet_path).slice(offset, limit).to_pylist()


def export_fixture_manifest(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"adapter": "synthetic", "version": "1.0"}))
