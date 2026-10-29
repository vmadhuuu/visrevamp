"""Confirmatory evaluation populations from AIDA testa, selected LABEL-BLIND.

Eligibility: testa documents, excluding documents that near-duplicate a train document
(phase1_audit.json) and the one testa population Phase 1 selected with gold ('portugal').
A population = all eligible testa occurrences sharing the conservative key (>=3), capped at 20 by a
seeded random sample. Category detectors use only surface form, desk topic and the Wikidata types
of the top label-search hit for the surface; no gold and no initial links.

  P1 sports_metonymy  top hit is a country/city/region/state or a sports team, and >=2 occurrences
                      are in sports-desk documents
  P2 demonym          adjective/demonym surface (e.g. 'German', 'Dutchman') whose top hit is not a place
  P3 historical       top hit is a dissolved state
  control             label-blind random populations matching no detector (overreach check)

Output: outputs/eval/populations.json, outputs/eval/occ_ids.txt
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

P1 = Path(__file__).resolve().parents[2] / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
from adapters import TextAdapter  # noqa: E402
from common import Wikidata  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "eval"
SEED = 20261027
PLAN = {"P1_sports_metonymy": 16, "P2_demonym": 5, "P3_historical": 4, "control": 3}
CAP = 20
PLACE = re.compile(r"country|sovereign state|city|capital|state of the united states|region|province|county|town|metropolis|constituent country|island|big city", re.I)
TEAM = re.compile(r"national .*team|football club|sports team|basketball team|cricket team|rugby .*team|ice hockey team|baseball team|sports club", re.I)
DEMONYM = re.compile(r"^[A-Z][a-z]+(an|ian|ese|ish|ic|ch|i|man|men)s?$")


def main() -> None:
    audit = json.loads((ROOT / "outputs" / "phase1_audit.json").read_text())
    dup_testa = {d for p in audit["aida_near_duplicate_docs_jaccard_ge_0.8"] if "train" in p["splits"] and "validation" in p["splits"]
                 for d, s in zip((p["a"], p["b"]), p["splits"], strict=True) if s == "validation"}
    within = [p for p in audit["aida_near_duplicate_docs_jaccard_ge_0.8"] if p["splits"] == ["validation", "validation"]]
    dup_testa |= {max(p["a"], p["b"]) for p in within}  # keep one of each within-testa duplicate pair
    occ = pd.read_parquet(P1 / "data/corpus/aida/occurrences.parquet")
    occ = occ[(occ.benchmark_split == "validation") & ~occ.doc_id.isin(dup_testa) & (occ.cons_key.str.len() > 1)]
    ta = TextAdapter("aida")
    topic = {d: ta.topic(d) for d in occ.doc_id.unique()}
    wd = Wikidata()
    groups = {k: g for k, g in occ.groupby("cons_key") if len(g) >= 3 and k != "portugal"}
    cats: dict[str, list[str]] = {c: [] for c in PLAN}
    info = {}
    for key, g in sorted(groups.items()):
        mention = g.mention.mode().iloc[0]
        hits = wd.label_search(mention, 1)
        top = wd.inspect(hits[0]["id"]) if hits else {}
        text = " ".join(top.get("properties", {}).get("instance of", [])) + " " + (top.get("description") or "")
        sports = sum(topic[d] != "NONE" and topic[d] not in ("RTRS", "PRESS DIGEST", "BALANCE", "INDICATORS") for d in g.doc_id)
        info[key] = {"mention": mention, "top_hit": hits[0]["id"] if hits else None, "top_hit_type": text[:120], "sports_desk_occ": sports, "size": len(g)}
        inst = " ".join(top.get("properties", {}).get("instance of", []))
        if top.get("properties", {}).get("dissolved") and re.search(r"country|state|republic|empire|kingdom", inst, re.I) and not re.search(r"business|company|bank|organization", inst, re.I):
            cats["P3_historical"].append(key)
        elif DEMONYM.match(mention) and not PLACE.search(text) and not re.search(r"family name|given name", text, re.I):
            cats["P2_demonym"].append(key)
        elif (PLACE.search(text) or TEAM.search(text)) and sports >= 2:
            cats["P1_sports_metonymy"].append(key)
        else:
            cats["control"].append(key)
    rng = random.Random(SEED)
    chosen = []
    for cat, n in PLAN.items():
        keys = sorted(cats[cat])
        rng.shuffle(keys)
        for key in keys[:n]:
            ids = sorted(groups[key].occ_id)
            capped = len(ids) > CAP
            if capped:
                ids = sorted(random.Random(f"{SEED}|{key}").sample(ids, CAP))
            chosen.append({"population_key": key, "category": cat, "occ_ids": ids, "full_size": len(groups[key]), "capped": capped, **info[key]})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "populations.json").write_text(json.dumps({"excluded_testa_docs": sorted(dup_testa), "candidates_per_category": {c: len(v) for c, v in cats.items()},
                                                        "candidates": cats, "populations": chosen}, indent=1, ensure_ascii=False))
    ids = sorted({o for p in chosen for o in p["occ_ids"]})
    (OUT / "occ_ids.txt").write_text("\n".join(ids) + "\n")
    print({c: len(v) for c, v in cats.items()}, "excluded docs", len(dup_testa))
    for p in chosen:
        print(p["category"], p["population_key"], len(p["occ_ids"]), p["full_size"], p["top_hit_type"][:60])
    print("occurrences", len(ids), "documents", occ[occ.occ_id.isin(ids)].doc_id.nunique())


if __name__ == "__main__":
    main()
