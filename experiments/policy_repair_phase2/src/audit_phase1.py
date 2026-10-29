"""Phase 1 audit, independent of Phase 1's evaluate.py.

1. Recompute headline numbers from raw run files + gold with a minimal re-implementation.
2. Attribute every agent repair that is not gold-correct to TARGET selection (the proposed QID is
   gold-acceptable for no occurrence of the population) or AFFECTED-SET selection (the QID is
   correct for some occurrences, but this occurrence was wrongly included).
3. Contamination: near-duplicate AIDA documents across splits; dev/held-out table overlap.

Output: outputs/phase1_audit.json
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
from common import Wikidata, qid, read_jsonl  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "outputs"
LINKER = {"aida": "rel", "toughtables": "lookup", "biodivtab": "lookup"}
wd = Wikidata()
_canon: dict[str, str] = {}


def canon(x):
    q = qid(x)
    if not q:
        return None
    if q not in _canon:
        r = wd.inspect(q)
        _canon[q] = r["id"] if r.get("exists") else q
    return _canon[q]


def load(ds):
    gold = pd.read_parquet(P1 / "data/gold" / ds / "gold.parquet").set_index("occ_id")
    links = pd.read_parquet(P1 / "data/corpus" / ds / f"initial_links_{LINKER[ds]}.parquet")
    links = {o: (q if isinstance(q, str) else None) for o, q in zip(links.occ_id, links.initial_qid, strict=True)}
    return gold, links


def ok(gold, o, link):
    g = gold.loc[o]
    c = canon(link)
    return bool(g.gold_nil) if c is None else c in {canon(q) for q in g.gold_qids}


def recompute(ds):
    gold, links = load(ds)
    runs = {r["task_id"]: r for r in read_jsonl(P1 / "outputs/runs" / f"{ds}_link_heldout.outputs.jsonl") if r.get("final")}
    correct = 0
    for tid, r in runs.items():
        o = tid.split(":link:heldout:", 1)[1]
        f = r["final"]
        pred = qid(f["entity_id"]) if f["decision"] == "link" else None
        valid = f["decision"] != "link" or pred in set(r["allowed_qids"])
        correct += int(f["decision"] in ("link", "nil") and valid and ok(gold, o, pred))
    tasks = read_jsonl(P1 / "outputs/tasks" / f"{ds}_repair_heldout.jsonl")
    rruns = {r["task_id"]: r for r in read_jsonl(P1 / "outputs/runs" / f"{ds}_repair_heldout.outputs.jsonl") if r.get("final")}
    fixed = broken = w2w = 0
    attribution = Counter()
    examples = []
    for t in tasks:
        r = rruns[t["task_id"]]
        pop = t["occ_ids"]
        final = {o: links.get(o) for o in pop}
        seen = set()
        for g in r["final"]["groups"]:
            mem = [o for o in g["occurrence_ids"] if o in final and o not in seen]
            seen |= set(mem)
            if g["action"] == "relink" and qid(g["entity_id"]) in set(r["allowed_qids"]):
                for o in mem:
                    final[o] = qid(g["entity_id"])
            elif g["action"] == "nil":
                for o in mem:
                    final[o] = None
        for o in pop:
            if canon(final[o]) == canon(links.get(o)):
                continue
            b, a = ok(gold, o, links.get(o)), ok(gold, o, final[o])
            if not b and a:
                fixed += 1
                continue
            broken += int(b)
            w2w += int(not b)
            target = canon(final[o])
            somewhere = any(ok(gold, x, final[o]) for x in pop)
            kind = "affected_set" if somewhere else "target"
            attribution[(kind, "broken" if b else "wrong_to_wrong")] += 1
            examples.append({"population": t["population_key"], "occ": o, "target": target, "attribution": kind, "was_correct": b})
    return {"b1_correct_of_40": correct, "b2_fixed": fixed, "b2_broken": broken, "b2_wrong_to_wrong": w2w,
            "b2_error_attribution": {f"{k[0]}|{k[1]}": v for k, v in attribution.items()},
            "b2_error_examples_by_population": dict(Counter((e["population"], e["attribution"]) for e in examples).most_common()) and
            {f"{p}|{a}": n for (p, a), n in Counter((e["population"], e["attribution"]) for e in examples).items()}}


def aida_duplicates(threshold=0.8):
    docs = pd.read_parquet(P1 / "data/corpus/aida/docs.parquet")
    toks = {d: set(re.findall(r"\w+", t.lower())) for d, t in zip(docs.doc_id, docs.text, strict=True)}
    split = dict(zip(docs.doc_id, docs.aida_split, strict=True))
    index = defaultdict(set)
    for d, ts in toks.items():
        for w in ts:
            index[w].add(d)
    pairs = []
    ids = sorted(toks)
    for d in ids:
        cand = Counter()
        for w in toks[d]:
            if len(index[w]) < 40:
                cand.update(index[w])
        for e, _ in cand.most_common(5):
            if e <= d:
                continue
            j = len(toks[d] & toks[e]) / len(toks[d] | toks[e])
            if j >= threshold:
                pairs.append({"a": d, "b": e, "jaccard": round(j, 3), "splits": [split[d], split[e]]})
    return pairs


def table_overlap(ds):
    tables = json.loads((P1 / "data/corpus" / ds / "tables.json").read_text())
    import csv

    vals = {}
    for tid, t in tables.items():
        with open(t["path"], newline="", encoding="utf-8", errors="replace") as h:
            rows = list(csv.reader(h))
        vals[tid] = {c.strip().lower() for r in rows[1:3000] for c in r if len(c.strip()) > 2 and not re.match(r"^[\d.,:%/+\- ]+$", c)}
    dev = [t for t in tables if tables[t]["split"] == "dev"]
    held = [t for t in tables if tables[t]["split"] == "heldout"]
    worst = []
    for a in dev:
        for b in held:
            if not vals[a] or not vals[b]:
                continue
            c = len(vals[a] & vals[b]) / min(len(vals[a]), len(vals[b]))
            worst.append((round(c, 3), a, b))
    worst.sort(reverse=True)
    return {"dev_tables": len(dev), "heldout_tables": len(held), "max_containment_top5": worst[:5],
            "pairs_containment_ge_0.5": sum(1 for w in worst if w[0] >= 0.5)}


def main():
    result = {ds: recompute(ds) for ds in ("aida", "toughtables", "biodivtab")}
    result["aida_near_duplicate_docs_jaccard_ge_0.8"] = aida_duplicates()
    result["table_dev_heldout_overlap"] = {ds: table_overlap(ds) for ds in ("toughtables", "biodivtab")}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "phase1_audit.json").write_text(json.dumps(result, indent=1, default=str))
    print(json.dumps(result, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main()
