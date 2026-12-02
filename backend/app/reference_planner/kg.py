"""Knowledge-graph access for convention compilation: retrieval and fact lookup, kept separate.

- select(): RETRIEVAL. Entities satisfying a target rule's constraints, from the Wikidata query
  service. This is how a target absent from every linker's candidates is found (a club-season item,
  a national team).
- facts(): the entities' own statements (labels and the claims a rule names), from the Wikidata
  entity API. VERIFICATION reads only these, never select()'s answer, so a retrieved target is
  checked against its own statements rather than against the query that found it.

Every call is made only by an explicit compile action. RecordingKG keeps what was read; the
compilation stores it, and ReplayKG answers from it, so verification and preview recompute offline
and deterministically (no network call ever comes from a read or a preview). A missing answer in a
replay is KGUnavailable: the affected checks become indeterminate, never supported.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.core.config import get_settings
from app.real_data.entity_labels import USER_AGENT

API = "https://www.wikidata.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
QID = re.compile(r"^Q[1-9]\d*$")
PID = re.compile(r"^P[1-9]\d*$")
LIMIT = 5
SEARCH_LIMIT = 8
# English, then Wikidata's language-independent "mul" label: many items (films, people) now carry their English
# name only as "mul", and an English-only request returned them with an empty label, so verification dropped them
# as "not in Wikidata" (found by the EuroVis evaluation, revision 1).
LANGUAGES = "en|mul"


def english(values: dict[str, Any] | None) -> str:
    """The English value of a labels/descriptions map, else its "mul" value, else empty."""
    values = values or {}
    return ((values.get("en") or values.get("mul")) or {}).get("value", "")


def _search_key(query: str) -> str:
    return " ".join(query.split()).casefold()


class KGUnavailable(RuntimeError):
    pass


Facts = dict[str, Any]  # {"label": str, "description": str, "claims": {pid: [qid or "+YYYY-MM-DD"]}}


def query_key(instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> str:
    """A stable key for one retrieval: the same constraints are one query."""
    return json.dumps({"instance_of": sorted(instance_of), "constraints": sorted([sorted(p), c, v] for p, c, v in constraints)}, sort_keys=True)


def sparql(instance_of: list[str], constraints: list[tuple[list[str], str, str | int]], limit: int = LIMIT) -> str:
    """The query for a target rule with resolved values. Ids and years are validated (no injection)."""
    lines: list[str] = []
    for index, (properties, compare, value) in enumerate(constraints):
        if not all(PID.match(p) for p in properties):
            raise ValueError("invalid property id")
        if compare == "entity":
            if not QID.match(str(value)):
                raise ValueError("invalid entity id")
            lines.append("{ " + " } UNION { ".join(f"?t wdt:{p} wd:{value} ." for p in properties) + " }")
        elif compare == "text":
            # A plain string literal: json.dumps escapes quotes and backslashes as SPARQL expects.
            literal = json.dumps(str(value)[:200], ensure_ascii=False)
            lines.append("{ " + " } UNION { ".join(f"?t wdt:{p} {literal} ." for p in properties) + " }")
        else:
            lines.append("{ " + " } UNION { ".join(f"?t wdt:{p} ?v{index} ." for p in properties) + " }"
                         f" FILTER(YEAR(?v{index}) = {int(value)})")
    if instance_of:
        if not all(QID.match(q) for q in instance_of):
            raise ValueError("invalid type id")
        lines.append("?t wdt:P31 ?type . VALUES ?type { " + " ".join(f"wd:{q}" for q in instance_of) + " }")
    return "SELECT DISTINCT ?t WHERE { " + " ".join(lines) + f" }} LIMIT {int(limit)}"


Hit = dict[str, str]  # {"id": QID, "label": str, "description": str}


class KG(Protocol):
    source: str

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]: ...
    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]: ...
    def search(self, query: str) -> list[Hit]: ...


class WikidataKG:
    """Live Wikidata (explicit compile actions only)."""

    source = "Wikidata (live)"

    def __init__(self, client: httpx.Client | None = None) -> None:
        settings = get_settings()
        self.client = client or httpx.Client(timeout=settings.kg_request_timeout_seconds * 3, headers={"User-Agent": USER_AGENT})

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        try:
            response = self.client.get(SPARQL, params={"query": sparql(instance_of, constraints), "format": "json"})
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise KGUnavailable(f"Wikidata query service unavailable ({type(exc).__name__})") from exc
        return [b["t"]["value"].rsplit("/", 1)[-1] for b in response.json()["results"]["bindings"]]

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        wanted = sorted({i for i in ids if QID.match(i)})
        found: dict[str, Facts] = {}
        for start in range(0, len(wanted), 50):
            try:
                response = self.client.get(API, params={"action": "wbgetentities", "ids": "|".join(wanted[start:start + 50]),
                                                        "props": "labels|descriptions|claims", "languages": LANGUAGES, "format": "json"})
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise KGUnavailable(f"Wikidata entity API unavailable ({type(exc).__name__})") from exc
            for key, entity in (response.json().get("entities") or {}).items():
                if "missing" in entity:
                    continue
                claims: dict[str, list[str]] = {}
                for prop in properties:
                    for claim in (entity.get("claims") or {}).get(prop, []):
                        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                        if isinstance(value, dict) and value.get("id"):
                            claims.setdefault(prop, []).append(value["id"])
                        elif isinstance(value, dict) and value.get("time"):
                            claims.setdefault(prop, []).append(value["time"][:11])
                        elif isinstance(value, str):  # a string statement (a taxon name, an identifier)
                            claims.setdefault(prop, []).append(value)
                found[key] = {"label": english(entity.get("labels")), "description": english(entity.get("descriptions")),
                              "claims": claims}
        return found

    def search(self, query: str) -> list[Hit]:
        """Items whose label or alias matches `query` (wbsearchentities): candidate RETRIEVAL for contextual
        inference, by a name the context supports. Recorded like every other answer; never verification."""
        return search_hits(query, self.client)


def search_hits(query: str, client: httpx.Client, limit: int = SEARCH_LIMIT) -> list[Hit]:
    try:
        response = client.get(API, params={"action": "wbsearchentities", "search": query[:200], "language": "en", "uselang": "en",
                                           "type": "item", "limit": limit, "format": "json"})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KGUnavailable(f"Wikidata search unavailable ({type(exc).__name__})") from exc
    return [{"id": item["id"], "label": item.get("label") or item["id"], "description": item.get("description") or ""}
            for item in response.json().get("search", []) if QID.match(item.get("id", ""))]


def property_info(kg: WikidataKG, pids: list[str]) -> dict[str, dict[str, Any]]:
    """Wikidata's own metadata for properties: label, datatype and the classes its subject type
    constraint allows (used to check a proposed interpretation, never while rendering)."""
    wanted = sorted({p for p in pids if PID.match(p)})
    if not wanted:
        return {}
    try:
        response = kg.client.get(API, params={"action": "wbgetentities", "ids": "|".join(wanted), "props": "labels|datatype|claims", "languages": LANGUAGES, "format": "json"})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KGUnavailable(f"Wikidata entity API unavailable ({type(exc).__name__})") from exc
    out: dict[str, dict[str, Any]] = {}
    for pid, entity in (response.json().get("entities") or {}).items():
        if "missing" in entity:
            out[pid] = {"label": "", "datatype": "", "subject_types": [], "missing": True}
            continue
        subject_types = []
        for claim in (entity.get("claims") or {}).get("P2302", []):
            if ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id") == SUBJECT_TYPE_CONSTRAINT:
                subject_types += [q["datavalue"]["value"]["id"] for q in (claim.get("qualifiers") or {}).get("P2308", []) if q.get("datavalue")]
        out[pid] = {"label": english(entity.get("labels")) or pid, "datatype": entity.get("datatype", ""), "subject_types": subject_types[:8]}
    return out


def connecting_properties(kg: WikidataKG, instance_of: list[str], value: str, limit: int = 5) -> list[dict[str, Any]]:
    """The properties that actually link instances of these types to this entity in Wikidata, most used
    first: grounded candidates for a relation, never invented ones."""
    if not value or not QID.match(value) or not instance_of or not all(QID.match(q) for q in instance_of):
        return []
    query = ("SELECT ?p (COUNT(DISTINCT ?t) AS ?n) WHERE { ?t wdt:P31 ?type . VALUES ?type { " + " ".join(f"wd:{q}" for q in instance_of)
             + f" }} ?t ?direct wd:{value} . ?p wikibase:directClaim ?direct . }} GROUP BY ?p ORDER BY DESC(?n) LIMIT {int(limit)}")
    try:
        response = kg.client.get(SPARQL, params={"query": query, "format": "json"})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KGUnavailable(f"Wikidata query service unavailable ({type(exc).__name__})") from exc
    found = [(b["p"]["value"].rsplit("/", 1)[-1], int(b["n"]["value"])) for b in response.json()["results"]["bindings"]]
    labels = property_info(kg, [pid for pid, _ in found]) if found else {}
    return [{"id": pid, "label": labels.get(pid, {}).get("label", pid), "count": n} for pid, n in found]


SUBJECT_TYPE_CONSTRAINT = "Q21503250"  # Wikidata's "subject type constraint" on a property (P2302)


def merge_facts(old: Facts | None, new: Facts) -> Facts:
    """One entity's record from two reads of different properties: the union of their statements."""
    if not old:
        return new
    return {**old, **{key: value for key, value in new.items() if key != "claims"},
            "claims": {**(old.get("claims") or {}), **(new.get("claims") or {})}}


def merge_snapshot(into: dict[str, Any], snapshot: dict[str, Any]) -> None:
    """Accumulate a snapshot into a cache (draft previews): statements and fetched properties are unioned
    per entity, so a later read of another property never loses, or is mistaken for, an earlier one."""
    into.setdefault("selects", {}).update(snapshot.get("selects", {}))
    into.setdefault("searches", {}).update(snapshot.get("searches", {}))
    facts, fetched = into.setdefault("facts", {}), into.setdefault("fetched", {})
    for entity, record in snapshot.get("facts", {}).items():
        facts[entity] = merge_facts(facts.get(entity), record)
    for entity, properties in (snapshot.get("fetched") or {}).items():
        fetched[entity] = sorted(set(fetched.get(entity, [])) | set(properties))


class RecordingKG:
    """Wraps a KG and keeps every answer, so a compilation can store exactly what it read. Per entity it
    records WHICH properties were read: a statement missing from a property that was read is a confirmed
    absence; a property that was never read is unknown and is fetched when a later evaluation needs it."""

    def __init__(self, inner: KG) -> None:
        self.inner, self.source = inner, inner.source
        self.selects: dict[str, list[str]] = {}
        self.searches: dict[str, list[Hit]] = {}
        self.entities: dict[str, Facts] = {}
        self.fetched: dict[str, set[str]] = {}
        self.properties: set[str] = set()
        self._lock = threading.Lock()  # contextual retrieval reads concurrently; merges must not interleave

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        key = query_key(instance_of, constraints)
        if key not in self.selects:
            self.selects[key] = self.inner.select(instance_of, constraints)
        return self.selects[key]

    def search(self, query: str) -> list[Hit]:
        key = _search_key(query)
        if key not in self.searches:
            self.searches[key] = self.inner.search(query)
        return self.searches[key]

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        wanted = set(properties)
        missing = [i for i in ids if i not in self.entities or not wanted <= self.fetched.get(i, set())]
        answer = self.inner.facts(missing, properties) if missing else {}
        with self._lock:
            for entity, record in answer.items():
                self.entities[entity] = merge_facts(self.entities.get(entity), record)
                self.fetched[entity] = self.fetched.get(entity, set()) | wanted
            self.properties |= wanted
            return {i: self.entities[i] for i in ids if i in self.entities}

    def snapshot(self) -> dict[str, Any]:
        return {"source": self.source, "selects": self.selects, "searches": self.searches, "facts": self.entities,
                "fetched": {entity: sorted(properties) for entity, properties in self.fetched.items()}}


class ReplayKG:
    """Answers from a stored snapshot (a compilation's own, or a recorded file); never the network."""

    def __init__(self, snapshot: dict[str, Any], source: str | None = None) -> None:
        self.selects: dict[str, list[str]] = snapshot.get("selects", {})
        self.searches: dict[str, list[Hit]] = snapshot.get("searches", {})
        self.entities: dict[str, Facts] = snapshot.get("facts", {})
        self.source = source or snapshot.get("source", "recorded")
        # Which properties were read per entity. Absent in snapshots recorded before this was kept: those
        # replay as they were pinned (an entity's record stands for every property asked of it).
        fetched = snapshot.get("fetched")
        self.fetched: dict[str, set[str]] | None = {entity: set(props) for entity, props in fetched.items()} if fetched is not None else None
        # Entities asked for that the snapshot does not hold (or not for the asked properties): unknown to
        # the replay, not missing from the KG.
        self.unrecorded: set[str] = set()

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        key = query_key(instance_of, constraints)
        if key not in self.selects:
            raise KGUnavailable("this retrieval was not recorded")
        return self.selects[key]

    def search(self, query: str) -> list[Hit]:
        key = _search_key(query)
        if key not in self.searches:
            raise KGUnavailable("this search was not recorded")
        return self.searches[key]

    def covers(self, entity: str, properties: list[str], legacy_present_only: bool = False) -> bool:
        """Whether the snapshot recorded these properties of the entity. A legacy snapshot (no fetched
        record) covers its pinned entities; when chained to a live KG it covers only the properties it
        holds statements for, so a newly needed property is fetched instead of assumed absent."""
        if entity not in self.entities:
            return False
        if self.fetched is not None:
            return set(properties) <= self.fetched.get(entity, set())
        return not legacy_present_only or set(properties) <= set(self.entities[entity].get("claims") or {})

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        known = [i for i in ids if self.covers(i, properties)]
        self.unrecorded |= set(ids) - set(known)
        return {i: self.entities[i] for i in known}

    @classmethod
    def from_file(cls, path: Path) -> ReplayKG:
        return cls(json.loads(path.read_text(encoding="utf-8")), source=f"recorded Wikidata ({path.name})")


class ChainKG:
    """A recorded snapshot first (an earlier compilation of the same interpretation), then a fallback
    for anything it did not record. Recompiling after an amendment reuses the evidence it was
    previewed on, and only new questions reach the fallback."""

    def __init__(self, primary: ReplayKG, fallback: KG) -> None:
        self.primary, self.fallback = primary, fallback
        self.source = f"{primary.source}, then {fallback.source} for new questions"

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        try:
            return self.primary.select(instance_of, constraints)
        except KGUnavailable:
            return self.fallback.select(instance_of, constraints)

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        known = {i: self.primary.entities[i] for i in ids if self.primary.covers(i, properties, legacy_present_only=True)}
        missing = [i for i in ids if i not in known]
        return {**known, **(self.fallback.facts(missing, properties) if missing else {})}

    def search(self, query: str) -> list[Hit]:
        try:
            return self.primary.search(query)
        except KGUnavailable:
            return self.fallback.search(query)


def compile_kg(case_id: str) -> KG:
    """The KG an explicit compile action reads: recorded answers when configured (a snapshot file, or a
    directory of <case id>.json snapshots; tests and offline demonstrations), otherwise live Wikidata."""
    replay = get_settings().reference_kg_replay
    if not replay:
        return WikidataKG()
    path = Path(replay)
    return ReplayKG.from_file(path / f"{case_id}.json" if path.is_dir() else path)


def year_of(value: str) -> int | None:
    found = re.match(r"^[+-]?(\d{4})", value)
    return int(found.group(1)) if found else None


# ---- entity search (a reviewer's explicit "Search Wikidata" in View 3) ---------------------------

def search_entities(query: str, client: httpx.Client | None = None) -> dict[str, Any]:
    """Wikidata items whose label or alias matches `query` (wbsearchentities, English), for the reviewer
    to choose a target no linker offered. With REFERENCE_KG_REPLAY set, recorded answers only
    (<replay dir>/search.json); an unrecorded query is KGUnavailable. Never called while rendering."""
    key = _search_key(query)
    replay = get_settings().reference_kg_replay
    if replay:
        path = Path(replay) / "search.json" if Path(replay).is_dir() else Path(replay).with_name("search.json")
        recorded = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if key not in recorded:
            raise KGUnavailable("this search was not recorded")
        return {"source": f"recorded Wikidata ({path.name})", "results": recorded[key]}
    http = client or httpx.Client(timeout=get_settings().kg_request_timeout_seconds * 3, headers={"User-Agent": USER_AGENT})
    return {"source": "Wikidata (live)", "results": search_hits(query, http)}
