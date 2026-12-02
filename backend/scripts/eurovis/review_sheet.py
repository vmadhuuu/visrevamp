"""EuroVis evaluation, 6.2 selection aid: B's (run 1) decisions per held-out case with each occurrence's source context,
in occurrence-id order, for the researcher's counterexample selection. Label-free with respect to gold (never read).

Run: cd backend && .venv/bin/python -I scripts/eurovis/review_sheet.py > ../evaluation/eurovis/adjudication/review_sheet_B.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROTOCOL, RAW, convention_for  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402


def native(o) -> str:
    if o.cell is not None:
        c = o.cell
        own = c.rows[c.target_row_offset]
        row = " | ".join(f"{h or '?'}={v}" for h, v in zip(c.headers, own, strict=False))
        return f"[table {c.table_id} row {c.row_index} · caption: {c.caption or '—'} · column: {c.headers[c.column_index]!r}] {row}"[:600]
    left, right = o.context.get("left", ""), o.context.get("right", "")
    title = f"[thread title: {o.document_title}] " if getattr(o, "document_title", None) else ""
    return f"{title}…{left[-400:]}[[{o.surface}]]{right[:300]}…".replace("\n", " ")


def main() -> None:
    rows = [json.loads(line) for line in (RAW / "predictions_B.jsonl").read_text().splitlines() if line.strip()]
    print("# B run 1 decisions with source context (no gold)\n")
    for case_id in sorted(PROTOCOL["splits"]["held_out_contextual"]["cases"]):
        case = load_case(case_id)
        by_id = {o.id: o for o in case.occurrences}
        mine = sorted((r for r in rows if r["case"] == case_id), key=lambda r: r["occurrence_id"])
        if not mine:
            continue
        print(f"## {case_id}\n\nConvention: {convention_for(case_id)['statement']}\n")
        for r in mine:
            cx = r.get("contextual") or {}
            print(f"- `{r['occurrence_id']}` **{r['outcome']}** · baseline {r['baseline']} ({r['baseline_title']}) → {r['proposal']} ({r['proposal_title']})")
            print(f"  - context: {native(by_id[r['occurrence_id']])}")
            if cx:
                print(f"  - P2: {cx.get('status')} / {cx.get('selection')} {cx.get('selected') or ''} — {(cx.get('meaning') or '')[:220]}")
        print()


if __name__ == "__main__":
    main()
