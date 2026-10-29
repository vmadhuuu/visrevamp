"""Mine AIDA TRAIN (policy-development split) for annotation-convention evidence.

Only the train split is read. For every train mention population with >1 gold target, fetch
Wikidata types of the targets and classify how competing targets relate:
  place_vs_team      a country/city/region target vs a sports team target
  historical_state   a dissolved state vs another target
  event_edition      a recurring event vs a specific edition/season
  nil_vs_linked      NIL vs a linked target
Writes outputs/dev_evidence/*.json with counts and contexts used to write policies.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

P1 = Path(__file__).resolve().parents[2] / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
from adapters import TextAdapter  # noqa: E402
from common import Wikidata  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "outputs" / "dev_evidence"
TEAM = re.compile(r"national .*team|football club|sports team|association football club|basketball team|cricket team|rugby .*team|ice hockey team|baseball team|sports club|club", re.I)
PLACE = re.compile(r"country|sovereign state|city|capital|state of the united states|region|province|county|town|metropolis|constituent country|island", re.I)
EVENT = re.compile(r"edition|season|tournament|competition|championship|grand prix|cup|olympic|games|race|sports event", re.I)


def types(wd: Wikidata, q: str) -> dict:
    r = wd.inspect(q)
    inst = " | ".join(r.get("properties", {}).get("instance of", []))
    return {"label": r.get("label"), "description": r.get("description") or "", "instance_of": inst,
            "dissolved": bool(r.get("properties", {}).get("dissolved")), "has_enwiki": bool(r.get("enwiki_title"))}


def kind(t: dict) -> str:
    text = f"{t['instance_of']} {t['description']}"
    if TEAM.search(text):
        return "team"
    if t["dissolved"] and re.search(r"state|country|empire|republic|kingdom", text, re.I):
        return "historical_state"
    if re.search(r"season|edition", text, re.I) or re.search(r"\b(19|20)\d\d\b", t["label"] or ""):
        return "event_edition"
    if EVENT.search(text):
        return "event"
    if PLACE.search(text):
        return "place"
    return "other"


def main() -> None:
    occ = pd.read_parquet(P1 / "data/corpus/aida/occurrences.parquet")
    gold = pd.read_parquet(P1 / "data/gold/aida/gold.parquet")
    df = occ.merge(gold, on="occ_id")
    train = df[df.benchmark_split == "train"]
    wd = Wikidata()
    ta = TextAdapter("aida")
    pops = []
    for key, g in train.groupby("cons_key"):
        targets = Counter("NIL" if r.gold_nil else r.gold_qids[0] for r in g.itertuples())
        if len(targets) > 1 and len(g) >= 3:
            pops.append((key, g, targets))
    print("heterogeneous train populations (>=3 occ):", len(pops))
    tcache: dict[str, dict] = {}
    relations: dict[str, list] = defaultdict(list)
    for key, g, targets in pops:
        kinds = {}
        for q in targets:
            if q == "NIL":
                kinds[q] = "NIL"
                continue
            tcache.setdefault(q, types(wd, q))
            kinds[q] = kind(tcache[q])
        ks = set(kinds.values())
        rels = []
        if "team" in ks and "place" in ks:
            rels.append("place_vs_team")
        if "historical_state" in ks:
            rels.append("historical_state")
        if "event_edition" in ks and ("event" in ks or len(ks) > 1):
            rels.append("event_edition")
        if "NIL" in ks:
            rels.append("nil_vs_linked")
        for rel in rels:
            examples = []
            for r in g.itertuples():
                t = "NIL" if r.gold_nil else r.gold_qids[0]
                c = ta.render(r, "compact")
                examples.append({"occ_id": r.occ_id, "topic": c["topic_desk"], "sentence": c["sentence_with_mention_marked"][:260],
                                 "gold": t, "gold_kind": kinds[t], "gold_label": tcache.get(t, {}).get("label") if t != "NIL" else None})
            relations[rel].append({"key": key, "size": len(g), "targets": {q: {"n": n, "kind": kinds[q], "label": tcache.get(q, {}).get("label")} for q, n in targets.items()},
                                   "examples": examples})
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {}
    for rel, items in relations.items():
        (OUT / f"{rel}.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
        summary[rel] = {"populations": len(items), "occurrences": sum(i["size"] for i in items), "keys": [i["key"] for i in items][:60]}
    (OUT / "target_types.json").write_text(json.dumps(tcache, indent=1, ensure_ascii=False))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1, ensure_ascii=False)[:4000])


if __name__ == "__main__":
    main()
