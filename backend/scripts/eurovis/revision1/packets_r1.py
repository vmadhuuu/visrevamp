"""Revision 1: blinded convention-relative adjudication packets for INDEPENDENT human reviewers (no gold, no model).

Held-out cases: every occurrence where the original (O) and revised (R) code end with different labels, and every
occurrence either proposes to change. Each row shows the convention, the mention in its source (thread title and
passage, or the table row) and the current link, and two outcomes, X and Y, whose assignment to O / R is a seeded hash
(the key is written to a separate file the reviewers must not open). Development cases: every NIL proposal R makes, as
its own packet. Reviewers judge each outcome under the convention as written (adjudication/rubric_r1.md).

    cd backend && .venv/bin/python -I scripts/eurovis/revision1/packets_r1.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))

from app.reference_planner.cases import load_case  # noqa: E402
from app.reference_planner.sources import condition_text  # noqa: E402

REVISION = HERE.parents[2].parent / "evaluation" / "eurovis" / "revision1"
PROTOCOL = json.loads((REVISION / "protocol.json").read_text())
OUT = REVISION / "adjudication"


def rows(name: str) -> dict[str, dict]:
    return {r["occurrence_id"]: r for r in map(json.loads, (REVISION / "raw" / name).read_text().splitlines())}


def final(r: dict) -> str:
    return r["proposal"] if r["outcome"] == "proposed_repair" else r["baseline"]


def shown(r: dict) -> str:
    if r["outcome"] == "proposed_repair":
        return f"CHANGE to {'no link (NIL)' if r['proposal'].startswith('nil') else (r.get('proposal_title') or r['proposal'])} ({r['proposal']})"
    return f"KEEP the current link ({r['outcome'].replace('_', ' ')})"


def source_of(case, oid: str) -> str:
    o = next(x for x in case.occurrences if x.id == oid)
    if o.cell is not None:
        return condition_text(o)[:600]
    return f"[{o.document_title[:160]}] …{' '.join(o.context.get('left', '').split()[-60:])} [[{o.surface}]] {' '.join(o.context.get('right', '').split()[:40])}…"


def convention(case_id: str) -> str:
    inputs = PROTOCOL["case_inputs"][case_id]
    return PROTOCOL["convention_templates"][inputs["template"]]["statement"].format(**inputs)


def main() -> None:
    o, r = rows("predictions_O.jsonl"), rows("predictions_R.jsonl")
    OUT.mkdir(parents=True, exist_ok=True)
    items, key = [], {}
    for oid, ro in sorted(o.items()):
        rr = r.get(oid)
        if rr is None or not (final(ro) != final(rr) or ro["outcome"] == "proposed_repair" or rr["outcome"] == "proposed_repair"):
            continue
        item = hashlib.sha256(f"eurovis-r1:{oid}".encode()).hexdigest()[:10]
        swap = int(hashlib.sha256(f"eurovis-r1-order:{oid}".encode()).hexdigest(), 16) % 2 == 1
        x, y = (rr, ro) if swap else (ro, rr)
        key[item] = {"X": "R" if swap else "O", "Y": "O" if swap else "R", "occurrence_id": oid}
        case = load_case(ro["case"])
        items.append({"item": item, "case": ro["case"], "convention": convention(ro["case"]), "source": source_of(case, oid),
                      "current_link": f"{ro.get('baseline_title') or ro['baseline']} ({ro['baseline']})",
                      "outcome_X": shown(x), "outcome_Y": shown(y), "same_final_label": final(ro) == final(rr),
                      "X_under_convention": "", "Y_under_convention": "", "harmful": "", "notes": ""})
    fields = list(items[0]) if items else []
    with (OUT / "packet_r1_heldout.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(items)
    (OUT / "KEY_r1_heldout.DO_NOT_OPEN_BEFORE_ADJUDICATING.json").write_text(json.dumps(key, indent=1) + "\n")
    nil = [x for x in r.values() if x.get("action") == "set_nil"]
    with (OUT / "packet_r1_nil.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["item", "case", "convention", "source", "current_link", "proposal", "correct_under_convention", "notes"])
        writer.writeheader()
        for x in sorted(nil, key=lambda x: x["occurrence_id"]):
            writer.writerow({"item": hashlib.sha256(f"eurovis-r1-nil:{x['occurrence_id']}".encode()).hexdigest()[:10], "case": x["case"],
                             "convention": convention(x["case"]), "source": source_of(load_case(x["case"]), x["occurrence_id"]),
                             "current_link": f"{x.get('baseline_title') or x['baseline']} ({x['baseline']})", "proposal": "remove the link (NIL)",
                             "correct_under_convention": "", "notes": ""})
    print({"heldout_items": len(items), "nil_items": len(nil)})


if __name__ == "__main__":
    main()
