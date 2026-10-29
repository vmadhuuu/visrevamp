"""Methods A (deterministic) and B (context similarity) over the unit tables. No model calls.

Every detector emits *candidate groups*: units of one mention population whose reference answers
are incompatible (disjoint acceptable-answer sets) together with the reason they were flagged.

Method A
  A1_same_container   same key in the same document (AIDA) / same table column (tables) with
                      incompatible answers ("one sense per discourse" violations).
  A2_identical_context same key and identical normalized local context (AIDA: +-6 tokens;
                      tables: all other cells of the row) with incompatible answers.
  A3_convention_split same key and same role (AIDA: NER tag + desk topic; tables: real header)
                      where at least two incompatible answers are each supported by >= 2
                      independent sources.
Method B
  B_context_similar   cross-source pairs with incompatible answers whose context similarity is at
                      least the frozen threshold: the 90th percentile of same-answer cross-source
                      pair similarity in dev; for tables the similarity must also exceed 0.5, i.e.
                      the header matches *and* some other row values are shared. (A median rule was
                      tried first on dev and rejected: it is 0 for MammoTab, so it flags everything.)
                      AIDA: all-MiniLM-L6-v2 on the masked +-25-token window. Tables: header match
                      plus Jaccard overlap of the other row values.

Usage:
  python -I src/detect.py calibrate      # dev only: writes configs/detectors.json (frozen)
  python -I src/detect.py run heldout    # frozen config; outputs/candidates_<partition>.parquet
  python -I src/detect.py run dev
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fcommon import (
    CONFIGS,
    DATA,
    DATASETS,
    OUT,
    REPO,
    components,
    is_generic,
    stable_hash,
    write_json,
)

CONFIG_PATH = CONFIGS / "detectors.json"
DEFAULTS = {
    "min_independent_sources_per_side": 2,
    "max_units_per_component_for_pairs": 25,
    "max_pairs_per_key": 400,
    "seed": 20261027,
    "table_similarity": "0.5*[same non-empty header] + 0.5*Jaccard(other row values)",
    "text_similarity": "cosine, all-MiniLM-L6-v2 (local ONNX), mention masked as [E], +-25 tokens",
}


def load_units(dataset: str, part: str | None = None) -> pd.DataFrame:
    frame = pd.read_parquet(DATA / f"units_{dataset}.parquet")
    frame = frame[frame.hetero & ~frame.key.map(is_generic)]
    return frame if part is None else frame[frame.partition == part]


def _families(group: pd.DataFrame) -> pd.Series:
    """Independent-source id per unit. MammoTab ships no page provenance, so tables of one group
    whose rows for this mention are identical are merged (likely copies of one source table)."""
    if group.dataset.iat[0] != "mammotab":
        return group.family_id
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_sig: dict[str, str] = {}
    for src, sig in zip(group.source_id, group.ctx_sig, strict=True):
        find(src)
        if sig and sig.replace("\x1f", "").strip():
            if sig in by_sig:
                parent[find(src)] = find(by_sig[sig])
            else:
                by_sig[sig] = src
    return group.source_id.map(lambda s: "mt-fam:" + find(s))


def _group_record(dataset: str, detector: str, key: str, part: str, units: pd.DataFrame, score: float, note: str) -> dict[str, Any]:
    comp = components(units.answer.tolist())
    fams = _families(units)
    per_answer: dict[str, set[str]] = defaultdict(set)
    for answer, fam in zip(units.answer, fams, strict=True):
        per_answer[answer].add(fam)
    ids = sorted(units.unit_id)
    return {
        "group_id": f"{detector}:{stable_hash([dataset, detector, ids], 12)}", "dataset": dataset, "detector": detector, "key": key,
        "partition": part, "n_units": len(units), "n_sources": int(units.source_id.nunique()), "n_families": int(fams.nunique()),
        "n_targets": len(set(comp)), "answers": json.dumps(units.answer.value_counts().to_dict()),
        "families_per_answer": json.dumps({a: len(f) for a, f in per_answer.items()}), "score": round(float(score), 4), "note": note,
        "unit_ids": json.dumps(ids), "mention": units.mention.iat[0],
    }


def _incompatible(answers: pd.Series) -> bool:
    return len(set(components(answers.tolist()))) > 1


def method_a(frame: pd.DataFrame, dataset: str, part: str, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    container = ["key", "source_id"] if dataset == "aida" else ["key", "source_id", "col"]
    for keys, g in frame.groupby(container, sort=False):
        if len(g) > 1 and _incompatible(g.answer):
            out.append(_group_record(dataset, "A1_same_container", keys[0], part, g, len(g), "same document" if dataset == "aida" else "same table column"))
    sig = frame[frame.ctx_sig.fillna("").str.replace("\x1f", "").str.strip().str.len() > 0]
    for (key, _), g in sig.groupby(["key", "ctx_sig"], sort=False):
        if len(g) > 1 and _incompatible(g.answer):
            out.append(_group_record(dataset, "A2_identical_context", key, part, g, len(g), "identical normalized context"))
    role_cols = ["key", "role", "topic"] if dataset == "aida" else ["key", "role"]
    roles = frame if dataset == "aida" else frame[frame.role != ""]
    need = cfg["min_independent_sources_per_side"]
    for keys, g in roles.groupby(role_cols, sort=False):
        if len(g) < 2 or not _incompatible(g.answer):
            continue
        fams = _families(g)
        comp = components(g.answer.tolist())
        support = defaultdict(set)
        for c, f in zip(comp, fams, strict=True):
            support[c].add(f)
        strong = [c for c, f in support.items() if len(f) >= need]
        if len(strong) >= 2:
            sizes = sorted((len(support[c]) for c in strong), reverse=True)
            out.append(_group_record(dataset, "A3_convention_split", keys[0], part, g, sizes[1], f"role={'/'.join(map(str, keys[1:]))}; minority side has {sizes[1]} independent sources"))
    return out


# --------------------------------------------------------------------------------------------
# Method B
# --------------------------------------------------------------------------------------------

def _encoder() -> Any:
    sys.path.insert(0, str(REPO / "backend"))
    from app.boundary_graph.representation import LocalMiniLMEncoder

    return LocalMiniLMEncoder(REPO / "backend" / "data" / "models" / "boundary-minilm", batch_size=64, threads=4)


def _masked(ctx: str) -> str:
    start, end = ctx.find("[["), ctx.find("]]")
    return ctx if start < 0 or end < 0 else ctx[:start] + "[E]" + ctx[end + 2:]


def _row_set(sig: str | None) -> set[str]:
    return {v for v in (sig or "").split("\x1f") if v}


def _pairs(g: pd.DataFrame, cfg: dict[str, Any], rng: random.Random) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Index pairs (positions in g): cross = incompatible answers from different sources; same = same answer, different sources."""
    comp = components(g.answer.tolist())
    by_comp: dict[int, list[int]] = defaultdict(list)
    for i, c in enumerate(comp):
        by_comp[c].append(i)
    cap = cfg["max_units_per_component_for_pairs"]
    for c, members in by_comp.items():
        if len(members) > cap:
            by_comp[c] = rng.sample(members, cap)
    src = g.source_id.tolist()
    cross = [(i, j) for a, b in combinations(sorted(by_comp), 2) for i in by_comp[a] for j in by_comp[b] if src[i] != src[j]]
    same = [(i, j) for c in by_comp for i, j in combinations(by_comp[c], 2) if src[i] != src[j]]
    limit = cfg["max_pairs_per_key"]
    return (rng.sample(cross, limit) if len(cross) > limit else cross), (rng.sample(same, limit) if len(same) > limit else same)


def similarities(frame: pd.DataFrame, dataset: str, cfg: dict[str, Any]) -> pd.DataFrame:
    rng = random.Random(cfg["seed"])
    rows = []
    vectors: dict[str, np.ndarray] = {}
    if dataset == "aida":
        enc = _encoder()
        texts = frame.ctx.map(_masked).tolist()
        mat = enc.encode(texts)
        vectors = dict(zip(frame.unit_id, mat, strict=True))
    for key, g in frame.groupby("key", sort=False):
        if g.source_id.nunique() < 2:
            continue
        g = g.reset_index(drop=True)
        cross, same = _pairs(g, cfg, rng)
        for kind, pairs in (("cross", cross), ("same", same)):
            for i, j in pairs:
                a, b = g.iloc[i], g.iloc[j]
                if dataset == "aida":
                    sim = float(vectors[a.unit_id] @ vectors[b.unit_id])
                else:
                    sa, sb = _row_set(a.ctx_sig), _row_set(b.ctx_sig)
                    jac = len(sa & sb) / len(sa | sb) if sa | sb else 0.0
                    sim = 0.5 * float(bool(a.role) and a.role == b.role) + 0.5 * jac
                rows.append({"key": key, "kind": kind, "a": a.unit_id, "b": b.unit_id, "sim": sim})
    return pd.DataFrame(rows)


def method_b(frame: pd.DataFrame, dataset: str, part: str, cfg: dict[str, Any], sims: pd.DataFrame) -> list[dict[str, Any]]:
    tau = cfg["tau"][dataset]
    hits = sims[(sims.kind == "cross") & (sims.sim >= tau)]
    out = []
    index = frame.set_index("unit_id")
    for key, h in hits.groupby("key", sort=False):
        ids = sorted(set(h.a) | set(h.b))
        g = index.loc[ids].reset_index()
        out.append(_group_record(dataset, "B_context_similar", key, part, g, h.sim.max(),
                                 f"{len(h)} cross-answer pairs with similarity >= {tau:.3f} (max {h.sim.max():.3f})"))
    return out


# --------------------------------------------------------------------------------------------

def calibrate() -> None:
    cfg = dict(DEFAULTS)
    cfg["tau"], cfg["dev_similarity"] = {}, {}
    for dataset in DATASETS:
        frame = load_units(dataset, "dev")
        if dataset == "mammotab":  # dev subsample keeps calibration tractable
            keys = sorted(frame.key.unique())
            frame = frame[frame.key.isin(random.Random(cfg["seed"]).sample(keys, min(3000, len(keys))))]
        sims = similarities(frame, dataset, cfg)
        same, cross = sims[sims.kind == "same"].sim, sims[sims.kind == "cross"].sim
        tau = float(np.percentile(same, 90))
        cfg["tau"][dataset] = round(tau if dataset == "aida" else max(tau, 0.5001), 4)
        cfg["dev_similarity"][dataset] = {"same_pairs": len(same), "same_median": round(float(same.median()), 4), "same_p90": round(tau, 4),
                                          "cross_pairs": len(cross), "cross_median": round(float(cross.median()), 4),
                                          "cross_share_at_or_above_tau": round(float((cross >= cfg["tau"][dataset]).mean()), 4)}
        print(dataset, cfg["dev_similarity"][dataset])
    cfg["frozen_note"] = "Thresholds chosen on dev populations only, before any held-out detection run."
    write_json(CONFIG_PATH, cfg)
    (CONFIGS / "detectors.sha256").write_text(stable_hash(json.loads(CONFIG_PATH.read_text()), 64) + "\n")


def run(part: str) -> None:
    cfg = json.loads(CONFIG_PATH.read_text())
    assert (CONFIGS / "detectors.sha256").read_text().strip() == stable_hash(cfg, 64), "detector config changed after freezing"
    groups, stats = [], {}
    for dataset in DATASETS:
        frame = load_units(dataset, part)
        a = method_a(frame, dataset, part, cfg)
        sims = similarities(frame, dataset, cfg)
        sims.to_parquet(OUT / f"similarities_{dataset}_{part}.parquet", index=False)
        b = method_b(frame, dataset, part, cfg, sims)
        groups += a + b
        stats[dataset] = {d: sum(1 for g in a + b if g["detector"] == d) for d in ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar")}
        stats[dataset] |= {"hetero_keys": int(frame.key.nunique()), "hetero_units": len(frame), "cross_pairs": int((sims.kind == "cross").sum()) if len(sims) else 0}
        print(dataset, stats[dataset])
    pd.DataFrame(groups).to_parquet(OUT / f"candidates_{part}.parquet", index=False)
    write_json(OUT / f"detection_stats_{part}.json", stats)


if __name__ == "__main__":
    if sys.argv[1] == "calibrate":
        calibrate()
    else:
        run(sys.argv[2])
