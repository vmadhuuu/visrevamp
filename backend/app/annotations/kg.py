from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Protocol

import httpx
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.core.config import get_settings
from app.db.models import KGCandidateCache


class CandidateProvider(Protocol):
    source: str

    def search(self, query: str, limit: int) -> list[dict[str, Any]]: ...


class WikidataCandidateProvider:
    source = "wikidata"

    def __init__(self, client: httpx.Client):
        self.client = client

    def search(self, query: str, limit: int) -> list[dict[str, Any]]:
        response = self.client.get(
            "https://www.wikidata.org/w/api.php",
            params={
                "action": "wbsearchentities",
                "search": query,
                "language": "en",
                "uselang": "en",
                "format": "json",
                "limit": limit,
            },
        )
        response.raise_for_status()
        return [
            {
                "uri": item.get("concepturi")
                or f"http://www.wikidata.org/entity/{item.get('id', '')}",
                "kg_source": self.source,
                "label": item.get("label", ""),
                "description": item.get("description", ""),
                "aliases": item.get("aliases", []),
                "types": [],
                "relevant_properties": {},
                "retrieval_score": max(0.0, 1.0 - index * 0.08),
                "retrieval_method": "wikidata_wbsearchentities",
            }
            for index, item in enumerate(response.json().get("search", []))
            if item.get("id") or item.get("concepturi")
        ]


class DBpediaCandidateProvider:
    source = "dbpedia"

    def __init__(self, client: httpx.Client):
        self.client = client

    def search(self, query: str, limit: int) -> list[dict[str, Any]]:
        response = self.client.get(
            "https://lookup.dbpedia.org/api/search",
            params={"query": query, "maxResults": limit, "format": "JSON"},
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        docs = response.json().get("docs", [])

        def plain(value: str) -> str:
            return re.sub(r"<[^>]+>", "", value)

        return [
            {
                "uri": (item.get("resource") or [""])[0],
                "kg_source": self.source,
                "label": plain((item.get("label") or [""])[0]),
                "description": plain((item.get("comment") or [""])[0]),
                "aliases": [],
                "types": item.get("type", []),
                "relevant_properties": {"categories": item.get("category", [])[:5]},
                "retrieval_score": max(0.0, 1.0 - index * 0.08),
                "retrieval_method": "dbpedia_lookup",
            }
            for index, item in enumerate(docs)
            if item.get("resource")
        ]


class CombinedKGCandidateSearch:
    def __init__(
        self,
        db: Session,
        providers: list[CandidateProvider] | None = None,
    ):
        settings = get_settings()
        self.db = db
        self.limit = settings.cea_max_entity_candidates
        self.retries = settings.kg_max_retries
        self.throttle = settings.kg_throttle_seconds
        self.client = httpx.Client(
            http2=True,
            timeout=settings.kg_request_timeout_seconds,
            headers={
                "User-Agent": "VisRevamp/0.1 (semantic annotation research prototype)",
                "Api-User-Agent": "VisRevamp/0.1 (semantic annotation research prototype)",
            },
        )
        self.providers = providers or [
            WikidataCandidateProvider(self.client),
            DBpediaCandidateProvider(self.client),
        ]

    def close(self) -> None:
        self.client.close()

    def search(
        self,
        query: str,
        context: dict[str, Any],
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        bounded_limit = min(limit or self.limit, self.limit)
        normalized = normalize_surface(query)
        context_hash = hashlib.sha256(
            json.dumps(context, sort_keys=True, default=str).encode()
        ).hexdigest()
        cache_key = hashlib.sha256(
            f"{normalized}|{context_hash}|combined_v2|{bounded_limit}".encode()
        ).hexdigest()
        cached = self.db.get(KGCandidateCache, cache_key)
        if cached and cached.status != "failed":
            return list(cached.candidates)

        collected: list[dict[str, Any]] = []
        errors: list[str] = []
        per_provider = max(1, bounded_limit)
        for provider in self.providers:
            for attempt in range(self.retries + 1):
                try:
                    collected.extend(provider.search(query, per_provider))
                    break
                except (httpx.HTTPError, ValueError, KeyError) as exc:
                    if attempt == self.retries:
                        errors.append(f"{provider.source}: {exc}")
                    else:
                        time.sleep(min(0.25 * (attempt + 1), 1.0))
            if self.throttle:
                time.sleep(self.throttle)

        deduplicated: list[dict[str, Any]] = []
        seen: set[str] = set()
        for candidate in sorted(
            collected,
            key=lambda item: (-float(item.get("retrieval_score", 0)), item.get("uri", "")),
        ):
            uri = candidate.get("uri", "")
            if not uri or uri in seen:
                continue
            seen.add(uri)
            deduplicated.append(candidate)
            if len(deduplicated) >= bounded_limit:
                break
        entry = cached or KGCandidateCache(
            cache_key=cache_key,
            normalized_query=normalized,
            context_hash=context_hash,
            provider="combined",
            candidates=[],
            status="failed",
            error=None,
        )
        entry.candidates = deduplicated
        entry.status = "partial" if errors and deduplicated else "failed" if errors else "complete"
        entry.error = "; ".join(errors) or None
        if cached is None:
            self.db.add(entry)
        self.db.commit()
        return deduplicated
