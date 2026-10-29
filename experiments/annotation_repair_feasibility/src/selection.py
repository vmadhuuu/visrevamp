"""W1a: which mentions should the simulated reviewer verify? Selection separated from propagation.

Each strategy produces one ordered verification list per trial (budget N = its first N items,
so budgets are nested). Every propagation arm is then scored on the *same* list, and every
strategy is scored with the *same* propagation arms. All judgments (confirm, correct, defer)
cost one unit of budget.

Selection never reads gold. Adaptive strategies see only the simulated reviewer's answers for
mentions they already selected. The one fitted component, the error estimate q0 (logistic
regression on label-blind linker/population features), is fitted on the DEV split and frozen;
it is a heuristic score, not a calibrated probability.

Strategies
  random               uniform order
  pps_roundrobin       the protocol order used for every earlier run (protocol.seed_order)
  uncertainty_margin   lowest linker margin first (least-confidence sampling)
  diversity_kcenter    farthest-first traversal of the MiniLM embeddings
  degree               most same-population neighbours with cosine >= tau first (connectivity)
  degree_one_per_pop   largest populations first, their best-connected member; one per population per round
  error_x_size_one_per_pop  populations by mean q0 x size, their highest-q0 member; one per population
                       per round (a static shortcut for boundary: impact x uncertainty, no model)
  boundary*            greedy one-step expected net gain under a 1-NN boundary model (D1n):
                         EV(x) = q(x) V(state + x corrected) + (1 - q(x)) V(state + x confirmed) - V(state)
                         V = direct fixes + sum over scheduled propagations of (q - (1 - q))
                       q is q0 updated by a similarity kernel over judged members of the same
                       population, so mentions near both a correction and a confirmation sit near
                       0.5 (conflicting interpretations).
  boundary-no_uncertainty   q0 := dev base error rate for every mention (structure only)
  boundary-no_impact        V counts x itself only (expected direct value of checking x)
  boundary-no_risk          V counts expected repairs only, never expected damage
  boundary-one_per_pop      boundary EV, but after a population is judged once it is never probed
                            again (population ranking only, no frontier probing)
  boundary-linker_q / error_x_size-linker_q
                            q0 := 1 - linker margin: no labelled dev data at all

Results are also scored per population stratum (reference labels used for scoring only):
hetero (>= 2 reference entities), recurrent (a wrong link repeated >= 2 times), low_recurrence
(errors, none repeated) and clean (no errors).

Run: python -I src/selection.py s2abel aida aidaclean cweb wnedwiki
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CONFIG, OUT, write_json
from evaluate import CALIBRATION, score
from features import load_embeddings
from methods import ARMS, emb_nn_posneg
from protocol import Reviewer, gold_labels, pool, seed_order

SEEDS = list(CONFIG["seeds"]) + [61, 67, 71, 79, 83]
MAX_BUDGET = max(CONFIG["budgets"])
PROPAGATORS = {
    "B_direct": ARMS["B_direct"],
    "D0_blanket_same_surface": ARMS["D0_blanket_same_surface"],
    "D1p_emb_threshold_population": ARMS["D1p_emb_threshold_population"],
    "D1n_emb_nn_posneg": lambda ds, f, j, c: emb_nn_posneg(ds, f, j, c["D1p"]),
    "D2n_knn_lp_posneg": ARMS["D2n_knn_lp_posneg"],
    "C2_harmony_posneg": ARMS["C2_harmony_posneg"],
    "C3_harmony_posneg_scope": ARMS["C3_harmony_posneg_scope"],
    "Cx_fused_proto_posneg_noGNN": ARMS["Cx_fused_proto_posneg_noGNN"],
}
PRIOR_WEIGHT = 1.0  # q0 counts as one fully similar judged neighbour (fixed a priori, not tuned)


# --------------------------------------------------------------------------------------------
# Label-blind error estimate (fitted on dev)
# --------------------------------------------------------------------------------------------


def _features(ds: str, frame: pd.DataFrame) -> np.ndarray:
    vectors, index = load_embeddings(ds)
    v = vectors[[index[m] for m in frame.mention_id]]
    centroid_cos = np.zeros(len(frame))
    cohesion = np.zeros(len(frame))
    for idx in frame.groupby("key").indices.values():
        x = v[idx]
        c = x.mean(0)
        centroid_cos[idx] = x @ (c / (np.linalg.norm(c) + 1e-12))
        s = x @ x.T
        cohesion[idx] = (s.sum() - len(idx)) / max(len(idx) * (len(idx) - 1), 1)
    sources = ["default_nil", "train_prior_exact", "train_prior_conservative", "kb_exact_name", "refined"]
    return np.column_stack([frame.initial_margin.to_numpy(float), np.log(frame.pop_size.to_numpy(float)), centroid_cos, cohesion,
                            *[(frame.initial_source == s).to_numpy(float) for s in sources]])


def error_model(ds: str) -> tuple[LogisticRegression, float, dict]:
    dev = pool(ds, "dev", "full")
    gold = gold_labels(ds)
    dev = dev[dev.mention_id.map(gold) != "UNMAPPED"]
    y = (dev.initial != dev.mention_id.map(gold)).to_numpy(int)
    model = LogisticRegression(max_iter=1000).fit(_features(ds, dev), y)
    return model, float(y.mean()), {"dev_mentions": len(dev), "dev_error_rate": round(float(y.mean()), 4),
                                    "dev_auc": round(float(roc_auc_score(y, model.predict_proba(_features(ds, dev))[:, 1])), 4)}


# --------------------------------------------------------------------------------------------
# Strategies: each returns an ordered list of mention ids (length <= MAX_BUDGET)
# --------------------------------------------------------------------------------------------


def _static(frame: pd.DataFrame, priority: np.ndarray, rng: random.Random) -> list[str]:
    jitter = np.array([rng.random() for _ in range(len(frame))])
    order = np.lexsort((jitter, -priority))
    return frame.mention_id.to_numpy()[order][:MAX_BUDGET].tolist()


def _round_robin(frame: pd.DataFrame, member: np.ndarray, population: dict[str, float], rng: random.Random) -> list[str]:
    jitter = {k: rng.random() for k in population}
    keys = sorted(population, key=lambda k: (-population[k], jitter[k]))
    groups = frame.groupby("key").indices
    ranked = {k: groups[k][np.lexsort(([rng.random() for _ in groups[k]], -member[groups[k]]))] for k in keys}
    order: list[str] = []
    for r in range(max(len(v) for v in ranked.values())):
        order += [frame.mention_id.iloc[ranked[k][r]] for k in keys if r < len(ranked[k])]
        if len(order) >= MAX_BUDGET:
            break
    return order[:MAX_BUDGET]


def kcenter(ds: str, frame: pd.DataFrame, rng: random.Random) -> list[str]:
    vectors, index = load_embeddings(ds)
    x = vectors[[index[m] for m in frame.mention_id]]
    first = rng.randrange(len(frame))
    chosen, dist = [first], 1 - x @ x[first]
    while len(chosen) < min(MAX_BUDGET, len(frame)):
        nxt = int(np.argmax(dist))
        chosen.append(nxt)
        dist = np.minimum(dist, 1 - x @ x[nxt])
    return frame.mention_id.iloc[chosen].tolist()


class BoundarySelector:
    """Greedy one-step expected net gain under the D1n boundary model, per population."""

    def __init__(self, ds: str, frame: pd.DataFrame, tau: float, q0: np.ndarray, rng: random.Random, *, impact: bool = True, risk: bool = True,
                 one_per_pop: bool = False):
        vectors, index = load_embeddings(ds)
        self.tau, self.impact, self.risk, self.rng, self.one_per_pop = tau, impact, risk, rng, one_per_pop
        self.ids = frame.mention_id.to_numpy()
        self.pops = {}
        for k, idx in frame.groupby("key").indices.items():
            x = vectors[[index[m] for m in self.ids[idx]]]
            sim = x @ x.T
            self.pops[k] = {"idx": idx, "w": np.where(sim >= tau, sim, 0.0), "sim": sim, "q0": q0[idx],
                            "pos": [], "neg": [], "free": np.ones(len(idx), dtype=bool)}
        self.key_of = {m: k for k, p in self.pops.items() for m in self.ids[p["idx"]]}
        self.local = {m: i for p in self.pops.values() for i, m in enumerate(self.ids[p["idx"]])}
        self.ev = {}
        for k in self.pops:
            self._refresh(k)

    def _posterior(self, p, pos, neg) -> np.ndarray:
        w = p["w"]
        sp = w[:, pos].sum(1) if pos else 0.0
        sn = w[:, neg].sum(1) if neg else 0.0
        return (PRIOR_WEIGHT * p["q0"] + sp) / (PRIOR_WEIGHT + sp + sn)

    def _value(self, p, pos, neg, free, only=None) -> float:
        q = self._posterior(p, pos, neg)
        if not pos:
            sched = np.zeros(len(q), dtype=bool)
        else:
            sp = p["sim"][:, pos].max(1)
            sn = p["sim"][:, neg].max(1) if neg else np.full(len(q), -np.inf)
            sched = free & (sp >= self.tau) & (sp > sn)
        if only is not None:
            sched = sched & (np.arange(len(q)) == only)
        gain = (2 * q - 1) if self.risk else q
        return float(gain[sched].sum()) + len(pos)

    def _refresh(self, k: str) -> None:
        p = self.pops[k]
        pos, neg, free = p["pos"], p["neg"], p["free"]
        q = self._posterior(p, pos, neg)
        for i in np.flatnonzero(free):
            f2 = free.copy()
            f2[i] = False
            only = None if self.impact else i
            now = self._value(p, pos, neg, free, only) - len(pos)
            if_wrong = self._value(p, pos + [i], neg, f2, only) - len(pos)
            if_right = self._value(p, pos, neg + [i], f2, only) - len(pos)
            self.ev[self.ids[p["idx"][i]]] = q[i] * if_wrong + (1 - q[i]) * if_right - now

    def next(self) -> str:
        if not self.ev:  # one_per_pop: every population judged once -> start the next round
            for k, p in self.pops.items():
                if p["free"].any():
                    self._refresh(k)
        best = max(self.ev.values())
        ties = [m for m, v in self.ev.items() if v >= best - 1e-12]
        return ties[self.rng.randrange(len(ties))]

    def observe(self, mention_id: str, verdict: str) -> None:
        k = self.key_of[mention_id]
        p, i = self.pops[k], self.local[mention_id]
        p["free"][i] = False
        if verdict == "correct":
            p["pos"].append(i)
        elif verdict == "confirm":
            p["neg"].append(i)
        del self.ev[mention_id]
        if self.one_per_pop:
            for other in self.ids[p["idx"]]:
                self.ev.pop(other, None)
        else:
            self._refresh(k)


def boundary_order(ds, frame, tau, q0, rng, reviewer, **flags) -> list[str]:
    sel = BoundarySelector(ds, frame, tau, q0, rng, **flags)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    order = []
    while len(order) < min(MAX_BUDGET, len(frame)):
        m = sel.next()
        order.append(m)
        sel.observe(m, reviewer.judge(m, initial[m]).verdict)  # only the selected item's answer is revealed
    return order


def orders(ds: str, frame: pd.DataFrame, tau: float, q0: np.ndarray, base_rate: float, seed: int) -> dict[str, list[str]]:
    def rng(name):
        return random.Random(f"{seed}-{name}")

    def review():
        return Reviewer(ds)

    vectors, index = load_embeddings(ds)
    degree = np.zeros(len(frame))
    for idx in frame.groupby("key").indices.values():
        x = vectors[[index[m] for m in frame.mention_id.iloc[idx]]]
        degree[idx] = ((x @ x.T) >= tau).sum(1) - 1
    flat = np.full(len(frame), base_rate)
    linker_q = np.clip(1 - frame.initial_margin.to_numpy(float), 0.01, 0.99)

    def error_x_size(q):
        return (pd.Series(q, index=frame.index).groupby(frame.key).mean() * frame.groupby("key").size()).to_dict()

    return {
        "random": _static(frame, np.zeros(len(frame)), rng("random")),
        "pps_roundrobin": seed_order(frame, seed)[:MAX_BUDGET],
        "uncertainty_margin": _static(frame, -frame.initial_margin.to_numpy(float), rng("margin")),
        "diversity_kcenter": kcenter(ds, frame, rng("kcenter")),
        "degree": _static(frame, degree, rng("degree")),
        "degree_one_per_pop": _round_robin(frame, degree, frame.groupby("key").size().astype(float).to_dict(), rng("dpp")),
        "error_x_size_one_per_pop": _round_robin(frame, q0, error_x_size(q0), rng("epp")),
        "error_x_size-linker_q": _round_robin(frame, linker_q, error_x_size(linker_q), rng("epp-l")),
        "boundary": boundary_order(ds, frame, tau, q0, rng("b"), review()),
        "boundary-no_uncertainty": boundary_order(ds, frame, tau, flat, rng("b-nu"), review()),
        "boundary-no_impact": boundary_order(ds, frame, tau, q0, rng("b-ni"), review(), impact=False),
        "boundary-no_risk": boundary_order(ds, frame, tau, q0, rng("b-nr"), review(), risk=False),
        "boundary-one_per_pop": boundary_order(ds, frame, tau, q0, rng("b-1"), review(), one_per_pop=True),
        "boundary-linker_q": boundary_order(ds, frame, tau, linker_q, rng("b-l"), review()),
    }


def strata(frame: pd.DataFrame, gold: dict[str, str]) -> dict[str, pd.Series]:
    """Population strata from reference labels. Scoring only; never visible to selection."""
    g = frame.mention_id.map(gold)
    f = frame.assign(gold=g, wrong=frame.initial != g)[g != "UNMAPPED"]
    hetero = f.groupby("key").gold.nunique() >= 2
    patterns = f[f.wrong].groupby(["key", "initial", "gold"]).size()
    repeated = set(patterns[patterns >= 2].index.get_level_values(0))
    has_err = set(f[f.wrong].key)
    key = frame.key
    return {"hetero": key.map(hetero).fillna(False).astype(bool), "recurrent": key.isin(repeated),
            "low_recurrence": key.isin(has_err - repeated), "clean": ~key.isin(has_err)}


def run(ds: str) -> tuple[list[dict], dict]:
    taus = {k: v["tau"] for k, v in json.loads(CALIBRATION.read_text())[ds].items()}
    model, base_rate, info = error_model(ds)
    gold = gold_labels(ds)
    rows = []
    for pool_kind in ("full", "llm"):
        frame = pool(ds, "test", pool_kind)
        q0 = model.predict_proba(_features(ds, frame))[:, 1]
        ev = frame.mention_id.map(gold) != "UNMAPPED"
        y = (frame.initial != frame.mention_id.map(gold))[ev]
        info[f"test_auc_{pool_kind} (diagnostic only)"] = round(float(roc_auc_score(y, q0[ev.to_numpy()])), 4)
        initial = dict(zip(frame.mention_id, frame.initial, strict=True))
        parts = {name: frame[mask.to_numpy()] for name, mask in strata(frame, gold).items()}
        key_of = dict(zip(frame.mention_id, frame.key, strict=True))
        for seed in SEEDS:
            start = time.perf_counter()
            for strategy, order in orders(ds, frame, taus["D1p"], q0, base_rate, seed).items():
                reviewer = Reviewer(ds)
                answers = [reviewer.judge(m, initial[m]) for m in order]
                for budget in CONFIG["budgets"]:
                    j = answers[:budget]
                    found = sum(a.verdict == "correct" for a in j)
                    repeat = len(j) - len({key_of[a.mention_id] for a in j})
                    for prop, fn in PROPAGATORS.items():
                        o = fn(ds, frame, j, taus)
                        by_stratum = {}
                        for name, part in parts.items():
                            sc = score(part, o, gold, len(j))
                            by_stratum |= {f"{name}_{k}": sc[k] for k in ("initial_errors", "benefit", "damage", "net_gain")}
                        rows.append({"dataset": ds, "pool": pool_kind, "strategy": strategy, "propagator": prop, "budget": budget,
                                     "trial_seed": seed, "judgments_used": len(j), "errors_found_by_reviewer": found,
                                     "repeat_population_judgments": repeat, **score(frame, o, gold, len(j)), **by_stratum})
            print(ds, pool_kind, seed, f"{time.perf_counter() - start:.1f}s", flush=True)
    return rows, info


if __name__ == "__main__":
    (OUT / "selection").mkdir(parents=True, exist_ok=True)
    infos = {}
    for name in sys.argv[1:]:
        result, infos[name] = run(name)
        pd.DataFrame(result).to_csv(OUT / "selection" / f"runs_{name}.csv", index=False)
    path = OUT / "selection" / "error_model.json"
    write_json(path, {**(json.loads(path.read_text()) if path.exists() else {}), **infos})
    print(json.dumps(infos, indent=1))
