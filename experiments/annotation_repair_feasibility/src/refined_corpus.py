"""Datasets with ReFinED initial links: aida_rf, aidaclean_rf, cweb_rf, wnedwiki_rf.

Same mentions (dev and test splits), references and embeddings as the base dataset; only the
initial link, its margin and the candidate list come from ReFinED (src/refined_links.py).
- AIDA: ReFinED's Wikidata QID is used directly (the reference is QIDs); no entity -> NIL.
- ZELDA: ReFinED's Wikipedia title is mapped to ZELDA's page id through ZELDA's own title list
  (exact, underscores as spaces); an unmapped title keeps its QID as the label, which can never
  match the reference and so counts as an error.
initial_margin := top-1 minus top-2 ReFinED score (label-free).

Run: python -I src/refined_corpus.py
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CORPUS, GOLD, NIL, RAW, write_json

LINKS = CACHE / "refined"
BASES = {"aida_rf": ("aida", "aida"), "aidaclean_rf": ("aida", "aidaclean"), "cweb_rf": ("cweb", "cweb"), "wnedwiki_rf": ("wnedwiki", "wnedwiki")}


def zelda_titles() -> dict[str, str]:
    out = {}
    with (RAW / "zelda" / "x" / "zelda" / "other" / "entity_descriptions.jsonl").open() as handle:
        for line in handle:
            e = json.loads(line)
            out.setdefault(e["wikipedia_title"].replace("_", " "), f"W{e['wikipedia_id']}")
    return out


def build(name: str, titles: dict[str, str] | None) -> dict:
    links_ds, gold_ds = BASES[name]
    m = pd.read_parquet(CORPUS / links_ds / "mentions.parquet")
    m = m[m.split.isin(["dev", "test"])].reset_index(drop=True)
    links = pd.read_parquet(LINKS / f"{links_ds}.parquet").set_index("mention_id")

    def label(qid, title):
        qid, title = (v if isinstance(v, str) and v else None for v in (qid, title))
        if titles is None:
            return qid or NIL
        if not title:
            return NIL
        return titles.get(str(title).replace("_", " ")) or (f"QID:{qid}" if qid else NIL)

    initial, margin, cands, extra_kb, unmapped = [], [], [], {}, 0
    for mid in m.mention_id:
        r = links.loc[mid]
        top = json.loads(r.top_k)
        first = label(r.qid, r.title)
        unmapped += first.startswith("QID:")
        ranked = list(dict.fromkeys([first] + [label(q, t) for q, t, _ in top if q or t]))
        scores = sorted((s for *_, s in top), reverse=True) + [0.0, 0.0]
        initial.append(first), margin.append(float(scores[0] - scores[1])), cands.append([c for c in ranked if c != NIL][:7] + [NIL])
        for q, t, _ in top:
            if q and t:
                extra_kb.setdefault(label(q, t), t.replace("_", " "))
    m["initial"], m["initial_margin"], m["candidates"], m["initial_source"] = initial, margin, cands, "refined"
    (CORPUS / name).mkdir(parents=True, exist_ok=True)
    (GOLD / name).mkdir(parents=True, exist_ok=True)
    m.to_parquet(CORPUS / name / "mentions.parquet", index=False)
    kb = pd.read_parquet(CORPUS / links_ds / "kb.parquet")
    known = set(kb.entity_id)
    add = pd.DataFrame([{"entity_id": e, "label": t, "description": ""} for e, t in extra_kb.items() if e not in known])
    pd.concat([kb, add], ignore_index=True).to_parquet(CORPUS / name / "kb.parquet", index=False)
    shutil.copy(GOLD / gold_ds / "gold.parquet", GOLD / name / "gold.parquet")
    for suffix in (".npy", "_ids.parquet"):
        shutil.copy(CACHE / "embeddings" / f"{links_ds}{suffix}", CACHE / "embeddings" / f"{name}{suffix}")
    summary = {"dataset": name, "mentions": len(m), "refined_title_unmapped_to_zelda": unmapped, "kb_entities_added": len(add)}
    write_json(CORPUS / name / "build_summary.json", summary)
    return summary


if __name__ == "__main__":
    zt = zelda_titles()
    for ds in BASES:
        print(build(ds, zt if ds.startswith(("cweb", "wnedwiki")) else None))
