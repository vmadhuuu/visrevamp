"""Stratified verification sample over HELD-OUT populations (no model calls).

A case is one mention population (dataset, key). Its unit set is the union of the units any detector
flagged for that key; random and detector-negative cases use all heterogeneous units of the key.
Every case records which detectors flagged it, so per-detector precision can be computed on the
shared sample.

Strata (per dataset, seeded):
  top_<detector>       the highest-scoring keys of each detector
  moderate_<detector>  keys around the detector's median score
  random_hetero        random heterogeneous populations (any detector status)
  detector_negative    random heterogeneous populations flagged by no detector
  top_sql_size         Baseline 1: the largest heterogeneous populations (ranking.py)
  top_composite        Baseline 2: the highest composite anomaly ranks (ranking.py)
Quotas are in QUOTAS. Previously examined (dev) populations cannot enter: the sample is held-out only.

Outputs: outputs/key_flags_heldout.parquet (every flagged held-out key), outputs/verification_sample.csv
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect import load_units
from fcommon import DATASETS, OUT, write_json

DETECTORS = ("A1_same_container", "A2_identical_context", "A3_convention_split", "B_context_similar")
QUOTAS = {
    "aida": {"top": 12, "moderate": 4, "random_hetero": 12, "detector_negative": 8, "sql_size": 8, "composite": 10},
    "mammotab": {"top": 12, "moderate": 4, "random_hetero": 12, "detector_negative": 8, "sql_size": 8, "composite": 10},
    "toughtables": {"top": 6, "moderate": 3, "random_hetero": 5, "detector_negative": 3, "sql_size": 4, "composite": 5},
    "biodivtab": {"top": 99, "moderate": 0, "random_hetero": 99, "detector_negative": 99, "sql_size": 0, "composite": 0},
}
SEED = 20261027


def key_flags(cands: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (dataset, key), g in cands.groupby(["dataset", "key"], sort=False):
        units = sorted({u for ids in g.unit_ids for u in json.loads(ids)})
        row = {"dataset": dataset, "key": key, "mention": g.mention.iat[0], "flagged_units": json.dumps(units), "n_flagged_units": len(units)}
        for d in DETECTORS:
            sub = g[g.detector == d]
            row[d] = bool(len(sub))
            row[f"{d}_score"] = float(sub.score.max()) if len(sub) else None
            row[f"{d}_groups"] = len(sub)
        row["max_families"] = int(g.n_families.max())
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    cands = pd.read_parquet(OUT / "candidates_heldout.parquet")
    flags = key_flags(cands)
    flags.to_parquet(OUT / "key_flags_heldout.parquet", index=False)
    import ranking

    ranks = ranking.rankings()
    rng = random.Random(SEED)
    chosen: dict[tuple[str, str], dict] = {}

    def add(dataset: str, key: str, stratum: str, units: list[str]) -> None:
        item = chosen.setdefault((dataset, key), {"dataset": dataset, "key": key, "strata": [], "units": set()})
        item["strata"].append(stratum)
        item["units"].update(units)

    summary = {}
    for dataset in DATASETS:
        q = QUOTAS[dataset]
        f = flags[flags.dataset == dataset]
        hetero = load_units(dataset, "heldout")
        het_units = {k: g.unit_id.tolist() for k, g in hetero.groupby("key")}
        for d in DETECTORS:
            fd = f[f[d]].sort_values([f"{d}_score", "key"], ascending=[False, True])
            for key, units in zip(fd.key.head(q["top"]), fd.flagged_units.head(q["top"]), strict=True):
                add(dataset, key, f"top_{d}", json.loads(units))
            if q["moderate"] and len(fd) > q["top"] + q["moderate"]:
                mid = len(fd) // 2
                window = fd.iloc[max(q["top"], mid - 10): mid + 10]
                for _, r in window.sample(min(q["moderate"], len(window)), random_state=SEED).iterrows():
                    add(dataset, r.key, f"moderate_{d}", json.loads(r.flagged_units))
        keys = sorted(het_units)
        for key in rng.sample(keys, min(q["random_hetero"], len(keys))):
            flagged = f[f.key == key]
            add(dataset, key, "random_hetero", json.loads(flagged.flagged_units.iat[0]) if len(flagged) else het_units[key])
        rk = ranks[ranks.dataset == dataset]
        for stratum, col in (("top_sql_size", "rank_sql_size"), ("top_composite", "rank_composite")):
            n = q["sql_size" if stratum == "top_sql_size" else "composite"]
            for key in rk.nsmallest(n, col).key:
                flagged = f[f.key == key]
                add(dataset, key, stratum, json.loads(flagged.flagged_units.iat[0]) if len(flagged) else het_units[key])
        negative = sorted(set(keys) - set(f.key))
        for key in rng.sample(negative, min(q["detector_negative"], len(negative))):
            add(dataset, key, "detector_negative", het_units[key])
        summary[dataset] = {"held_out_hetero_keys": len(keys), "flagged_keys": len(f),
                            **{f"keys_{d}": int(f[d].sum()) for d in DETECTORS},
                            "sampled": sum(1 for (ds, _k) in chosen if ds == dataset)}
    rows = []
    for (dataset, key), item in sorted(chosen.items()):
        fr = flags[(flags.dataset == dataset) & (flags.key == key)]
        rows.append({"case_id": f"{dataset}:{len(rows):03d}", "dataset": dataset, "key": key, "strata": "|".join(item["strata"]),
                     **{d: bool(fr[d].iat[0]) if len(fr) else False for d in DETECTORS},
                     "n_units": len(item["units"]), "unit_ids": json.dumps(sorted(item["units"])),
                     "mention": load_mention(dataset, min(item["units"]))})
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "verification_sample.csv", index=False)
    write_json(OUT / "verification_sample_summary.json", summary)
    print(json.dumps(summary, indent=1))


def load_mention(dataset: str, unit_id: str) -> str:
    import cases

    return str(cases.units(dataset).loc[unit_id].mention)


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


SANITY = {"aida": ["yugoslavia", "zairean", "england", "tunbridge wells", "costa"], "biodivtab": None}


def dev_sanity() -> None:
    """Development/sanity cases (dev partition; never counted as discoveries): known earlier
    VisRevamp examples in AIDA and every heterogeneous BioDivTab dev population."""
    rows = []
    for dataset, keys in SANITY.items():
        dev = load_units(dataset, "dev")
        for key in keys or sorted(dev.key.unique()):
            units = sorted(dev[dev.key == key].unit_id)
            if units:
                rows.append({"case_id": f"dev-{dataset}:{len(rows):03d}", "dataset": dataset, "key": key, "strata": "dev_sanity",
                             **dict.fromkeys(DETECTORS, False), "n_units": len(units), "unit_ids": json.dumps(units),
                             "mention": load_mention(dataset, units[0])})
    pd.DataFrame(rows).to_csv(OUT / "dev_sanity_sample.csv", index=False)
    print(len(rows), "dev sanity cases")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "sanity":
    dev_sanity()
