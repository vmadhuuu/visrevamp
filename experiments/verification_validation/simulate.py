"""PRELIMINARY FEASIBILITY ONLY (simulated reviewers): does decision-sensitive verification pick
more useful questions than simpler active-review baselines under equal action budgets?

Every method starts from the same state: the AI run's links, plus one human draft (the scenario of
the mechanism: a reviewer states a bulk intent). Each further action is one question answered, or
one mention verified. Reviewers are simulated from gold (an oracle, optionally noisy); no real
human took part, and no model is called.

Methods (question methods choose from the SAME candidate pool: the unchanged experimental module,
reference_planner/experimental/verification.py, called with a large limit):
  dsv            its own ranking (balance x (coherence + contrast + dispute))
  largest_reach  the question whose answers change the most outcomes
  uncertainty    the question whose affected mentions the AI is least sure of (label-blind)
  diversity      the question touching the most documents/tables not yet touched
  random         uniformly at random (10 seeds)
  oracle_best    the question whose best answer gains most (uses gold: an upper bound, not a method)
Mention-level active review (one action = one mention verified; the reviewer supplies its label):
  mention_uncertainty, mention_random (10 seeds)   on top of the same draft
  mention_uncertainty_nodraft                      no draft; its budget includes the draft's action

Drafts: "gold_intent" (the population's most frequent gold label, every mention: the reviewer's
dominant intent) and "ai_majority" (the AI's most frequent link, every mention: the naive same-text
rule; no gold).
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from populations import BACKEND, Population, all_populations

sys.path.insert(0, str(BACKEND))
from app.reference_planner.experimental.verification import (
    DRAFT_ID,
    verification_questions,
)
from app.reference_planner.planner import plan
from app.reference_planner.schemas import (
    Case,
    Decision,
    DecisionDraft,
    Scope,
)

BUDGETS = [0, 1, 2, 3, 5, 8]
SEEDS = range(10)
MIN_GOLD = 4
CACHE = HERE / "outputs" / "populations.json"


# ---- populations (cached as JSON; gold kept in its own field) ------------------------------------

def load_populations() -> list[Population]:
    if not CACHE.exists():
        CACHE.write_text(json.dumps([{"id": p.id, "medium": p.medium, "case": json.loads(p.case.model_dump_json()),
                                      "gold": {k: sorted(v) for k, v in p.gold.items()}, "uncertainty": p.uncertainty}
                                     for p in all_populations()]))
    return [Population(d["id"], d["medium"], Case.model_validate(d["case"]), {k: set(v) for k, v in d["gold"].items()}, d["uncertainty"])
            for d in json.loads(CACHE.read_text())]


# ---- scoring ------------------------------------------------------------------------------------

def outcome_of(pop: Population, decisions: list[Decision]):
    return {o.occurrence_id: o for o in plan(pop.case, decisions).outcomes}


def score(pop: Population, outcomes) -> dict[str, int]:
    s = Counter()
    for oid, accepted in pop.gold.items():
        o = outcomes[oid]
        before = o.current.key() in accepted
        after_key = o.proposed.key() if o.status == "changed" and o.proposed is not None else o.current.key()
        after = after_key in accepted
        s["correct_before"] += before
        s["correct"] += after
        s["repairs"] += (not before) and after
        s["damage"] += before and not after
        s["abstained"] += o.status in ("unresolved", "conflicting")
    s["net"] = s["correct"] - s["correct_before"]
    return dict(s)


def label_for(pop: Population, key: str) -> dict:
    if key.startswith("nil"):
        return {"kind": "nil"}
    qid = key.split(":", 1)[1]
    for o in pop.case.occurrences:
        for p in o.predictions:
            for item in [p.label, *(c["label"] for c in p.candidates)]:
                item = item if isinstance(item, dict) else item.model_dump()
                if item.get("id") == qid:
                    return {"kind": "entity", "id": qid, "title": item.get("title") or qid}
    return {"kind": "entity", "id": qid, "title": qid}  # the reviewer names a target the AI never offered


def initial_draft(pop: Population, kind: str) -> tuple[DecisionDraft, str] | None:
    if kind == "gold_intent":
        counts = Counter(k for accepted in pop.gold.values() for k in accepted)
        if not counts:
            return None
        key = counts.most_common(1)[0][0]
        wants = [o for o in pop.case.occurrences if key in pop.gold.get(o.id, set())]
        anchor = next((o for o in wants if pop.case.current(o).key() != key), wants[0])
    else:
        key = Counter(pop.case.current(o).key() for o in pop.case.occurrences).most_common(1)[0][0]
        anchor = next(o for o in pop.case.occurrences if pop.case.current(o).key() == key)
    surface = anchor.surface
    draft = DecisionDraft(kind="explicit_label", label=label_for(pop, key), rationale="simulated bulk intent",
                          scope={"kind": "corpus", "surface": surface, "justification": "simulated"})
    return draft, anchor.id


def amend(pop: Population, draft: DecisionDraft, anchor_id: str, amendment: dict | None) -> DecisionDraft:
    """An answer's amendment as View 3's form applies it."""
    if amendment is None:
        return draft
    anchor = next(o for o in pop.case.occurrences if o.id == anchor_id)
    if amendment["kind"] == "exceptions":
        return draft.model_copy(update={"exclude_ids": sorted({*draft.exclude_ids, *amendment["add"]})})
    choice = amendment["scope"]
    scope = {"annotation": {"kind": "annotation", "occurrence_ids": [anchor.id]},
             "document": {"kind": "document", "document_ids": [anchor.document_id], "surface": anchor.surface},
             "corpus": {"kind": "corpus", "surface": anchor.surface, "justification": "simulated"}}.get(choice)
    if choice == "group":
        feature = amendment["grouping_key"].removeprefix("feature:")
        scope = {"kind": "subgroup", "surface": anchor.surface,
                 "conditions": [{"field": "feature", "key": feature, "op": "equals", "value": anchor.features[feature]}]}
    return draft.model_copy(update={"scope": Scope.model_validate(scope),
                                    "exclude_ids": [i for i in draft.exclude_ids if i != anchor.id]})


def decide(draft: DecisionDraft, extra: list[Decision]) -> list[Decision]:
    return [*extra, Decision(**draft.model_dump(), id=DRAFT_ID)]


# ---- selection rules ------------------------------------------------------------------------------

def container_of(pop: Population):
    return {o.id: o.document_id for o in pop.case.occurrences}


def choose(method: str, pool: list[dict], pop: Population, state: dict, rng: random.Random, draft, anchor, extra) -> dict:
    if method == "dsv":
        return pool[0]
    if method == "largest_reach":
        return max(pool, key=lambda q: (q["divergence"], -pool.index(q)))
    if method == "uncertainty":
        return max(pool, key=lambda q: (mean(pop.uncertainty[i] for i in q["affected"]), -pool.index(q)))
    if method == "diversity":
        where = container_of(pop)
        return max(pool, key=lambda q: (len({where[i] for i in q["affected"]} - state["touched"]), -pool.index(q)))
    if method == "random":
        return rng.choice(pool)
    if method == "oracle_best":
        return max(pool, key=lambda q: (best_answer(pop, q, draft, anchor, extra)[1], -pool.index(q)))
    raise ValueError(method)


def best_answer(pop: Population, q: dict, draft, anchor, extra) -> tuple[dict, int]:
    """The simulated reviewer's answer: the one whose plan is most correct (ties: keep the draft)."""
    scored = []
    for a in q["answers"]:
        candidate = amend(pop, draft, anchor, a["amendment"])
        scored.append((score(pop, outcome_of(pop, decide(candidate, extra)))["correct"], a["amendment"] is None, a))
    scored.sort(key=lambda x: (-x[0], not x[1]))
    return scored[0][2], scored[0][0]


# ---- runs ---------------------------------------------------------------------------------------

def run_questions(pop: Population, method: str, draft_kind: str, seed: int = 0, noise: float = 0.0):
    start = initial_draft(pop, draft_kind)
    if start is None:
        return None
    draft, anchor = start
    rng, flip = random.Random(seed), random.Random(1000 + seed)
    asked, state, curve, log = set(), {"touched": set()}, {}, []
    inspected = 0
    for step in range(max(BUDGETS) + 1):
        if step in BUDGETS:
            curve[step] = {**score(pop, outcome_of(pop, decide(draft, []))), "inspected": inspected}
        if step == max(BUDGETS):
            break
        pool = [q for q in verification_questions(pop.case, [], draft, anchor, limit=1000)["questions"]
                if (q["kind"], q["prompt"]) not in asked]
        if not pool:
            for later in BUDGETS:
                if later > step:
                    curve[later] = curve.get(later) or {**score(pop, outcome_of(pop, decide(draft, []))), "inspected": inspected, "exhausted": True}
            break
        q = choose(method, pool, pop, state, rng, draft, anchor, [])
        asked.add((q["kind"], q["prompt"]))
        answer, _ = best_answer(pop, q, draft, anchor, [])
        if noise and flip.random() < noise:
            answer = flip.choice([a for a in q["answers"] if a is not answer] or [answer])
        where = container_of(pop)
        state["touched"] |= {where[i] for i in q["affected"]}
        inspected += len(q["affected"])
        log.append({"step": step, "question": q["prompt"], "kind": q["kind"], "affected": q["affected"], "score": q["score"],
                    "divergence": q["divergence"], "answer": answer["id"], "amended": answer["amendment"] is not None,
                    "ai_coherent": coherent(pop, q["affected"])})
        draft = amend(pop, draft, anchor, answer["amendment"])
    return curve, log


def run_mentions(pop: Population, method: str, draft_kind: str | None, seed: int = 0):
    start = initial_draft(pop, draft_kind) if draft_kind else None
    if draft_kind and start is None:
        return None
    draft, _ = start if start else (None, None)
    rng = random.Random(seed)
    extra: list[Decision] = []
    order = [oid for oid in pop.gold]  # the simulated reviewer can only verify mentions it has a label for
    order = sorted(order, key=lambda i: (-pop.uncertainty[i], i)) if method == "mention_uncertainty" else rng.sample(order, len(order))
    curve = {}
    shift = 0 if draft_kind else 1  # without a draft, the draft's action is spent on one more mention
    for step in range(max(BUDGETS) + 1):
        if step in BUDGETS:
            decisions = decide(draft, extra) if draft else list(extra)
            curve[step] = {**score(pop, outcome_of(pop, decisions)), "inspected": len(extra)}
        if step == max(BUDGETS):
            break
        for _ in range(1 + (shift if step == 0 else 0)):
            if not order:
                break
            oid = order.pop(0)
            occurrence = next(o for o in pop.case.occurrences if o.id == oid)
            current = pop.case.current(occurrence).key()
            target = current if current in pop.gold[oid] else min(pop.gold[oid])
            kind = "confirm_current" if target == current else "explicit_label"
            extra.append(Decision(id=f"m{len(extra)}", kind=kind, scope={"kind": "annotation", "occurrence_ids": [oid]},
                                  rationale="verified", **({"label": label_for(pop, target)} if kind == "explicit_label" else {})))
    return curve, None


def coherent(pop: Population, ids: list[str]) -> bool:
    counts = Counter(pop.case.current(o).key() for o in pop.case.occurrences if o.id in set(ids))
    return bool(ids) and counts.most_common(1)[0][1] / len(ids) >= 0.8


def spearman(xs, ys) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = mean(rx), mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else float("nan")


def main() -> None:
    pops = [p for p in load_populations() if len(p.gold) >= MIN_GOLD]
    results: dict = {"populations": [{"id": p.id, "medium": p.medium, "mentions": len(p.case.occurrences), "gold": len(p.gold),
                                      "ai_correct": sum(p.case.current(o).key() in p.gold.get(o.id, set()) for o in p.case.occurrences)}
                                     for p in pops], "runs": defaultdict(dict), "logs": {}, "ranking": {}}
    question_methods = ["dsv", "largest_reach", "uncertainty", "diversity", "random", "oracle_best"]
    for p in pops:
        for draft_kind in ("gold_intent", "ai_majority"):
            for method in question_methods:
                seeds = SEEDS if method == "random" else [0]
                runs = [run_questions(p, method, draft_kind, seed) for seed in seeds]
                if runs[0] is None:
                    continue
                results["runs"][f"{draft_kind}|{method}"][p.id] = [r[0] for r in runs]
                if method == "dsv":
                    results["logs"][f"{draft_kind}|{p.id}"] = runs[0][1]
            noisy = [run_questions(p, "dsv", draft_kind, seed, noise=0.15) for seed in SEEDS]
            if noisy[0] is not None:
                results["runs"][f"{draft_kind}|dsv_noisy15"][p.id] = [r[0] for r in noisy]
            for method in ("mention_uncertainty", "mention_random"):
                seeds = SEEDS if method == "mention_random" else [0]
                runs = [run_mentions(p, method, draft_kind, seed) for seed in seeds]
                if runs[0] is not None:
                    results["runs"][f"{draft_kind}|{method}"][p.id] = [r[0] for r in runs]
        results["runs"]["none|mention_uncertainty_nodraft"][p.id] = [run_mentions(p, "mention_uncertainty", None)[0]]
        # Ranking audit on the first pool of the gold-intent draft.
        start = initial_draft(p, "gold_intent")
        if start:
            pool = verification_questions(p.case, [], start[0], start[1], limit=1000)["questions"]
            if len(pool) >= 3:
                changed = {o.occurrence_id for o in plan(p.case, decide(start[0], [])).outcomes if o.status == "changed"}
                size = [len(q["affected"]) for q in pool]
                balance = [min(len(q["affected"]), max(len(changed - set(q["affected"])), 1)) for q in pool]
                results["ranking"][p.id] = {"n": len(pool), "rho_score_size": spearman([q["score"] for q in pool], size),
                                            "rho_score_balance": spearman([q["score"] for q in pool], balance),
                                            "top_is_largest": pool[0]["divergence"] == max(q["divergence"] for q in pool),
                                            "top_is_most_balanced": balance[0] == max(balance)}
        print("done", p.id, flush=True)
    (HERE / "outputs" / "results.json").write_text(json.dumps(results, indent=1, default=list))


if __name__ == "__main__":
    main()
