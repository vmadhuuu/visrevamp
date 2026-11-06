"""Score the pilot logs against the frozen rubric (outputs/rubric.json). Written before any run.

Part 2 (24 convention runs), per run:
  compliant          linked an accepted QID, or abstained/clarified where that is the expected outcome
  other_convention   linked the other convention's expected target (followed the wrong rule)
  scope_error        in scope: reported the policy as not applying; control: changed the target or
                     reported the policy as applying
  retrieval_failure  no accepted QID appears in the input candidates, current link or any tool result
  unsupported        linked a QID that appears in neither the input nor any tool result
  abstain / clarify  the action, with the clarification question and kind
Part 1 (22 runs without a policy): the reading the answer falls in (per rubric), and for factual
cases and controls whether it is the factual target.
Usage: tokens, tool calls and cost per run and in total, from the logs and the ledger.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "outputs"
rubric = json.loads((OUT / "rubric.json").read_text())
runs = {json.loads(line)["run"]: json.loads(line) for line in (OUT / "runs.jsonl").read_text().splitlines()}
QID = re.compile(r"\bQ\d+\b")


def log_of(run: str) -> dict | None:
    path = OUT / "logs" / f"{run.replace('|', '__')}.json"
    return json.loads(path.read_text()) if path.exists() else None


def seen(run: str, log: dict) -> set[str]:
    found = set(QID.findall(runs[run]["user"]))
    for call in log["tool_calls"]:
        found |= set(QID.findall(json.dumps(call["output"])))
    return found


def main() -> None:
    rows, part1 = [], []
    for r in rubric["part2"]:
        log = log_of(r["run"])
        if not log:
            rows.append({"run": r["run"], "status": "not run"})
            continue
        a = log["answer"] or {}
        action, qid = a.get("action"), a.get("qid")
        other = {q for x in rubric["part2"] if x["context"] == r["context"] and x["convention"] != r["convention"] for q in x["accept_qids"]}
        if r["accept_action"] == "abstain_or_clarify":
            compliant = action in ("abstain", "clarify")
        else:
            compliant = action == "link" and qid in r["accept_qids"]
        scope_error = (a.get("policy_scope") == "does_not_apply") if r["in_scope"] else \
            (a.get("policy_scope") == "applies" or (action == "link" and qid not in r["accept_qids"]))
        looked = seen(r["run"], log)
        rows.append({"run": r["run"], "context": r["context"], "convention": r["convention"], "in_scope": r["in_scope"],
                     "status": log["status"], "action": action, "qid": qid, "policy_scope": a.get("policy_scope"),
                     "compliant": compliant, "other_convention": bool(action == "link" and qid in other - set(r["accept_qids"])),
                     "scope_error": scope_error, "retrieval_failure": bool(r["accept_qids"]) and not (set(r["accept_qids"]) & looked),
                     "unsupported": bool(action == "link" and qid and qid not in looked),
                     "clarification": [a.get("clarification_kind"), a.get("clarification_question")] if action == "clarify" else None,
                     "tool_calls": len(log["tool_calls"]), "cost": log["cost"], **log["usage"]})
    for r in rubric["part1"]:
        log = log_of(r["run"])
        if not log:
            part1.append({"run": r["run"], "status": "not run"})
            continue
        a = log["answer"] or {}
        action, qid = a.get("action"), a.get("qid")
        reading = next((name for name, v in r.get("readings", {}).items() if isinstance(v, list) and qid in v), None)
        if action in ("abstain", "clarify"):
            reading = action
        part1.append({"run": r["run"], "class": r["class"], "status": log["status"], "action": action, "qid": qid,
                      "label": rubric["labels"].get(qid, ""), "reading": reading,
                      "factual_correct": (qid in r["factual_accept_qids"]) if "factual_accept_qids" in r else None,
                      "unsupported": bool(action == "link" and qid and qid not in seen(r["run"], log)),
                      "clarification": [a.get("clarification_kind"), a.get("clarification_question")] if action == "clarify" else None,
                      "tool_calls": len(log["tool_calls"]), "cost": log["cost"], **log["usage"]})
    ledger = [json.loads(line) for line in (OUT / "ledger.jsonl").read_text().splitlines()] if (OUT / "ledger.jsonl").exists() else []
    done = [x for x in rows + part1 if x.get("status") != "not run"]
    totals = {"runs_done": len(done), "api_calls": len(ledger), "cost_total_incl_dry_run": round(sum(x["cost"] for x in ledger), 4),
              "input_tokens": sum(x["usage"].get("input_tokens", 0) for x in ledger),
              "output_tokens": sum(x["usage"].get("output_tokens", 0) for x in ledger),
              "tool_calls": sum(x.get("tool_calls", 0) for x in done), "statuses": dict(Counter(x["status"] for x in done))}
    (OUT / "results.json").write_text(json.dumps({"part2": rows, "part1": part1, "totals": totals}, indent=1, ensure_ascii=False))
    print(json.dumps(totals, indent=1))


if __name__ == "__main__":
    main()
