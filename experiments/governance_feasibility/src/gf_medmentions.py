"""MedMentions (Mohan & Li, AKBC 2019) -> the shared mention schema, plus a frozen prior linker.

Source: github.com/chanzuckerberg/MedMentions at commit 14578232 (CC0). Downloads are untrusted
text and are only parsed (run with `python -I`). Two annotation versions of the same abstracts:
- st21pv: 21 semantic types, 18 preferred vocabularies (the version used for EL benchmarks);
- full: every UMLS 2017AA concept the annotators linked.
They are one team's annotations under two policies, not independent references.

The "model" is the same context-free prior linker the earlier studies used for their weak-linker
runs: normalised surface -> the most frequent st21pv CUI in the TRAIN split; an unseen surface gets
NIL (a missed link). No strong biomedical linker (SapBERT, SciSpacy) was run: they need UMLS-derived
indexes we do not have locally, and the UMLS itself is licence-restricted.

Run: python -I src/gf_medmentions.py   -> data/derived/medmentions.parquet, outputs/medmentions_build.json
"""

from __future__ import annotations

import gzip
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import DERIVED, NIL, OUT, RAW, norm, write_json

SRC = RAW / "medmentions"


def parse(path) -> list[dict]:
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 6:
                pmid, start, end, text, types, cui = parts
                rows.append({"pmid": pmid, "start": int(start), "end": int(end), "mention": text, "types": types,
                             "cui": cui.removeprefix("UMLS:")})
    return rows


def titles(path) -> dict[str, str]:
    out = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if "|t|" in line[:20]:
                pmid, _, title = line.rstrip("\n").split("|", 2)
                out[pmid] = title
    return out


def build() -> pd.DataFrame:
    split_of = {}
    for name, split in (("trng", "train"), ("dev", "dev"), ("test", "test")):
        for pmid in (SRC / f"full_data_corpus_pubtator_pmids_{name}.txt").read_text().split():
            split_of[pmid] = split
    st = pd.DataFrame(parse(SRC / "st21pv_data_corpus_pubtator.txt.gz"))
    full = pd.DataFrame(parse(SRC / "full_data_corpus_pubtator.txt.gz"))
    full_cui = {(r.pmid, r.start, r.end): r.cui for r in full.itertuples()}
    title = titles(SRC / "st21pv_data_corpus_pubtator.txt.gz")
    st["split"] = st.pmid.map(split_of)
    st["key"] = st.mention.map(norm)
    st["doc_id"] = "pmid:" + st.pmid
    st["mention_id"] = "mm:" + st.pmid + ":" + st.start.astype(str) + "-" + st.end.astype(str)
    st["full_cui"] = [full_cui.get((r.pmid, r.start, r.end)) for r in st.itertuples()]
    st["doc_title"] = st.pmid.map(title)
    # Frozen prior linker, fitted on train only.
    counts: dict[str, Counter] = defaultdict(Counter)
    for k, c in zip(st[st.split == "train"].key, st[st.split == "train"].cui, strict=True):
        counts[k][c] += 1
    prior = {k: min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0] for k, c in counts.items()}
    st["initial"] = st.key.map(prior).fillna(NIL)
    st["train_cuis_for_key"] = st.key.map(lambda k: sorted(counts.get(k, {})))
    # Spans annotated in the full version but dropped by the st21pv policy (link-scope difference).
    st_spans = set(zip(st.pmid, st.start, st.end, strict=True))
    full["split"] = full.pmid.map(split_of)
    dropped = full[[(p, s, e) not in st_spans for p, s, e in zip(full.pmid, full.start, full.end, strict=True)]]
    write_json(OUT / "medmentions_build.json", {
        "source_commit": "14578232bb6cdf290fea9dd7fee60a3e01ee6fd5",
        "st21pv_mentions": {s: int((st.split == s).sum()) for s in ("train", "dev", "test")},
        "full_mentions": {s: int((full.split == s).sum()) for s in ("train", "dev", "test")},
        "full_spans_dropped_by_st21pv": {s: int((dropped.split == s).sum()) for s in ("train", "dev", "test")},
        "st21pv_spans_with_a_different_full_cui": {s: int(((st.split == s) & st.full_cui.notna() & (st.full_cui != st.cui)).sum())
                                                   for s in ("train", "dev", "test")},
        "st21pv_spans_absent_from_full": int(st.full_cui.isna().sum()),
        "prior_linker": "normalised surface -> most frequent train st21pv CUI; unseen -> NIL",
        "prior_linker_accuracy": {s: round(float((st[st.split == s].initial == st[st.split == s].cui).mean()), 4) for s in ("dev", "test")},
    })
    DERIVED.mkdir(parents=True, exist_ok=True)
    st.drop(columns=["pmid"]).to_parquet(DERIVED / "medmentions.parquet", index=False)
    return st


if __name__ == "__main__":
    frame = build()
    print(frame.groupby("split").size().to_dict())
    print((OUT / "medmentions_build.json").read_text())
