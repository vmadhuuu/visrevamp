"""Pilot sample and task construction. Reads gold ONLY to stratify and to pick oracle seeds; task files
contain occurrence ids (and, for the labeled oracle-seed condition, the seed's proposed target).

Stages:
  sample <ds>   random occurrences (B1) and mention populations (B2/B3), held-out and dev splits
  tasks  <ds>   after initial links exist: B1/B2/B3 task files and the oracle seeds

Sampling (seed 20261026):
  random      uniform over held-out occurrences, at most 3 per container, header cells excluded
  population  held-out occurrences grouped by conservative key, 5-200 occurrences, not numeric;
              populations over 30 are capped to a label-blind random 30 (marked 'capped')
              stratum 'challenge' = gold-heterogeneous (gold-informed selection, reported separately)
              stratum 'random'    = label-blind random populations
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import answer_set, components  # noqa: E402
from common import CORPUS, GOLD, OUT, write_json, write_jsonl  # noqa: E402

SEED = 20261026
PLAN = {  # random B1 sample, dev B1, challenge pops, random pops, dev pops
    "aida": {"random": 40, "dev_link": 5, "challenge": 6, "random_pops": 3, "dev_pops": 1},
    "toughtables": {"random": 40, "dev_link": 5, "challenge": 6, "random_pops": 3, "dev_pops": 1},
    "biodivtab": {"random": 40, "dev_link": 5, "challenge": 4, "random_pops": 2, "dev_pops": 1},
}
LINKER = {"aida": "rel", "toughtables": "lookup", "biodivtab": "lookup"}
NUMERIC = re.compile(r"^[\s\d.,:%/+\-–()$€£]*$")
SAMPLES = OUT / "samples"
TASKS = OUT / "tasks"


def _load(dataset: str) -> pd.DataFrame:
    occ = pd.read_parquet(CORPUS / dataset / "occurrences.parquet")
    gold = pd.read_parquet(GOLD / dataset / "gold.parquet")
    frame = occ.merge(gold, on="occ_id")
    if "is_header" in frame:
        frame = frame[~frame.is_header.fillna(False).astype(bool)]
    return frame[(frame.cons_key.str.len() > 1) & ~frame.cons_key.str.match(NUMERIC)]


def _random_sample(frame: pd.DataFrame, n: int, rng: random.Random) -> list[str]:
    ids = frame.occ_id.tolist()
    rng.shuffle(ids)
    doc = dict(zip(frame.occ_id, frame.doc_id, strict=True))
    per, out = {}, []
    for i in ids:
        if per.get(doc[i], 0) < 3:
            out.append(i)
            per[doc[i]] = per.get(doc[i], 0) + 1
        if len(out) == n:
            break
    return out


def _populations(frame: pd.DataFrame, rng: random.Random, n_challenge: int, n_random: int, exclude: set[str]) -> list[dict]:
    groups = {k: g for k, g in frame.groupby("cons_key") if 5 <= len(g) <= 200 and k not in exclude}
    hetero = []
    for key, g in groups.items():
        comp = components([answer_set(r) for r in g.itertuples()])
        if len(set(comp)) > 1:
            hetero.append(key)
    hetero.sort()
    rng.shuffle(hetero)
    # Prefer complete populations (<= 30) and cross-container heterogeneity.
    hetero.sort(key=lambda k: (len(groups[k]) > 30, groups[k].doc_id.nunique() < 2))
    chosen = [(k, "challenge") for k in hetero[:n_challenge]]
    rest = sorted(k for k in groups if k not in dict(chosen))
    rng.shuffle(rest)
    chosen += [(k, "random") for k in rest[:n_random]]
    out = []
    for key, stratum in chosen:
        ids = sorted(groups[key].occ_id)
        capped = len(ids) > 30
        if capped:
            ids = sorted(random.Random(f"{SEED}|{key}").sample(ids, 30))
        out.append({"population_key": key, "stratum": stratum, "occ_ids": ids, "full_size": len(groups[key]), "capped": capped})
    return out


def sample(dataset: str) -> dict:
    plan = PLAN[dataset]
    rng = random.Random(f"{SEED}|{dataset}")
    frame = _load(dataset)
    held, dev = frame[frame.split == "heldout"], frame[frame.split == "dev"]
    result = {
        "dataset": dataset,
        "random_heldout": _random_sample(held, plan["random"], rng),
        "random_dev": _random_sample(dev, plan["dev_link"], rng),
        "populations_heldout": _populations(held, rng, plan["challenge"], plan["random_pops"], set()),
        "populations_dev": _populations(dev, rng, plan["dev_pops"], 0, set()),
    }
    SAMPLES.mkdir(parents=True, exist_ok=True)
    write_json(SAMPLES / f"{dataset}.json", result)
    ids = set(result["random_heldout"]) | set(result["random_dev"])
    for p in result["populations_heldout"] + result["populations_dev"]:
        ids |= set(p["occ_ids"])
    (SAMPLES / f"{dataset}_occ_ids.txt").write_text("\n".join(sorted(ids)) + "\n")
    return {"dataset": dataset, "occurrences_needing_links": len(ids),
            "populations": [(p["population_key"], p["stratum"], len(p["occ_ids"]), p["full_size"]) for p in result["populations_heldout"]]}


def restrict_to_available(dataset: str, docs_file: str) -> dict:
    """Restrict a drawn sample to containers that the initial linker could process (AIDA: the REL
    public API returned HTTP 502 for the remaining documents on 2026-10-26). Label-blind: random
    occurrences in unavailable documents are replaced by further draws from available documents
    with the same rule; populations keep only members in available documents."""
    s = json.loads((SAMPLES / f"{dataset}.json").read_text())
    available = set(json.loads(Path(docs_file).read_text()))
    frame = _load(dataset)
    ok = set(frame[frame.doc_id.isin(available)].occ_id)
    note = {"available_documents": len(available)}
    for split, n in (("heldout", PLAN[dataset]["random"]), ("dev", PLAN[dataset]["dev_link"])):
        kept = [o for o in s[f"random_{split}"] if o in ok]
        pool = frame[(frame.split == split) & frame.occ_id.isin(ok) & ~frame.occ_id.isin(kept)]
        extra = _random_sample(pool, n - len(kept), random.Random(f"{SEED}|{dataset}|{split}|topup")) if n > len(kept) else []
        note[f"random_{split}"] = {"kept": len(kept), "replaced": len(extra), "dropped": len(s[f"random_{split}"]) - len(kept)}
        s[f"random_{split}"] = kept + extra
        for p in s[f"populations_{split}"]:
            before = len(p["occ_ids"])
            p["occ_ids"] = [o for o in p["occ_ids"] if o in ok]
            p["dropped_unavailable"] = before - len(p["occ_ids"])
        s[f"populations_{split}"] = [p for p in s[f"populations_{split}"] if len(p["occ_ids"]) >= 2]
    s["availability_restriction"] = note
    write_json(SAMPLES / f"{dataset}.json", s)
    ids = set(s["random_heldout"]) | set(s["random_dev"])
    for p in s["populations_heldout"] + s["populations_dev"]:
        ids |= set(p["occ_ids"])
    (SAMPLES / f"{dataset}_occ_ids.txt").write_text("\n".join(sorted(ids)) + "\n")
    return note


def _oracle_seed(pop: dict, gold: pd.DataFrame, links: dict) -> dict | None:
    """Seed = an occurrence whose initial link is wrong; target = the gold QID shared by the most
    wrongly-linked occurrences (largest opportunity). Deterministic; ORACLE (gold-informed)."""
    rows = gold.loc[pop["occ_ids"]]
    wrong = [(o, r) for o, r in rows.iterrows() if r.gold_qids is not None and len(r.gold_qids) and links.get(o) not in set(r.gold_qids)]
    if not wrong:
        return None
    counts: dict[str, int] = {}
    for _, r in wrong:
        for q in r.gold_qids:
            counts[q] = counts.get(q, 0) + 1
    target = sorted(counts, key=lambda q: (-counts[q], q))[0]
    seed = sorted(o for o, r in wrong if target in set(r.gold_qids))[0]
    return {"seed_occ_id": seed, "proposed_target": target}


def tasks(dataset: str) -> dict:
    s = json.loads((SAMPLES / f"{dataset}.json").read_text())
    linker = LINKER[dataset]
    links_frame = pd.read_parquet(CORPUS / dataset / f"initial_links_{linker}.parquet")
    links = dict(zip(links_frame.occ_id, links_frame.initial_qid, strict=True))
    gold = pd.read_parquet(GOLD / dataset / "gold.parquet").set_index("occ_id")
    TASKS.mkdir(parents=True, exist_ok=True)
    counts = {}
    for split in ("heldout", "dev"):
        link_tasks = [{"task_id": f"{dataset}:link:{split}:{o}", "task": "link", "dataset": dataset, "linker": linker, "occ_ids": [o], "stratum": "random"}
                      for o in s[f"random_{split}"]]
        repair_tasks, boundary_tasks, seeds = [], [], []
        for p in s[f"populations_{split}"]:
            base = {"dataset": dataset, "linker": linker, "population_key": p["population_key"], "stratum": p["stratum"], "occ_ids": p["occ_ids"], "capped": p["capped"]}
            repair_tasks.append({**base, "task_id": f"{dataset}:repair:{split}:{p['population_key']}", "task": "repair"})
            seed = _oracle_seed(p, gold, links)
            if seed and p["stratum"] == "challenge":
                seeds.append({"population_key": p["population_key"], **seed, "seed_source": "oracle"})
                boundary_tasks.append({**base, **seed, "seed_source": "oracle", "task_id": f"{dataset}:boundary-oracle:{split}:{p['population_key']}", "task": "boundary"})
        write_jsonl(TASKS / f"{dataset}_link_{split}.jsonl", link_tasks)
        write_jsonl(TASKS / f"{dataset}_repair_{split}.jsonl", repair_tasks)
        write_jsonl(TASKS / f"{dataset}_boundary_oracle_{split}.jsonl", boundary_tasks)
        write_json(SAMPLES / f"{dataset}_oracle_seeds_{split}.json", seeds)
        counts[split] = {"link": len(link_tasks), "repair": len(repair_tasks), "boundary_oracle": len(boundary_tasks)}
    return counts


if __name__ == "__main__":
    stage, *names = sys.argv[1:]
    if stage == "restrict":
        print(json.dumps(restrict_to_available(names[0], names[1])))
        sys.exit()
    for name in names:
        print(json.dumps((sample if stage == "sample" else tasks)(name), ensure_ascii=False))
