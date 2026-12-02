"""EuroVis evaluation: correctness UNDER THE CONVENTION, from the filled R-6.1 packet (independent reviewers).

Not run by the authors' assistant: the packet is empty until independent reviewers fill it. With one or more filled
copies (adjudication/packet_6_1_reddit.<reviewer>.csv), it reports per condition: proposals judged correct /
proposals judged, erroneous baseline links corrected / erroneous judged, correct links broken, and Cohen's kappa
between the first two reviewers on the referent.

Run: cd backend && .venv/bin/python -I scripts/eurovis/adjudicated_score.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVAL, RAW, SUMMARY, dump  # noqa: E402


def referent(row: dict) -> str | None:
    if row.get("cannot_tell", "").strip():
        return None
    if row.get("referent_is_none", "").strip():
        return "nil:"
    q = row.get("referent_qid", "").strip()
    return f"entity:{q}" if q else None


def main() -> None:
    copies = sorted((EVAL / "adjudication").glob("packet_6_1_reddit.*.csv"))
    if not copies:
        print("no filled packet (adjudication/packet_6_1_reddit.<reviewer>.csv): nothing to score")
        return
    judged = [{r["occurrence_id"]: referent(r) for r in csv.DictReader(p.open(encoding="utf-8"))} for p in copies]
    report: dict = {"reviewers": [p.name for p in copies]}
    if len(judged) >= 2:
        both = [o for o in judged[0] if judged[0][o] and judged[1].get(o)]
        agree = sum(judged[0][o] == judged[1][o] for o in both)
        p0 = agree / len(both) if both else 0
        c0, c1 = Counter(judged[0][o] for o in both), Counter(judged[1][o] for o in both)
        pe = sum(c0[k] * c1.get(k, 0) for k in c0) / (len(both) ** 2) if both else 0
        report["kappa_referent"] = {"n": len(both), "observed": round(p0, 3), "kappa": round((p0 - pe) / (1 - pe), 3) if pe < 1 else None}
    ref = {o: v for o, v in judged[0].items() if v and all(j.get(o) == v for j in judged)}  # unanimous only
    for cond in ("A_named", "B"):
        rows = [json.loads(line) for line in (RAW / f"predictions_{cond}.jsonl").read_text().splitlines() if line.strip()]
        rows = [r for r in rows if r["case"].startswith("reddit")]
        out = Counter()
        for r in rows:
            gold = ref.get(r["occurrence_id"])
            if gold is None:
                continue
            final = r["proposal"] if r["outcome"] == "proposed_repair" else r["baseline"]
            out["judged"] += 1
            if r["outcome"] == "proposed_repair":
                out["proposals_judged"] += 1
                out["proposals_correct"] += r["proposal"] == gold
            if r["baseline"] != gold:
                out["baseline_wrong"] += 1
                out["corrected"] += final == gold
            else:
                out["baseline_right"] += 1
                out["broken"] += final != gold
        report[cond] = dict(out)
    dump(SUMMARY / "6_1_adjudicated.json", report)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
