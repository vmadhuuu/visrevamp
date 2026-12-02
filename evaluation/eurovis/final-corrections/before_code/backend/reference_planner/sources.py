"""Source containers: what one occurrence's source medium contributes to the common annotation case.

An occurrence is one existing entity link under review, in a text document or a table cell. Its
container (`Case.medium`) supplies, through one adapter per medium:
1. `native`: the original source context as the native renderer needs it (text: the passage
   around the mention; table: the real rows, headers, caption and the cell's coordinates);
2. `attributes`: named context attributes and their provenance (what the reviewer reads, and what
   "context contains" conditions and similarity scopes match against);
3. `features`: label-independent grouping features (document, table, column header, layout), the
   only things a subgroup scope or a View 1/4 grouping may use besides the text;
4. `evidence`: the entity candidates the sources give, with the sources that give them.

Every adapter reads only the occurrence's source and its sources' labels; none reads evaluation
gold (that is never in a reviewer-visible case; see cases.py). The planner itself is
medium-blind: it calls `context_text` and `condition_text` and nothing else from here, so text and
table occurrences get identical planner semantics.
"""

from __future__ import annotations

from typing import Any, Protocol

from .schemas import Case, Label, Occurrence, TableCell


def is_wikidata(entity_id: str) -> bool:
    return entity_id[:1] == "Q" and entity_id[1:].isdigit()


def entity(label: Label) -> dict[str, Any] | None:
    """A label as a workspace entity, or None for NIL / missing (shown as "no link")."""
    if label.kind != "entity" or not label.id:
        return None
    wikidata = is_wikidata(label.id)
    uri = f"http://www.wikidata.org/entity/{label.id}" if wikidata else f"https://en.wikipedia.org/wiki/{(label.title or label.id).replace(' ', '_')}"
    return {"entity_id": label.id, "uri": uri, "label": label.title or label.id,
            "kg_source": "Wikidata" if wikidata else "Wikipedia", "description": label.description}


def prediction_sources(case: Case) -> set[str]:
    return {p.source for o in case.occurrences for p in o.predictions}


def candidates(case: Case, occurrence: Occurrence) -> list[dict[str, Any]]:
    """Evidence (4): every entity a reference or a prediction gives, once, with the sources that give it and
    their recorded scores (model scores, not calibrated probabilities). Medium-independent."""
    found: dict[str, dict[str, Any]] = {}

    def add(label: Label, source: str, score: float | None = None) -> None:
        found_entity = entity(label)
        if found_entity is None:
            return
        item = found.setdefault(found_entity["entity_id"], {**found_entity, "aliases": [], "types": [], "evidence": {
            "sources": [], "source_kinds": {}, "prediction_scores": {}}})
        if source not in item["evidence"]["sources"]:
            item["evidence"]["sources"].append(source)
            item["evidence"]["source_kinds"][source] = "prediction" if source in prediction_sources(case) else "reference"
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


class SourceContainer(Protocol):
    medium: str
    unit: str  # what one container is called in the UI ("document", "table")

    def native(self, occurrence: Occurrence, siblings: list[Occurrence]) -> dict[str, Any]: ...
    def attributes(self, occurrence: Occurrence) -> list[tuple[str, str]]: ...
    def features(self, occurrence: Occurrence) -> dict[str, str]: ...


class TextDocument:
    """A mention in running text: context is the passage before and after it."""

    medium = "text"
    unit = "document"
    headers = ["Before", "Mention", "After"]

    @staticmethod
    def _row(occurrence: Occurrence) -> list[str]:
        return [occurrence.context.get("left", ""), occurrence.surface, occurrence.context.get("right", "")]

    def native(self, occurrence: Occurrence, siblings: list[Occurrence]) -> dict[str, Any]:
        """The bridged workspace row: one row per mention of the document, in reading order."""
        index = siblings.index(occurrence)
        window = siblings[max(0, index - NEIGHBOURS): index + NEIGHBOURS + 1]
        return {"row_index": index, "column_index": 1,
                "row_context": {"values": self._row(occurrence), "neighboring_rows": [self._row(o) for o in window],
                                "target_row_offset": window.index(occurrence)},
                "column_context": {"header": "Mention", "position": 1},
                "table_context": {"headers": self.headers, "caption": occurrence.document_title}}

    def attributes(self, occurrence: Occurrence) -> list[tuple[str, str]]:
        return [("before", occurrence.context.get("left", "")), ("after", occurrence.context.get("right", ""))]

    def features(self, occurrence: Occurrence) -> dict[str, str]:
        return {"document": occurrence.document_id, **occurrence.features}


class Table:
    """A cell in a real table: context is its caption, its column header and the rest of its row."""

    medium = "table"
    unit = "table"

    def native(self, occurrence: Occurrence, siblings: list[Occurrence]) -> dict[str, Any]:
        cell = occurrence.cell
        assert cell is not None  # a table case's occurrences carry their cell (schemas.Case)
        return {"row_index": cell.row_index, "column_index": cell.column_index,
                "row_context": {"values": cell.rows[cell.target_row_offset], "neighboring_rows": cell.rows,
                                "target_row_offset": cell.target_row_offset},
                "column_context": {"header": cell.headers[cell.column_index], "position": cell.column_index},
                "table_context": {"headers": cell.headers, "caption": cell.caption, "display_name": occurrence.document_title,
                                  "source_header_provenance": self.header_provenance(cell)}}

    @staticmethod
    def header_provenance(cell: TableCell) -> dict[str, Any]:
        """The header check in the table renderer's terms: verified when the source supplies the
        cell's own column header (an unverified header is empty, never an anonymised "colN")."""
        return {"verified": bool(cell.headers[cell.column_index]), "source": cell.provenance.get("headers", "source table"),
                "equal_cell_fraction": cell.provenance.get("equal_cell_fraction"),
                "reason": cell.provenance.get("header_check", ""), **cell.provenance}

    def attributes(self, occurrence: Occurrence) -> list[tuple[str, str]]:
        return table_attributes(occurrence)

    def features(self, occurrence: Occurrence) -> dict[str, str]:
        return {"table": occurrence.document_id, **occurrence.features}


NEIGHBOURS = 2  # rows shown above and below a text mention, as for tables
CONTAINERS: dict[str, SourceContainer] = {"text": TextDocument(), "table": Table()}


def container(case: Case) -> SourceContainer:
    return CONTAINERS[case.medium]


def table_attributes(occurrence: Occurrence) -> list[tuple[str, str]]:
    """A cell's context in reading order: caption, column header, then the other cells of its row
    as "header: value". Real headers only; a header the source does not verify is left out."""
    cell = occurrence.cell
    if cell is None:
        return []
    row = cell.rows[cell.target_row_offset]
    others = [f"{cell.headers[i]}: {value}" if cell.headers[i] else value
              for i, value in enumerate(row) if i != cell.column_index and str(value).strip()]
    return [("caption", cell.caption), ("header", cell.headers[cell.column_index]), ("row", "; ".join(others))]


def context_text(occurrence: Occurrence) -> str:
    """The occurrence's context without its own surface: what similarity scopes compare."""
    if occurrence.cell is not None:
        return " ".join(value for _, value in table_attributes(occurrence))
    return f"{occurrence.context.get('left', '')} {occurrence.context.get('right', '')}"


def condition_text(occurrence: Occurrence) -> str:
    """The occurrence in its context: what a "context contains" condition reads."""
    if occurrence.cell is not None:
        return f"{context_text(occurrence)} {occurrence.surface}"
    return f"{occurrence.context.get('left', '')} {occurrence.surface} {occurrence.context.get('right', '')}"
