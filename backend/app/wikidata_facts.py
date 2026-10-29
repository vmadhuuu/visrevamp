"""Live Wikidata facts for the Enquiry Lens: key properties of candidates, and entity search.

Requested only when a reviewer opens the lens. Only entity IDs and search terms leave the
server. Results are cached in memory and returned with their provenance so the interface can
show them as retrieved evidence, distinct from table records and AI proposals.
"""

from __future__ import annotations

import logging
from threading import Lock
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.real_data.entity_labels import USER_AGENT

API = "https://www.wikidata.org/w/api.php"
# The same key properties as the offline agent pilot (agent_repair_context_pilot.KEY_PROPERTIES).
KEY_PROPERTIES = {
    "P31": "instance of", "P279": "subclass of", "P361": "part of", "P17": "country", "P131": "located in",
    "P641": "sport", "P118": "league", "P3450": "season of", "P571": "inception", "P576": "dissolved",
    "P580": "start time", "P582": "end time", "P585": "point in time", "P27": "citizenship", "P106": "occupation",
    "P569": "born", "P570": "died", "P50": "author", "P57": "director", "P175": "performer", "P495": "country of origin",
    "P449": "original broadcaster", "P1001": "applies to jurisdiction",
    # Relationship properties for entities named in a row (a program, a person, a film).
    "P39": "position held", "P768": "electoral district", "P102": "member of political party", "P161": "cast member",
    "P674": "characters", "P1441": "present in work", "P54": "member of sports team", "P176": "manufacturer", "P1716": "brand",
    # Taxonomy (BioDivTab): a taxon's rank and its parent.
    "P105": "taxon rank", "P171": "parent taxon",
}
# Qualifiers that carry the deciding detail of a statement (the district of a seat, a cast member's role).
QUALIFIERS = {"P768": "electoral district", "P453": "character role", "P580": "from", "P582": "until", "P642": "of"}
_cache: dict[str, Any] = {}
_lock = Lock()
_logger = logging.getLogger(__name__)


class EntityFacts(BaseModel):
    id: str
    label: str = ""
    description: str = ""
    properties: dict[str, list[str]] = Field(default_factory=dict)
    source: str = "Wikidata (live)"


def _get(params: dict[str, Any]) -> dict[str, Any]:
    key = repr(sorted(params.items()))
    with _lock:
        if key in _cache:
            return _cache[key]
    settings = get_settings()
    with httpx.Client(timeout=settings.kg_request_timeout_seconds, headers={"User-Agent": USER_AGENT}) as client:
        response = client.get(API, params={**params, "format": "json"})
        response.raise_for_status()
        data = response.json()
    with _lock:
        if len(_cache) > 512:
            _cache.clear()
        _cache[key] = data
    return data


def _qid(value: str) -> str | None:
    tail = value.rstrip("/").rsplit("/", 1)[-1].upper()
    return tail if tail.startswith("Q") and tail[1:].isdigit() else None


def _labels(ids: list[str]) -> dict[str, str]:
    names: dict[str, str] = {}
    for start in range(0, len(ids), 50):
        data = _get({"action": "wbgetentities", "ids": "|".join(ids[start:start + 50]), "props": "labels", "languages": "en"})
        for key, entity in (data.get("entities") or {}).items():
            names[key] = ((entity.get("labels") or {}).get("en") or {}).get("value", key)
    return names


def _text(value: str, names: dict[str, str]) -> str:
    """An entity value as "Label [Q123]", so namesakes stay distinguishable; dates as they are."""
    return f"{names.get(value, value)} [{value}]" if _qid(value) else value


def candidate_facts(candidate_ids: list[str]) -> dict[str, EntityFacts]:
    """Key properties for Wikidata items, keyed by the request's own candidate IDs."""
    by_qid = {qid: original for original in candidate_ids if (qid := _qid(original))}
    if not by_qid:
        return {}
    data = _get({"action": "wbgetentities", "ids": "|".join(sorted(by_qid)), "props": "labels|descriptions|claims", "languages": "en"})
    raw: dict[str, tuple[dict[str, Any], dict[str, list[tuple[str, list[tuple[str, str]]]]]]] = {}
    refs: set[str] = set()

    def read(snak: dict[str, Any]) -> str | None:
        value = (snak.get("datavalue") or {}).get("value")
        if isinstance(value, dict) and value.get("id"):
            refs.add(value["id"])
            return value["id"]
        if isinstance(value, dict) and value.get("time"):
            return value["time"].lstrip("+")[:10].removesuffix("-00-00").removesuffix("-00")
        return None

    for key, entity in (data.get("entities") or {}).items():
        if "missing" in entity or key not in by_qid:
            continue
        values: dict[str, list[tuple[str, list[tuple[str, str]]]]] = {}
        for prop, name in KEY_PROPERTIES.items():
            for claim in ((entity.get("claims") or {}).get(prop) or [])[:8]:
                main = read(claim.get("mainsnak") or {})
                if main is None:
                    continue
                qualifiers = [(QUALIFIERS[qp], q) for qp in QUALIFIERS for snak in (claim.get("qualifiers") or {}).get(qp, [])[:2] if (q := read(snak))]
                values.setdefault(name, []).append((main, qualifiers))
        raw[key] = (entity, values)
    names = _labels(sorted(refs)) if refs else {}
    return {
        by_qid[key]: EntityFacts(
            id=key,
            label=((entity.get("labels") or {}).get("en") or {}).get("value", ""),
            description=((entity.get("descriptions") or {}).get("en") or {}).get("value", ""),
            properties={name: [_text(main, names) + (" (" + ", ".join(f"{q}: {_text(v, names)}" for q, v in qualifiers) + ")" if qualifiers else "")
                               for main, qualifiers in entries] for name, entries in values.items()},
        )
        for key, (entity, values) in raw.items()
    }


def search(query: str, limit: int = 5) -> list[EntityFacts]:
    """Wikidata items matching a search, with their key properties.

    Label search needs an item's exact label prefix and full-text search tolerates other wordings,
    so both run and their results are merged in that order.
    """
    query = query[:120]
    by_label = _get({"action": "wbsearchentities", "search": query, "language": "en", "uselang": "en", "type": "item", "limit": max(1, min(limit, 8))})
    full_text = _get({"action": "query", "list": "search", "srsearch": query, "srlimit": max(1, min(limit, 8)), "srnamespace": 0})
    ids = list(dict.fromkeys([item["id"] for item in by_label.get("search", []) if item.get("id")]
                             + [item["title"] for item in (full_text.get("query") or {}).get("search", []) if _qid(item.get("title", ""))]))[:limit]
    facts = candidate_facts(ids)
    return [facts[identifier] for identifier in ids if identifier in facts]


def season_for_year(series_id: str, year: int) -> list[EntityFacts]:
    """Seasons whose "season of" is the series and whose date falls in the year (via the query service)."""
    if not _qid(series_id):
        return []
    query = (f"SELECT DISTINCT ?s WHERE {{ ?s wdt:P3450 wd:{_qid(series_id)} . "
             "{ ?s wdt:P585 ?t } UNION { ?s wdt:P580 ?t } "
             f"FILTER(YEAR(?t) = {int(year)}) }} LIMIT 4")
    key = ("sparql", query)
    with _lock:
        cached = _cache.get(repr(key))
    if cached is None:
        settings = get_settings()
        with httpx.Client(timeout=settings.kg_request_timeout_seconds * 2, headers={"User-Agent": USER_AGENT}) as client:
            response = client.get("https://query.wikidata.org/sparql", params={"query": query, "format": "json"})
            response.raise_for_status()
            cached = [binding["s"]["value"].rsplit("/", 1)[-1] for binding in response.json()["results"]["bindings"]]
        with _lock:
            _cache[repr(key)] = cached
    facts = candidate_facts(cached)
    return [facts[identifier] for identifier in cached if identifier in facts]
