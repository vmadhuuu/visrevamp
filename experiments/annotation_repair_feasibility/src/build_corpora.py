"""Build the shared mention schema, frozen initial links and candidates for S2abEL, AIDA and ZELDA (CWEB, WNED-WIKI).

Outputs (method-visible) data/corpus/<ds>/mentions.parquet, kb.parquet
Outputs (evaluation-only) data/gold/<ds>/gold.parquet

Initial annotations are produced by a context-free *prior linker* fitted only on the training
partition: normalized surface -> most frequent training target (NIL included), with a KB
exact-name fallback (S2abEL only) and NIL otherwise. This is the "automatically expanded,
unverified annotation" being repaired; its errors are real linker errors, not injected noise, but
they are not naturally occurring *human* annotation errors either.

Mention inventories (which spans/cells are mentions) and their coarse type tags (S2abEL cell
type, AIDA NER tag) come from the benchmarks, as in their entity-disambiguation settings.

Run: python -I src/build_corpora.py s2abel aida cweb wnedwiki
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CONFIG, CORPUS, GOLD, NIL, RAW, ROOT, clean_cell, normalize_surface, stable_hash, write_json

CITE_RE = re.compile(r"(\s*\[\d+(,\s*\d+)*\]|\s+\d{1,3})+$")


def conservative_key(mention: str) -> str:
    """Drop trailing citation markers ('MemNN 2', 'X [12]') and parenthetical variants."""
    text = CITE_RE.sub("", mention)
    text = re.sub(r"\s*\([^)]*\)\s*", " ", text)
    text = re.sub(r"[†‡*∗†‡§]+", "", text)
    return normalize_surface(re.sub(r"[-_]", " ", text)).strip(" .,:;") or normalize_surface(mention)


def prior_linker(train: pd.DataFrame, key: str = "key") -> dict[str, tuple[str, float, int, list[str]]]:
    """surface -> (top target, top share, n, ranked targets) from training gold only."""
    table: dict[str, Counter] = defaultdict(Counter)
    for k, label in zip(train[key], train["gold"], strict=True):
        table[k][label] += 1
    out = {}
    for k, counts in table.items():
        ranked = [t for t, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
        n = sum(counts.values())
        out[k] = (ranked[0], counts[ranked[0]] / n, n, ranked[:5])
    return out


# --------------------------------------------------------------------------------------------
# S2abEL
# --------------------------------------------------------------------------------------------


def build_s2abel() -> dict:
    src = RAW / "s2abel" / "x"
    papers = {(p := json.loads(line))["arxiv_id"]: p for line in (src / "papers.jsonl").open()}
    cell_type = {(c := json.loads(line))["cell_id"]: c["cell_type"] for line in (src / "cell_type.jsonl").open()}
    links = [json.loads(line) for line in (src / "entity_linking.jsonl").open()]
    cfg = CONFIG["s2abel"]
    rows, gold = [], []
    for item in links:
        cell_id = item["cell_id"]
        arxiv, table_name, r, c = cell_id.split("/")
        paper = papers[arxiv]
        table = paper["tables"][f"{arxiv}/{table_name}"]
        r, c = int(r), int(c)
        mention = clean_cell(table[r][c])
        headers = [clean_cell(h) for h in table[0]]
        topic = paper["topic"]
        split = "test" if topic in cfg["test_topics"] else "dev" if topic in cfg["dev_topics"] else "train"
        rows.append({
            "mention_id": f"s2abel:{cell_id}", "dataset": "s2abel", "doc_id": arxiv, "container_id": f"{arxiv}/{table_name}",
            "split": split, "topic": topic, "row": r, "col": c, "mention": mention, "key": normalize_surface(mention),
            "cons_key": conservative_key(mention), "type_tag": cell_type.get(cell_id, "unknown"),
            "column_header": headers[c] if c < len(headers) else "", "headers": headers,
            "row_values": [clean_cell(v) for v in table[r]], "row_header": clean_cell(table[r][0]),
            "doc_title": paper["title"], "left_context": "", "right_context": "",
        })
        gold.append({"mention_id": f"s2abel:{cell_id}", "gold": NIL if item["pwc_url"] in ("0", 0) else item["pwc_url"]})
    mentions = pd.DataFrame(rows)
    gold_df = pd.DataFrame(gold)

    # KB: Papers-with-Code archive (the live site is shut down); spam rows are kept, not curated.
    methods = pd.read_parquet(RAW / "pwc_archive" / "methods.parquet")
    datasets = pd.read_parquet(RAW / "pwc_archive" / "datasets.parquet")
    kb = pd.concat([
        pd.DataFrame({"entity_id": methods.url, "label": methods.name, "alt": methods.full_name,
                      "description": methods.description.fillna("").str.slice(0, 400), "kind": "method",
                      "popularity": methods.num_papers.fillna(0)}),
        pd.DataFrame({"entity_id": datasets.url, "label": datasets.name, "alt": datasets.full_name.fillna(""),
                      "description": datasets.description.fillna("").str.slice(0, 400), "kind": "dataset",
                      "popularity": datasets.num_papers.fillna(0)}),
    ]).drop_duplicates("entity_id").reset_index(drop=True)
    kb["label"] = kb["label"].fillna("").map(clean_cell)
    kb["alt"] = kb["alt"].fillna("").map(clean_cell)

    merged = mentions.merge(gold_df, on="mention_id")
    train = merged[merged.split == "train"]
    prior = prior_linker(train, "key")
    prior_c = prior_linker(train, "cons_key")
    name_index: dict[str, list[str]] = defaultdict(list)
    for entity_id, label, alt, pop in sorted(zip(kb.entity_id, kb.label, kb.alt, kb.popularity, strict=True), key=lambda x: -x[3]):
        for name in {conservative_key(label), conservative_key(alt)} - {""}:
            name_index[name].append(entity_id)

    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4), min_df=1)
    kb_text = (kb.label + " " + kb.alt).str.lower()
    kb_matrix = vectorizer.fit_transform(kb_text)

    initial, source, margin, cands = [], [], [], []
    queries = vectorizer.transform(mentions.cons_key)
    for i, m in mentions.iterrows():
        ranked: list[str] = []
        if m.key in prior:
            top, share, _, ranked_p = prior[m.key]
            initial.append(top), source.append("train_prior_exact"), margin.append(share)
            ranked += ranked_p
        elif m.cons_key in prior_c:
            top, share, _, ranked_p = prior_c[m.cons_key]
            initial.append(top), source.append("train_prior_conservative"), margin.append(share)
            ranked += ranked_p
        elif m.cons_key in name_index:
            hits = name_index[m.cons_key]
            initial.append(hits[0]), source.append("kb_exact_name"), margin.append(1.0 / len(hits))
            ranked += hits[:3]
        else:
            initial.append(NIL), source.append("default_nil"), margin.append(0.0)
        sims = (queries[i] @ kb_matrix.T).toarray().ravel()
        top = np.argsort(-sims)[:5]
        ranked += [kb.entity_id[j] for j in top if sims[j] >= 0.3]
        seen, final = set(), []
        for e in ranked + [NIL]:
            if e not in seen:
                seen.add(e), final.append(e)
        cands.append(final[:8])
    mentions["initial"] = initial
    mentions["initial_source"] = source
    mentions["initial_margin"] = margin
    mentions["candidates"] = cands
    return _save("s2abel", mentions, gold_df, kb)


# --------------------------------------------------------------------------------------------
# AIDA CoNLL-YAGO (Wikidata mapping), reused from ../general_entity_link_repair
# --------------------------------------------------------------------------------------------

PRIOR_EXP = ROOT.parent / "general_entity_link_repair"


def build_aida() -> dict:
    occ = pd.read_parquet(PRIOR_EXP / "data" / "corpus" / "aida" / "occurrences.parquet")
    docs = pd.read_parquet(PRIOR_EXP / "data" / "corpus" / "aida" / "docs.parquet").set_index("doc_id")
    g = pd.read_parquet(PRIOR_EXP / "data" / "gold" / "aida" / "gold.parquet")
    text = docs.text.to_dict()
    title = docs.title.to_dict()
    rows = []
    for o in occ.itertuples():
        t = text[o.doc_id]
        rows.append({
            "mention_id": o.occ_id, "dataset": "aida", "doc_id": o.doc_id, "container_id": o.doc_id, "split": {"heldout": "test"}.get(o.split, o.split),
            "topic": "", "row": int(o.start), "col": int(o.end), "mention": o.mention, "key": normalize_surface(o.mention),
            "cons_key": normalize_surface(o.mention), "type_tag": o.ner_tag, "column_header": "", "headers": [],
            "row_values": [], "row_header": "", "doc_title": title[o.doc_id],
            "left_context": t[max(0, o.start - 240):o.start], "right_context": t[o.end:o.end + 240],
        })
    mentions = pd.DataFrame(rows)
    # Gold: QID, or NIL when YAGO had no entity. A Wikipedia title that could not be mapped to a
    # QID is *untrustworthy* gold and is excluded from scoring (flagged, not guessed).
    gold_rows = []
    for r in g.itertuples():
        qids = list(r.gold_qids)
        if qids:
            gold_rows.append({"mention_id": r.occ_id, "gold": qids[0], "gold_trust": "linked"})
        elif r.gold_raw:
            gold_rows.append({"mention_id": r.occ_id, "gold": "UNMAPPED", "gold_trust": "unmapped_title"})
        else:
            gold_rows.append({"mention_id": r.occ_id, "gold": NIL, "gold_trust": "nil"})
    gold_df = pd.DataFrame(gold_rows)
    merged = mentions.merge(gold_df, on="mention_id")
    train = merged[(merged.split == "train") & (merged.gold != "UNMAPPED")]
    prior = prior_linker(train, "key")
    initial, source, margin, cands = [], [], [], []
    for m in mentions.itertuples():
        if m.key in prior:
            top, share, _, ranked = prior[m.key]
            initial.append(top), source.append("train_prior_exact"), margin.append(share), cands.append(ranked + ([NIL] if NIL not in ranked else []))
        else:
            initial.append(NIL), source.append("default_nil"), margin.append(0.0), cands.append([NIL])
    mentions["initial"], mentions["initial_source"], mentions["initial_margin"], mentions["candidates"] = initial, source, margin, cands
    ids = sorted({c for cs in cands for c in cs if c != NIL})
    kb = pd.DataFrame({"entity_id": ids})  # labels/descriptions are filled lazily from Wikidata (kb_aida.py)
    return _save("aida", mentions, gold_df, kb)


# --------------------------------------------------------------------------------------------
# ZELDA test sets (Milich & Akbik, EACL 2023): CWEB (ClueWeb pages, links from the automatic
# FACC1 annotation, sampled by Guo & Barbosa 2018) and WNED-WIKI (Wikipedia hyperlinks)
# --------------------------------------------------------------------------------------------

ZELDA = RAW / "zelda" / "x" / "zelda"
ZELDA_SETS = {"cweb": "test_cweb", "wnedwiki": "test_wned-wiki"}


def _zelda_prior() -> dict[str, tuple[str, float, int, list[str]]]:
    """surface -> ranked Wikipedia ids from ZELDA train (Wikipedia hyperlinks; no test documents)."""
    cache = CACHE / "zelda_prior.json"
    if cache.exists():
        return {k: tuple(v) for k, v in json.loads(cache.read_text()).items()}
    table: dict[str, Counter] = defaultdict(Counter)
    with (ZELDA / "train_data" / "zelda_train.jsonl").open() as handle:
        for line in handle:
            d = json.loads(line)
            for (s, e), wid in zip(d["index"], d["wikipedia_ids"], strict=True):
                table[normalize_surface(d["text"][s:e])][f"W{wid}"] += 1
    out = {}
    for k, counts in table.items():
        ranked = [t for t, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
        n = sum(counts.values())
        out[k] = (ranked[0], counts[ranked[0]] / n, n, ranked[:7])
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out))
    return out


def build_zelda(ds: str) -> dict:
    docs = [json.loads(line) for line in (ZELDA / "test_data" / "jsonl" / f"{ZELDA_SETS[ds]}.jsonl").open()]
    dev_share = CONFIG["zelda"]["dev_share"]
    rows, gold = [], []
    for d in docs:
        # Label-blind document split: hash of the document id only.
        split = "dev" if int(stable_hash(["zelda-split", ds, d["id"]]), 16) % 1000 < dev_share * 1000 else "test"
        text = d["text"]
        title = d["id"].replace("_", " ") if ds == "wnedwiki" else text.split("\n", 1)[0][:120]
        for n, ((s, e), wid) in enumerate(zip(d["index"], d["wikipedia_ids"], strict=True)):
            mid = f"{ds}:{d['id']}:{n}"
            rows.append({
                "mention_id": mid, "dataset": ds, "doc_id": d["id"], "container_id": d["id"], "split": split, "topic": "",
                "row": int(s), "col": int(e), "mention": text[s:e], "key": normalize_surface(text[s:e]),
                "cons_key": normalize_surface(text[s:e]), "type_tag": "mention", "column_header": "", "headers": [],
                "row_values": [], "row_header": "", "doc_title": title,
                "left_context": " ".join(text[max(0, s - 240):s].split()), "right_context": " ".join(text[e:e + 240].split()),
            })
            gold.append({"mention_id": mid, "gold": f"W{wid}", "gold_trust": "linked"})
    mentions = pd.DataFrame(rows)
    prior = _zelda_prior()
    initial, source, margin, cands = [], [], [], []
    for key in mentions.key:
        if key in prior:
            top, share, _, ranked = prior[key]
            initial.append(top), source.append("train_prior_exact"), margin.append(share), cands.append(list(ranked) + [NIL])
        else:
            initial.append(NIL), source.append("default_nil"), margin.append(0.0), cands.append([NIL])
    mentions["initial"], mentions["initial_source"], mentions["initial_margin"], mentions["candidates"] = initial, source, margin, cands
    # KB: ZELDA's entity inventory (Wikipedia id, title, first-sentence description).
    kb_rows = []
    with (ZELDA / "other" / "entity_descriptions.jsonl").open() as handle:
        for line in handle:
            e = json.loads(line)
            kb_rows.append({"entity_id": f"W{e['wikipedia_id']}", "label": e["wikipedia_title"].replace("_", " "),
                            "description": (e.get("description") or "")[:300]})
    kb = pd.DataFrame(kb_rows).drop_duplicates("entity_id")
    return _save(ds, mentions, pd.DataFrame(gold), kb)


def _save(ds: str, mentions: pd.DataFrame, gold: pd.DataFrame, kb: pd.DataFrame) -> dict:
    (CORPUS / ds).mkdir(parents=True, exist_ok=True)
    (GOLD / ds).mkdir(parents=True, exist_ok=True)
    mentions.to_parquet(CORPUS / ds / "mentions.parquet", index=False)
    kb.to_parquet(CORPUS / ds / "kb.parquet", index=False)
    gold.to_parquet(GOLD / ds / "gold.parquet", index=False)
    summary = {"dataset": ds, "mentions": len(mentions), "splits": mentions.split.value_counts().to_dict(),
               "initial_source": mentions.groupby("split").initial_source.value_counts().unstack(fill_value=0).to_dict(orient="index"),
               "kb_entities": len(kb)}
    write_json(CORPUS / ds / "build_summary.json", summary)
    return summary


if __name__ == "__main__":
    for name in sys.argv[1:]:
        builder = {"s2abel": build_s2abel, "aida": build_aida}.get(name) or (lambda name=name: build_zelda(name))
        print(json.dumps(builder(), indent=1, default=str))
