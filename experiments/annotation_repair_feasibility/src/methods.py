"""Arms B, C and D. Every arm receives the same pool and the same simulated judgments.

All arms apply the reviewer's direct corrections to the reviewed mentions (that is arm B).
Propagation may only change *unreviewed*, non-deferred mentions. A mention is never changed when
two proposed targets compete for it (abstain).

B   direct                    corrections to reviewed mentions only
D0  blanket                   majority corrected target -> every member of the seeded population
D1p emb_threshold_pop         MiniLM cosine to the corrected-seed prototype >= tau, same population
D1g emb_threshold_global      ... any pool mention with the same current label (cross-surface)
D2  knn_lp[_posneg]           label spreading on a global k-NN MiniLM graph (cross-surface)
C   visrevamp_harmony*        backend ExactContextualKnn graph + frozen HarmonyGNN + R1 gates
                              (positive-only / pos+neg / pos+neg+scope), per population
Cx  visrevamp_fused_proto     same graph and gates, prototype on the fused features (no GNN)
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE
from features import encoder, load_embeddings, runtime_case
from protocol import Judgment

SCOPE_MENU = {
    "s2abel": [(), ("type_tag",), ("column_header",), ("type_tag", "column_header"), ("doc_id",), ("container_id",)],
    "aida": [(), ("type_tag",), ("doc_id",)],
    "aidaclean": [(), ("type_tag",), ("doc_id",)],
    "cweb": [(), ("doc_id",)],
    "wnedwiki": [(), ("doc_id",)],
}
SCOPE_MENU |= {f"{ds}_rf": SCOPE_MENU[ds] for ds in ("aida", "aidaclean", "cweb", "wnedwiki")}


@dataclass
class Outcome:
    changes: dict[str, str] = field(default_factory=dict)  # mention_id -> new label
    direct: set[str] = field(default_factory=set)
    abstained: set[str] = field(default_factory=set)
    extra_judgments: int = 0
    notes: dict = field(default_factory=dict)


@dataclass
class Teaching:
    """Judgments organised per population: corrected targets, confirmations, deferrals."""

    positives: dict[str, dict[str, list[str]]]  # key -> target -> ids
    confirms: dict[str, list[str]]
    defers: set[str]
    reviewed: set[str]


def organise(frame: pd.DataFrame, judgments: list[Judgment]) -> Teaching:
    key_of = dict(zip(frame.mention_id, frame.key, strict=True))
    positives: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    confirms: dict[str, list[str]] = defaultdict(list)
    defers = set()
    for j in judgments:
        k = key_of[j.mention_id]
        if j.verdict == "correct":
            positives[k][j.label].append(j.mention_id)
        elif j.verdict == "confirm":
            confirms[k].append(j.mention_id)
        else:
            defers.add(j.mention_id)
    return Teaching({k: dict(v) for k, v in positives.items()}, dict(confirms), defers, {j.mention_id for j in judgments})


def direct(judgments: list[Judgment]) -> Outcome:
    out = Outcome()
    for j in judgments:
        if j.verdict == "correct":
            out.changes[j.mention_id] = j.label
            out.direct.add(j.mention_id)
    return out


def _assign(out: Outcome, proposals: dict[str, list[tuple[float, str]]]) -> Outcome:
    for mid, options in proposals.items():
        targets = {t for _, t in options}
        if len(targets) > 1:
            out.abstained.add(mid)
        else:
            out.changes[mid] = targets.pop()
    return out


def _free(frame: pd.DataFrame, t: Teaching) -> pd.DataFrame:
    return frame[~frame.mention_id.isin(t.reviewed | t.defers)]


# --------------------------------------------------------------------------------------------
# D: automatic propagation
# --------------------------------------------------------------------------------------------


def blanket(frame: pd.DataFrame, judgments: list[Judgment]) -> Outcome:
    t, out = organise(frame, judgments), direct(judgments)
    proposals = defaultdict(list)
    free = _free(frame, t)
    for k, targets in t.positives.items():
        target = min(targets, key=lambda b: (-len(targets[b]), b))
        for mid in free[free.key == k].mention_id:
            proposals[mid].append((1.0, target))
    return _assign(out, proposals)


def emb_threshold(ds: str, frame: pd.DataFrame, judgments: list[Judgment], tau: float, scope: str) -> Outcome:
    t, out = organise(frame, judgments), direct(judgments)
    vectors, index = load_embeddings(ds)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    free = _free(frame, t)
    proposals = defaultdict(list)
    for k, targets in t.positives.items():
        for b, ids in targets.items():
            seeds = vectors[[index[i] for i in ids]]
            if scope == "population":
                cand = free[free.key == k]
                proto = seeds.mean(0)
                proto /= np.linalg.norm(proto) + 1e-12
                scores = vectors[[index[i] for i in cand.mention_id]] @ proto
            else:  # global: same current label, any surface; nearest corrected seed
                a = initial[ids[0]]
                cand = free[free.initial == a]
                scores = (vectors[[index[i] for i in cand.mention_id]] @ seeds.T).max(axis=1) if len(cand) else np.array([])
            for mid, s in zip(cand.mention_id, scores, strict=True):
                if s >= tau and b != initial[mid]:
                    proposals[mid].append((float(s), b))
    return _assign(out, proposals)


def emb_nn_posneg(ds: str, frame: pd.DataFrame, judgments: list[Judgment], tau: float) -> Outcome:
    """D1n: within a population, an unreviewed mention takes the target of its nearest corrected
    seed if that cosine is >= tau and beats its nearest negative (confirmed member, or a seed
    corrected to another target). The 1-NN rule the boundary selector models (selection.py)."""
    t, out = organise(frame, judgments), direct(judgments)
    vectors, index = load_embeddings(ds)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    free = _free(frame, t)
    proposals = defaultdict(list)
    for k, targets in t.positives.items():
        cand = free[free.key == k]
        if not len(cand):
            continue
        x = vectors[[index[i] for i in cand.mention_id]]
        confirms = t.confirms.get(k, [])
        for b, ids in targets.items():
            sp = (x @ vectors[[index[i] for i in ids]].T).max(axis=1)
            negs = confirms + [m for b2, ms in targets.items() if b2 != b for m in ms]
            sn = (x @ vectors[[index[i] for i in negs]].T).max(axis=1) if negs else np.full(len(cand), -np.inf)
            for mid, p, n in zip(cand.mention_id, sp, sn, strict=True):
                if p >= tau and p > n and b != initial[mid]:
                    proposals[mid].append((float(p), b))
    return _assign(out, proposals)


@lru_cache(maxsize=8)
def _knn_graph(ds: str, ids: tuple[str, ...], k: int = 10) -> sparse.csr_matrix:
    vectors, index = load_embeddings(ds)
    x = vectors[[index[i] for i in ids]]
    sim = x @ x.T
    np.fill_diagonal(sim, -1)
    rows, cols, data = [], [], []
    for i in range(len(ids)):
        nn = np.argpartition(-sim[i], min(k, len(ids) - 1))[:k]
        for j in nn:
            if sim[i, j] > 0:
                rows.append(i), cols.append(j), data.append(sim[i, j])
    w = sparse.csr_matrix((data, (rows, cols)), shape=(len(ids), len(ids)))
    return w.maximum(w.T).tocsr()


def _spread(w: sparse.csr_matrix, seeds: list[int], alpha: float = 0.9, steps: int = 40) -> np.ndarray:
    n = w.shape[0]
    d = np.asarray(w.sum(axis=1)).ravel()
    dinv = sparse.diags(1 / np.sqrt(np.maximum(d, 1e-12)))
    s = dinv @ w @ dinv
    y = np.zeros(n)
    y[seeds] = 1.0
    f = y.copy()
    for _ in range(steps):
        f = alpha * (s @ f) + (1 - alpha) * y
    return f / (f.max() + 1e-12)


def knn_lp(ds: str, frame: pd.DataFrame, judgments: list[Judgment], tau: float, use_negatives: bool) -> Outcome:
    t, out = organise(frame, judgments), direct(judgments)
    ids = tuple(frame.mention_id)
    pos_of = {m: i for i, m in enumerate(ids)}
    w = _knn_graph(ds, ids)
    initial = dict(zip(frame.mention_id, frame.initial, strict=True))
    free = _free(frame, t)
    actions: dict[tuple[str, str], list[str]] = defaultdict(list)
    for targets in t.positives.values():
        for b, seeds in targets.items():
            actions[(initial[seeds[0]], b)] += seeds
    keeps = [m for ms in t.confirms.values() for m in ms]
    proposals = defaultdict(list)
    for (a, b), seeds in actions.items():
        fpos = _spread(w, [pos_of[s] for s in seeds])
        negs = [m for m in keeps if initial[m] == a] + [m for (a2, b2), ss in actions.items() if a2 == a and b2 != b for m in ss]
        fneg = _spread(w, [pos_of[m] for m in negs]) if (use_negatives and negs) else np.zeros(len(ids))
        for mid in free[free.initial == a].mention_id:
            i = pos_of[mid]
            if fpos[i] >= tau and fpos[i] > fneg[i]:
                proposals[mid].append((float(fpos[i]), b))
    return _assign(out, proposals)


# --------------------------------------------------------------------------------------------
# C: VisRevamp boundary (backend code, frozen thresholds)
# --------------------------------------------------------------------------------------------


@lru_cache(maxsize=4096)
def _population_graph(ds: str, key: str, ids: tuple[str, ...]):
    from app.boundary_graph.service import prepare_population

    frame = _FRAMES[ds]
    rows = frame.set_index("mention_id").loc[list(ids)].reset_index().to_dict("records")
    feats = tuple(runtime_case(ds, r, r["initial"]) for r in rows)
    graph, _ = prepare_population(feats, encoder=encoder(), cache_directory=CACHE / "boundary_graph")
    return graph


_FRAMES: dict[str, pd.DataFrame] = {}


def register_frame(ds: str, frame: pd.DataFrame) -> None:
    _FRAMES[ds] = frame if ds not in _FRAMES else pd.concat([_FRAMES[ds], frame]).drop_duplicates("mention_id")


def _scope_mask(ds: str, members: pd.DataFrame, pos: list[str], neg: list[str]) -> tuple[np.ndarray, tuple]:
    """Broadest menu scope that all positives share and that excludes every negative.
    No negatives -> unrestricted. No separating scope -> seeds only."""
    rows = members.set_index("mention_id")
    for attrs in SCOPE_MENU[ds]:
        values = {a: rows.loc[pos, a].astype(str).unique() for a in attrs}
        if any(len(v) != 1 for v in values.values()):
            continue
        match = np.ones(len(members), dtype=bool)
        for a in attrs:
            match &= members[a].astype(str).to_numpy() == values[a][0]
        if not any(match[members.mention_id.isin(neg).to_numpy()]):
            return match, attrs
    return members.mention_id.isin(pos).to_numpy(), ("seeds_only",)


def visrevamp(ds: str, frame: pd.DataFrame, judgments: list[Judgment], *, negatives: bool, scope: bool, scorer: str = "harmony") -> Outcome:
    from app.boundary_graph import harmony_core as core
    from app.boundary_graph import harmony_model
    from app.boundary_graph.harmony import population_embedding

    register_frame(ds, frame)
    t, out = organise(frame, judgments), direct(judgments)
    proposals = defaultdict(list)
    scopes = Counter()
    for k, targets in t.positives.items():
        members = frame[frame.key == k].sort_values("mention_id").reset_index(drop=True)
        ids = tuple(members.mention_id)
        graph = _population_graph(ds, k, ids)
        assert tuple(f.case_id for f in graph.representation.features) == ids
        index = {m: i for i, m in enumerate(ids)}
        for b, pos_ids in targets.items():
            neg_ids = (t.confirms.get(k, []) + [m for b2, ms in targets.items() if b2 != b for m in ms]) if negatives else []
            eligible = np.ones(len(ids), dtype=bool)
            if scope:
                eligible, attrs = _scope_mask(ds, members, pos_ids, neg_ids)
                scopes[attrs] += 1
            mask = sparse.diags(eligible.astype(float))
            adjacency = (mask @ graph.adjacency @ mask).tocsr()
            pos, neg = [index[m] for m in pos_ids], [index[m] for m in neg_ids]
            if scorer == "harmony":
                signed = harmony_model.prototype_scores(population_embedding(graph), pos, neg)
            else:  # no GNN: the same prototype rule on the fused multi-channel features
                z = graph.representation.fused().toarray()
                z /= np.linalg.norm(z, axis=1, keepdims=True) + 1e-12
                p = z[pos].mean(0)
                signed = z @ (p / (np.linalg.norm(p) + 1e-12))
                if neg:
                    q = z[neg].mean(0)
                    signed = signed - z @ (q / (np.linalg.norm(q) + 1e-12))
            decision = core.decide(adjacency, signed, pos, neg, tau=core.TAU)
            for i in np.flatnonzero(decision.include & eligible):
                mid = ids[i]
                if mid not in t.reviewed and mid not in t.defers and b != members.initial[i]:
                    proposals[mid].append((float(decision.dominance[i]), b))
    out = _assign(out, proposals)
    out.notes["scopes"] = {"+".join(a) or "unrestricted": n for a, n in scopes.items()}
    return out


ARMS = {
    "B_direct": lambda ds, f, j, c: direct(j),
    "D0_blanket_same_surface": lambda ds, f, j, c: blanket(f, j),
    "D1p_emb_threshold_population": lambda ds, f, j, c: emb_threshold(ds, f, j, c["D1p"], "population"),
    "D1g_emb_threshold_global": lambda ds, f, j, c: emb_threshold(ds, f, j, c["D1g"], "global"),
    "D2_knn_lp_posonly": lambda ds, f, j, c: knn_lp(ds, f, j, c["D2"], False),
    "D2n_knn_lp_posneg": lambda ds, f, j, c: knn_lp(ds, f, j, c["D2n"], True),
    "C1_harmony_posonly": lambda ds, f, j, c: visrevamp(ds, f, j, negatives=False, scope=False),
    "C2_harmony_posneg": lambda ds, f, j, c: visrevamp(ds, f, j, negatives=True, scope=False),
    "C3_harmony_posneg_scope": lambda ds, f, j, c: visrevamp(ds, f, j, negatives=True, scope=True),
    "Cx_fused_proto_posneg_noGNN": lambda ds, f, j, c: visrevamp(ds, f, j, negatives=True, scope=False, scorer="fused"),
}
