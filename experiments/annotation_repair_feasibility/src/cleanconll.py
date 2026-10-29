"""AIDA re-referenced against CleanCoNLL (Rücker & Akbik, EMNLP 2023): dataset 'aidaclean'.

CleanCoNLL re-checked the AIDA Wikipedia links of CoNLL-03 (semi-automatic relabeling with expert
cross-checking). Its released annotation files mask the tokens but keep the Wikipedia column, so
the links can be aligned to our AIDA mentions without the licensed CoNLL text:

1. per document (231 test / 216 dev, same order), CleanCoNLL mentions are the final NER spans
   (last column), linked to the Wikipedia tag on their first token ('O' -> NIL);
2. our mentions and CleanCoNLL mentions are aligned on the sequence of (redirect-resolved)
   targets; mismatching runs of equal length with equal token counts are paired positionally;
3. both titles are resolved to QIDs through live enwiki pageprops with redirects followed
   (disk-cached), so renames such as China_PR_national_football_team -> China_national_football_team
   are not counted as changes.

Mentions that cannot be aligned keep the original AIDA reference and are counted. Mentions that
CleanCoNLL added are outside our mention inventory and are ignored. Our mentions, initial links,
KB and embeddings are copied unchanged from 'aida'; only the reference (and therefore the
simulated reviewer) differs.

Run: python -I src/cleanconll.py
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CORPUS, GOLD, NIL, OUT, RAW, ROOT, write_json

SRC = RAW / "cleanconll"
PRIOR_EXP = ROOT.parent / "general_entity_link_repair"


def parse(path: Path) -> list[list[dict]]:
    """Documents -> mentions [{n_tokens, ner, title}] from the masked CleanCoNLL column file."""
    docs: list[list[dict]] = []
    current: dict | None = None
    for line in path.read_text().splitlines():
        cols = line.split("\t")
        if len(cols) < 5:
            current = None
            continue
        if cols[1] == "-X-":
            docs.append([])
            current = None
            continue
        wiki, ner = cols[2], cols[4]
        if ner.startswith("B-"):
            current = {"n_tokens": 1, "ner": ner[2:], "title": NIL if wiki == "O" else wiki[2:]}
            docs[-1].append(current)
        elif ner.startswith("I-") and current is not None:
            current["n_tokens"] += 1
        else:
            current = None
    return docs


def _wikidata():
    spec = importlib.util.spec_from_file_location("gelr_common", PRIOR_EXP / "src" / "common.py")
    gelr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gelr)
    spec2 = importlib.util.spec_from_file_location("gelr_initial_links", PRIOR_EXP / "src" / "initial_links.py")
    sys.modules["common"], saved = gelr, sys.modules.get("common")
    try:
        links = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(links)
    finally:
        sys.modules["common"] = saved
    return gelr.Wikidata(cache=CACHE / "wikidata"), links.titles_to_qids


def build() -> dict:
    occ = pd.read_parquet(PRIOR_EXP / "data" / "corpus" / "aida" / "occurrences.parquet")
    g = pd.read_parquet(PRIOR_EXP / "data" / "gold" / "aida" / "gold.parquet").set_index("occ_id")
    ours = pd.read_parquet(GOLD / "aida" / "gold.parquet").set_index("mention_id")
    wd, titles_to_qids = _wikidata()
    stats: dict = {}
    changes: list[dict] = []
    new_gold = ours.gold.to_dict()
    source = {m: "aida_unaligned" for m in new_gold}
    for split, fname, benchmark in (("test", "cleanconll_annotations.test", "test"), ("dev", "cleanconll_annotations.dev", "validation")):
        clean_docs = parse(SRC / fname)
        part = occ[occ.benchmark_split == benchmark].copy()
        part["doc_num"] = part.doc_id.str.extract(r"(\d+)$").astype(int)
        ours_docs = [grp.sort_values("start") for _, grp in part.sort_values(["doc_num", "start"]).groupby("doc_num", sort=True)]
        assert len(ours_docs) == len(clean_docs), (split, len(ours_docs), len(clean_docs))
        titles = {m["title"] for d in clean_docs for m in d if m["title"] != NIL} | {t for t in g.loc[part.occ_id].gold_raw if t}
        qid = titles_to_qids(wd, sorted(titles))
        counts = {"our_mentions": len(part), "cleanconll_mentions": sum(map(len, clean_docs)), "aligned_same": 0,
                  "aligned_changed": 0, "unaligned": 0, "rename_only": 0}
        for mine, theirs in zip(ours_docs, clean_docs, strict=True):
            a = [qid.get(t) or t if t else NIL for t in g.loc[mine.occ_id].gold_raw]
            b = [qid.get(m["title"]) or m["title"] if m["title"] != NIL else NIL for m in theirs]
            pairs = []
            for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
                if op == "equal":
                    pairs += [(i1 + k, j1 + k) for k in range(i2 - i1)]
                elif op == "replace" and i2 - i1 == j2 - j1:
                    pairs += [(i1 + k, j1 + k) for k in range(i2 - i1)
                              if len(mine.mention.iloc[i1 + k].split()) == theirs[j1 + k]["n_tokens"]]
            for i, j in pairs:
                mid = mine.occ_id.iloc[i]
                raw_old, raw_new = g.gold_raw[mid] or NIL, theirs[j]["title"]
                label = NIL if raw_new == NIL else (qid.get(raw_new) or "UNMAPPED")
                source[mid] = "cleanconll"
                if label == ours.gold[mid] or (raw_old != NIL and raw_new != NIL and qid.get(raw_old) and qid.get(raw_old) == qid.get(raw_new)):
                    counts["aligned_same"] += 1
                    counts["rename_only"] += raw_old != raw_new
                    continue
                counts["aligned_changed"] += 1
                new_gold[mid] = label
                changes.append({"mention_id": mid, "split": split, "mention": mine.mention.iloc[i], "aida_title": raw_old,
                                "aida_gold": ours.gold[mid], "cleanconll_title": raw_new, "cleanconll_gold": label})
            counts["unaligned"] += len(mine) - len(pairs)
        stats[split] = counts
    frame = pd.DataFrame({"mention_id": list(new_gold), "gold": list(new_gold.values())})
    frame["gold_trust"] = frame.mention_id.map(source)
    (GOLD / "aidaclean").mkdir(parents=True, exist_ok=True)
    frame.to_parquet(GOLD / "aidaclean" / "gold.parquet", index=False)
    # Same mentions, initial links, KB and embeddings as 'aida'.
    shutil.copytree(CORPUS / "aida", CORPUS / "aidaclean", dirs_exist_ok=True)
    for suffix in (".npy", "_ids.parquet"):
        shutil.copy(CACHE / "embeddings" / f"aida{suffix}", CACHE / "embeddings" / f"aidaclean{suffix}")
    kinds = pd.DataFrame(changes)
    if len(kinds):
        kinds["kind"] = [("NIL->entity" if a == NIL else "entity->NIL" if c == NIL else "UNMAPPED" if c == "UNMAPPED" else "entity->entity")
                         for a, c in zip(kinds.aida_gold, kinds.cleanconll_gold, strict=True)]
        stats["change_kinds"] = kinds.groupby(["split", "kind"]).size().unstack(fill_value=0).to_dict(orient="index")
    stats["wikidata_network_calls"] = wd.network_calls
    write_json(OUT / "cleanconll" / "alignment.json", stats)
    kinds.to_json(OUT / "cleanconll" / "changes.jsonl", orient="records", lines=True, force_ascii=False)
    return stats


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
