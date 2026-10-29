"""Offline repairability audit (no model calls). Reads gold: evaluation/stratification only.

A population is the set of occurrences sharing a normalized surface key (exact or conservative).
Distinct targets within a population are connected components of gold answer sets (an occurrence's
acceptable QIDs plus "NIL" when NIL is acceptable), so alternative IDs listed for one cell (2T
redirect alternatives, BioDivTab "NIL,Q...") do not count as heterogeneity.

Outputs under outputs/audit/: dataset_inventory.csv, mention_population_statistics.csv,
heterogeneous_populations.csv, populations_<ds>.parquet, audit_summary.json
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, DATASETS, GOLD, OUT, write_json  # noqa: E402

AUDIT = OUT / "audit"


def load(dataset: str, include_headers: bool = False) -> pd.DataFrame:
    occ = pd.read_parquet(CORPUS / dataset / "occurrences.parquet")
    gold = pd.read_parquet(GOLD / dataset / "gold.parquet")
    frame = occ.merge(gold, on="occ_id", validate="one_to_one")
    if "is_header" in frame and not include_headers:
        frame = frame[~frame.is_header.fillna(False).astype(bool)]
    return frame[frame.cons_key.str.len() > 0]


def answer_set(row: Any) -> frozenset[str]:
    values = set(row.gold_qids)
    if row.gold_nil:
        values.add("NIL")
    return frozenset(values)


def components(sets: list[frozenset[str]]) -> list[int]:
    """Component index per occurrence; occurrences whose answer sets intersect share a target."""
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for s in sets:
        items = sorted(s) or ["<empty>"]
        for item in items[1:]:
            parent[find(item)] = find(items[0])
    roots = [find(sorted(s)[0] if s else "<empty>") for s in sets]
    ids = {r: i for i, r in enumerate(dict.fromkeys(roots))}
    return [ids[r] for r in roots]


def populations(frame: pd.DataFrame, key: str) -> pd.DataFrame:
    rows = []
    for value, group in frame.groupby(key, sort=False):
        if len(group) < 2:
            rows.append({"key": value, "size": 1, "n_docs": 1, "n_families": 1, "n_targets": 1, "heterogeneous": False})
            continue
        sets = [answer_set(r) for r in group.itertuples()]
        comp = components(sets)
        counts = Counter(comp)
        fam_by_comp: dict[int, set[str]] = defaultdict(set)
        doc_by_comp: dict[int, set[str]] = defaultdict(set)
        nil_comps = set()
        for c, s, fam, doc in zip(comp, sets, group.family_id, group.doc_id, strict=True):
            fam_by_comp[c].add(fam)
            doc_by_comp[c].add(doc)
            if s == frozenset({"NIL"}):
                nil_comps.add(c)
        k = len(counts)
        shares = [n / len(group) for n in counts.values()]
        families = set(group.family_id)
        # Heterogeneity that survives collapsing augmented copies: two targets observed in different families.
        cross_family = k > 1 and any(fam_by_comp[a] != fam_by_comp[b] or len(fam_by_comp[a]) > 1 for a in counts for b in counts if a < b) and len(families) > 1
        rows.append({
            "key": value, "size": len(group), "n_docs": group.doc_id.nunique(), "n_families": len(families), "n_targets": k,
            "heterogeneous": k > 1, "hetero_cross_family": bool(cross_family), "hetero_single_family_only": k > 1 and len(families) == 1,
            "has_nil_and_linked": bool(nil_comps) and k > len(nil_comps), "nil_share": sum(counts[c] for c in nil_comps) / len(group),
            "majority_share": max(shares), "entropy_bits": -sum(p * math.log2(p) for p in shares),
            "n_splits": group.split.nunique(),
            "targets": json.dumps({",".join(sorted(next(s for s, cc in zip(sets, comp, strict=True) if cc == c))): n for c, n in counts.most_common(8)}),
            "docs_per_target": json.dumps([len(doc_by_comp[c]) for c, _ in counts.most_common(8)]),
            "examples": json.dumps(list(dict.fromkeys(group.mention))[:3], ensure_ascii=False),
        })
    return pd.DataFrame(rows)


def dataset_stats(dataset: str, frame: pd.DataFrame, pops: pd.DataFrame, key: str) -> dict[str, Any]:
    rep = pops[pops["size"] >= 2]
    het = pops[pops.heterogeneous.fillna(False)]
    sizes = pops["size"]
    return {
        "dataset": dataset, "key": key, "occurrences": int(len(frame)), "containers": int(frame.doc_id.nunique()),
        "families": int(frame.family_id.nunique()), "unique_mentions": int(len(pops)),
        "mentions_ge2": int((sizes >= 2).sum()), "mentions_ge5": int((sizes >= 5).sum()), "mentions_ge10": int((sizes >= 10).sum()),
        "occ_in_mentions_ge2": int(sizes[sizes >= 2].sum()), "occ_in_mentions_ge10": int(sizes[sizes >= 10].sum()),
        "heterogeneous_populations": int(len(het)), "occ_in_heterogeneous": int(het["size"].sum()),
        "hetero_cross_family": int(het.hetero_cross_family.sum()), "hetero_single_family_only": int(het.hetero_single_family_only.sum()),
        "hetero_with_nil_and_linked": int(het.has_nil_and_linked.sum()),
        "hetero_ge5_cross_family": int(((het["size"] >= 5) & het.hetero_cross_family).sum()),
        "share_repeated_populations_heterogeneous": round(len(het) / max(1, len(rep)), 4),
        "nil_occurrence_share": round(float(frame.gold_nil.mean()), 4),
        "size_p50": float(sizes.median()), "size_p90": float(sizes.quantile(0.9)), "size_p99": float(sizes.quantile(0.99)), "size_max": int(sizes.max()),
        "size_buckets": {b: int(n) for b, n in pd.cut(sizes, [0, 1, 4, 9, 49, 199, 10**9], labels=["1", "2-4", "5-9", "10-49", "50-199", "200+"]).value_counts().sort_index().items()},
        "hetero_size_buckets": {b: int(n) for b, n in pd.cut(het["size"], [1, 4, 9, 49, 199, 10**9], labels=["2-4", "5-9", "10-49", "50-199", "200+"]).value_counts().sort_index().items()},
    }


def main(datasets: list[str]) -> None:
    AUDIT.mkdir(parents=True, exist_ok=True)
    stats, hetero = [], []
    for dataset in datasets:
        if not (CORPUS / dataset / "occurrences.parquet").exists():
            print("skip (not imported):", dataset)
            continue
        frame = load(dataset)
        for key in ("exact_key", "cons_key"):
            pops = populations(frame, key)
            stats.append(dataset_stats(dataset, frame, pops, key))
            if key == "cons_key":
                pops.to_parquet(AUDIT / f"populations_{dataset}.parquet", index=False)
                h = pops[pops.heterogeneous.fillna(False)].sort_values("size", ascending=False).assign(dataset=dataset)
                hetero.append(h)
        print(dataset, "done")
    pd.DataFrame([{k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in s.items()} for s in stats]).to_csv(AUDIT / "mention_population_statistics.csv", index=False)
    if hetero:
        pd.concat(hetero).to_csv(AUDIT / "heterogeneous_populations.csv", index=False)
    write_json(AUDIT / "audit_summary.json", stats)


if __name__ == "__main__":
    main(sys.argv[1:] or list(DATASETS))
