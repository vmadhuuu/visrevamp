from __future__ import annotations

import re
from typing import Any

from app.db.models import AnnotationCaseRecord
from app.real_data.entity_labels import display_entity


def _entity_identity(entity: dict[str, Any] | None) -> str:
    identity = str((entity or {}).get("uri") or (entity or {}).get("entity_id") or "").strip()
    match = re.fullmatch(r"https?://(?:www\.)?wikidata\.org/entity/(Q\d+)", identity)
    return match.group(1) if match else identity


def _review_evidence(
    cases: list[AnnotationCaseRecord], total_count: int, *, candidate_limit: int | None = None
) -> dict[str, Any]:
    """Observed evidence for the queue's occurrence population, never correctness or confidence."""
    entities: dict[str, dict[str, Any]] = {}
    links: dict[str, int] = {}
    candidate_ids: set[str] = set()
    nil_count = missing_prediction_count = no_candidate_count = 0

    def remember(entity: dict[str, Any], identity: str) -> None:
        entry = entities.setdefault(
            identity, {"id": identity, "label": identity, "description": None}
        )
        if entity.get("label") and (entry["label"] == identity or entry["label"].startswith("Wikidata Q")):
            entry["label"] = str(entity["label"])
        if entity.get("description") and not entry["description"]:
            entry["description"] = str(entity["description"])

    # A case can be referenced more than once; it still contributes exactly one observation.
    unique_cases = {case.id: case for case in cases}
    for case in unique_cases.values():
        available = set()
        for candidate in case.candidate_entities or []:
            identity = _entity_identity(candidate)
            if identity and identity.upper() != "NIL":
                remember(candidate, identity)
                available.add(identity)
        candidate_ids.update(available)
        no_candidate_count += not available
        current = display_entity(case.current_prediction)
        identity = _entity_identity(current)
        if identity.upper() == "NIL":
            nil_count += 1
        elif not identity:
            missing_prediction_count += 1
        else:
            remember(current, identity)
            links[identity] = links.get(identity, 0) + 1

    return {
        "total_count": total_count,
        "candidate_limit": candidate_limit,
        "observed_count": len(unique_cases),
        "current_links": [
            {**entities[identity], "count": count}
            for identity, count in sorted(links.items(), key=lambda item: (-item[1], item[0]))
        ],
        # Alphabetical display order is deliberately not a candidate ranking.
        "candidates": [
            entities[identity]
            for identity in sorted(
                candidate_ids, key=lambda key: (entities[key]["label"].casefold(), key)
            )
        ],
        "nil_count": nil_count,
        "missing_prediction_count": missing_prediction_count,
        "no_candidate_count": no_candidate_count,
    }
