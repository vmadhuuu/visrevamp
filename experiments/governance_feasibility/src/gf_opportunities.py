"""Tasks 2-3: repair opportunities, what each one needs, and prevalence at three levels.

For every dataset with a full set of model predictions and a reference:
- level 1, all annotations: the evaluated mentions or cells;
- level 2, model-reference disagreements (the model label differs from the reference);
- level 3, distinct repair opportunities: patterns (population key, model label, reference label),
  i.e. "same text, same wrong label, same fix", the unit one correction could repair.

Each disagreement gets one primary need, in this order (gf_common.NEEDS):
1. contested reference: another reference agrees with the model, or the same reference contradicts
   itself (it is NIL here but links the model's entity for the same text elsewhere);
2. policy / authority: the disagreement is a convention (NIL / KB-snapshot policy, link scope,
   metonymy, granularity, demonym, event/season) rather than a fact the text settles;
3. missing target: the reference target is absent from the model's candidates and the Wikipedia
   anchor prior (a human, or a search tool, must supply it);
4. scope / counterexample: the target is available, but the opportunity's population also holds
   mentions with the same model label that are right (or need another fix), so propagating the fix
   needs a scope or a counterexample;
5. ordinary correction: the target is available and the opportunity is homogeneous.
Need 4 is also reported as an orthogonal flag on every opportunity ("mixed").

All classes are relative to the references and heuristic; nothing is human-adjudicated. Track A's
classifier (annotation_repair_feasibility/src/human_knowledge.py) supplies needs 1-3 for the
ReFinED datasets; the other datasets use the reduced rules documented in each loader.

Run: python -I src/gf_opportunities.py  -> outputs/opportunities.json, outputs/opportunities_<ds>.parquet
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import ARF, DERIVED, M25_BENCH, M25_GRASP, NEEDS, NIL, OUT, pct, write_json

TRACK_A = {"reference-disputed": NEEDS[0], "convention-dependent": NEEDS[1], "external knowledge (target absent)": NEEDS[2]}
REFINED = ("aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf")


# --------------------------------------------------------------------------------------------
# Loaders: one row per evaluated mention, columns
#   mention_id, split, doc_id, key, mention, R (model), G (reference), correct, need13 (needs 1-3 or "")
# --------------------------------------------------------------------------------------------

def load_refined(ds: str) -> pd.DataFrame:
    m = pd.read_parquet(ARF / "data/corpus" / ds / "mentions.parquet")
    gold = pd.read_parquet(ARF / "data/gold" / ds / "gold.parquet").set_index("mention_id").gold
    m["G"] = m.mention_id.map(gold)
    m = m[m.G != "UNMAPPED"].copy()
    m["R"] = m.initial
    m["correct"] = m.R == m.G
    d = pd.concat([pd.read_parquet(ARF / f"outputs/human_knowledge/disagreements_{ds}_{s}.parquet") for s in ("dev", "test")])
    cls = d.set_index("mention_id")
    m["need13"] = m.mention_id.map(cls.primary.map(TRACK_A)).fillna("")
    for col in ("kind", "relation", "evidence", "arbitration"):
        m[col] = m.mention_id.map(cls[col]).fillna("")
    return m[["mention_id", "split", "doc_id", "key", "mention", "R", "G", "correct", "need13", "kind", "relation", "evidence", "arbitration"]]


def load_s2abel() -> pd.DataFrame:
    """Prior linker. Contested: reference NIL (outKB) while the same reference links the model's entity
    for the same text elsewhere. Policy: the reference's outKB decision against a model link (S2abEL
    leaves many method variants outKB). Missing target: the reference entity is not a candidate or is
    missing from the archived KB snapshot."""
    m = pd.read_parquet(ARF / "data/corpus/s2abel/mentions.parquet")
    m["G"] = m.mention_id.map(pd.read_parquet(ARF / "data/gold/s2abel/gold.parquet").set_index("mention_id").gold)
    kb = set(pd.read_parquet(ARF / "data/corpus/s2abel/kb.parquet").entity_id)
    m["R"] = m.initial
    m["correct"] = m.R == m.G
    used = m[m.G != NIL].groupby("key").G.agg(set).to_dict()
    need = []
    for r in m.itertuples():
        if r.correct:
            need.append("")
        elif r.G == NIL and r.R in used.get(r.key, set()):
            need.append(NEEDS[0])
        elif r.G == NIL:
            need.append(NEEDS[1])
        elif r.G not in kb or r.G not in set(r.candidates):
            need.append(NEEDS[2])
        else:
            need.append("")
    m["need13"] = need
    m["kind"] = ["" if c else "missed_link" if r == NIL else "spurious_link" if g == NIL else "wrong_entity" for c, r, g in zip(m.correct, m.R, m.G, strict=True)]
    m["doc_id"] = m.container_id.str.split("/").str[0]
    return m[["mention_id", "split", "doc_id", "key", "mention", "R", "G", "correct", "need13", "kind"]]


def _qid(uri: str | None) -> str:
    if not uri or uri == NIL:
        return NIL
    return uri.rsplit("/", 1)[-1]


def m25_lookups(cls):
    """Track A's Lookups, filled from the MAmmoTab-specific extraction (gf_m25_lookups.py)."""
    import json

    t = pd.read_parquet(DERIVED / "m25_types.parquet").set_index("qid")
    pem = pd.read_parquet(DERIVED / "m25_pem.parquet")
    lk = cls.__new__(cls)
    lk.title, lk.coarse = t.title.to_dict(), t.coarse.to_dict()
    lk.country = {q: json.loads(v) for q, v in t.country_qids.items()}
    lk.sports = {q: json.loads(v) for q, v in t.sports.items()}
    lk.pem = {k: [q for q, _ in json.loads(v)] for k, v in zip(pem.key, pem.candidates, strict=True)}
    lk.zq, lk.qz = {}, {}
    return lk


def load_mammotab() -> pd.DataFrame:
    """GRASP (Qwen3-Next-80B agentic linker, published SemTab 2025 output) on the 84,907 official CEA
    targets. The gold accepts a set of URIs (one here) or NIL. GRASP published no candidate lists, so
    "missing target" uses the Wikipedia anchor prior p(e|m) only. Policy uses Track A's relation
    classifier on ReFinED's bundled Wikidata classes; contested uses the NIL-inconsistency rule.
    There is no train split: all targets are scored, and no rule reads labels."""
    from human_knowledge import CONVENTION_RELATIONS, Lookups, nil_relation, relation

    t = pq.read_table(M25_BENCH / "targets.parquet", columns=["target_id", "table_id", "raw_value", "normalized_value"]).to_pandas()
    g = pq.read_table(M25_BENCH / "ground_truth/cea.parquet", columns=["target_id", "accepted_uris", "label_state"]).to_pandas()
    p = pq.read_table(M25_GRASP, columns=["target_id", "predicted_entity_uri"]).to_pandas()
    m = t.merge(g, on="target_id").merge(p, on="target_id")
    m["G"] = [NIL if s == "NIL" else _qid(a[0]) for s, a in zip(m.label_state, m.accepted_uris, strict=True)]
    m["R"] = m.predicted_entity_uri.map(_qid)
    m["correct"] = m.R == m.G
    m = m.rename(columns={"target_id": "mention_id", "table_id": "doc_id", "raw_value": "mention", "normalized_value": "key"})
    m["split"] = "test"
    lk = m25_lookups(Lookups)
    used = m[m.G != NIL].groupby("key").G.agg(set).to_dict()
    need, kinds, rels, evid = [], [], [], []
    for r in m.itertuples():
        if r.correct:
            need.append("")
            kinds.append("")
            rels.append("")
            evid.append("")
            continue
        kind = "missed_link" if r.R == NIL else "spurious_link" if r.G == NIL else "wrong_entity"
        rel = relation(lk, r.mention, r.R, r.G) if kind == "wrong_entity" else nil_relation(lk, kind, r.mention, r.R, r.G)
        ev = "n/a (NIL target)" if r.G == NIL else "in_prior" if r.G in lk.prior(r.mention) else "absent"
        if r.G == NIL and r.R in used.get(r.key, set()):
            n = NEEDS[0]
        elif rel in CONVENTION_RELATIONS:
            n = NEEDS[1]
        elif ev == "absent":
            n = NEEDS[2]
        else:
            n = ""
        need.append(n)
        kinds.append(kind)
        rels.append(rel)
        evid.append(ev)
    m["need13"], m["kind"], m["relation"], m["evidence"] = need, kinds, rels, evid
    return m[["mention_id", "split", "doc_id", "key", "mention", "R", "G", "correct", "need13", "kind", "relation", "evidence"]]


def load_medmentions() -> pd.DataFrame:
    """Prior linker vs st21pv. Contested indicator: the reference links the same text to the model's
    CUI elsewhere in the same abstract (one abstract, one string, two concepts). Missing target: the
    reference CUI was never linked from this text in train. Policy (granularity between UMLS concepts)
    is not measurable without the licence-restricted UMLS hierarchy, so it is never assigned."""
    m = pd.read_parquet(DERIVED / "medmentions.parquet")
    m = m.rename(columns={"cui": "G", "initial": "R"})
    m["correct"] = m.R == m.G
    in_doc = m.groupby(["doc_id", "key"]).G.agg(set).to_dict()
    need = []
    for r in m.itertuples():
        if r.correct:
            need.append("")
        elif r.R != NIL and r.R in in_doc[(r.doc_id, r.key)]:
            need.append(NEEDS[0])
        elif r.G not in set(r.train_cuis_for_key):
            need.append(NEEDS[2])
        else:
            need.append("")
    m["need13"] = need
    m["kind"] = ["" if c else "missed_link" if r == NIL else "wrong_entity" for c, r in zip(m.correct, m.R, strict=True)]
    return m[["mention_id", "split", "doc_id", "key", "mention", "R", "G", "correct", "need13", "kind"]]


LOADERS = {**{ds: (lambda ds=ds: load_refined(ds)) for ds in REFINED},
           "s2abel": load_s2abel, "mammotab25": load_mammotab, "medmentions": load_medmentions}
LINKER = {"aida_rf": "ReFinED (aida_model)", "aidaclean_rf": "ReFinED (aida_model)", "cweb_rf": "ReFinED (aida_model)",
          "wnedwiki_rf": "ReFinED (aida_model)", "s2abel": "context-free prior linker", "mammotab25": "GRASP (Qwen3-Next-80B, published)",
          "medmentions": "context-free prior linker"}
REFERENCE = {"aida_rf": "AIDA (expert, 2010 KB)", "aidaclean_rf": "CleanCoNLL (expert re-annotation)", "cweb_rf": "FACC1 (automatic)",
             "wnedwiki_rf": "Wikipedia hyperlinks", "s2abel": "two annotators, κ≈0.61", "mammotab25": "Wikipedia links in tables (SemTab gold)",
             "medmentions": "expert annotators, st21pv"}


# --------------------------------------------------------------------------------------------
# Opportunities and needs
# --------------------------------------------------------------------------------------------

def opportunities(m: pd.DataFrame) -> pd.DataFrame:
    """One row per disagreement pattern (key, R, G) within a split, with its population mix."""
    e = m[~m.correct]
    pop = m.groupby(["split", "key", "R"]).agg(pop_n=("mention_id", "size"), pop_right=("correct", "sum")).reset_index()
    o = e.groupby(["split", "key", "R", "G"]).agg(errors=("mention_id", "size"), docs=("doc_id", "nunique"),
                                                   need13=("need13", lambda s: s.mode().iat[0])).reset_index()
    o = o.merge(pop, on=["split", "key", "R"])
    # Same text and same model label, but the reference is the model label (would be damaged by a
    # blanket fix) or another target (the fix would be wrong there too).
    o["collateral_right"] = o.pop_right
    o["other_fix"] = o.pop_n - o.pop_right - o.errors
    o["mixed"] = (o.collateral_right > 0) | (o.other_fix > 0)
    o["need"] = [n13 if n13 else NEEDS[3] if mixed else NEEDS[4] for n13, mixed in zip(o.need13, o.mixed, strict=True)]
    return o


def mention_needs(m: pd.DataFrame, o: pd.DataFrame) -> pd.DataFrame:
    """Each disagreement keeps its own need 1-3; needs 4-5 come from its opportunity's mix."""
    e = m[~m.correct].merge(o[["split", "key", "R", "G", "mixed", "errors"]], on=["split", "key", "R", "G"])
    e["need"] = [n13 if n13 else NEEDS[3] if mixed else NEEDS[4] for n13, mixed in zip(e.need13, e.mixed, strict=True)]
    return e


def summarise(ds: str, m: pd.DataFrame, o: pd.DataFrame, split: str) -> dict:
    mm, oo = m[m.split == split], o[o.split == split]
    errors = int((~mm.correct).sum())
    e = mention_needs(mm, oo)
    by_need = {}
    for need in NEEDS:
        x = oo[oo.need == need]
        n = int((e.need == need).sum())
        by_need[need] = {
            "disagreements": n, "pct_of_disagreements": pct(n, errors), "pct_of_annotations": pct(n, len(mm)),
            "disagreements_in_mixed_opportunities": int(((e.need == need) & e.mixed).sum()),
            "opportunities": len(x),
            "opportunities_size_ge2": int((x.errors >= 2).sum()), "errors_in_size_ge2": int(x[x.errors >= 2].errors.sum()),
            "largest": x.nlargest(3, "errors")[["key", "errors"]].to_dict("records"),
        }
    return {
        "dataset": ds, "split": split, "linker": LINKER[ds], "reference": REFERENCE[ds],
        "level1_annotations": len(mm), "level2_disagreements": errors, "disagreement_rate_pct": pct(errors, len(mm)),
        "level3_opportunities": len(oo), "opportunities_size_ge2": int((oo.errors >= 2).sum()),
        "pct_errors_in_repeated_opportunities": pct(oo[oo.errors >= 2].errors.sum(), errors),
        "mean_errors_per_opportunity": round(float(oo.errors.mean()), 2) if len(oo) else None,
        "opportunities_mixed": int(oo.mixed.sum()), "errors_in_mixed_opportunities_pct": pct(oo[oo.mixed].errors.sum(), errors),
        "collateral_right_in_mixed": int(oo.drop_duplicates(["key", "R"]).query("mixed").collateral_right.sum()),
        "by_need": by_need,
    }


def main(names: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    out = {}
    for ds in names:
        m = LOADERS[ds]()
        o = opportunities(m)
        m.to_parquet(OUT / f"mentions_{ds}.parquet", index=False)
        o.to_parquet(OUT / f"opportunities_{ds}.parquet", index=False)
        out[ds] = {s: summarise(ds, m, o, s) for s in ("dev", "test") if (m.split == s).any()}
        t = out[ds]["test"]
        print(ds, t["level1_annotations"], t["level2_disagreements"], t["level3_opportunities"],
              {k: v["pct_of_disagreements"] for k, v in t["by_need"].items()}, flush=True)
    path = OUT / "opportunities.json"
    prev = __import__("json").loads(path.read_text()) if path.exists() else {}
    write_json(path, {**prev, **out})


if __name__ == "__main__":
    main(sys.argv[1:] or [*REFINED, "s2abel", "medmentions", "mammotab25"])
