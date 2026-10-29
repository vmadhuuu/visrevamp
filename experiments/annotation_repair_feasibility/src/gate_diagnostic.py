"""Which HarmonyGNN/R1 gate withholds arm C's unreviewed candidates, and were they right to?

For every seeded population (llm pool, budget 20, all trials), each unreviewed mention that C did
not change is attributed to the first failing gate, and split by whether the reference label says
the correction should have applied. Reads gold (analysis only).

Run: python -I src/gate_diagnostic.py s2abel aida
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, OUT, write_json
from evaluate import judgments_for
from methods import _population_graph, organise, register_frame
from protocol import gold_labels, pool


def diagnose(ds: str, budget: int = 20) -> dict:
    from app.boundary_graph import harmony_core as core
    from app.boundary_graph import harmony_model
    from app.boundary_graph.harmony import population_embedding

    frame = pool(ds, "test", "llm")
    register_frame(ds, frame)
    gold = gold_labels(ds)
    counts = Counter()
    for seed in CONFIG["seeds"]:
        t = organise(frame, judgments_for(ds, frame, seed, budget))
        for key, targets in t.positives.items():
            members = frame[frame.key == key].sort_values("mention_id").reset_index(drop=True)
            ids = tuple(members.mention_id)
            graph = _population_graph(ds, key, ids)
            index = {m: i for i, m in enumerate(ids)}
            for target, pos_ids in targets.items():
                neg_ids = t.confirms.get(key, []) + [m for b, ms in targets.items() if b != target for m in ms]
                pos, neg = [index[m] for m in pos_ids], [index[m] for m in neg_ids]
                signed = harmony_model.prototype_scores(population_embedding(graph), pos, neg)
                d = core.decide(graph.adjacency, signed, pos, neg)
                need = core.ONE_SIDED_CONNECTION if d.one_sided else core.INCLUDE_CONNECTION
                for i, mid in enumerate(ids):
                    if mid in t.reviewed or d.include[i]:
                        continue
                    if d.positive_connection[i] < need:
                        gate = f"path connection < {need}"
                    elif d.dominance[i] < core.INCLUDE_DOMINANCE:
                        gate = "dominance < 0.9"
                    else:
                        gate = "local share / relative support"
                    counts[(gate, "should_apply" if gold[mid] == target else "correctly_withheld")] += 1
    return {f"{g} | {w}": n for (g, w), n in sorted(counts.items())}


if __name__ == "__main__":
    result = {ds: diagnose(ds) for ds in sys.argv[1:]}
    write_json(OUT / "c_gate_diagnostic.json", result)
    print(json.dumps(result, indent=1))
