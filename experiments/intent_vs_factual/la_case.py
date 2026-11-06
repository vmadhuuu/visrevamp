"""The Los Angeles division-winner cells: missing season retrieval vs the club-or-season convention.

Step 1 (agent-side, no gold): from the visible cell context only (the row's year, the cell text,
  the column header) search Wikidata for "<year> <cell> season", keep hits that are MLB seasons
  (P31 Q26896697), and read each hit's club (P5138) and the club's league (P118). The column header
  says which league (AL / NL). Also check what the case's own candidates (the KG cache) offer.
Step 2 (evaluation only): compare with the withheld gold, and check how the whole source table is
  annotated (every target cell of the table, not only "Los Angeles"): seasons or clubs?
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "backend")]
from audit import cache, entities, get, search

# Wikidata gives the Dodgers league claims MLB + National League (Q858082); the Angels only MLB.
# So an NL column picks the season whose club is in the NL, an AL column the one whose club is not.
MLB_SEASON, NL = "Q26896697", "Q858082"
case = json.loads((ROOT / "backend/app/reference_planner/fixtures/mammotab-los-angeles.json").read_text())
cells = [o for o in case["occurrences"] if o["features"]["column_header"] in ("NL West", "AL West")]


def claims(qid: str, prop: str) -> list[str]:
    """Item values of one property (wbgetentities through audit.get: contact User-Agent, back-off)."""
    key = f"claims:{qid}:{prop}"
    if key not in cache["searches"]:
        time.sleep(0.5)
        data = get({"action": "wbgetentities", "ids": qid, "props": "claims"})
        found = data.get("entities", {}).get(qid, {}).get("claims", {}).get(prop, [])
        cache["searches"][key] = [c["mainsnak"]["datavalue"]["value"]["id"] for c in found if c["mainsnak"].get("datavalue")]
    return cache["searches"][key]


lines = ["# Los Angeles division-winner cells", "", "## Step 1: context-only retrieval (no gold)", "",
         "| header | year | GRASP link | KG-cache candidates include a season? | seasons found by search (club, league) | agent-side pick |",
         "|---|---|---|---|---|---|"]
picks = {}
for o in cells:
    cell = o["cell"]
    year = next((m for v in cell["rows"][cell["target_row_offset"]] for m in re.findall(r"\b(?:19|20)\d\d\b", v)), "")
    header = cell["headers"][cell["column_index"]]
    hits = search(f"{year} {o['surface']} season")
    entities(set(hits))
    seasons = [h for h in hits if MLB_SEASON in cache["entities"].get(h, {}).get("p31", [])
               and cache["entities"][h]["label"].startswith(year)]
    found = []
    for h in seasons:
        club = (claims(h, "P5138") or [""])[0]
        league = (claims(club, "P118") or [""]) if club else [""]
        found.append((h, club, "NL" if NL in league else "AL" if club else ""))
    want = "NL" if header.startswith("NL") else "AL"
    pick = next((h for h, _, lg in found if lg == want), None)
    picks[o["id"]] = pick
    in_cache = any("season" in (c["label"].get("title") or "").lower() for c in o["predictions"][0]["candidates"])
    labels = "; ".join(f"{cache['entities'][h]['label']} ({lg or '?'})" for h, _, lg in found) or "none"
    lines.append(f"| {header} | {year} | {o['predictions'][0]['label'].get('title')} | {'yes' if in_cache else 'no'} | {labels} | "
                 f"{cache['entities'][pick]['label'] if pick else 'abstain'} |")
(HERE / "outputs" / "wikidata.json").write_text(json.dumps(cache))

# Step 2: evaluation only.
gold = json.loads((ROOT / "backend/app/evaluation/gold/reference_planner/mammotab-los-angeles.json").read_text())["occurrences"]
accepted = {oid: {u.rsplit("/", 1)[-1] for u in g["accepted_uris"]} for oid, g in gold.items()}
hit = sum(picks[o["id"]] in accepted[o["id"]] for o in cells)
grasp = sum(o["predictions"][0]["label"].get("id") in accepted[o["id"]] for o in cells)
lines += ["", "## Step 2: evaluation against the withheld gold", "",
          f"- GRASP (club links): {grasp}/{len(cells)} correct; context-only season retrieval: {hit}/{len(cells)} correct.",
          f"- Abstentions of the retrieval: {sum(p is None for p in picks.values())}."]

import pyarrow.parquet as pq

bench = ROOT / "backend/data/mammotab25/benchmark/semtab-2025-round-1"
tables = sorted({o["cell"]["table_id"] for o in cells})
targets = pq.read_table(bench / "ground_truth/cea.parquet", columns=["table_id", "accepted_uris"], filters=[("table_id", "in", tables)]).to_pylist()
qids = {u.rsplit("/", 1)[-1] for t in targets for u in (t["accepted_uris"] or [])}
entities(qids)
kinds = Counter()
for t in targets:
    for u in (t["accepted_uris"] or [])[:1]:
        e = cache["entities"].get(u.rsplit("/", 1)[-1], {})
        kinds["season" if MLB_SEASON in e.get("p31", []) else "other: " + (e.get("description") or "?")[:40]] += 1
lines += [f"- Every target cell of the source table(s) {', '.join(tables)}: {dict(kinds.most_common(6))}", ""]
(HERE / "outputs" / "la_case.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
