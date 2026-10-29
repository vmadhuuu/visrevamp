"""Baseline 1 (standard SQL listing) and Baseline 2 (automated anomaly ranking) over held-out keys.

Both are fixed *before* any review label exists. Neither uses an LLM or Wikidata.

Baseline 1, "sql_size": heterogeneous populations ordered by number of occurrences. It stands for the
first query an analyst would type:
  SELECT key, count(*), count(DISTINCT answer) FROM units GROUP BY key HAVING count(DISTINCT answer) > 1 ORDER BY 2 DESC

Baseline 2, "composite": the mean percentile rank of
  minority_units        units not carrying the population's majority answer (downstream impact)
  min_side_families     independent families supporting the second-largest answer (cross-source support)
  n_detectors           how many of A1/A2/A3/B flagged the key (detector agreement)
  b_similarity          the highest context similarity among cross-answer pairs (0 if B did not flag)
  a2_identical          1 if identical contexts carry incompatible answers
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect import load_units
from fcommon import DATASETS, OUT, components

DETECTORS = ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar")


def population_features(dataset: str) -> pd.DataFrame:
    frame = load_units(dataset, "heldout")
    rows = []
    for key, g in frame.groupby("key", sort=False):
        comp = components(g.answer.tolist())
        sizes = pd.Series(comp).value_counts()
        fam = pd.DataFrame({"c": comp, "f": g.family_id.values})
        fams = fam.groupby("c").f.nunique().reindex(sizes.index)
        rows.append({"dataset": dataset, "key": key, "units": len(g), "answers": len(sizes),
                     "minority_units": int(len(g) - sizes.iloc[0]), "min_side_families": int(fams.iloc[1]) if len(fams) > 1 else 0})
    return pd.DataFrame(rows)


def rankings() -> pd.DataFrame:
    flags = pd.read_parquet(OUT / "key_flags_heldout.parquet")
    out = []
    for dataset in DATASETS:
        feats = population_features(dataset).merge(flags[flags.dataset == dataset].drop(columns=["dataset"]), on="key", how="left")
        for d in DETECTORS:
            feats[d] = feats[d].fillna(False).astype(bool)
        feats["n_detectors"] = feats[list(DETECTORS)].sum(axis=1)
        feats["b_similarity"] = feats["B_context_similar_score"].fillna(0.0)
        feats["a2_identical"] = feats["A2_identical_context"].astype(int)
        parts = ["minority_units", "min_side_families", "n_detectors", "b_similarity", "a2_identical"]
        feats["composite"] = sum(feats[p].rank(pct=True) for p in parts) / len(parts)
        feats["rank_composite"] = feats.composite.rank(ascending=False, method="first").astype(int)
        feats["rank_sql_size"] = feats.units.rank(ascending=False, method="first").astype(int)
        out.append(feats)
    result = pd.concat(out, ignore_index=True)
    result.to_parquet(OUT / "rankings_heldout.parquet", index=False)
    return result


if __name__ == "__main__":
    r = rankings()
    for dataset in DATASETS:
        sub = r[r.dataset == dataset]
        print(dataset, len(sub), "top composite:", sub.nsmallest(8, "rank_composite").key.tolist())
        print("   top size:", sub.nsmallest(8, "rank_sql_size").key.tolist())
    print(json.dumps({"rows": len(r)}))
