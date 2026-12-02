"""EuroVis evaluation: blinded adjudication packets for independent reviewers (no gold; no condition outputs).

R-6.1 (adjudication/packet_6_1_reddit.csv): one row per held-out Reddit occurrence, shuffled by a fixed hash. The
reviewer records the referent under the convention; no A/B output, model reading or benchmark label is shown.
Once filled, scripts/eurovis/adjudicated_score.py computes per-condition precision/recall against it.
R-6.2 (adjudication/packet_6_2_refinements.md): per scenario, the convention, the challenged occurrence with the
reviewer's reason, the refinement's changed clauses (not P3's explanation) and the additionally affected occurrences.

Run: cd backend && .venv/bin/python -I scripts/eurovis/packets.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVAL, PROTOCOL, RAW, convention_for  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402

OUT = EVAL / "adjudication"


def r61() -> int:
    rows = []
    for case_id in PROTOCOL["splits"]["held_out_contextual"]["cases"]:
        if not case_id.startswith("reddit"):
            continue
        case = load_case(case_id)
        for o in case.occurrences:
            cur = case.current(o)
            rows.append({"item": hashlib.sha256(f"eurovis-r61:{o.id}".encode()).hexdigest()[:10], "occurrence_id": o.id,
                         "convention": convention_for(case_id)["statement"], "thread_title": o.document_title or "",
                         "context": f"{o.context.get('left', '')[-500:]}[[{o.surface}]]{o.context.get('right', '')[:400]}".replace("\n", " "),
                         "current_link": f"{cur.title or cur.kind} ({cur.id or '-'})",
                         "referent_qid": "", "referent_is_none": "", "cannot_tell": "", "error_if_current_wrong": "", "confidence": "", "note": ""})
    rows.sort(key=lambda r: r["item"])
    with (OUT / "packet_6_1_reddit.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def r62() -> int:
    path = RAW / "refinement_6_2.json"
    if not path.is_file():
        return 0
    results = json.loads(path.read_text())
    lines = ["# R-6.2 refinement sheets (independent review; see rubric.md)", ""]
    for sid, s in results.items():
        sc = s["scenario"]
        case = load_case(sc["case"])
        by = {o.id: o for o in case.occurrences}
        o = by[sc["challenged"]]
        p3 = s.get("p3") or {}
        lines += [f"## {sid}", "", f"Convention: {convention_for(sc['case'])['statement']}", "",
                  f"Challenged ({sc['kind']}): …{o.context.get('left', '')[-300:]}**{o.surface}**{o.context.get('right', '')[:200]}… (thread: {o.document_title})", "",
                  f"Reviewer's reason: {sc['reason']}", ""]
        if s.get("void"):
            lines += [f"VOID: {s['void']}", ""]
        if p3.get("kind") != "agent_revision":
            lines += [f"Outcome: {p3.get('kind') or p3}. No refinement to rate.", ""]
            continue
        lines += ["Changed clauses (as compiled):", "```", json.dumps(p3.get("changes"), indent=1, ensure_ascii=False)[:3000], "```", ""]
        extra = p3.get("extra") or []
        lines += [f"Additionally affected occurrences: {len(extra)}"]
        for oid in extra:
            e = by[oid]
            lines.append(f"- `{oid}`: …{e.context.get('left', '')[-200:]}**{e.surface}**{e.context.get('right', '')[:150]}… (thread: {e.document_title})")
        lines += ["", "| Criterion | Rating | Note |", "|---|---|---|"] + [f"| {c} | | |" for c in ("Faithful", "Supported", "Meaningful", "Overgeneralized")]
        lines += [f"| Additional effect `{oid}` | | |" for oid in extra] + [""]
    (OUT / "packet_6_2_refinements.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(results)


if __name__ == "__main__":
    print("R-6.1 items:", r61(), "| R-6.2 sheets:", r62())
    assert "app.evaluation.reference_gold" not in sys.modules
