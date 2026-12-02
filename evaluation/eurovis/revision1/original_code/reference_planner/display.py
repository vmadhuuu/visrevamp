"""Display names for entity labels that arrive as bare Wikidata IDs (a case's stored candidates often carry only
"Q4172847"). Names and descriptions come from the local entity-label store (`data/entity-labels.json`, filled
offline by `python -m app.cli refresh-entity-labels`); rendering never contacts Wikidata, and an ID missing from
the store stays as it is. Applied to API responses only: the stored case, its ids, and every planner, P3 or
contextual request (and so their recorded digests) are unchanged.
"""

from __future__ import annotations

from typing import Any

from app.real_data.entity_labels import is_placeholder, label_store

from .schemas import Case


def bare_entity_ids(value: Any) -> set[str]:
    """Every entity id in a dumped case whose label has no name of its own."""
    found: set[str] = set()
    if isinstance(value, dict):
        if value.get("kind") == "entity" and value.get("id") and is_placeholder(value.get("title"), str(value["id"])):
            found.add(str(value["id"]))
        for item in value.values():
            found |= bare_entity_ids(item)
    elif isinstance(value, list):
        for item in value:
            found |= bare_entity_ids(item)
    return found


def _named(value: Any, store: dict[str, dict[str, str]]) -> Any:
    if isinstance(value, list):
        return [_named(item, store) for item in value]
    if not isinstance(value, dict):
        return value
    filled = {key: _named(item, store) for key, item in value.items()}
    known = store.get(str(value.get("id") or "")) if value.get("kind") == "entity" else None
    if known and is_placeholder(value.get("title"), str(value["id"])) and known.get("label"):
        filled["title"] = known["label"][:200]
        if known.get("description") and not value.get("description"):
            filled["description"] = known["description"]
    return filled


def display_case(case: Case) -> Case:
    """The case with stored names in place of bare ids (labels only; ids, scores and order untouched)."""
    store = label_store()
    dumped = case.model_dump(mode="json")
    if not store or not bare_entity_ids(dumped):
        return case
    return Case.model_validate(_named(dumped, store))
