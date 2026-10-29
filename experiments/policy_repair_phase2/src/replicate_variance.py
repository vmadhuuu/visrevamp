"""Run-to-run variance: compare A vs A#2 and C vs C#2 on identical tasks and frozen links.

Output: outputs/eval/<stem>.replicates.json
Usage: python -I src/replicate_variance.py <tasks.jsonl> <links.parquet>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "general_entity_link_repair" / "src"))
sys.path.insert(0, str(ROOT / "src"))
from common import read_jsonl  # noqa: E402
from evaluate import Gold, _repair_finals, canon  # noqa: E402
from evaluate_phase2 import latest  # noqa: E402

RUNS, EVAL = ROOT / "outputs" / "runs", ROOT / "outputs" / "eval"


def finals(stem: str, cond: str, tasks: list, links: dict) -> dict:
    runs = latest(RUNS / f"{stem}.{cond}.outputs.jsonl")
    out = {}
    for t in tasks:
        r = runs.get(f"{t['task_id']}|{cond}")
        if r and r.get("final"):
            out.update(_repair_finals(r, t["occ_ids"], links)[0])
    return out


def score(f: dict, links: dict, gold: Gold) -> dict:
    fixed = broken = 0
    for o, q in f.items():
        if canon(q) == canon(links.get(o)):
            continue
        b, a = gold.correct(o, links.get(o)), gold.correct(o, q)
        fixed += int(not b and a)
        broken += int(b and not a)
    return {"fixed": fixed, "broken": broken, "net": fixed - broken, "accuracy": round(sum(gold.correct(o, q) for o, q in f.items()) / len(f), 4)}


def main(tasks_path: str, links_path: str) -> None:
    stem = Path(tasks_path).stem
    tasks = read_jsonl(Path(tasks_path))
    frame = pd.read_parquet(links_path)
    links = {o: (q if isinstance(q, str) else None) for o, q in zip(frame.occ_id, frame.initial_qid, strict=True)}
    gold = Gold("aida")
    pop = {o: t["population_key"] for t in tasks for o in t["occ_ids"]}
    out = {}
    for c in ("A", "C"):
        r1, r2 = finals(stem, c, tasks, links), finals(stem, f"{c}#2", tasks, links)
        common = sorted(set(r1) & set(r2))
        disagree = [o for o in common if canon(r1[o]) != canon(r2[o])]
        out[c] = {"run1": score({o: r1[o] for o in common}, links, gold), "run2": score({o: r2[o] for o in common}, links, gold),
                  "occurrences": len(common), "final_link_disagreements": len(disagree),
                  "populations_with_disagreement": sorted({pop[o] for o in disagree})}
    a1, c1 = finals(stem, "A", tasks, links), finals(stem, "C", tasks, links)
    a2, c2 = finals(stem, "A#2", tasks, links), finals(stem, "C#2", tasks, links)
    out["A_vs_C_net_difference_per_replicate"] = [score(c1, links, gold)["net"] - score(a1, links, gold)["net"], score(c2, links, gold)["net"] - score(a2, links, gold)["net"]]
    EVAL.joinpath(f"{stem}.replicates.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
