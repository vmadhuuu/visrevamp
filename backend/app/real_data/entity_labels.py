"""Names and descriptions for linked Wikidata entities that arrive as bare IDs.

GRASP's published predictions carry only an entity URI, and an entity outside the cached candidate
search has no stored name, so the interface used to show "Wikidata Q743309". This module keeps a
local store of English labels and descriptions, filled once by an explicit offline command
(`python -m app.cli refresh-entity-labels`), and fills them in when a stored link is displayed.
Rendering never contacts Wikidata; an entity missing from the store keeps its ID.
"""

from __future__ import annotations

import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

STORE = Path(__file__).resolve().parents[2] / "data" / "entity-labels.json"
VERIFIED_STORE = Path(__file__).resolve().parents[2] / "data" / "source-verified-entity-labels.json"
PLACEHOLDER = re.compile(r"^(?:Wikidata\s+)?(Q\d+)$", re.IGNORECASE)
QID = re.compile(r"(Q\d+)$")
BATCH = 50
# Wikimedia's robot policy asks for a contact link in the User-Agent; override with the environment.
USER_AGENT = os.environ.get(
    "VISREVAMP_WIKIDATA_USER_AGENT",
    "VisRevamp/0.1 (https://github.com/vmadhuuu; research prototype) python-httpx",
)


def qid_of(entity: dict[str, Any] | None) -> str | None:
    raw = str((entity or {}).get("uri") or (entity or {}).get("entity_id") or "").strip()
    match = QID.search(raw)
    return match.group(1) if match else None


def is_placeholder(label: str | None, qid: str | None) -> bool:
    """True when a label is only the entity's ID ("Wikidata Q743309", "Q743309") or missing."""
    text = (label or "").strip()
    return not text or bool(PLACEHOLDER.match(text)) or (qid is not None and text == qid)


@lru_cache(maxsize=2)
def _store(signature: float) -> dict[str, dict[str, str]]:
    del signature  # the file's modification time is part of the cache key
    return json.loads(STORE.read_text()) if STORE.exists() else {}


def label_store() -> dict[str, dict[str, str]]:
    known = _store(STORE.stat().st_mtime if STORE.exists() else 0.0)
    verified = _verified_store(VERIFIED_STORE.stat().st_mtime if VERIFIED_STORE.exists() else 0.0)
    return {**known, **verified}


@lru_cache(maxsize=2)
def _verified_store(signature: float) -> dict[str, dict[str, str]]:
    del signature
    return json.loads(VERIFIED_STORE.read_text()) if VERIFIED_STORE.exists() else {}


def display_entity(entity: dict[str, Any] | None) -> dict[str, Any] | None:
    """Resolve the displayed identity from a URI; retain a disagreeing source label."""
    if not entity:
        return entity
    qid = qid_of(entity)
    known = label_store().get(qid or "")
    if not known:
        return entity
    filled = dict(entity)
    source_verified = qid in _verified_store(VERIFIED_STORE.stat().st_mtime if VERIFIED_STORE.exists() else 0.0)
    if known.get("label") and (source_verified or is_placeholder(str(entity.get("label") or ""), qid)):
        filled["label"] = known["label"]
    if known.get("description") and not entity.get("description"):
        filled["description"] = known["description"]
    return filled


def fetch_labels(qids: list[str], client: httpx.Client) -> dict[str, dict[str, str]]:
    """English labels and descriptions from Wikidata's wbgetentities, 50 IDs per request."""
    found: dict[str, dict[str, str]] = {}
    for start in range(0, len(qids), BATCH):
        response = client.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbgetentities",
                "ids": "|".join(qids[start : start + BATCH]),
                "props": "labels|descriptions",
                "languages": "en",
                "format": "json",
            },
        )
        response.raise_for_status()
        time.sleep(0.2)  # stay well under the API's rate limits
        for qid, item in (response.json().get("entities") or {}).items():
            label = ((item.get("labels") or {}).get("en") or {}).get("value")
            description = ((item.get("descriptions") or {}).get("en") or {}).get("value")
            if label or description:
                found[qid] = {"label": label or "", "description": description or ""}
    return found


def refresh_entity_labels(qids: set[str], client: httpx.Client | None = None) -> dict[str, int]:
    """Fetch names for IDs not yet stored and merge them into the local store."""
    store = dict(_store(STORE.stat().st_mtime if STORE.exists() else 0.0))
    missing = sorted(qid for qid in qids if qid not in store)
    owned = client is None
    client = client or httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT})
    try:
        fetched = fetch_labels(missing, client) if missing else {}
    finally:
        if owned:
            client.close()
    store.update(fetched)
    STORE.write_text(json.dumps(store, sort_keys=True, ensure_ascii=False, indent=0))
    _store.cache_clear()
    return {"requested": len(missing), "stored": len(fetched), "total": len(store)}
