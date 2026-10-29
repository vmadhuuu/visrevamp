"""Paid arms A (autonomous audit + verifier) and E (LLM-inferred repair rules from the same seeds).

Both run on the label-blind 'llm' pool. Prompts never contain reference labels: A sees mentions,
context, current labels and KB candidates; E additionally sees only the simulated reviewer's
verdicts on the selected seeds (exactly what arms B-D receive).

Run: python -I src/llm_arms.py estimate s2abel aida
     python -I src/llm_arms.py A s2abel aida
     python -I src/llm_arms.py E s2abel aida --budgets 2 5 10 20 --seeds 11
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LLM, NIL, OUT, PROMPTS, TEXT_DATASETS, BudgetExceeded, append_jsonl, read_jsonl, total_spent
from features import entity_card
from methods import Outcome, direct, organise
from protocol import Judgment, pool

LLM_OUT = OUT / "llm"


def _str(enum=None):
    return {"type": "string", "enum": enum} if enum else {"type": "string"}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SCHEMA_A = _obj({"population_note": _str(), "decisions": {"type": "array", "items": _obj({
    "id": _str(), "action": _str(["keep", "change", "abstain"]), "label": _str(),
    "confidence": _str(["low", "medium", "high"]), "reason": _str()})}})
SCHEMA_V = _obj({"verdicts": {"type": "array", "items": _obj({"id": _str(), "verdict": _str(["accept", "reject", "unsure"]), "reason": _str()})}})
SCHEMA_E = _obj({"rule": _str(), "exceptions": _str(), "scope": _str(), "decisions": {"type": "array", "items": _obj({
    "id": _str(), "action": _str(["apply", "keep", "abstain"]), "label": _str(), "reason": _str()})}})


def _mention_view(ds: str, r: dict) -> dict:
    if ds in TEXT_DATASETS:
        return {"text": r["mention"], "context": f"...{r['left_context'][-150:]}[[{r['mention']}]]{r['right_context'][:150]}...",
                "document": r["doc_title"][:100], **({"ner": r["type_tag"]} if ds.startswith("aida") else {})}
    row = " | ".join(v[:30] for v in list(r["row_values"])[:8])
    return {"text": r["mention"], "column": r["column_header"][:40], "row": row, "paper": r["doc_title"][:100], "cell_type": r["type_tag"]}


class Codebook:
    """Short ids for mentions (m0..) and KB entries (e0..) to keep prompts small."""

    def __init__(self, ds: str):
        self.ds, self.e2s, self.s2e = ds, {NIL: NIL}, {NIL: NIL}

    def ent(self, entity_id: str) -> str:
        if entity_id not in self.e2s:
            short = f"e{len(self.e2s) - 1}"
            self.e2s[entity_id], self.s2e[short] = short, entity_id
        return self.e2s[entity_id]

    def cards(self) -> list[dict]:
        return [{"id": s, **{k: v for k, v in entity_card(self.ds, e).items() if k != "id"}} for e, s in self.e2s.items() if e != NIL]


def population_payload(ds: str, members: pd.DataFrame, extra_targets: list[str] = ()) -> tuple[dict, Codebook, dict[str, str]]:
    book = Codebook(ds)
    ids = {}
    rows = []
    cands = list(dict.fromkeys([c for cs in members.candidates for c in cs] + list(members.initial) + list(extra_targets)))
    for c in cands:
        book.ent(c)
    for n, r in enumerate(members.sort_values("mention_id").to_dict("records")):
        ids[f"m{n}"] = r["mention_id"]
        rows.append({"id": f"m{n}", **_mention_view(ds, r), "current_label": book.ent(r["initial"])})
    payload = {"dataset": {"s2abel": "S2abEL: cells of ML-paper result tables linked to Papers-with-Code methods/datasets",
                           "aida": "AIDA CoNLL-YAGO: Reuters news mentions linked to Wikidata",
                           "aidaclean": "AIDA CoNLL-YAGO: Reuters news mentions linked to Wikidata",
                           "cweb": "ZELDA CWEB: web-page mentions linked to Wikipedia",
                           "wnedwiki": "ZELDA WNED-WIKI: Wikipedia-article mentions linked to Wikipedia"}[ds],
               "surface_form": members.mention.iloc[0], "candidates": book.cards(), "mentions": rows}
    return payload, book, ids


# --------------------------------------------------------------------------------------------
# Arm A
# --------------------------------------------------------------------------------------------


def run_A(llm: LLM, ds: str, workers: int = 4) -> None:
    frame = pool(ds, "test", "llm")
    out = LLM_OUT / f"A_{ds}.jsonl"
    done = {r["key"] for r in read_jsonl(out)}

    def work(key: str) -> None:
        if key in done:
            return
        members = frame[frame.key == key]
        payload, book, ids = population_payload(ds, members)
        first = llm.call(step="A-audit", prompt_file="A_audit_v1.txt", payload=payload, schema=SCHEMA_A)
        record = {"key": key, "audit": first, "verify": None, "ids": ids, "codebook": book.s2e}
        changes = [d for d in ((first.get("output") or {}).get("decisions") or []) if d["action"] == "change"]
        if changes:
            vpay = {**payload, "proposed_changes": [{"id": d["id"], "proposed_label": d["label"]} for d in changes]}
            record["verify"] = llm.call(step="A-verify", prompt_file="A_verify_v1.txt", payload=vpay, schema=SCHEMA_V)
        append_jsonl(out, record)
        print(ds, "A", key, f"spent ${total_spent():.2f}", flush=True)

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(work, sorted(frame.key.unique())))


def outcomes_A(ds: str) -> dict[str, Outcome]:
    """A_aggressive: every first-pass change. A_conservative: high confidence AND verifier accept."""
    aggressive, conservative = Outcome(), Outcome()
    calls = cost = 0
    for rec in read_jsonl(LLM_OUT / f"A_{ds}.jsonl"):
        verdicts = {v["id"]: v["verdict"] for v in (((rec.get("verify") or {}).get("output") or {}).get("verdicts") or [])}
        for step in ("audit", "verify"):
            if rec.get(step):
                calls += 1
                cost += rec[step]["cost_usd"]  # original billed cost, also when replayed from cache
        for d in ((rec["audit"].get("output") or {}).get("decisions") or []):
            mid = rec["ids"].get(d["id"])
            if mid is None:
                continue
            if d["action"] == "abstain":
                aggressive.abstained.add(mid), conservative.abstained.add(mid)
            elif d["action"] == "change" and d["label"] in rec["codebook"]:
                aggressive.changes[mid] = rec["codebook"][d["label"]]
                if d["confidence"] == "high" and verdicts.get(d["id"]) == "accept":
                    conservative.changes[mid] = rec["codebook"][d["label"]]
                else:
                    conservative.abstained.add(mid)
    for o in (aggressive, conservative):
        o.notes = {"llm_calls": calls, "llm_cost_usd": round(cost, 4)}
    return {"A_agent_aggressive": aggressive, "A_agent_conservative_verified": conservative}


def with_direct(agent: Outcome, judgments: list[Judgment]) -> Outcome:
    """A then B: the agent's changes, with reviewed mentions overridden by the reviewer."""
    d = direct(judgments)
    reviewed = {j.mention_id for j in judgments}
    out = Outcome(changes={m: v for m, v in agent.changes.items() if m not in reviewed}, abstained=agent.abstained - reviewed, notes=agent.notes)
    out.changes.update(d.changes)
    out.direct = d.direct
    # reviewer confirmations undo agent changes on reviewed mentions (already excluded above)
    return out


# --------------------------------------------------------------------------------------------
# Arm E
# --------------------------------------------------------------------------------------------


def run_E(llm: LLM, ds: str, seed: int, budget: int, judgments: list[Judgment], workers: int = 4, strategy: str = "pps_roundrobin") -> Outcome:
    frame = pool(ds, "test", "llm")
    t = organise(frame, judgments)
    out = direct(judgments)
    calls = cost = 0
    by_key = {j.mention_id: j for j in judgments}

    def work(key: str):
        members = frame[frame.key == key]
        targets = list(t.positives[key])
        payload, book, ids = population_payload(ds, members, targets)
        reviewed, unreviewed = [], []
        for row in payload["mentions"]:
            j = by_key.get(ids[row["id"]])
            if j is None:
                unreviewed.append(row)
            else:
                verdict = {"correct": f"corrected to {book.ent(j.label)}", "confirm": "confirmed: current label is correct", "defer": "deferred (unresolved)"}[j.verdict]
                reviewed.append({**row, "reviewer_verdict": verdict})
        payload = {k: v for k, v in payload.items() if k != "mentions"} | {"reviewed_examples": reviewed, "unreviewed_mentions": unreviewed}
        res = llm.call(step="E-rules", prompt_file="E_rules_v1.txt", payload=payload, schema=SCHEMA_E)
        append_jsonl(LLM_OUT / f"E_{ds}.jsonl", {"key": key, "seed": seed, "budget": budget, "strategy": strategy, "result": res, "ids": ids, "codebook": book.s2e})
        allowed = {book.ent(b) for b in targets}
        decided = []
        for d in ((res.get("output") or {}).get("decisions") or []):
            mid = ids.get(d["id"])
            if mid is None or mid in t.reviewed or mid in t.defers:
                continue
            if d["action"] == "apply" and d["label"] in allowed:
                decided.append((mid, "apply", book.s2e[d["label"]]))
            elif d["action"] == "abstain":
                decided.append((mid, "abstain", None))
        return res, decided

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(work, sorted(t.positives)))
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    for res, decided in results:
        calls += 1
        cost += res["cost_usd"]  # original billed cost, also when replayed from cache
        for mid, action, label in decided:
            if action == "apply" and label != initial[mid]:
                out.changes[mid] = label
            elif action == "abstain":
                out.abstained.add(mid)
    out.notes = {"llm_calls": calls, "llm_cost_usd": round(cost, 4)}
    return out


def estimate(ds: str) -> dict:
    """Prompt-size estimate (chars/4) for arm A and an upper bound for E, before any paid call."""
    frame = pool(ds, "test", "llm")
    sizes = []
    for key in frame.key.unique():
        payload, _, _ = population_payload(ds, frame[frame.key == key])
        sizes.append(len(json.dumps(payload, indent=1)) / 4 + len((PROMPTS / "A_audit_v1.txt").read_text()) / 4)
    n = len(sizes)
    mean_in = sum(sizes) / n
    per_call = mean_in * 12.5e-6 + 1500 * 50e-6  # conservative input rate + ~1.5k output/reasoning tokens
    return {"populations": n, "mentions": len(frame), "mean_input_tokens": round(mean_in), "est_usd_per_call": round(per_call, 4),
            "est_A_usd (audit+verify all)": round(2 * n * per_call, 2)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["estimate", "A", "E"])
    parser.add_argument("datasets", nargs="+")
    parser.add_argument("--budgets", nargs="+", type=int, default=[2, 5, 10, 20])
    parser.add_argument("--seeds", nargs="+", type=int, default=[11])
    args = parser.parse_args()
    if args.command == "estimate":
        for ds in args.datasets:
            print(ds, estimate(ds))
        sys.exit()
    llm = LLM()
    try:
        for ds in args.datasets:
            if args.command == "A":
                run_A(llm, ds)
            else:
                from evaluate import judgments_for

                frame = pool(ds, "test", "llm")
                for seed in args.seeds:
                    for budget in args.budgets:
                        o = run_E(llm, ds, seed, budget, judgments_for(ds, frame, seed, budget))
                        print(ds, "E", seed, budget, o.notes, f"spent ${total_spent():.2f}", flush=True)
    except BudgetExceeded as exc:
        print("STOPPED:", exc)
