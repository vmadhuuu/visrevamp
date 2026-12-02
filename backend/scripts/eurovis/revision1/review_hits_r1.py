"""Revision 1, Phase 3, post hoc: how many review suggestions land on an occurrence whose R outcome disagrees with the
benchmark majority reference ("disagreement hit"), per strategy at the same budget. Reads the references score_r1.py
wrote after all inference; the suggestion strategies never saw them. Disagreement with the benchmark is not an error
under the convention, so this is a proxy for "worth a reviewer's look", not a correctness measure.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/review_hits_r1.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import dump  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"


def main() -> None:
    refs = json.loads((REVISION / "raw" / "references.jsonl.json").read_text())["references"]
    rows = {r["occurrence_id"]: r for r in map(json.loads, (REVISION / "raw" / "predictions_R.jsonl").read_text().splitlines())}
    review = json.loads((REVISION / "raw" / "review_eval.json").read_text())

    def disagrees(oid: str) -> bool | None:
        ref = (refs.get(oid) or {}).get("reference")
        if not ref:
            return None
        r = rows[oid]
        return (r["proposal"] if r["outcome"] == "proposed_repair" else r["baseline"]) != ref

    out: dict = {"definition": "suggested occurrence whose R final label differs from the benchmark majority reference", "cases": {}, "totals": {}}
    totals = {"suggested": [0, 0], "priority_only": [0, 0], "random_mean": [0.0, 0], "population_rate": [0, 0]}
    for case_id, v in review.items():
        def hits(ids: list[str]) -> tuple[int, int]:
            judged = [disagrees(i) for i in ids]
            return sum(j is True for j in judged), sum(j is not None for j in judged)
        s, p = hits(v["suggested"]["ids"]), hits(v["priority_only"]["ids"])
        draws = [hits(ids) for ids in v["random_draw_ids"]]
        rnd = (sum(h for h, _ in draws) / len(draws), sum(n for _, n in draws) / len(draws)) if draws else (0.0, 0)
        pop = hits([oid for oid, r in rows.items() if r["case"] == case_id])
        out["cases"][case_id] = {"split": v["split"], "budget": v["suggested"]["count"], "suggested": s, "priority_only": p,
                                 "random_mean": [round(rnd[0], 2), round(rnd[1], 2)], "population": pop}
        for key, val in (("suggested", s), ("priority_only", p), ("random_mean", rnd), ("population_rate", pop)):
            totals[key][0] += val[0]
            totals[key][1] += val[1]
    out["totals"] = {k: {"hits": round(h, 2), "judged": round(n, 2), "rate": round(h / n, 3) if n else None} for k, (h, n) in totals.items()}
    dump(REVISION / "summary" / "review_hits.json", out)
    print(json.dumps(out["totals"], indent=1))


if __name__ == "__main__":
    main()
