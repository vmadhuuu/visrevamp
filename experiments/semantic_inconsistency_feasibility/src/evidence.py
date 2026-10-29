"""Knowledge-base evidence for candidate groups (no model calls; live Wikidata/Wikipedia, disk-cached).

- ``facts(qids)``        selected Wikidata statements via the Wikidata Query Service, plus labels,
                         descriptions, the enwiki title and item redirects (merged items).
- ``kind(f)``            coarse entity kind from P31 labels (team, country, historical_state, place,
                         person, party, event, taxon, work, organization, other).
- ``relation(a, b)``     typed relation between two incompatible reference answers:
                         nil_vs_linked, merged_items, historical_succession, part_whole,
                         team_vs_place, same_kind_distinct, different_kind.
- ``wikipedia_at(title, when)``  the enwiki page as of a timestamp (first 300 characters), used for
                         historical provenance: shows whether a title was a redirect in 2010.

Relation typing is descriptive evidence, not a verdict: team_vs_place is consistent with both a
legitimate contextual difference and a convention disagreement.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import DATA, Wikidata, stable_hash

CACHE = DATA / "cache"
WDQS = "https://query.wikidata.org/sparql"
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
PROPS = {
    "P31": "instance of", "P279": "subclass of", "P361": "part of", "P527": "has part", "P131": "located in",
    "P150": "contains", "P17": "country", "P171": "parent taxon", "P1365": "replaces", "P1366": "replaced by",
    "P155": "follows", "P156": "followed by", "P460": "said to be the same as", "P1889": "different from",
    "P576": "dissolved", "P571": "inception", "P641": "sport", "P118": "league", "P3450": "sports season of",
    "P1344": "participant in", "P463": "member of",
}
SUCCESSION = {"P1365", "P1366", "P155", "P156", "P460"}
PART_WHOLE = {"P279", "P361", "P527", "P131", "P150", "P171"}


class Evidence:
    def __init__(self) -> None:
        self.wd = Wikidata(CACHE / "wikidata")
        self.client = httpx.Client(timeout=90, headers={"User-Agent": self.wd.client.headers["User-Agent"]})
        self.store_path = CACHE / "facts.json"
        self.store: dict[str, Any] = json.loads(self.store_path.read_text()) if self.store_path.exists() else {}

    def save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(json.dumps(self.store))

    def _sparql(self, query: str) -> list[dict[str, Any]]:
        key = stable_hash(query, 24)
        path = CACHE / "wdqs" / key[:2] / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text())
        for attempt in range(5):
            try:
                response = self.client.post(WDQS, data={"query": query, "format": "json"})
                if response.status_code in (429, 500, 502, 503, 504):
                    time.sleep(5 * (attempt + 1))
                    continue
                response.raise_for_status()
                rows = response.json()["results"]["bindings"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(rows))
                time.sleep(0.5)
                return rows
            except (httpx.HTTPError, json.JSONDecodeError, KeyError):
                time.sleep(5 * (attempt + 1))
        raise RuntimeError("WDQS request failed")

    def facts(self, qids: list[str]) -> dict[str, Any]:
        todo = sorted({q for q in qids if q and q != "NIL" and q not in self.store})
        values = " ".join(f"wd:{q}" for q in PROPS)
        for start in range(0, len(todo), 150):
            batch = todo[start:start + 150]
            items = " ".join(f"wd:{q}" for q in batch)
            query = f"""SELECT ?item ?target ?p ?v ?label ?desc ?title WHERE {{
              VALUES ?item {{ {items} }}
              OPTIONAL {{ ?item owl:sameAs ?target }}
              OPTIONAL {{ ?item rdfs:label ?label FILTER(lang(?label)='en') }}
              OPTIONAL {{ ?item schema:description ?desc FILTER(lang(?desc)='en') }}
              OPTIONAL {{ ?title schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}
              OPTIONAL {{ VALUES ?prop {{ {values} }} ?prop wikibase:directClaim ?p . ?item ?p ?v }}
            }}"""
            rows = self._sparql(query)
            for q in batch:
                self.store[q] = {"label": None, "description": None, "enwiki": None, "redirect_to": None, "claims": {}}
            for r in rows:
                q = r["item"]["value"].rsplit("/", 1)[-1]
                f = self.store[q]
                if "target" in r:
                    f["redirect_to"] = r["target"]["value"].rsplit("/", 1)[-1]
                if "label" in r:
                    f["label"] = r["label"]["value"]
                if "desc" in r:
                    f["description"] = r["desc"]["value"]
                if "title" in r:
                    f["enwiki"] = r["title"]["value"].rsplit("/", 1)[-1]
                if "p" in r:
                    prop = r["p"]["value"].rsplit("/", 1)[-1]
                    value = r["v"]["value"].rsplit("/", 1)[-1] if r["v"]["type"] == "uri" else r["v"]["value"][:10]
                    f["claims"].setdefault(prop, [])
                    if value not in f["claims"][prop]:
                        f["claims"][prop].append(value)
        redirected = [f["redirect_to"] for q in qids if (f := self.store.get(q)) and f.get("redirect_to") and f["redirect_to"] not in self.store]
        if redirected:
            self.facts(redirected)
        classes = sorted({c for q in qids if q in self.store for c in self.store[q]["claims"].get("P31", []) if f"label:{c}" not in self.store})
        if classes:
            for c, label in self.wd.labels(classes).items():
                self.store[f"label:{c}"] = label
        return {q: self.store.get(q) for q in qids}

    def class_labels(self, q: str) -> list[str]:
        f = self.store.get(q) or {}
        return [str(self.store.get(f"label:{c}", c)).lower() for c in f.get("claims", {}).get("P31", [])]

    def kind(self, q: str) -> str:
        if q == "NIL":
            return "nil"
        f = self.store.get(q) or {}
        labels = " ; ".join(self.class_labels(q))
        claims = f.get("claims", {})
        if any(w in labels for w in ("team", "club", "franchise")) or ("P641" in claims and "P118" in claims):
            return "team"
        if "human" in labels:
            return "person"
        if any(w in labels for w in ("historical country", "former", "historical state", "historical unrecognized state")) or (
                "country" in labels and "P576" in claims):
            return "historical_state"
        if any(w in labels for w in ("sovereign state", "country", "dependent territory", "constituent country")):
            return "country"
        if "political party" in labels:
            return "party"
        if "taxon" in labels:
            return "taxon"
        if any(w in labels for w in ("season", "tournament", "championship", "election", "competition", "edition", "event", "race", "olympic")):
            return "event"
        if any(w in labels for w in ("city", "town", "municipality", "village", "county", "region", "province", "settlement", "capital",
                                     "borough", "district", "island", "river", "lake", "mountain", "state of", "federated state", "territory",
                                     "neighborhood", "suburb", "u.s. state", "federated state", "state of australia", "commune", "prefecture", "census", "drainage basin", "watercourse")):
            return "place"
        if any(w in labels for w in ("film", "album", "song", "single", "book", "novel", "television", "series", "video game", "episode", "work")):
            return "work"
        if any(w in labels for w in ("organization", "company", "business", "university", "school", "agency", "association", "enterprise")):
            return "organization"
        return "other"

    def _linked(self, a: str, b: str, props: set[str]) -> str | None:
        for x, y in ((a, b), (b, a)):
            claims = (self.store.get(x) or {}).get("claims", {})
            for p in props:
                if y in claims.get(p, []):
                    return f"{x} {PROPS[p]} {y}"
        return None

    def relation(self, a: str, b: str) -> tuple[str, str]:
        """Relation between two reference answers (each a single QID or NIL)."""
        if "NIL" in (a, b):
            return "nil_vs_linked", ""
        fa, fb = self.store.get(a) or {}, self.store.get(b) or {}
        ra, rb = fa.get("redirect_to") or a, fb.get("redirect_to") or b
        if ra == rb:
            return "merged_items", f"{a} and {b} resolve to {ra}"
        if why := self._linked(ra, rb, SUCCESSION):
            return "historical_succession", why
        ka, kb = self.kind(ra), self.kind(rb)
        if "historical_state" in (ka, kb) and {ka, kb} <= {"historical_state", "country", "place"} and (shared := _shared_words(fa, fb)):
            return "historical_succession", f"kinds {ka}/{kb}; shared name {shared}"
        if why := self._linked(ra, rb, PART_WHOLE):
            return "part_whole", why
        if "team" in (ka, kb) and ({ka, kb} & {"country", "historical_state", "place"}):
            return "team_vs_place", f"kinds {ka}/{kb}"
        if why := self._linked(ra, rb, {"P17"}):
            return "part_whole", why
        if ka == kb:
            return "same_kind_distinct", f"kind {ka}"
        return "different_kind", f"kinds {ka}/{kb}"

    def card(self, q: str) -> dict[str, Any]:
        if q == "NIL":
            return {"id": "NIL"}
        f = self.store.get(q) or {}
        return {"id": q, "label": f.get("label"), "description": f.get("description"), "enwiki": f.get("enwiki"),
                "redirect_to": f.get("redirect_to"), "instance_of": self.class_labels(q)[:4], "kind": self.kind(q),
                "dissolved": f.get("claims", {}).get("P576", [None])[0], "inception": f.get("claims", {}).get("P571", [None])[0]}

    def wikipedia_at(self, title: str, when: str = "2010-08-17T00:00:00Z") -> dict[str, Any]:
        """The enwiki page as it was at ``when`` (latest revision not after it)."""
        data = self.wd._get({"action": "query", "prop": "revisions", "titles": title.replace("_", " "), "rvlimit": 1, "rvstart": when,
                             "rvdir": "older", "rvprop": "timestamp|content", "rvslots": "main", "formatversion": 2}, url=WIKIPEDIA)
        pages = (data.get("query") or {}).get("pages") or []
        if not pages or pages[0].get("missing") or not pages[0].get("revisions"):
            return {"title": title, "as_of": when, "exists": False}
        rev = pages[0]["revisions"][0]
        content = ((rev.get("slots") or {}).get("main") or {}).get("content", "")
        redirect = content.split("]]")[0].split("[[")[-1] if content.lstrip().upper().startswith("#REDIRECT") else None
        return {"title": title, "as_of": when, "exists": True, "revision_timestamp": rev.get("timestamp"), "redirect_to": redirect,
                "excerpt": None if redirect else content[:300]}

    def wikipedia_now(self, title: str) -> dict[str, Any]:
        data = self.wd._get({"action": "query", "titles": title.replace("_", " "), "redirects": 1, "prop": "pageprops",
                             "ppprop": "wikibase_item", "formatversion": 2}, url=WIKIPEDIA)
        q = data.get("query") or {}
        pages = q.get("pages") or []
        page = pages[0] if pages else {}
        return {"title": title, "resolves_to": page.get("title"), "qid": (page.get("pageprops") or {}).get("wikibase_item"),
                "via_redirect": bool(q.get("redirects"))}


def _shared_words(fa: dict[str, Any], fb: dict[str, Any]) -> str:
    words = [{w for w in str(f.get("label") or "").lower().replace(",", " ").split() if len(w) >= 4 and w not in {"republic", "federal", "democratic", "people's", "kingdom", "state"}}
             for f in (fa, fb)]
    return ",".join(sorted(words[0] & words[1]))
