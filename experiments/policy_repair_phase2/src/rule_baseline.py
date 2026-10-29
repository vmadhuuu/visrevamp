"""Condition F: deterministic, label-blind application of the explicit policies (no LLM).

  sports-metonymy   target kind from desk topic + context pattern (patterns from the train analysis):
                    dateline / nationality parenthetical / non-sports desk -> place;
                    sports desk + score, match or affiliation pattern -> team; otherwise unchanged.
                    The item is found with Wikidata search; if none is found, the link is unchanged.
  nil-reference-kb  a linked item without an English Wikipedia article -> NIL.
demonym-nationality and geopolitical-name-resolution need mapping resources and are not applied.

Usage: python -I src/rule_baseline.py <tasks.jsonl> <links.parquet> <out.jsonl>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT.parent / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
sys.path.insert(0, str(ROOT / "src"))
from adapters import TextAdapter  # noqa: E402
from build_policies import pattern  # noqa: E402
from common import CORPUS, Wikidata, assert_no_gold_path, read_jsonl  # noqa: E402

TEAM = re.compile(r"national .*team|football club|sports team|basketball team|cricket team|rugby .*team|ice hockey team|baseball team|sports club|county cricket club|franchise", re.I)
PLACE = re.compile(r"country|sovereign state|city|capital|state of the united states|region|province|county|town|metropolis|constituent country|island", re.I)
DESK_SPORT = {"SOCCER": "football", "CRICKET": "cricket", "RUGBY UNION": "rugby union", "RUGBY LEAGUE": "rugby league", "BASEBALL": "baseball",
              "NHL ICE HOCKEY": "ice hockey", "ICE HOCKEY": "ice hockey", "BASKETBALL": "basketball", "NBA BASKETBALL": "basketball"}
NON_SPORT = {"NONE", "RTRS", "PRESS DIGEST", "BALANCE", "INDICATORS", "FEATURE", "FOCUS", "WEATHER", "RESEARCH ALERT", "OFFICIAL JOURNAL CONTENTS"}


def kind(wd: Wikidata, q: str | None) -> tuple[str, dict]:
    if not q:
        return "nil", {}
    r = wd.inspect(q)
    text = " ".join(r.get("properties", {}).get("instance of", [])) + " " + (r.get("description") or "")
    return ("team" if TEAM.search(text) else "place" if PLACE.search(text) else "other"), r


def decide(wd: Wikidata, mention: str, sentence: str, desk: str, current: str | None) -> tuple[str | None, str]:
    k, record = kind(wd, current)
    if current and record.get("exists") and not record.get("enwiki_title"):
        return None, "nil-reference-kb: item has no English Wikipedia article"
    pat = pattern(sentence)
    if pat in ("dateline", "parenthetical") or desk in NON_SPORT:
        need = "place"
    elif pat in ("score", "match", "affiliation") and desk in DESK_SPORT:
        need = "team"
    else:
        return current, f"no rule ({pat}, {desk})"
    if k == need or k not in ("team", "place"):
        return current, f"kept ({need}, current {k})"
    if need == "place":
        for h in wd.label_search(mention, 5):
            if kind(wd, h["id"])[0] == "place":
                return h["id"], "sports-metonymy: place"
        return current, "no place candidate"
    sport = DESK_SPORT[desk]
    query = f"{mention} national {sport} team" if re.search(r"country|sovereign state|constituent country", record.get("description", "") + " ".join(record.get("properties", {}).get("instance of", [])), re.I) else f"{mention} {sport}"
    for h in wd.search(query, 6):
        if mention.lower().split()[0] in (h.get("label") or "").lower() and kind(wd, h["id"])[0] == "team":
            return h["id"], f"sports-metonymy: team via '{query}'"
    return current, "no team candidate"


def main(tasks_path: str, links_path: str, out_path: str) -> None:
    assert_no_gold_path(links_path)
    wd, ta = Wikidata(), TextAdapter("aida")
    occ = pd.read_parquet(CORPUS / "aida" / "occurrences.parquet").set_index("occ_id", drop=False)
    links_frame = pd.read_parquet(links_path)
    links = {o: (q if isinstance(q, str) else None) for o, q in zip(links_frame.occ_id, links_frame.initial_qid, strict=True)}
    rows = []
    for t in read_jsonl(Path(tasks_path)):
        for o in t["occ_ids"]:
            r = ta.render(occ.loc[o], "compact")
            final, why = decide(wd, occ.loc[o].mention, r["sentence_with_mention_marked"], r["topic_desk"], links.get(o))
            rows.append({"task_id": f"{t['task_id']}|F", "population_key": t["population_key"], "occ_id": o, "initial": links.get(o), "final": final, "rule": why})
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("".join(json.dumps(r) + "\n" for r in rows))
    changed = sum(r["initial"] != r["final"] for r in rows)
    print("occurrences", len(rows), "changed", changed)


if __name__ == "__main__":
    main(*sys.argv[1:4])
