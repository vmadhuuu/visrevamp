"""Shared paths, normalization, I/O, the Wikidata client and the cost ledger.

Gold isolation: gold annotations live only under ``data/gold``. Modules that build agent inputs
(``agent.py``, ``linker_lookup.py``) never import ``GOLD`` and ``assert_no_gold_path`` guards every
file they open. Only ``import_datasets``, ``audit``, ``select_populations`` and ``evaluate`` read gold.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
RAW = ROOT / "data" / "raw"
EXTERNAL = REPO / "data" / "manifests" / "external"
CORPUS = ROOT / "data" / "corpus"  # label-free occurrences and source context (agent-visible)
GOLD = ROOT / "data" / "gold"  # evaluation-only
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "outputs"
DATASETS = ("toughtables", "biodivtab", "aida")
USER_AGENT = "VisRevamp-research/0.1 (UC Davis entity-link repair study; mvenkat@ucdavis.edu) python-httpx"

QID_RE = re.compile(r"(Q\d+)$")


def assert_no_gold_path(path: Path | str) -> None:
    resolved = Path(path).resolve()
    if GOLD.resolve() in resolved.parents or resolved == GOLD.resolve():
        raise PermissionError(f"agent-side code attempted to read gold data: {resolved}")


def qid(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() == "NIL":
        return None
    match = QID_RE.search(text.rstrip("/"))
    return match.group(1) if match else None


# --------------------------------------------------------------------------------------------
# Mention normalization
# --------------------------------------------------------------------------------------------

_SPACE = re.compile(r"\s+")
_EDGE_PUNCT = re.compile(r"^[\s\"'`“”‘’()\[\]{}.,;:*]+|[\s\"'`“”‘’()\[\]{}.,;:*]+$")


def exact_key(mention: str) -> str:
    """Exact surface: only surrounding whitespace removed."""
    return mention.strip()


def conservative_key(mention: str) -> str:
    """Unicode NFKC, case-folded, whitespace collapsed, surrounding quotes/brackets/periods removed.

    Diacritics, inner punctuation, word order and abbreviations are preserved, so distinct names
    such as "Bara" and "Bára" or "U.S." and "US" stay distinct.
    """
    text = unicodedata.normalize("NFKC", mention).casefold()
    text = _SPACE.sub(" ", text)
    return _EDGE_PUNCT.sub("", text)


# --------------------------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------------------------

def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))


_append_lock = threading.Lock()


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _append_lock, path.open("a") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n")


def stable_hash(value: Any, length: int = 16) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:length]


# --------------------------------------------------------------------------------------------
# Wikidata (live API, disk-cached). Adapted from backend/app/evaluation/agent_repair_context_pilot.py
# with its own cache, and full-text search merged into label search as in app/wikidata_facts.py.
# --------------------------------------------------------------------------------------------

KEY_PROPERTIES = {
    "P31": "instance of", "P279": "subclass of", "P361": "part of", "P17": "country", "P131": "located in",
    "P641": "sport", "P118": "league", "P571": "inception", "P576": "dissolved", "P580": "start time",
    "P582": "end time", "P27": "citizenship", "P106": "occupation", "P569": "born", "P570": "died",
    "P54": "member of sports team", "P413": "position played", "P102": "member of political party",
    "P39": "position held", "P36": "capital", "P1376": "capital of", "P150": "contains", "P159": "headquarters",
    "P452": "industry", "P136": "genre", "P264": "record label", "P495": "country of origin",
    "P105": "taxon rank", "P171": "parent taxon", "P225": "taxon name", "P1843": "taxon common name",
    "P1082": "population", "P625": "coordinates",
}


class Wikidata:
    def __init__(self, cache: Path = CACHE / "wikidata") -> None:
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT})
        self.lock = threading.Lock()
        self.last = 0.0
        self.network_calls = 0

    def _get(self, params: dict[str, Any], url: str = "https://www.wikidata.org/w/api.php") -> dict[str, Any]:
        key = stable_hash([url, params], 24)
        path = self.cache / key[:2] / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        for attempt in range(5):
            with self.lock:  # polite: at most ~5 requests/second overall
                wait = 0.2 - (time.monotonic() - self.last)
                if wait > 0:
                    time.sleep(wait)
                self.last = time.monotonic()
                self.network_calls += 1
            try:
                response = self.client.get(url, params={**params, "format": "json"})
                if response.status_code == 429 or response.status_code >= 500:
                    time.sleep(3 * (attempt + 1))
                    continue
                response.raise_for_status()
                data = response.json()
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data))
                return data
            except (httpx.HTTPError, json.JSONDecodeError):
                time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"Wikidata request failed: {params}")

    def label_search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        limit = max(1, min(10, int(limit)))
        data = self._get({"action": "wbsearchentities", "search": query[:200], "language": "en", "uselang": "en", "type": "item", "limit": limit})
        return [{"id": i.get("id"), "label": i.get("label"), "description": i.get("description")} for i in data.get("search", []) if i.get("id")]

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        """Label/alias prefix search merged with full-text search (label hits first)."""
        limit = max(1, min(10, int(limit)))
        hits = self.label_search(query, limit)
        full = self._get({"action": "query", "list": "search", "srsearch": query[:200], "srlimit": limit, "srnamespace": 0})
        seen = {h["id"] for h in hits}
        extra = [item["title"] for item in (full.get("query") or {}).get("search", []) if qid(item.get("title")) and item["title"] not in seen]
        if extra:
            entities = self._get({"action": "wbgetentities", "ids": "|".join(extra[:limit]), "props": "labels|descriptions", "languages": "en"}).get("entities") or {}
            for identifier in extra[:limit]:
                entity = entities.get(identifier) or {}
                hits.append({"id": identifier, "label": ((entity.get("labels") or {}).get("en") or {}).get("value"),
                             "description": ((entity.get("descriptions") or {}).get("en") or {}).get("value")})
        return hits[: limit + 4]

    def labels(self, ids: list[str]) -> dict[str, str]:
        out: dict[str, str] = {}
        ids = sorted(set(ids))
        for start in range(0, len(ids), 50):
            data = self._get({"action": "wbgetentities", "ids": "|".join(ids[start:start + 50]), "props": "labels", "languages": "en"})
            for key, entity in (data.get("entities") or {}).items():
                out[key] = ((entity.get("labels") or {}).get("en") or {}).get("value", key)
        return out

    def inspect(self, entity_id: str) -> dict[str, Any]:
        entity_id = (qid(entity_id) or "").upper()
        if not entity_id:
            return {"id": None, "exists": False, "error": "not a Wikidata item ID"}
        data = self._get({"action": "wbgetentities", "ids": entity_id, "props": "labels|descriptions|aliases|claims|sitelinks",
                          "languages": "en", "sitefilter": "enwiki", "redirects": "yes"})
        entities = data.get("entities") or {}
        if not entities:
            return {"id": entity_id, "exists": False}
        key, entity = next(iter(entities.items()))
        if "missing" in entity:
            return {"id": entity_id, "exists": False}
        claims = entity.get("claims") or {}
        values: dict[str, list[str]] = {}
        refs: set[str] = set()
        for prop in KEY_PROPERTIES:
            for claim in (claims.get(prop) or [])[:6]:
                value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
                if isinstance(value, dict) and value.get("id"):
                    values.setdefault(prop, []).append(value["id"])
                    refs.add(value["id"])
                elif isinstance(value, dict) and value.get("time"):
                    values.setdefault(prop, []).append(value["time"].lstrip("+")[:10])
                elif isinstance(value, dict) and "amount" in value:
                    values.setdefault(prop, []).append(str(value["amount"]).lstrip("+"))
                elif isinstance(value, dict) and "latitude" in value:
                    values.setdefault(prop, []).append(f"{value['latitude']:.3f},{value['longitude']:.3f}")
                elif isinstance(value, str):
                    values.setdefault(prop, []).append(value)
                elif isinstance(value, dict) and value.get("text"):
                    values.setdefault(prop, []).append(value["text"])
        names = self.labels(sorted(refs)) if refs else {}
        return {
            "id": key,
            "exists": True,
            "redirected_from": entity_id if key != entity_id else None,
            "label": ((entity.get("labels") or {}).get("en") or {}).get("value"),
            "description": ((entity.get("descriptions") or {}).get("en") or {}).get("value"),
            "aliases": [a.get("value") for a in ((entity.get("aliases") or {}).get("en") or [])[:6]],
            "enwiki_title": ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title"),
            "properties": {KEY_PROPERTIES[p]: [f"{names[v]} [{v}]" if v in names else v for v in vs] for p, vs in values.items()},
        }

    def enwiki_titles_to_qids(self, titles: list[str]) -> dict[str, str | None]:
        """Current enwiki title -> QID (following Wikipedia redirects is not done here)."""
        out: dict[str, str | None] = {}
        for start in range(0, len(titles), 50):
            batch = titles[start:start + 50]
            data = self._get({"action": "wbgetentities", "sites": "enwiki", "titles": "|".join(batch), "props": "sitelinks", "sitefilter": "enwiki"})
            found = {}
            for key, entity in (data.get("entities") or {}).items():
                title = ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title")
                if title and "missing" not in entity:
                    found[title] = key
            for title in batch:
                out[title] = found.get(title.replace("_", " "))
        return out


# --------------------------------------------------------------------------------------------
# Cost accounting
# --------------------------------------------------------------------------------------------

MODEL_CONFIG = json.loads((ROOT / "configs" / "model.json").read_text()) if (ROOT / "configs" / "model.json").exists() else {}


def price_usd(usage: dict[str, int], prices: dict[str, float] | None = None) -> float:
    """Conservative: uncached input billed at the cache-write rate."""
    prices = prices or MODEL_CONFIG["prices_per_million_usd"]
    cached = usage.get("cached_input_tokens", 0)
    uncached = max(0, usage.get("input_tokens", 0) - cached)
    return (uncached * prices["cache_write_input"] + cached * prices["cached_input"] + usage.get("output_tokens", 0) * prices["output"]) / 1e6


LEDGER = OUT / "cost_ledger.jsonl"


def total_spent() -> float:
    return round(sum(r.get("cost_usd", 0.0) for r in read_jsonl(LEDGER)), 6)
