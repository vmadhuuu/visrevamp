"""Final study 6.2: the offline oracle-review simulation (protocol.json `oracle_simulation_6_2`). Not a user study.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/oracle_sim.py [--conditions S1,S2,S3,S3_no_reason] [--seeds 25]

Runs ONLY on resolved independent human references (references/resolved/R1_text.json, written by score_references.py
once both reviewers finished and every disagreement is resolved). Without them it writes summary/oracle_status.json
= BLOCKED and stops: benchmark labels are never substituted.

Pool: the adjudicated text occurrences. Per seed: one random permutation of the pool, shared by every condition. The
oracle answers one queried occurrence at a time (its resolved reference and the reviewers' reason); no condition and no
authorization step reads an unqueried reference. Initial state: B2's resulting annotations (primary); S1/S2 also from B0.

- S1 instance-only: the queried occurrence takes the oracle's answer.
- S2 fixed scope: S1, and a change X -> Y also applies to every UNREVIEWED occurrence of the same convention whose
  current annotation is X.
- S3 Convera: confirm, or challenge through the real API (expected outcome + reason), the system's diagnosis and
  routing, P3 only when routed to a semantic refinement (recorded/replayed), the predeclared authorization policy
  (expectation achieved; no reviewed occurrence contradicted; up to V = 2 affected unreviewed occurrences verified by
  budget-charged oracle queries), else the one-occurrence fallback. Every attempt is logged.
Writes raw/oracle_steps_<condition>.jsonl, summary/oracle_curves.json and summary/oracle_refinements.json.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import PROTOCOL, RAW, STUDY, SUMMARY, read_jsonl, write_jsonl  # noqa: E402

POLICY = PROTOCOL["oracle_simulation_6_2"]
BUDGETS: list[int] = POLICY["budgets"]
V = 2
RESOLVED = STUDY / "references" / "resolved" / "R1_text.json"


def is_nil(label: str | None) -> bool:
    return bool(label) and label.startswith("nil")


def same(a: str | None, b: str | None) -> bool:
    return (is_nil(a) and is_nil(b)) or (a is not None and a == b)


@dataclass
class Answer:
    """The oracle's answer for one occurrence: 'entity:Q..', 'nil:' or 'undecidable' (applied as withhold), and the reason."""

    reference: str
    reason: str = ""

    @property
    def decidable(self) -> bool:
        return self.reference != "undecidable"


def correct(state: str | None, answer: Answer) -> bool | None:
    return None if not answer.decidable else same(state, answer.reference)


class Oracle:
    """One queried occurrence at a time; the simulation sees only what it has queried."""

    def __init__(self, references: dict[str, Answer]) -> None:
        self._references = references
        self.queried: list[str] = []

    def ask(self, oid: str) -> Answer:
        self.queried.append(oid)
        return self._references[oid]


@dataclass
class Run:
    condition: str
    seed: int
    state: dict[str, str | None]
    case_of: dict[str, str]
    order: list[str]
    reviewed: dict[str, Answer] = field(default_factory=dict)
    steps: list[dict] = field(default_factory=list)
    snapshots: dict[int, dict[str, str | None]] = field(default_factory=dict)
    initial: dict[str, str | None] = field(default_factory=dict)
    baseline: dict[str, str | None] = field(default_factory=dict)

    def next_unreviewed(self) -> str | None:
        return next((o for o in self.order if o not in self.reviewed), None)

    def spent(self) -> int:
        return len(self.reviewed)

    def snapshot(self) -> None:
        if self.spent() in BUDGETS and self.spent() not in self.snapshots:
            self.snapshots[self.spent()] = dict(self.state)


def _instance(run: Run, oid: str, answer: Answer) -> list[dict]:
    """Set exactly the queried occurrence to the oracle's answer (undecidable -> unchanged)."""
    before = run.state[oid]
    if answer.decidable and not same(before, answer.reference):
        run.state[oid] = answer.reference
        return [{"occurrence_id": oid, "from": before, "to": answer.reference, "queried": True}]
    return []


def step_s1(run: Run, oracle: Oracle, oid: str) -> dict:
    answer = oracle.ask(oid)
    run.reviewed[oid] = answer
    return {"queried": oid, "answer": answer.reference, "changes": _instance(run, oid, answer)}


def step_s2(run: Run, oracle: Oracle, oid: str) -> dict:
    old = run.state[oid]
    answer = oracle.ask(oid)
    run.reviewed[oid] = answer
    changes = _instance(run, oid, answer)
    if changes:
        for other in run.order:
            if other != oid and other not in run.reviewed and run.case_of[other] == run.case_of[oid] and same(run.state[other], old):
                changes.append({"occurrence_id": other, "from": run.state[other], "to": answer.reference, "queried": False, "propagated": True})
                run.state[other] = answer.reference
    return {"queried": oid, "answer": answer.reference, "changes": changes}


class System(Protocol):
    """What S3 needs from Convera, implemented over the real HTTP API (ApiSystem) or a stub in tests."""

    def challenge(self, case_id: str, oid: str, answer: Answer, with_reason: bool) -> dict[str, Any]: ...
    def authorize(self, case_id: str, attempt: dict[str, Any]) -> dict[str, str | None]: ...
    def correct(self, case_id: str, oid: str, answer: Answer) -> None: ...


def preview_labels(attempt: dict[str, Any]) -> dict[str, str | None]:
    """occurrence -> resulting annotation under a previewed refinement, for every occurrence it changes."""
    return dict(attempt.get("after_labels") or {})


def step_s3(run: Run, oracle: Oracle, oid: str, system: System, budget: int, with_reason: bool = True) -> dict:
    case_id = run.case_of[oid]
    answer = oracle.ask(oid)
    run.reviewed[oid] = answer
    record: dict[str, Any] = {"queried": oid, "answer": answer.reference, "changes": []}
    if answer.decidable and same(run.state[oid], answer.reference):
        record["kind"] = "confirmed"
        return record
    if not answer.decidable and same(run.state[oid], run.baseline.get(oid)):
        record["kind"] = "withhold_confirmed"
        return record
    attempt = system.challenge(case_id, oid, answer, with_reason)
    record["challenge"] = {k: attempt.get(k) for k in ("challenge_id", "source", "route", "routed_actions", "p3_called", "p3_kind", "expectation", "extra",
                                                         "p3_http", "error")}
    accepted, why = False, []
    if attempt.get("p3_kind") == "agent_revision":
        after = preview_labels(attempt)
        if (attempt.get("expectation") or {}).get("status") != "achieves":
            why.append("a: the expectation is not achieved on the challenged occurrence")
        contradicted = [o for o, label in after.items() if o in run.reviewed and o != oid and run.reviewed[o].decidable and not same(label, run.reviewed[o].reference)]
        contradicted += [o for o, label in after.items() if o in run.reviewed and o != oid and not run.reviewed[o].decidable and not same(label, run.state[o])]
        if contradicted:
            why.append(f"b: contradicts {len(contradicted)} reviewed occurrence(s)")
        verified = []
        if not why:
            pending = [o for o in run.order if o in after and o not in run.reviewed and o != oid and not same(after[o], run.state[o])]
            for other in pending[:V]:
                if run.spent() >= budget:
                    break
                checked = oracle.ask(other)
                run.reviewed[other] = checked
                ok = correct(after[other], checked)
                verified.append({"occurrence_id": other, "answer": checked.reference, "proposed": after[other], "ends_correct": ok})
                run.snapshot()
            if any(v["ends_correct"] is not True for v in verified):
                why.append("c: a verified affected occurrence would not end at its oracle answer")
        record["verification"] = verified
        if not why:
            accepted = True
            before = dict(run.state)
            new = system.authorize(case_id, attempt)
            for o, label in new.items():
                if o in run.reviewed and o != oid and o not in {v["occurrence_id"] for v in verified}:
                    continue  # reviewed occurrences keep their reviewed state (policy b guarantees agreement)
                if not same(before.get(o), label):
                    run.state[o] = label
                    record["changes"].append({"occurrence_id": o, "from": before.get(o), "to": label, "queried": o == oid or o in {v["occurrence_id"] for v in verified},
                                              "propagated": o != oid and o not in {v["occurrence_id"] for v in verified}})
        record["authorization"] = {"accepted": accepted, "rejected_because": why}
    if not accepted:
        record["kind"] = "instance_fallback" if attempt.get("p3_kind") else "instance_route"
        system.correct(case_id, oid, answer)
        record["changes"] += _instance(run, oid, answer) if answer.decidable else _withhold(run, oid)
    else:
        record["kind"] = "refinement_authorized"
    # every oracle-judged occurrence ends at its answer (a verification is a judgment like any other)
    for v in record.get("verification", []):
        checked = run.reviewed[v["occurrence_id"]]
        if checked.decidable and not same(run.state[v["occurrence_id"]], checked.reference):
            system.correct(case_id, v["occurrence_id"], checked)
            record["changes"] += _instance(run, v["occurrence_id"], checked)
    return record


def _withhold(run: Run, oid: str) -> list[dict]:
    base = run.baseline.get(oid)
    if not same(run.state[oid], base):
        before = run.state[oid]
        run.state[oid] = base
        return [{"occurrence_id": oid, "from": before, "to": base, "queried": True}]
    return []


def simulate(condition: str, seed: int, pool: list[str], case_of: dict[str, str], initial: dict[str, str | None], baseline: dict[str, str | None],
             references: dict[str, Answer], system_factory: Callable[[], System] | None = None) -> Run:
    order = list(pool)
    random.Random(seed).shuffle(order)
    run = Run(condition=condition, seed=seed, state=dict(initial), case_of=case_of, order=order, initial=dict(initial), baseline=dict(baseline))
    oracle = Oracle(references)
    system = system_factory() if system_factory and condition.startswith("S3") else None
    top = max(BUDGETS)
    run.snapshot()
    while run.spent() < top:
        oid = run.next_unreviewed()
        if oid is None:
            break
        if condition.startswith("S1"):
            record = step_s1(run, oracle, oid)
        elif condition.startswith("S2"):
            record = step_s2(run, oracle, oid)
        else:
            assert system is not None
            record = step_s3(run, oracle, oid, system, top, with_reason=condition != "S3_no_reason")
        record.update({"condition": condition, "seed": seed, "judgments_after": run.spent()})
        run.steps.append(record)
        run.snapshot()
    for b in BUDGETS:  # a pool smaller than a budget: the state stays as it is
        run.snapshots.setdefault(b, dict(run.state))
    assert set(oracle.queried) == set(run.reviewed), "the oracle answered only what was queried"
    return run


def accuracy(state: dict[str, str | None], references: dict[str, Answer], ids: list[str]) -> tuple[int, int]:
    judged = [o for o in ids if references[o].decidable]
    return sum(1 for o in judged if same(state[o], references[o].reference)), len(judged)


def alc(points: list[float]) -> float:
    area = sum((BUDGETS[i + 1] - BUDGETS[i]) * (points[i] + points[i + 1]) / 2 for i in range(len(BUDGETS) - 1))
    return area / (BUDGETS[-1] - BUDGETS[0])


def summarize(runs: list[Run], references: dict[str, Answer], pool: list[str]) -> dict:
    by_condition: dict[str, list[Run]] = defaultdict(list)
    for r in runs:
        by_condition[r.condition].append(r)
    out: dict[str, Any] = {}
    for condition, items in by_condition.items():
        curves = [[accuracy(r.snapshots[b], references, pool) for b in BUDGETS] for r in items]
        acc = [[k / n if n else None for k, n in c] for c in curves]
        changes = [c for r in items for s in r.steps for c in s["changes"]]
        final_changes = [(r, o) for r in items for o in pool if not same(r.state[o], r.initial[o])]
        propagated = [c for c in changes if c.get("propagated")]
        harmful = [c for c in propagated if references[c["occurrence_id"]].decidable and same(c["from"], references[c["occurrence_id"]].reference)
                   and not same(c["to"], references[c["occurrence_id"]].reference)]
        beneficial = [c for c in propagated if references[c["occurrence_id"]].decidable and not same(c["from"], references[c["occurrence_id"]].reference)
                      and same(c["to"], references[c["occurrence_id"]].reference)]
        decided = [(r, o) for r, o in final_changes if references[o].decidable]
        out[condition] = {
            "seeds": len(items), "budgets": BUDGETS, "denominator_decidable": curves[0][0][1] if curves else None,
            "accuracy_mean_by_budget": [sum(a[i] for a in acc) / len(acc) for i in range(len(BUDGETS))],
            "accuracy_by_seed": acc, "alc_by_seed": [alc(a) for a in acc], "alc_mean": sum(alc(a) for a in acc) / len(acc),
            "repair_precision_at_max_budget": {"k": sum(1 for r, o in decided if same(r.state[o], references[o].reference)), "n": len(decided)},
            "propagated_changes": len(propagated), "harmful_propagated": len(harmful), "beneficial_propagated": len(beneficial),
        }
    return out


def refinement_accounting(runs: list[Run], references: dict[str, Answer]) -> dict:
    out = {}
    for condition in sorted({r.condition for r in runs if r.condition.startswith("S3")}):
        steps = [s for r in runs if r.condition == condition for s in r.steps]
        challenged = [s for s in steps if "challenge" in s]
        p3 = [s for s in challenged if s["challenge"].get("p3_called")]
        executable = [s for s in p3 if s["challenge"].get("p3_kind") == "agent_revision"]
        reach = [s for s in executable if s["challenge"].get("extra")]
        accepted = [s for s in steps if s.get("kind") == "refinement_authorized"]
        extras = [c for s in accepted for c in s["changes"] if c.get("propagated")]
        out[condition] = {
            "judgments": len(steps), "confirmed": sum(1 for s in steps if s.get("kind") in ("confirmed", "withhold_confirmed")), "challenges": len(challenged),
            "diagnosed_source": dict(Counter(s["challenge"].get("source") for s in challenged)),
            "routed_to_P3": len(p3), "executable_refinement": len(executable), "affects_unreviewed": len(reach),
            "rejected_by_policy": dict(Counter(w.split(":")[0] for s in executable for w in (s.get("authorization") or {}).get("rejected_because", []))),
            "authorized": len(accepted),
            "extra_changes_beneficial": sum(1 for c in extras if references[c["occurrence_id"]].decidable and same(c["to"], references[c["occurrence_id"]].reference)),
            "extra_changes_harmful": sum(1 for c in extras if references[c["occurrence_id"]].decidable and same(c["from"], references[c["occurrence_id"]].reference)
                                         and not same(c["to"], references[c["occurrence_id"]].reference)),
            "resolved_by_instance_correction": sum(1 for s in steps if s.get("kind") in ("instance_fallback", "instance_route")),
            "note": "counts are summed over seeds; a refinement repeated in several seeds counts once per seed",
        }
    return out


def load_references() -> dict[str, Answer] | None:
    if not RESOLVED.is_file():
        return None
    data = json.loads(RESOLVED.read_text())
    if data.get("status") != "complete":
        return None
    return {oid: Answer(v["reference"], v.get("reason", "")) for oid, v in data["references"].items()}


def main() -> None:
    args = sys.argv[1:]
    conditions = (args[args.index("--conditions") + 1] if "--conditions" in args else "S1,S2,S3,S3_no_reason").split(",")
    seeds = list(range(1, (int(args[args.index("--seeds") + 1]) if "--seeds" in args else 25) + 1))
    references = load_references()
    if references is None:
        SUMMARY.mkdir(parents=True, exist_ok=True)
        (SUMMARY / "oracle_status.json").write_text(json.dumps({
            "status": "BLOCKED", "reason": "no complete, resolved independent human references (references/resolved/R1_text.json); "
            "benchmark labels are never substituted (protocol.json oracle_simulation_6_2)", "conditions": conditions, "seeds": len(seeds), "budgets": BUDGETS}, indent=1) + "\n")
        print("BLOCKED: no resolved independent references")
        return
    b2 = {r["occurrence_id"]: r for r in read_jsonl(RAW / "predictions_B2.jsonl") if r["modality"] == "text"}
    pool = sorted(o for o in b2 if o in references)
    case_of = {o: b2[o]["case"] for o in pool}
    initial_b2 = {o: b2[o]["resulting"] for o in pool}
    baseline = {o: b2[o]["baseline"] for o in pool}
    factory = None
    if any(c.startswith("S3") for c in conditions):
        from api_system import ApiSystem  # noqa: I001  (the real HTTP API on a temporary database)

        factory = ApiSystem.factory()
    runs: list[Run] = []
    for condition in conditions:
        for seed in seeds:
            runs.append(simulate(condition, seed, pool, case_of, initial_b2, baseline, references, factory))
        if condition in ("S1", "S2"):  # secondary: the same policies starting from the existing annotations
            for seed in seeds:
                runs.append(simulate(f"{condition}_from_B0", seed, pool, case_of, baseline, baseline, references, None))
        write_jsonl(RAW / f"oracle_steps_{condition}.jsonl", [s for r in runs if r.condition == condition for s in r.steps])
    summary = summarize(runs, references, pool)
    (SUMMARY / "oracle_curves.json").write_text(json.dumps({"pool": len(pool), "conditions": summary}, indent=1) + "\n")
    (SUMMARY / "oracle_refinements.json").write_text(json.dumps(refinement_accounting(runs, references), indent=1) + "\n")
    print(json.dumps({c: {"alc_mean": v["alc_mean"], "acc": v["accuracy_mean_by_budget"]} for c, v in summary.items()}, indent=1))


if __name__ == "__main__":
    main()
