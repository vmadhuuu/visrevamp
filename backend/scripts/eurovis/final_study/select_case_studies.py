"""Final study 6.3: apply the predeclared case-study rule (protocol.json `case_studies_6_3`, amendment 2) to B2's replayed
plans only (no reference is read), and list each chosen case's proposed changes in occurrence-id order with their source,
for the researcher to read and choose the challenge by the rule. Writes case-studies/candidates.json.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/select_case_studies.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import RAW, STUDY, read_jsonl  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402


def source(case_id: str, oid: str) -> dict:
    o = next(x for x in load_case(case_id).occurrences if x.id == oid)
    if o.cell is not None:
        return {"table": o.cell.table_id, "caption": o.cell.caption, "header": o.cell.headers, "rows": o.cell.rows, "target_row_offset": o.cell.target_row_offset,
                "column_index": o.cell.column_index}
    return {"thread_title": o.document_title, "left": o.context.get("left", "")[-300:], "mention": o.surface, "right": o.context.get("right", "")[:200]}


def main() -> None:
    b2 = read_jsonl(RAW / "predictions_B2.jsonl")
    by_case: dict[str, list[dict]] = {}
    for r in b2:
        by_case.setdefault(r["case"], []).append(r)
    text = sorted((c for c in by_case if not c.startswith("mammotab-")), key=lambda c: (-len({r["action"] for r in by_case[c]}), -len(by_case[c]), c))
    table = sorted((c for c in by_case if c.startswith("mammotab-")), key=lambda c: (-sum(r["action"] == "set_entity" for r in by_case[c]), c))
    out = {"rule": "protocol.json case_studies_6_3 + amendment 2; computed from B2's replayed plans only",
           "A": {"case": text[0], "distinct_actions": len({r["action"] for r in by_case[text[0]]}), "actions": dict(Counter(r["action"] for r in by_case[text[0]])),
                 "runner_up": text[1]},
           "B": {"case": table[0], "proposed_changes": sum(r["action"] == "set_entity" for r in by_case[table[0]]), "actions": dict(Counter(r["action"] for r in by_case[table[0]])),
                 "runner_up": table[1]}}
    for key in ("A", "B"):
        case_id = out[key]["case"]
        out[key]["proposed_changes_in_order"] = [
            {"occurrence_id": r["occurrence_id"], "action": r["action"], "current": r["baseline"], "current_title": r["baseline_title"], "proposal": r["proposal"],
             "proposal_title": r.get("proposal_title"), "meaning": (r.get("contextual") or {}).get("meaning"), "evidence": (r.get("contextual") or {}).get("evidence"),
             "source": source(case_id, r["occurrence_id"])}
            for r in sorted(by_case[case_id], key=lambda r: r["occurrence_id"]) if r["action"] in ("set_entity", "set_nil")]
    path = STUDY / "case-studies" / "candidates.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: {m: out[k][m] for m in out[k] if m != "proposed_changes_in_order"} for k in ("A", "B")}, indent=1))
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
