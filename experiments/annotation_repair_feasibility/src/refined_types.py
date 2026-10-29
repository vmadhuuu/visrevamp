"""Offline entity types and mention priors from ReFinED's bundled Wikidata/Wikipedia resources.

Runs in .venv-refined (needs lmdb). Reads only ReFinED's lmdb/JSON/memmap tables (never the
bundled NLTK pickle) and writes two lookup tables under data/cache/refined/:

- types.parquet: qid, title, classes (Wikidata class labels, incl. ReFinED's <sports,..> and
  <country,Q..> tags), sports, country_qids, coarse (TEAM, SEASON_EVENT, COUNTRY, PLACE, PERSON,
  PEOPLE, ORG, OTHER). Covers every entity that appears as an initial link, candidate, prior
  candidate or reference label, so that analysis can type both sides of a disagreement. Methods
  only ever look up entities they already hold (initial links and prior candidates); they never
  enumerate this table.
- pem.parquet: key (ReFinED's normalize_surface_form of the mention), candidates (top-30 [qid, p(e|m)]).
  This is Wikipedia anchor-text statistics, independent of the benchmark references.
- zelda_qids.parquet: ZELDA entity id (W<page id>) -> QID via exact Wikipedia title match.

Run: .venv-refined/bin/python -I src/refined_types.py
"""

from __future__ import annotations

import json
from pathlib import Path

import lmdb
import numpy as np
import pandas as pd
from unidecode import unidecode

ROOT = Path(__file__).resolve().parents[1]
CORPUS, GOLD = ROOT / "data" / "corpus", ROOT / "data" / "gold"
OUT = ROOT / "data" / "cache" / "refined"
W = OUT / "model_data" / "wikipedia_data"
DATASETS = ("aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf")
NIL = "NIL"


_ENVS: dict[str, lmdb.Environment] = {}


def _db(name: str) -> lmdb.Environment:
    if name not in _ENVS:
        _ENVS[name] = lmdb.open(str(W / name), readonly=True, subdir=False, lock=False)
    return _ENVS[name]


def _get(txn, key: str):
    value = txn.get(key.encode()) if key else None
    return None if value is None else json.loads(value)


def pem_key(surface: str) -> str:
    """ReFinED's normalize_surface_form (refined.resource_management.loaders)."""
    s = surface.lower()
    s = s[4:] if s[:4] == "the " else s
    return unidecode(s).replace(".", "").strip(" ").replace('"', "").replace("'s", "").replace("'", "").replace("`", "")


def coarse(classes: list[str], human: bool) -> str:
    c = set(classes)
    if human:
        return "PERSON"
    if c & {"sports team", "sports club", "national sports team", "association football club"}:
        return "TEAM"
    if any(k in c for k in ("sports season", "season", "sports competition", "sporting event", "tournament", "competition",
                            "Olympic Games", "championship", "election", "sports event", "recurring sporting event")):
        return "SEASON_EVENT"
    if c & {"country", "sovereign state"}:
        return "COUNTRY"
    if c & {"ethnic group", "nationality", "people", "nation", "demonym", "population group"} or (
            "group of humans" in c and not c & {"organization", "legal person", "business"}) or (
            "group of humans" in c and "linguistic unit" in c):
        return "PEOPLE"
    if c & {"human settlement", "city", "town", "municipality", "big city", "capital", "administrative territorial entity",
            "geographic region", "location", "territorial entity", "geographic entity", "building", "venue", "stadium"}:
        return "PLACE"
    if c & {"organization", "business", "company", "enterprise", "political party", "government agency", "legal person"}:
        return "ORG"
    return "OTHER"


def main() -> None:
    surfaces: set[str] = set()
    qids: set[str] = set()
    zelda_ids: dict[str, str] = {}
    for ds in DATASETS:
        m = pd.read_parquet(CORPUS / ds / "mentions.parquet")
        surfaces |= {pem_key(s) for s in m.mention}
        g = pd.read_parquet(GOLD / ds / "gold.parquet")
        ids = set(m.initial) | {c for cs in m.candidates for c in cs} | set(g.gold)
        kb = pd.read_parquet(CORPUS / ds / "kb.parquet").drop_duplicates("entity_id").set_index("entity_id").label
        for e in ids:
            if e.startswith("Q"):
                qids.add(e)
            elif e.startswith("QID:"):
                qids.add(e[4:])
            elif e.startswith("W"):
                zelda_ids[e] = str(kb.get(e, ""))
    for name in ("aida", "cweb", "wnedwiki"):
        raw = pd.read_parquet(OUT / f"{name}.parquet")
        qids |= {q for q in raw.qid if isinstance(q, str) and q}
        qids |= {q for t in raw.top_k for q, _, _ in json.loads(t) if q}

    pem_rows = []
    with _db("pem.lmdb").begin() as txn:
        for s in sorted(surfaces):
            cands = (_get(txn, s) or [])[:30]
            pem_rows.append({"key": s, "candidates": json.dumps(cands)})
            qids |= {q for q, _ in cands}
    pd.DataFrame(pem_rows).to_parquet(OUT / "pem.parquet", index=False)

    # ZELDA W ids -> QID by exact title (ZELDA titles use '_' or ' '; ReFinED titles use ' ').
    wanted = {t.replace("_", " "): w for w, t in zelda_ids.items() if t and not t.startswith("W")}
    zmap = {}
    with _db("qcode_to_wiki.lmdb").begin() as txn:
        for k, v in txn.cursor():
            title = json.loads(v)
            if title in wanted:
                zmap[wanted[title]] = k.decode()
    pd.DataFrame([{"entity_id": w, "qid": q} for w, q in zmap.items()]).to_parquet(OUT / "zelda_qids.parquet", index=False)
    qids |= set(zmap.values())

    class_to_idx = json.loads((W / "class_to_idx.json").read_text())
    idx_to_class = {v: k for k, v in class_to_idx.items()}
    class_to_label = json.loads((W / "class_to_label.json").read_text())
    humans = set((W / "human_qcodes.json").read_text().split())
    mm = np.memmap(W / "qcode_to_class_tns_6269457-138.np", mode="r", dtype=np.int16, shape=(6269457, 138))
    rows = []
    with _db("qcode_to_idx.lmdb").begin() as ti, _db("qcode_to_wiki.lmdb").begin() as tw:
        for q in sorted(qids):
            idx = _get(ti, q)
            raw = [idx_to_class.get(int(x)) for x in mm[idx] if x > 0] if idx is not None else []
            labels = [class_to_label.get(c, c) for c in raw if c]
            sports = sorted({lab[len("<sports,"):-1] for lab in labels if lab.startswith("<sports,")})
            countries = sorted({c[len("<country,"):-1] for c in raw if c and c.startswith("<country,")})
            rows.append({"qid": q, "title": _get(tw, q) or "", "classes": json.dumps(labels), "sports": json.dumps(sports),
                         "country_qids": json.dumps(countries), "coarse": coarse(labels, q in humans), "known": idx is not None})
    types = pd.DataFrame(rows)
    types.to_parquet(OUT / "types.parquet", index=False)
    print({"surfaces": len(surfaces), "qids": len(types), "known_to_refined": int(types.known.sum()),
           "zelda_ids": len(zelda_ids), "zelda_mapped": len(zmap), "coarse": types.coarse.value_counts().to_dict()})


if __name__ == "__main__":
    main()
