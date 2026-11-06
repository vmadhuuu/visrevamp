"""Audit of the held-out populations: factual repair (A) vs intent-governed repair (B).

Evaluation-only (reads gold to characterise errors; no agent sees gold). Uses the populations of
experiments/verification_validation (unchanged) and free Wikidata API reads, cached in
outputs/wikidata.json here, never in the app's label store.

For every mention whose AI link is not in the gold set:
- in_candidates:   gold is among the evidence candidates the case already offers (a ranking error)
- retrievable:     gold is found by a label-blind search built from the visible context only
                   (the surface; surface + column header; a year in the row + surface + "season")
- related:         gold and the AI's link are directly connected in Wikidata (one names the other in
                   a claim, e.g. a team season's "season of club"): the same referent at a different
                   granularity, a candidate for an annotation convention
- unrelated:       none of the above
Output: outputs/audit.json (per mention) and outputs/clusters.md (per population and pattern).
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "verification_validation" / "outputs" / "populations.json"
CACHE = HERE / "outputs" / "wikidata.json"
API = "https://www.wikidata.org/w/api.php"
UA = "VisRevamp/0.1 (https://github.com/vmadhuuu; research prototype) urllib"
YEAR = re.compile(r"\b(1[89]\d\d|20[0-4]\d)\b")
MIN_GOLD = 4

cache: dict = json.loads(CACHE.read_text()) if CACHE.exists() else {"entities": {}, "searches": {}}


def get(params: dict) -> dict:
    url = f"{API}?{urllib.parse.urlencode({**params, 'format': 'json'})}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as response:
                time.sleep(0.1)
                return json.loads(response.read())
        except OSError:  # includes HTTP 429: back off
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(url)


def entities(qids: set[str]) -> None:
    missing = sorted(q for q in qids if q not in cache["entities"] and re.fullmatch(r"Q\d+", q))
    for i in range(0, len(missing), 50):
        data = get({"action": "wbgetentities", "ids": "|".join(missing[i:i + 50]), "props": "labels|descriptions|claims", "languages": "en"})
        for qid, e in data.get("entities", {}).items():
            items = sorted({snak["mainsnak"]["datavalue"]["value"]["id"] for claims in e.get("claims", {}).values() for snak in claims
                            if snak["mainsnak"].get("datavalue", {}).get("type") == "wikibase-entityid"})
            cache["entities"][qid] = {"label": e.get("labels", {}).get("en", {}).get("value", qid),
                                      "description": e.get("descriptions", {}).get("en", {}).get("value", ""),
                                      "p31": [s["mainsnak"]["datavalue"]["value"]["id"] for s in e.get("claims", {}).get("P31", [])
                                              if s["mainsnak"].get("datavalue")],
                                      "links": items}
    CACHE.write_text(json.dumps(cache))


def search(text: str) -> list[str]:
    """Label-blind Wikidata search (full text), top 20 item ids."""
    if text not in cache["searches"]:
        data = get({"action": "query", "list": "search", "srsearch": text, "srlimit": 20, "srnamespace": 0})
        cache["searches"][text] = [hit["title"] for hit in data.get("query", {}).get("search", [])]
        CACHE.write_text(json.dumps(cache))
    return cache["searches"][text]


def queries(o: dict) -> list[str]:
    """Search strings from the visible context only (never gold)."""
    surface = o["surface"]
    found = [surface]
    cell = o.get("cell")
    if cell:
        header = cell["headers"][cell["column_index"]]
        found.append(f"{surface} {header}")
        row = cell["rows"][cell["target_row_offset"]]
        years = [m for value in row for m in YEAR.findall(value)]
        if years:
            found.append(f"{years[0]} {surface} season")
    else:
        context = f"{o['context'].get('left', '')[-80:]} {o['context'].get('right', '')[:80]}"
        found.append(f"{surface} {' '.join(w for w in re.findall(r'[A-Za-z]{5,}', context)[:4])}")
    return found


def qid(key: str) -> str:
    return key.split(":", 1)[1] if key.startswith("entity:") else ""


def main() -> None:
    pops = [p for p in json.loads(SOURCE.read_text()) if len(p["gold"]) >= MIN_GOLD]
    rows = []
    for p in pops:
        occurrences = {o["id"]: o for o in p["case"]["occurrences"]}
        for oid, gold in p["gold"].items():
            o = occurrences[oid]
            current = o["predictions"][0]["label"]
            ai = f"entity:{current['id']}" if current["kind"] == "entity" else "nil:"
            candidates = {f"entity:{c['label']['id']}" for c in o["predictions"][0].get("candidates", []) if c["label"].get("id")}
            rows.append({"population": p["id"], "medium": p["medium"], "id": oid, "surface": o["surface"], "ai": ai,
                         "gold": gold, "correct": ai in gold, "in_candidates": bool(candidates & set(gold)), "occurrence": o})
    errors = [r for r in rows if not r["correct"]]
    entities({qid(k) for r in errors for k in [r["ai"], *r["gold"]]} - {""})
    for r in errors:
        hits = {q: search(q) for q in queries(r["occurrence"])}
        r["queries"] = {q: sorted(set(ids) & {qid(g) for g in r["gold"]}) for q, ids in hits.items()}
        r["retrievable"] = any(r["queries"].values())
        a = cache["entities"].get(qid(r["ai"]), {})
        golds = [cache["entities"].get(qid(g), {}) for g in r["gold"]]
        r["related"] = bool(qid(r["ai"])) and any(qid(r["ai"]) in g.get("links", []) or any(qid(x) in a.get("links", []) for x in r["gold"])
                                                  for g in golds)
        r["ai_label"] = f"{a.get('label', r['ai'])} — {a.get('description', '')}" if a else r["ai"]
        r["gold_label"] = "; ".join(f"{g.get('label', '?')} — {g.get('description', '')}" for g in golds)
        r["kind"] = ("in_candidates" if r["in_candidates"] else "related" if r["related"]
                     else "retrievable" if r["retrievable"] else "unrelated")
    for r in rows:
        r.pop("occurrence")
        r["gold"] = sorted(r["gold"])
    (HERE / "outputs" / "audit.json").write_text(json.dumps(rows, indent=1))

    lines = ["# Error clusters (evaluation-only; gold used to characterise, never as agent input)", ""]
    by_pop = defaultdict(list)
    for r in errors:
        by_pop[r["population"]].append(r)
    totals = Counter()
    for p in pops:
        mine = [r for r in rows if r["population"] == p["id"]]
        wrong = by_pop[p["id"]]
        totals["mentions"] += len(mine)
        totals["errors"] += len(wrong)
        lines.append(f"## {p['id']} ({p['medium']}): {len(wrong)} of {len(mine)} AI links not in gold")
        clusters = Counter((r["ai_label"], r["gold_label"].split(" — ")[0][:60], r["kind"], r["retrievable"]) for r in wrong)
        for (ai, gold, kind, retrievable), n in clusters.most_common(8):
            lines.append(f"- {n} × AI **{ai[:90]}** → gold **{gold}** · {kind}{' · retrievable by context search' if retrievable else ''}")
        lines.append("")
    kinds = Counter(r["kind"] for r in errors)
    retrievable = sum(r["retrievable"] for r in errors)
    summary = (f"Totals: {totals['errors']} errors among {totals['mentions']} gold-labelled mentions; by kind {dict(kinds)}; "
               f"retrievable by a context-only search: {retrievable}")
    lines[2:2] = [summary, ""]
    (HERE / "outputs" / "clusters.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
