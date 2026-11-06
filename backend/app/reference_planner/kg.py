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


class KG(Protocol):
    source: str

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]: ...
    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]: ...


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
                                                        "props": "labels|descriptions|claims", "languages": "en", "format": "json"})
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
                found[key] = {"label": ((entity.get("labels") or {}).get("en") or {}).get("value", ""),
                              "description": ((entity.get("descriptions") or {}).get("en") or {}).get("value", ""),
                              "claims": claims}
        return found


class RecordingKG:
    """Wraps a KG and keeps every answer, so a compilation can store exactly what it read."""

    def __init__(self, inner: KG) -> None:
        self.inner, self.source = inner, inner.source
        self.selects: dict[str, list[str]] = {}
        self.entities: dict[str, Facts] = {}
        self.properties: set[str] = set()

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        key = query_key(instance_of, constraints)
        if key not in self.selects:
            self.selects[key] = self.inner.select(instance_of, constraints)
        return self.selects[key]

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        missing = [i for i in ids if i not in self.entities]
        if missing:
            self.entities.update(self.inner.facts(missing, properties))
        self.properties |= set(properties)
        return {i: self.entities[i] for i in ids if i in self.entities}

    def snapshot(self) -> dict[str, Any]:
        return {"source": self.source, "selects": self.selects, "facts": self.entities}


class ReplayKG:
    """Answers from a stored snapshot (a compilation's own, or a recorded file); never the network."""

    def __init__(self, snapshot: dict[str, Any], source: str | None = None) -> None:
        self.selects: dict[str, list[str]] = snapshot.get("selects", {})
        self.entities: dict[str, Facts] = snapshot.get("facts", {})
        self.source = source or snapshot.get("source", "recorded")
        # Entities asked for that the snapshot does not hold: unknown to the replay, not missing from the KG.
        self.unrecorded: set[str] = set()

    def select(self, instance_of: list[str], constraints: list[tuple[list[str], str, str | int]]) -> list[str]:
        key = query_key(instance_of, constraints)
        if key not in self.selects:
            raise KGUnavailable("this retrieval was not recorded")
        return self.selects[key]

    def facts(self, ids: list[str], properties: list[str]) -> dict[str, Facts]:
        self.unrecorded |= {i for i in ids if i not in self.entities}
        return {i: self.entities[i] for i in ids if i in self.entities}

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
        known = self.primary.facts(ids, properties)
        missing = [i for i in ids if i not in known]
        return {**known, **(self.fallback.facts(missing, properties) if missing else {})}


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

SEARCH_LIMIT = 8


def _search_key(query: str) -> str:
    return " ".join(query.split()).casefold()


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
    try:
        response = http.get(API, params={"action": "wbsearchentities", "search": query, "language": "en", "uselang": "en",
                                         "type": "item", "limit": SEARCH_LIMIT, "format": "json"})
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise KGUnavailable(f"Wikidata search unavailable ({type(exc).__name__})") from exc
    results = [{"id": item["id"], "label": item.get("label") or item["id"], "description": item.get("description") or ""}
               for item in response.json().get("search", []) if QID.match(item.get("id", ""))]
    return {"source": "Wikidata (live)", "results": results}
