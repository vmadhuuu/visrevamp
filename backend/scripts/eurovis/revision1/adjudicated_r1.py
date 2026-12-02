"""Revision 1: convention-relative scores from FILLED independent adjudication packets (no model, no gold).

Reads adjudication/packet_r1_heldout.<reviewer>.csv and packet_r1_nil.<reviewer>.csv (filled by human reviewers per
rubric_r1.md), joins the held-out packet with the hidden X/Y key, and reports per reviewer and condition: outcomes judged
correct / incorrect / cannot tell, harmful outcomes, and, with two reviewers, raw agreement and Cohen's kappa on the
correctness judgments. Writes revision1/summary/adjudicated.json. Reports "no filled packet" when none exists.

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/adjudicated_r1.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ADJ = Path(__file__).resolve().parents[4] / "evaluation" / "eurovis" / "revision1" / "adjudication"


def kappa(a: list[str], b: list[str]) -> float | None:
    if not a:
        return None
    labels = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b, strict=True)) / len(a)
    pe = sum((a.count(label) / len(a)) * (b.count(label) / len(b)) for label in labels)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def main() -> None:
    key = json.loads((ADJ / "KEY_r1_heldout.DO_NOT_OPEN_BEFORE_ADJUDICATING.json").read_text())
    filled = sorted(ADJ.glob("packet_r1_heldout.*.csv"))
    out: dict = {"reviewers": {}, "nil": {}}
    judgments: dict[str, dict[tuple[str, str], str]] = {}
    for path in filled:
        reviewer = path.name.split(".")[1]
        per = {"O": Counter(), "R": Counter(), "harmful": Counter()}
        judgments[reviewer] = {}
        for row in csv.DictReader(path.open(encoding="utf-8")):
            mapping = key[row["item"]]
            for side in ("X", "Y"):
                verdict = (row[f"{side}_under_convention"] or "").strip() or "blank"
                per[mapping[side]][verdict] += 1
                judgments[reviewer][(row["item"], mapping[side])] = verdict
            harm = (row["harmful"] or "").strip()
            for side in ("X", "Y"):
                if harm in (side, "both"):
                    per["harmful"][mapping[side]] += 1
        out["reviewers"][reviewer] = {k: dict(v) for k, v in per.items()}
    if len(judgments) >= 2:
        a, b = list(judgments)[:2]
        shared = sorted(set(judgments[a]) & set(judgments[b]))
        x, y = [judgments[a][k] for k in shared], [judgments[b][k] for k in shared]
        out["agreement"] = {"reviewers": [a, b], "n": len(shared), "raw": round(sum(i == j for i, j in zip(x, y, strict=True)) / len(shared), 3) if shared else None, "kappa": kappa(x, y)}
    for path in sorted(ADJ.glob("packet_r1_nil.*.csv")):
        out["nil"][path.name.split(".")[1]] = dict(Counter((r["correct_under_convention"] or "blank").strip() for r in csv.DictReader(path.open(encoding="utf-8"))))
    if not filled:
        out["status"] = "no filled packet: independent adjudication has not been done"
    (ADJ.parent / "summary" / "adjudicated.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
