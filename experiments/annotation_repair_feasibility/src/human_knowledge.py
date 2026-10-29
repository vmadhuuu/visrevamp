"""Track A: where does human knowledge add value beyond a strong linker (ReFinED)?

Analysis-side code: it reads reference labels (data/gold) to classify disagreements. Nothing here
builds method inputs; the executable conventions live in conventions.py and are label-blind.

Every ReFinED initial link that disagrees with a reference is classified on four axes:
- kind: missed_link (ReFinED NIL), spurious_link (reference NIL), wrong_entity;
- relation between ReFinED's entity and the reference entity, from ReFinED's own Wikidata classes
  (src/refined_types.py): place<->team metonymy, demonym/people/language<->country, event/season
  specificity, geographic granularity, institution<->place, team granularity, same-name homonym,
  other. NIL disagreements are split into missed concept vs named-entity links (a link-scope
  convention: Wikipedia links concepts, AIDA only named entities) and spurious links to an
  entity named like the mention (a NIL / KB-snapshot policy question) vs to another entity;
- evidence: is the reference target among ReFinED's candidates, or in Wikipedia's anchor prior
  p(e|m) for the surface (top 30)? If neither, a human would have to supply it;
- reference status: AIDA has a second, expert-corrected reference (CleanCoNLL), so AIDA errors are
  arbitrated three ways; for every dataset, a reference NIL is "internally inconsistent" when the
  same reference links ReFinED's entity for the same surface elsewhere (dev+test).

The primary "who could fix it" class is assigned in this order: reference-disputed ->
convention-dependent -> external knowledge (target absent) -> context disambiguation (homonym
with the target available) -> other model error. All classes are relative to the references;
nothing is human-adjudicated.

Run: python -I src/human_knowledge.py classify
     python -I src/human_knowledge.py summary   (after conventions.py and convention_constraints.py)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CORPUS, GOLD, NIL, OUT, write_json

HK = OUT / "human_knowledge"
REF = CACHE / "refined"
DATASETS = ("aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf")
PLACE_LIKE = {"COUNTRY", "PLACE"}
CONVENTION_RELATIONS = ("missed_link: concept", "spurious_link: name match", "place<->team metonymy", "demonym/people<->country", "event/season specificity", "geographic granularity",
                        "institution<->place metonymy", "team granularity")


def pem_key(surface: str) -> str:
    """ReFinED's normalize_surface_form, without the unidecode step (keys built in refined_types.py)."""
    s = surface.lower()
    s = s[4:] if s[:4] == "the " else s
    return s.replace(".", "").strip(" ").replace('"', "").replace("'s", "").replace("'", "").replace("`", "")


class Lookups:
    """ReFinED-derived entity types, Wikipedia priors and ZELDA id -> QID (all label-free)."""

    def __init__(self) -> None:
        t = pd.read_parquet(REF / "types.parquet").set_index("qid")
        self.title, self.coarse = t.title.to_dict(), t.coarse.to_dict()
        self.country = {q: json.loads(v) for q, v in t.country_qids.items()}
        self.sports = {q: json.loads(v) for q, v in t.sports.items()}
        pem = pd.read_parquet(REF / "pem.parquet")
        self.pem = {k: [q for q, _ in json.loads(v)] for k, v in zip(pem.key, pem.candidates, strict=True)}
        z = pd.read_parquet(REF / "zelda_qids.parquet")
        self.zq = dict(zip(z.entity_id, z.qid, strict=True))
        self.qz = {q: w for w, q in self.zq.items()}

    def qid(self, e: str) -> str | None:
        if e == NIL or not isinstance(e, str):
            return None
        if e.startswith("QID:"):
            return e[4:]
        if e.startswith("W"):
            return self.zq.get(e)
        return e

    def prior(self, surface: str) -> list[str]:
        from unicodedata import normalize

        key = pem_key(surface)
        return self.pem.get(key) or self.pem.get(normalize("NFKD", key).encode("ascii", "ignore").decode()) or []

    def info(self, e: str) -> tuple[str, str, list[str], list[str]]:
        q = self.qid(e)
        if q is None:
            return ("NIL", "", [], []) if e == NIL else ("UNKNOWN", "", [], [])
        return self.coarse.get(q, "UNKNOWN"), self.title.get(q, ""), self.country.get(q, []), self.sports.get(q, [])


def _core(title: str) -> str:
    return re.sub(r"\s*\(.*?\)", "", title).lower().strip()


def nested(a: str, b: str) -> bool:
    a, b = _core(a), _core(b)
    return bool(a and b) and (a in b or b in a)


def relation(lk: Lookups, mention: str, r: str, g: str) -> str:
    (cr, tr, kr, _), (cg, tg, kg, _) = lk.info(r), lk.info(g)
    pair = {cr, cg}
    if pair & PLACE_LIKE and (pair & {"PEOPLE"} or tr.endswith(" language") or tg.endswith(" language")):
        return "demonym/people<->country"
    if "TEAM" in pair and pair & (PLACE_LIKE | {"PEOPLE"}):
        return "place<->team metonymy"
    if "PEOPLE" in pair and pair & PLACE_LIKE:
        return "demonym/people<->country"
    if "SEASON_EVENT" in pair and (len(pair) == 2 or nested(tr, tg)):
        return "event/season specificity"
    contains = lk.qid(r) in kg or lk.qid(g) in kr  # e.g. Tehran's country is Iran
    if pair <= PLACE_LIKE and (nested(tr, tg) or ("COUNTRY" in pair and contains)):
        return "geographic granularity"
    if pair == {"ORG"} | (pair & PLACE_LIKE) and len(pair) == 2:
        return "institution<->place metonymy"
    if pair == {"TEAM"} and nested(tr, tg):
        return "team granularity"
    head = _core(mention).split()
    if cr == cg and head and all(_core(tr).find(h) >= 0 or _core(tg).find(h) >= 0 for h in head[-1:]):
        return "same-name homonym"
    return "other"


def name_match(mention: str, title: str) -> bool:
    """ReFinED's entity is named like the mention (all words, or an acronym of the title)."""
    words = [w for w in re.findall(r"[a-z0-9]+", mention.lower()) if len(w) > 1]
    core = _core(title)
    if words and all(w in core for w in words):
        return True
    initials = "".join(w[0] for w in re.findall(r"[a-z0-9]+", core) if w not in {"of", "the", "and", "for", "de"})
    return mention.isupper() and len(mention) >= 2 and mention.lower().replace(".", "") == initials


def nil_relation(lk: Lookups, kind: str, mention: str, r: str, g: str) -> str:
    if kind == "missed_link":
        # Link-scope convention: a lower-case common noun (Wikipedia/FACC1 link concepts; AIDA only names).
        return "missed_link: concept" if lk.info(g)[0] == "OTHER" and mention[:1].islower() else "missed_link: named entity"
    return "spurious_link: name match" if name_match(mention, lk.info(r)[1]) else "spurious_link: other entity"


def frame(ds: str, lk: Lookups) -> pd.DataFrame:
    m = pd.read_parquet(CORPUS / ds / "mentions.parquet")
    gold = pd.read_parquet(GOLD / ds / "gold.parquet").set_index("mention_id").gold
    m["G"] = m.mention_id.map(gold)
    if ds.startswith("aida"):
        other = "aidaclean_rf" if ds == "aida_rf" else "aida_rf"
        m["G_other"] = m.mention_id.map(pd.read_parquet(GOLD / other / "gold.parquet").set_index("mention_id").gold)
    base = ds.removesuffix("_rf").replace("aidaclean", "aida")
    prior = pd.read_parquet(CORPUS / base / "mentions.parquet").set_index("mention_id").initial
    m["prior_linker"] = m.mention_id.map(prior)
    m = m[m.G != "UNMAPPED"].copy()
    m["R"] = m.initial
    m["sport"] = m.doc_title.str.extract(r"^([A-Z][A-Z .'&/-]+?)\s*-\s")[0].fillna("") if ds.startswith("aida") else ""
    return m


def classify(ds: str, lk: Lookups) -> pd.DataFrame:
    m = frame(ds, lk)
    # Same-surface reference usage over dev+test (for the internal-consistency check).
    used = m[m.G != NIL].groupby("key").G.agg(set).to_dict()
    e = m[m.R != m.G].copy()
    rows = []
    for r in e.itertuples():
        kind = "missed_link" if r.R == NIL else "spurious_link" if r.G == NIL else "wrong_entity"
        rel = relation(lk, r.mention, r.R, r.G) if kind == "wrong_entity" else nil_relation(lk, kind, r.mention, r.R, r.G)
        gq = lk.qid(r.G)
        cands = {lk.qid(c) for c in r.candidates if c != NIL}
        prior = lk.prior(r.mention)
        evidence = "n/a (NIL target)" if r.G == NIL else "in_candidates" if gq in cands else "in_prior" if gq in prior else "absent"
        ref_links_R_elsewhere = r.R != NIL and r.R in used.get(r.key, set())
        arb = ""
        if ds.startswith("aida"):
            if r.R == r.G_other:
                arb = "model = other reference"
            elif r.G == r.G_other:
                arb = "both references disagree with model"
            else:
                arb = "all three differ"
        if arb == "model = other reference" or (kind == "spurious_link" and ref_links_R_elsewhere):
            primary = "reference-disputed"
        elif rel in CONVENTION_RELATIONS:
            primary = "convention-dependent"
        elif evidence == "absent":
            primary = "external knowledge (target absent)"
        elif rel in ("same-name homonym", "spurious_link: other entity"):
            primary = "context disambiguation (target available)"
        else:
            primary = "other model error (target available)"
        cr, tr, _, _ = lk.info(r.R)
        cg, tg, _, _ = lk.info(r.G)
        rows.append({"mention_id": r.mention_id, "split": r.split, "doc_id": r.doc_id, "key": r.key, "mention": r.mention,
                     "type_tag": r.type_tag, "sport": r.sport, "doc_title": r.doc_title, "R": r.R, "G": r.G,
                     "G_other": getattr(r, "G_other", None), "prior_linker": r.prior_linker, "R_title": tr, "G_title": tg,
                     "R_coarse": cr, "G_coarse": cg, "kind": kind, "relation": rel, "evidence": evidence, "arbitration": arb,
                     "ref_links_R_for_surface_elsewhere": ref_links_R_elsewhere,
                     "prior_linker_agrees_with_model": r.prior_linker == r.R, "primary": primary})
    return pd.DataFrame(rows)


def summarise(ds: str, c: pd.DataFrame, n_mentions: int) -> dict:
    out = {"mentions": n_mentions, "errors": len(c), "kind": c.kind.value_counts().to_dict(),
           "relation": c.relation.value_counts().to_dict(), "evidence": c.evidence.value_counts().to_dict(),
           "primary": c.primary.value_counts().to_dict(),
           "spurious_link_reference_links_entity_elsewhere": int((c.kind.eq("spurious_link") & c.ref_links_R_for_surface_elsewhere).sum()),
           "prior_linker_agrees_with_model_against_reference": int((c.prior_linker_agrees_with_model & c.R.ne(NIL)).sum())}
    if ds.startswith("aida"):
        out["arbitration"] = c.arbitration.value_counts().to_dict()
    # How many errors does one decision cover? Surface pattern = (surface, model label, reference label).
    pat = c.groupby(["key", "R", "G"]).size()
    out["surface_patterns"] = {"patterns": len(pat), "errors_in_repeated": int(pat[pat >= 2].sum()), "max": int(pat.max()) if len(pat) else 0}
    return out


def run_classify() -> None:
    lk = Lookups()
    summary = {}
    for ds in DATASETS:
        for split in ("dev", "test"):
            m = frame(ds, lk)
            c = classify(ds, lk)
            c = c[c.split == split]
            HK.mkdir(parents=True, exist_ok=True)
            c.to_parquet(HK / f"disagreements_{ds}_{split}.parquet", index=False)
            summary[f"{ds}:{split}"] = summarise(ds, c, int((m.split == split).sum()))
            print(ds, split, json.dumps(summary[f"{ds}:{split}"]["primary"]), flush=True)
    write_json(HK / "disagreement_summary.json", summary)


def run_summary() -> dict:
    """Reach of one judgment (surface patterns) and the break-even cost of a previewed check."""
    out = {"reach": {}, "preview_break_even": {}}
    for ds in DATASETS:
        c = pd.read_parquet(HK / f"disagreements_{ds}_test.parquet")
        pat = c.groupby(["key", "R", "G"]).size().sort_values(ascending=False)
        cum = pat.cumsum() / len(c)
        out["reach"][ds] = {"errors": len(c), "patterns": len(pat), "singleton_patterns": int((pat == 1).sum()),
                            "share_in_patterns>=2": round(float(pat[pat >= 2].sum() / len(c)), 3),
                            "share_in_patterns>=5": round(float(pat[pat >= 5].sum() / len(c)), 3),
                            "patterns_for_50pct_of_errors": int((cum < 0.5).sum() + 1), "largest": pat.head(5).tolist()}
    d = pd.read_csv(HK / "convention_constraints.csv")
    m = d.groupby(["dataset", "strategy", "budget", "arm"]).agg(net=("net_gain", "mean"), extra=("authorisations", "mean"))
    for (ds, st), g in m.groupby(level=[0, 1]):
        g = g.droplevel([0, 1])
        marginal = (g.loc[(50, "D1n"), "net"] - g.loc[(20, "D1n"), "net"]) / 30
        gain = g.loc[(50, "D1n+lift+preview"), "net"] - g.loc[(50, "D1n"), "net"]
        per_action = gain / g.loc[(50, "D1n+lift+preview"), "extra"]
        out["preview_break_even"][f"{ds}:{st}"] = {"D1n_net@50": round(g.loc[(50, "D1n"), "net"], 1),
                                                    "marginal_net_per_judgment_20_to_50": round(marginal, 2),
                                                    "preview_lift_gain": round(gain, 1), "preview_actions": round(g.loc[(50, "D1n+lift+preview"), "extra"], 1),
                                                    "gain_per_preview_action": round(per_action, 2),
                                                    "break_even_check_cost_in_judgments": round(per_action / marginal, 2) if marginal > 0 else None}
    write_json(HK / "track_a_summary.json", out)
    return out


if __name__ == "__main__":
    {"classify": run_classify, "summary": run_summary}[sys.argv[1]]()
