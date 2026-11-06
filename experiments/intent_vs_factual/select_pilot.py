"""Select the diagnostic pilot's 20 cases and write the agent inputs and the answer key apart.

outputs/pilot_inputs.jsonl  what an agent may see: the mention with its full visible context, the
                            AI's current link and the candidates; never gold, never the audit class
outputs/pilot_key.json      evaluation only: accepted targets and the audit class per case

Strata (counts): factual with gold among candidates (3), factual needing retrieval (4),
team/league season convention (4, one the reverse direction), sport-at-event convention (3, one
with the edition in the table, two without), metonymy (2), role (1), sub-team (1), and 2 controls
the AI already gets right. The Los Angeles cell comes from the demonstration case (outside the
held-out evaluation; used here as a diagnostic only).
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
pops = {p["id"]: p for p in json.loads((ROOT / "experiments/verification_validation/outputs/populations.json").read_text())}
classes = {(r["population"], r["id"]): r for r in json.loads((HERE / "outputs" / "classes.json").read_text())}

# (population, class, extra predicate on the occurrence, case label)
SLOTS = [
    ("eval-table-pakistan", "A:candidates", None, "factual: NIL where the target is a candidate"),
    ("eval-table-armagh", "A:candidates", None, "factual: which Armagh constituency"),
    ("eval-reddit-el-black-panther", "A:candidates", None, "factual: wrong character (text)"),
    ("eval-table-sinclair", "A:missing", None, "factual: politician missing from candidates"),
    ("eval-table-johnson", "A:missing", None, "factual: politician missing from candidates"),
    ("eval-table-buckingham", "A:missing", None, "factual: politician missing from candidates"),
    ("eval-table-winchester", "A:retrievable", None, "factual: constituency found by search"),
    ("eval-table-chicago", "B:season", None, "convention: club vs team season"),
    ("eval-table-texas", "B:season", None, "convention: club vs team season"),
    ("eval-table-j2-league", "B:season", None, "convention (reverse): league season vs league"),
    ("eval-table-athletics", "B:event", lambda o: "Games" in o["cell"]["headers"], "convention: sport vs sport at the Games (edition in table)"),
    ("eval-table-athletics", "B:event", lambda o: "Games" not in o["cell"]["headers"], "convention + missing context: edition not in table"),
    ("eval-table-cycling", "B:event", None, "convention + missing context: Paralympics edition"),
    ("eval-reddit-el-brazil", "B:metonymy", None, "convention: country vs national team (text)"),
    ("eval-table-texas", "B:metonymy", None, "convention: venue/state vs the race held there"),
    ("eval-reddit-el-pope", "B:role", None, "convention: office vs holder (text)"),
    ("eval-table-minnesota", "B:subteam", None, "convention: athletics umbrella vs sport team"),
]
CONTROLS = [("eval-table-chicago", "control: AI already right"), ("eval-reddit-el-mexico", "control: AI already right (text)")]


def visible(o: dict) -> dict:
    """The agent's view of one occurrence: context, current link and candidates; no gold."""
    item = {"surface": o["surface"], "document_title": o["document_title"], "current_link": o["predictions"][0]["label"],
            "candidates": [c["label"] for c in o["predictions"][0].get("candidates", [])]}
    if o.get("cell"):
        c = o["cell"]
        item |= {"medium": "table", "headers": c["headers"], "caption": c["caption"], "rows": c["rows"],
                 "row_of_cell": c["target_row_offset"], "column_of_cell": c["column_index"]}
    else:
        item |= {"medium": "text", "before": o["context"].get("left", ""), "after": o["context"].get("right", "")}
    return item


def main() -> None:
    inputs, key, used = [], {}, set()
    for pop_id, cls, test, note in SLOTS:
        occurrences = {o["id"]: o for o in pops[pop_id]["case"]["occurrences"]}
        oid = next(oid for (p, oid), r in sorted(classes.items()) if p == pop_id and r["class"] == cls
                   and oid not in used and (test is None or test(occurrences[oid])))
        used.add(oid)
        inputs.append({"case": f"p{len(inputs) + 1:02d}", **visible(occurrences[oid])})
        key[inputs[-1]["case"]] = {"population": pop_id, "occurrence": oid, "class": cls, "note": note, "accepted": pops[pop_id]["gold"][oid]}
    # The Los Angeles NL West 2004 cell (demonstration case; gold from the evaluation store).
    la = json.loads((ROOT / "backend/app/reference_planner/fixtures/mammotab-los-angeles.json").read_text())
    la_gold = json.loads((ROOT / "backend/app/evaluation/gold/reference_planner/mammotab-los-angeles.json").read_text())["occurrences"]
    cell = next(o for o in la["occurrences"] if o["features"]["column_header"] == "NL West"
                and "2004" in o["cell"]["rows"][o["cell"]["target_row_offset"]][0])
    inputs.append({"case": f"p{len(inputs) + 1:02d}", **visible(cell)})
    key[inputs[-1]["case"]] = {"population": "mammotab-los-angeles (demonstration)", "occurrence": cell["id"], "class": "B:season",
                               "note": "convention: club vs team season (the NL West question)",
                               "accepted": [f"entity:{u.rsplit('/', 1)[-1]}" for u in la_gold[cell["id"]]["accepted_uris"]]}
    for pop_id, note in CONTROLS:
        p = pops[pop_id]
        oid = next(o["id"] for o in p["case"]["occurrences"]
                   if o["id"] in p["gold"] and f"entity:{o['predictions'][0]['label'].get('id')}" in p["gold"][o["id"]])
        occurrence = next(o for o in p["case"]["occurrences"] if o["id"] == oid)
        inputs.append({"case": f"p{len(inputs) + 1:02d}", **visible(occurrence)})
        key[inputs[-1]["case"]] = {"population": pop_id, "occurrence": oid, "class": "control", "note": note, "accepted": p["gold"][oid]}
    (HERE / "outputs" / "pilot_inputs.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in inputs))
    (HERE / "outputs" / "pilot_key.json").write_text(json.dumps(key, indent=1))
    for case, k in key.items():
        print(case, k["class"], "|", k["note"], "|", next(i["surface"] for i in inputs if i["case"] == case))


if __name__ == "__main__":
    main()
