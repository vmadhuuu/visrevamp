"""Which populations make realistic governance case studies, and can label-free petals carry an A/B
consequence comparison for them? (AIDA/CleanCoNLL, WNED-CWEB, WNED-WIKI, S2abEL; dev split only.)

Nothing here treats any label as truth. Every label is an *interpretation* from a named source:
- AIDA: AIDA (the working annotation), CleanCoNLL (a second expert reference), ReFinED, prior linker;
- CWEB / WNED-WIKI: the reference (FACC1 automatic / Wikipedia hyperlinks; the working annotation,
  i.e. what would be repaired), ReFinED, prior linker;
- S2abEL: the reference (two annotators) and the prior linker only (no strong linker exists here).

Petals (grouping) are label-free: the source document (text) or table (S2abEL); AIDA also has a
desk class from the headline prefix ("SOCCER -", "CRICKET -", news), also label-free.

Candidate decisions are label-free in construction: "adopt source X for every mention of this
text". A vs B differ where X and Y disagree. The question for the petal view is whether the
label-free petals *separate* where A and B disagree: eta^2 of the disagreement indicator over
petals (1 = whole petals differ or agree, 0 = differences spread evenly, no petal structure).

`dev` mode reads dev mentions only. `pooled` mode pools dev and test to find larger populations;
any population chosen from it must then be excluded from a later quantitative evaluation (each
row records how many of its mentions are test mentions).

Run: python -I src/gf_cases.py dev|pooled -> outputs/cases_<mode>.json, outputs/cases_<mode>_<ds>.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import ARF, NIL, OUT, write_json

# gf_common puts annotation_repair_feasibility/src on the path; its modules are imported read-only.
# isort: split
from human_knowledge import Lookups

MIN_N, MIN_PETALS = 10, 3
# Realistic candidate decisions: keep the working annotation vs adopt a competing authority or a
# strong linker. The context-free prior linker is not a decision anyone would adopt.
PAIRS = {"aida": [("aida", "cleanconll"), ("aida", "refined"), ("cleanconll", "refined")],
         "cweb": [("reference", "refined")], "wnedwiki": [("reference", "refined")],
         "s2abel": [("reference", "prior_linker")]}


def _gold(ds: str) -> pd.Series:
    return pd.read_parquet(ARF / "data/gold" / ds / "gold.parquet").set_index("mention_id").gold


def desks(m: pd.DataFrame, min_docs: int = 5) -> pd.Series:
    """AIDA desk class, label-free: a headline prefix before a dash ("SOCCER -", "ALPINE SKIING-")
    that recurs in at least `min_docs` documents of the loaded corpus; anything else is NEWS."""
    prefix = m.doc_title.str.extract(r"^([A-Z][A-Z .'&/]{1,30}?)\s*-")[0].str.strip()
    counts = prefix.groupby(m.doc_id).first().value_counts()
    recurring = set(counts[counts >= min_docs].index)
    return prefix.where(prefix.isin(recurring)).fillna("NEWS")


def purity(labels: pd.Series, groups: pd.Series) -> float:
    """Share of mentions carrying their group's most common label (1 = groups predict labels)."""
    return float(labels.groupby(groups).agg(lambda s: s.value_counts().iat[0]).sum() / len(labels))


def frame(name: str, splits: tuple[str, ...]) -> tuple[pd.DataFrame, list[str]]:
    """Dev mentions with one column per source; returns (frame, source names, working source first)."""
    if name == "s2abel":
        m = pd.read_parquet(ARF / "data/corpus/s2abel/mentions.parquet")
        m = m[m.split.isin(splits)].copy()
        m["reference"] = m.mention_id.map(_gold("s2abel"))
        m["prior_linker"] = m.initial
        m["petal"] = m.container_id
        m["petal_alt"] = m.column_header.fillna("").str.lower()
        return m, ["reference", "prior_linker"]
    base = {"aida": "aida", "cweb": "cweb", "wnedwiki": "wnedwiki"}[name]
    m = pd.read_parquet(ARF / f"data/corpus/{base}_rf/mentions.parquet")
    m = m[m.split.isin(splits)].copy()
    m["refined"] = m.initial
    m["prior_linker"] = m.mention_id.map(pd.read_parquet(ARF / f"data/corpus/{base}/mentions.parquet").set_index("mention_id").initial)
    m["petal"] = m.doc_id
    if name == "aida":
        m["aida"] = m.mention_id.map(_gold("aida_rf"))
        m["cleanconll"] = m.mention_id.map(_gold("aidaclean_rf"))
        m = m[(m.aida != "UNMAPPED") & (m.cleanconll != "UNMAPPED")]
        m["petal_alt"] = desks(m)
        return m, ["aida", "cleanconll", "refined", "prior_linker"]
    m["reference"] = m.mention_id.map(_gold(f"{base}_rf"))
    m["petal_alt"] = m.doc_id
    return m, ["reference", "refined", "prior_linker"]


def eta2(indicator: np.ndarray, groups: np.ndarray) -> float:
    """Share of the variance of a 0/1 indicator explained by the grouping, corrected for chance.

    With k groups over n items, a random grouping already explains (k - 1) / (n - 1) on average
    (singleton petals explain everything), so the score is (eta^2 - E0) / (1 - E0), floored at 0.
    """
    total = indicator.var() * len(indicator)
    if total == 0:
        return 0.0
    between = sum(len(idx) * (indicator[idx].mean() - indicator.mean()) ** 2 for idx in pd.Series(range(len(groups))).groupby(groups).indices.values())
    k, n = len(set(groups)), len(groups)
    chance = (k - 1) / (n - 1) if n > 1 else 1.0
    return float(max(0.0, (between / total - chance) / (1 - chance))) if chance < 1 else 0.0


def population_rows(name: str, m: pd.DataFrame, sources: list[str]) -> list[dict]:
    rows = []
    working = sources[0]
    for key, p in m.groupby("key"):
        petals = p.petal.nunique()
        if len(p) < MIN_N or petals < MIN_PETALS:
            continue
        labels = p[sources].to_numpy()
        contested = float((labels != labels[:, :1]).any(axis=1).mean())
        interpretations = len({x for x in labels.ravel() if x != NIL})
        best = None
        for a, b in PAIRS[name]:
            differ = (p[a] != p[b]).to_numpy().astype(float)
            k = int(differ.sum())
            if k < 3 or k == len(p):
                continue
            e = eta2(differ, p.petal.to_numpy())
            mixed = int(sum(0 < differ[idx].mean() < 1 for idx in p.groupby("petal").indices.values()))
            pair = {"A": a, "B": b, "differ": k, "eta2_doc": round(e, 2),
                    "eta2_alt": round(eta2(differ, p.petal_alt.to_numpy()), 2), "petals_mixed": mixed,
                    "petals_differ": int(p[differ.astype(bool)].petal.nunique())}
            # Prefer comparisons that involve the working annotation (what a reviewer would change).
            rank = (working in (a, b), min(k, len(p) - k) * (0.5 + e))
            if best is None or rank > best[0]:
                best = (rank, pair)
        if best is None:
            continue
        pair = best[1]
        rows.append({"dataset": name, "key": key, "n": len(p), "test_mentions": int((p.split == "test").sum()), "petals": petals,
                     "median_petal_size": float(p.groupby("petal").size().median()), "petals_alt": int(p.petal_alt.nunique()),
                     "interpretations": interpretations, "contested_share": round(contested, 2),
                     "working_distinct": int(p[working].nunique()),
                     # How well label-free petals predict the working labels, against one petal for all.
                     "purity_population": round(purity(p[working], pd.Series(0, index=p.index)), 2),
                     "purity_doc": round(purity(p[working], p.petal), 2), "purity_alt": round(purity(p[working], p.petal_alt), 2),
                     **pair,
                     "score": round(np.log(len(p)) * contested * (0.5 + pair["eta2_doc"]) * min(pair["differ"], len(p) - pair["differ"]) ** 0.5, 2)})
    return rows


def titles(name: str, lk: Lookups) -> callable:
    if name == "s2abel":
        return lambda e: e.rsplit("/", 2)[-1] if e != NIL else "NIL"
    kb = {}
    for ds in ("aida_rf", "cweb_rf", "wnedwiki_rf"):
        k = pd.read_parquet(ARF / f"data/corpus/{ds}/kb.parquet")
        kb.update(dict(zip(k.entity_id, k.label, strict=True)))

    def title(e: str) -> str:
        if e == NIL:
            return "NIL"
        q = lk.qid(e)
        return lk.title.get(q) or kb.get(e) or e
    return title


def profile(name: str, m: pd.DataFrame, sources: list[str], key: str, title) -> dict:
    p = m[m.key == key]
    out = {"sources": {}}
    for s in sources:
        out["sources"][s] = {title(e): int(c) for e, c in p[s].value_counts().items()}
    petals = []
    for petal, g in p.groupby("petal"):
        petals.append({"petal": petal, "n": len(g), "alt": g.petal_alt.iloc[0],
                       **{s: "; ".join(f"{title(e)}×{c}" for e, c in g[s].value_counts().items()) for s in sources}})
    out["petals"] = sorted(petals, key=lambda r: -r["n"])
    return out


def main(mode: str) -> None:
    splits = ("dev",) if mode == "dev" else ("dev", "test")
    lk = Lookups()
    result = {}
    for name in ("aida", "cweb", "wnedwiki", "s2abel"):
        m, sources = frame(name, splits)
        rows = pd.DataFrame(population_rows(name, m, sources))
        rows = rows.sort_values("score", ascending=False)
        rows.to_csv(OUT / f"cases_{mode}_{name}.csv", index=False)
        title = titles(name, lk)
        top = rows.head(12).to_dict("records")
        for r in top[:6]:
            r["profile"] = profile(name, m, sources, r["key"], title)
        eligible = rows[(rows.differ >= 3)]
        result[name] = {
            "sources": sources, "mentions": len(m), "populations_n>=10_petals>=3": len(rows),
            "with_petal_structure_eta2>=0.5": int((eligible.eta2_doc >= 0.5).sum()),
            "median_eta2_doc": round(float(eligible.eta2_doc.median()), 2) if len(eligible) else None,
            "top": top,
        }
        print(name, len(m), len(rows), result[name]["with_petal_structure_eta2>=0.5"], result[name]["median_eta2_doc"], flush=True)
        print(rows.head(15)[["key", "n", "test_mentions", "petals", "median_petal_size", "purity_population", "purity_alt", "interpretations", "contested_share", "A", "B", "differ", "eta2_doc", "eta2_alt", "petals_mixed", "score"]].to_string(), flush=True)
    write_json(OUT / f"cases_{mode}.json", result)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
