"""Phase 44: teaching-example acquisition policies.

The reviewer's first judgment is fixed: correct the seed cell. Every policy then chooses which
FURTHER cells to ask about. A queried cell becomes a positive example if the correction is
accepted there and a counterexample otherwise -- that answer is the reviewer's, revealed only
after the query, and is never used to choose the query.

ACQUISITION USES NO GOLD. The only inputs are the graph, the current propagation state and the
Teach Next signals, all observable at query time. The `oracle` policy is the sole exception and
exists only as an upper bound.

The herding family is one rule with two knobs:

    gain(s | S) = sum_x [ max(K[x,s], cover_S(x)) - cover_S(x) ] * u(x)^alpha

  alpha = 0  ->  MaxHerding (pure coverage, Bae et al. ICLR 2025)
  alpha > 0  ->  UHerding (uncertainty-weighted coverage)
  K = identity ->  uncertainty-only selection
"""
import numpy as np
from scipy import sparse

from phase42_methods import (INCLUDE_CONNECTION, LOCAL_CONSISTENCY, MINIMUM_RELATIVE_SUPPORT,
                             ONE_SIDED_CONNECTION, decision_include, outcome, run_inference)

FROZEN_LOCAL, FROZEN_RELATIVE = LOCAL_CONSISTENCY, MINIMUM_RELATIVE_SUPPORT
TEACH_NEXT_WEIGHTS = dict(uncertainty=0.35, influence=0.35, representativeness=0.20,
                          diversity=0.10)
RESOLVED_DISCOUNT, MIN_NEIGHBOR_IMPACT, RESOLVED_UNCERTAINTY = 0.90, 0.10, 0.25


def r1_mask(adjacency, inference, positives, negatives):
    """R1, confirmed on held-out: gates apply only when evidence is two-sided."""
    lc, rs = (0.0, 0.0) if inference.one_sided else (FROZEN_LOCAL, FROZEN_RELATIVE)
    return decision_include(adjacency, inference, positives, negatives,
                            local_consistency=lc, minimum_relative_support=rs)


def simulate(entry, adjacency, seed, extras):
    """Run the frozen mechanism with the seed correction plus the chosen extra judgments."""
    answers = entry["after_ok"]
    positives = sorted({seed} | {c for c in extras if answers[c]})
    negatives = sorted({c for c in extras if not answers[c]})
    inference = run_inference(adjacency, positives, negatives)
    mask = r1_mask(adjacency, inference, positives, negatives)
    result = outcome(entry, mask)
    result["one_sided"] = bool(inference.one_sided)
    result["n_counterexamples"] = len(negatives)
    return result


def query_state(adjacency, positives, negatives):
    """Everything a policy may look at. Mirrors teaching.rank_queries' components."""
    n = adjacency.shape[0]
    inference = run_inference(adjacency, positives, negatives)
    include, exclude = inference.support[:, 0], inference.support[:, 1]
    mass, balance = include + exclude, include - exclude
    weak = np.maximum(0.0, 1.0 - mass)
    conflict = np.maximum(0.0, mass - np.abs(balance))
    uncertainty = np.clip(weak + conflict, 0.0, 1.0)
    taught = np.zeros(n, dtype=bool)
    taught[list(positives) + list(negatives)] = True
    impact = np.asarray(adjacency @ (uncertainty * (~taught))).ravel()
    degree = np.asarray(adjacency.sum(axis=1)).ravel()
    unresolved = ~(inference.base_include | inference.base_exclude)
    return {"inference": inference, "uncertainty": uncertainty, "impact": impact,
            "degree": degree, "unresolved": unresolved, "taught": taught,
            "influence": impact / impact.max() if impact.max() > 0 else impact,
            "representativeness": degree / degree.max() if degree.max() > 0 else degree,
            "diversity": np.maximum(0.0, 1.0 - np.maximum(inference.positive_connection,
                                                          inference.negative_connection))}


def teach_next_scores(adjacency, state):
    """Production Teach Next scoring, including its low-impact filter."""
    n = adjacency.shape[0]
    score = np.where(state["unresolved"], 1.0, RESOLVED_DISCOUNT) * (
        TEACH_NEXT_WEIGHTS["uncertainty"] * state["uncertainty"]
        + TEACH_NEXT_WEIGHTS["influence"] * state["influence"]
        + TEACH_NEXT_WEIGHTS["representativeness"] * state["representativeness"]
        + TEACH_NEXT_WEIGHTS["diversity"] * state["diversity"])
    unresolved_neighbors = np.asarray(adjacency @ state["unresolved"].astype(float)).ravel()
    admissible = (state["impact"] >= MIN_NEIGHBOR_IMPACT) & (
        state["unresolved"] | (unresolved_neighbors > 0)
        | (state["uncertainty"] >= RESOLVED_UNCERTAINTY))
    return score, admissible


def kernel(adjacency, hops):
    """Similarity kernel from the existing graph. hops=2 softens 1-hop sparsity."""
    a = adjacency.copy()
    a.data = np.clip(a.data, 0.0, 1.0)
    k = a if hops == 1 else (a + a @ a)
    k = sparse.csr_matrix(k)
    k.data = np.clip(k.data, 0.0, 1.0)
    dense = k.toarray()
    np.fill_diagonal(dense, 1.0)
    return dense


def herding_pick(K, cover, uncertainty, candidates, alpha):
    gains = np.empty(len(candidates))
    for position, candidate in enumerate(candidates):
        improved = np.maximum(K[:, candidate], cover)
        weight = uncertainty ** alpha if alpha else 1.0
        gains[position] = float(((improved - cover) * weight).sum())
    return int(candidates[int(np.argmax(gains))])


def choose(entry, adjacency, seed, policy, budget_extras, *, K=None, alpha=1.0, rng=None,
           hash_order=None):
    """Greedy sequential acquisition. Returns the chosen extras in order."""
    n = adjacency.shape[0]
    chosen, cover = [], np.zeros(n)
    if K is not None:
        cover = np.maximum(cover, K[:, seed])
    for _ in range(budget_extras):
        answers = entry["after_ok"]
        positives = sorted({seed} | {c for c in chosen if answers[c]})
        negatives = sorted({c for c in chosen if not answers[c]})
        state = query_state(adjacency, positives, negatives)
        candidates = np.flatnonzero(~state["taught"])
        if not len(candidates):
            break
        if policy == "random":
            pick = int(rng.choice(candidates))
        elif policy == "hash_order":
            remaining = [i for i in hash_order if i not in set(chosen) and i != seed]
            if not remaining:
                break
            pick = remaining[0]
        elif policy == "teach_next":
            score, admissible = teach_next_scores(adjacency, state)
            pool = candidates[admissible[candidates]]
            pool = pool if len(pool) else candidates
            pick = int(pool[int(np.argmax(score[pool]))])
        elif policy == "confirmatory":
            # Suggested by the oracle diagnostic, NOT by any gold signal: the oracle keeps
            # evidence one-sided far more often than any heuristic, and under R1 one-sided
            # evidence is ungated. Querying the cell the propagation ALREADY supports most
            # is the observable way to seek a confirming answer rather than a contradicting
            # one -- the opposite of uncertainty sampling.
            pick = int(candidates[int(np.argmax(
                state["inference"].positive_connection[candidates]))])
        elif policy == "uncertainty_only":
            pick = int(candidates[int(np.argmax(state["uncertainty"][candidates]))])
        elif policy in ("maxherding", "uherding"):
            use_alpha = 0.0 if policy == "maxherding" else alpha
            pick = herding_pick(K, cover, state["uncertainty"], candidates, use_alpha)
        elif policy == "oracle":
            best, best_net = None, None
            for candidate in candidates:
                got = simulate(entry, adjacency, seed, chosen + [int(candidate)])
                if best_net is None or got["net"] > best_net:
                    best, best_net = int(candidate), got["net"]
            pick = best
        else:
            raise ValueError(policy)
        chosen.append(pick)
        if K is not None:
            cover = np.maximum(cover, K[:, pick])
    return chosen
