"""Explicit annotation conventions as executable, label-blind (scope, transformation) rules.

A convention is what a human who knows a dataset's annotation policy could state once, e.g.
"in SOCCER reports, ORG-tagged mentions the linker resolved to a city denote the club" or "a person
named like the mention but absent from the 2010 KB is NIL". We cannot ask that human, so we
SIMULATE one who learned the policy from the dev split:

- scope (label-blind): context (AIDA: the sport prefix of the headline, else 'news'; ZELDA: one
  context), surface class (AIDA: NER tag; ZELDA: lower-case common noun vs name), the coarse type
  of ReFinED's entity (or NIL), and whether that entity is named like the mention;
- transformation (label-blind): unlink, or switch to the first entity of a stated coarse type
  among ReFinED's candidates and the Wikipedia anchor prior p(e|m) for the surface that is
  related to ReFinED's entity (title nesting or a country/capital link); for mentions ReFinED left
  unlinked, also "link to the surface's most frequent Wikipedia referent". If none is found the
  convention cannot act ("unresolved": the target would have to be supplied by the human);
- mining: per reference, on DEV only, keep the transformation with the best dev net for each scope
  with >= MIN_ERRORS dev errors if it nets >= MIN_NET and repairs at least twice what it breaks.
  Conventions are then frozen and applied to TEST.

This is an optimistic simulation of convention knowledge (it is fitted to the dev reference) and a
pessimistic one of its expressiveness (scopes are limited to the features above). Target IDs for
ZELDA are mapped from titles through ZELDA's full entity inventory, never through reference labels.

Run: python -I src/conventions.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, GOLD, NIL, write_json
from human_knowledge import HK, Lookups, name_match, nested
from refined_corpus import zelda_titles

MIN_ERRORS, MIN_NET = 3, 3
TYPES = ("TEAM", "COUNTRY", "PLACE", "PEOPLE", "ORG", "SEASON_EVENT", "PERSON", "OTHER")
DATASETS = ("aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf")


class Resolver:
    """Label-blind scope keys and transformations for one dataset."""

    def __init__(self, ds: str, lk: Lookups, ztitles: dict[str, str]):
        self.ds, self.lk, self.zt = ds, lk, ztitles
        self.aida = ds.startswith("aida")

    def to_id(self, qid: str) -> str:
        if self.aida:
            return qid
        title = self.lk.title.get(qid, "")
        return self.zt.get(title) or f"QID:{qid}"

    def scope(self, r) -> tuple:
        ctx = (f"sport:{r.sport}" if r.sport else "news") if self.aida else self.ds.removesuffix("_rf")
        surface = r.type_tag if self.aida else ("lower" if r.mention[:1].islower() else "name")
        if r.initial == NIL:
            return ctx, surface, "NIL", "-"
        ctype, title, _, _ = self.lk.info(r.initial)
        return ctx, surface, ctype, name_match(r.mention, title)

    def apply(self, r, action: str) -> str | None:
        """New label, or None if the convention cannot find a target."""
        if action == "NIL":
            return NIL
        if action == "PRIOR":  # link to the most frequent Wikipedia referent of the surface
            first = next(iter(self.lk.prior(r.mention)), None)
            return self.to_id(first) if first else None
        rq = self.lk.qid(r.initial)
        pool = [self.lk.qid(c) for c in r.candidates if c != NIL] + self.lk.prior(r.mention)
        rc = self.lk.country.get(rq, []) if rq else []
        for q in dict.fromkeys(q for q in pool if q):
            if q == rq or self.lk.coarse.get(q) != action:
                continue
            if rq is None or nested(self.lk.title.get(rq, ""), self.lk.title.get(q, "")) or rq in self.lk.country.get(q, []) or q in rc:
                return self.to_id(q)
        return None


def load(ds: str) -> pd.DataFrame:
    m = pd.read_parquet(CORPUS / ds / "mentions.parquet")
    m["sport"] = m.doc_title.str.extract(r"^([A-Z][A-Z .'&/-]+?)\s*-\s")[0].fillna("") if ds.startswith("aida") else ""
    return m


def mine(ds: str, res: Resolver, dev: pd.DataFrame, gold: dict[str, str]) -> list[dict]:
    dev = dev.assign(scope=[res.scope(r) for r in dev.itertuples()])
    dev = dev[dev.mention_id.map(gold) != "UNMAPPED"]
    out = []
    for scope, g in dev.groupby("scope"):
        errors = int((g.initial != g.mention_id.map(gold)).sum())
        if errors < MIN_ERRORS:
            continue
        best = None
        for action in (("PRIOR",) if scope[2] == "NIL" else ("NIL",)) + TYPES:
            stats = outcome(res, g, action, gold)
            if best is None or stats["net"] > best[1]["net"]:
                best = (action, stats)
        action, stats = best
        if stats["net"] >= MIN_NET and stats["fixed"] >= 2 * stats["damaged"]:
            out.append({"scope": list(scope), "action": action, "dev": stats})
    return out


def outcome(res: Resolver, g: pd.DataFrame, action: str, gold: dict[str, str]) -> dict:
    fixed = damaged = wrong_to_wrong = unresolved = changed = 0
    for r in g.itertuples():
        new = res.apply(r, action)
        ref = gold[r.mention_id]
        if new is None:
            unresolved += r.initial != ref
            continue
        if new == r.initial:
            continue
        changed += 1
        if r.initial != ref and new == ref:
            fixed += 1
        elif r.initial == ref:
            damaged += 1
        else:
            wrong_to_wrong += 1
    return {"in_scope": len(g), "errors_in_scope": int((g.initial != g.mention_id.map(gold)).sum()), "changed": changed, "fixed": fixed,
            "damaged": damaged, "wrong_to_wrong": wrong_to_wrong, "unresolved_errors": unresolved, "net": fixed - damaged,
            "surfaces_touched": int(g.key.nunique()), "documents_touched": int(g.doc_id.nunique())}


def statement(scope: list, action: str) -> str:
    ctx, surface, rtype, nm = scope
    who = {"NIL": "mentions the linker left unlinked"}.get(rtype, f"mentions the linker resolved to a {rtype.lower()}")
    named = "" if nm == "-" else (" named like the mention" if nm else " not named like the mention")
    tgt = {"NIL": "are NIL (unlink)", "PRIOR": "should be linked to their usual Wikipedia referent"}.get(action, f"denote the related {action.lower()} entity")
    where = ctx.replace("sport:", "").lower() + (" reports" if ctx.startswith("sport:") else "")
    return f"In {where}, {surface}-tagged {who}{named} {tgt}."


def run() -> dict:
    lk, zt = Lookups(), zelda_titles()
    results = {}
    for ds in DATASETS:
        res = Resolver(ds, lk, zt)
        m = load(ds)
        refs = {ds: dict(pd.read_parquet(GOLD / ds / "gold.parquet")[["mention_id", "gold"]].itertuples(index=False))}
        if ds.startswith("aida"):  # the same conventions scored under the other expert reference
            other = "aidaclean_rf" if ds == "aida_rf" else "aida_rf"
            refs[other] = dict(pd.read_parquet(GOLD / other / "gold.parquet")[["mention_id", "gold"]].itertuples(index=False))
        conv = mine(ds, res, m[m.split == "dev"], refs[ds])
        test = m[m.split == "test"].copy()
        test["scope"] = [tuple(res.scope(r)) for r in test.itertuples()]
        rows = []
        for c in conv:
            g = test[test.scope == tuple(c["scope"])]
            row = {"statement": statement(c["scope"], c["action"]), **c}
            for name, gold in refs.items():
                gg = g[g.mention_id.map(gold) != "UNMAPPED"]
                row[f"test@{name}"] = outcome(res, gg, c["action"], gold)
            rows.append(row)
        totals = defaultdict(lambda: defaultdict(int))
        for row in rows:
            for k, v in row.items():
                if k.startswith("test@"):
                    for f in ("in_scope", "errors_in_scope", "fixed", "damaged", "wrong_to_wrong", "unresolved_errors", "net"):
                        totals[k][f] += v[f]
        ev = test[test.mention_id.map(refs[ds]) != "UNMAPPED"]
        results[ds] = {"conventions": rows, "n_conventions": len(rows), "test_totals": {k: dict(v) for k, v in totals.items()},
                       "test_initial_errors": int((ev.initial != ev.mention_id.map(refs[ds])).sum())}
        print(ds, len(rows), "conventions;", json.dumps(results[ds]["test_totals"]), "of", results[ds]["test_initial_errors"], "errors", flush=True)
    write_json(HK / "conventions.json", results)
    return results


if __name__ == "__main__":
    run()
