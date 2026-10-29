"""Validate the AIDA Wikipedia-title -> Wikidata QID mapping (cyanic-selkie, March 2023 dumps).

For a seeded random sample of distinct linked entities, resolve the stored Wikipedia page ID and the
stored title (following redirects) through the live English Wikipedia API and compare the
``wikibase_item`` page property with the dataset QID. Evaluation-side script: reads gold.

Usage: python -I src/validate_aida_mapping.py [sample_size]
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import GOLD, OUT, Wikidata, write_json  # noqa: E402

WIKIPEDIA = "https://en.wikipedia.org/w/api.php"


def main(sample_size: int = 400) -> dict:
    gold = pd.read_parquet(GOLD / "aida" / "gold.parquet")
    linked = gold[~gold.gold_nil].drop_duplicates("gold_raw")
    rows = linked.to_dict("records")
    random.Random(20261026).shuffle(rows)
    rows = rows[:sample_size]
    wd = Wikidata()
    by_pageid: dict[int, str | None] = {}
    by_title: dict[str, str | None] = {}
    for start in range(0, len(rows), 50):
        batch = rows[start:start + 50]
        data = wd._get({"action": "query", "pageids": "|".join(str(int(r["gold_pageid"])) for r in batch), "prop": "pageprops", "ppprop": "wikibase_item"}, url=WIKIPEDIA)
        for page_id, page in (data.get("query") or {}).get("pages", {}).items():
            by_pageid[int(page_id)] = (page.get("pageprops") or {}).get("wikibase_item")
        data = wd._get({"action": "query", "titles": "|".join(r["gold_raw"] for r in batch), "redirects": 1, "prop": "pageprops", "ppprop": "wikibase_item"}, url=WIKIPEDIA)
        query = data.get("query") or {}
        alias = {n["from"]: n["to"] for n in query.get("normalized", [])}
        alias.update({r["from"]: r["to"] for r in query.get("redirects", [])})
        resolved = {p.get("title"): (p.get("pageprops") or {}).get("wikibase_item") for p in query.get("pages", {}).values()}
        for r in batch:
            title = r["gold_raw"]
            target = alias.get(alias.get(title, title), alias.get(title, title))
            by_title[title] = resolved.get(target)
    outcomes = Counter()
    mismatches = []
    for r in rows:
        dataset_qid = r["gold_qids"][0]
        via_pageid = by_pageid.get(int(r["gold_pageid"]))
        via_title = by_title.get(r["gold_raw"])
        if via_pageid == dataset_qid or via_title == dataset_qid:
            outcomes["agrees"] += 1
        elif via_pageid is None and via_title is None:
            outcomes["unresolvable_now"] += 1
            mismatches.append({"title": r["gold_raw"], "dataset_qid": dataset_qid, "via_pageid": via_pageid, "via_title": via_title})
        else:
            outcomes["disagrees"] += 1
            mismatches.append({"title": r["gold_raw"], "dataset_qid": dataset_qid, "via_pageid": via_pageid, "via_title": via_title})
    result = {"sample_size": len(rows), "distinct_linked_titles_total": int(linked.shape[0]), "outcomes": dict(outcomes),
              "mismatches": mismatches, "method": "live enwiki pageprops.wikibase_item by pageid and by title (redirects followed), 2026-10-26"}
    write_json(OUT / "audit" / "aida_mapping_validation.json", result)
    return result


if __name__ == "__main__":
    out = main(int(sys.argv[1]) if len(sys.argv) > 1 else 400)
    print(out["outcomes"], out["mismatches"][:15])
