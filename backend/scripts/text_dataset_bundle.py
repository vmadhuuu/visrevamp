"""Stage 1 of the text-dataset pipeline: a downloaded corpus -> one generic bundle.

The bundle is the data contract every later stage reads; only this file knows dataset formats.

    {"dataset":   {id, name, modality, task, split, status, status_note, document_source, license_note,
                   source: {url, file, sha256}, references: {source: {label, description}},
                   annotator_panel: {size, description} | null},
     "documents": [{id, title, text, features: {name: value}}],
     "mentions":  [{id, document_id, start, end, surface,
                    references: {source: label},          # optional human references (may be {})
                    panel: {size, marked_by, disagreement, votes: [{label, annotators, surface, start, end}]} | null}]}

Labels are {"kind": "entity", "title": <Wikipedia title>} or {"kind": "nil"}: exactly what the
dataset says. Wikidata ids are resolved in stage 2 (link_text_dataset.py), never guessed here.

Adapters:
- msnbc: one reference (Cucerzan 2007, as distributed with ReFinED's evaluation data).
- reddit_el: three anonymous annotators (Botzer et al., Zenodo 3970806). Annotations come in
  agreement tiers (gold 3/3, silver 2/3, bronze 1/3) without annotator ids, so each mention keeps
  per-label vote counts; overlapping spans in a document are aligned into one mention, and the
  split is classified as entity / boundary / detection / mixed. The 2-of-3 label (the dataset's
  gold + silver definition) is exposed as the reference "annotator-majority"; mentions without one have
  no reference label.

Run on downloaded data in isolated mode (stdlib only):
    backend/.venv/bin/python -I backend/scripts/text_dataset_bundle.py msnbc <data dir>
    backend/.venv/bin/python -I backend/scripts/text_dataset_bundle.py reddit_el <data dir>
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entity(title: str | None) -> dict:
    title = (title or "").replace("_", " ").strip()
    return {"kind": "entity", "title": title} if title else {"kind": "nil"}


# ---- MSNBC: one reference ------------------------------------------------------------------------

def msnbc(root: Path) -> dict:
    path = root / "msnbc_parsed.json"
    documents, mentions, repaired, dropped = [], [], 0, 0
    for line in path.read_text(encoding="utf-8").splitlines():
        doc = json.loads(line)
        doc_id = f"msnbc:{doc['doc_title']}"
        text = doc["text"]
        documents.append({"id": doc_id, "title": text.split("\n", 1)[0].strip(), "text": text, "features": {}})
        spans = []
        for m in doc["mentions"]:
            start, end = m["start"], m["start"] + m["length"]
            if text[start:end] != m["text"]:  # a few offsets are shifted: take the nearest exact match
                found = [i.start() for i in re.finditer(re.escape(m["text"]), text)]
                if not found:
                    dropped += 1
                    continue
                start = min(found, key=lambda i: abs(i - start))
                end, repaired = start + len(m["text"]), repaired + 1
            spans.append((start, end, m["text"], m["wiki_name"]))
        for index, (start, end, surface, title) in enumerate(sorted(spans)):
            mentions.append({"id": f"{doc_id}:{index}", "document_id": doc_id, "start": start, "end": end,
                             "surface": surface, "references": {"msnbc": entity(title)}, "panel": None})
    print({"documents": len(documents), "mentions": len(mentions), "offsets_repaired": repaired, "dropped": dropped})
    return {
        "dataset": {
            "id": "msnbc", "name": "MSNBC", "modality": "text", "task": "entity linking in news text",
            "split": "test", "status": "prototype",
            "status_note": "All 20 documents; AI links on the dataset's mention spans. One human reference.",
            "document_source": "MSNBC news article; one row per mention",
            "license_note": "MSNBC news articles (Cucerzan, 2007) via ReFinED's public evaluation copy; copyrighted "
                            "news text for research use: keep this repository private.",
            "source": {"url": "https://s3.amazonaws.com/refined.public/2022_oct/datasets/msnbc_parsed.json",
                       "file": path.name, "sha256": sha256(path)},
            "references": {"msnbc": {"label": "MSNBC gold", "description": "MSNBC gold annotation (Cucerzan, 2007): one human reference"}},
            "annotator_panel": None,
        },
        "documents": documents, "mentions": mentions}


# ---- Reddit EL: three anonymous annotators -------------------------------------------------------

TIERS = {"gold": 3, "silver": 2, "bronze": 1}
COMMENT_START = re.compile(r"(?:^|\n)(?=[0-9a-z]+\tt[13]_[0-9a-z]+\t[0-9a-z]+\t[^\t\n]+\t)")


def _comments(path: Path) -> dict[str, dict]:
    """comments.tsv keeps raw newlines inside bodies (readme): split on record starts, not lines."""
    out = {}
    for record in COMMENT_START.split(path.read_text(encoding="utf-8")):
        if not record.strip():
            continue
        rid, parent, link, subreddit, body = record.split("\t", 4)
        out[rid] = {"parent": parent, "link": link, "subreddit": subreddit, "body": body}
    return out


def _clusters(rows: list[dict]) -> list[list[dict]]:
    """Overlapping spans in one document form one mention (transitively)."""
    rows = sorted(rows, key=lambda r: (r["start"], -r["end"]))
    groups: list[list[dict]] = []
    end = -1
    for row in rows:
        if groups and row["start"] < end:
            groups[-1].append(row)
            end = max(end, row["end"])
        else:
            groups.append([row])
            end = row["end"]
    return groups


def _panel(group: list[dict], size: int) -> tuple[dict, dict]:
    """(panel, the canonical span): the span most annotators marked, then the longer one."""
    votes = sorted(({"label": entity(r["title"]), "annotators": r["annotators"], "surface": r["surface"],
                     "start": r["start"], "end": r["end"]} for r in group),
                   key=lambda v: (-v["annotators"], v["start"], -(v["end"] - v["start"])))
    per_span = Counter()
    for v in votes:
        per_span[(v["start"], v["end"])] += v["annotators"]
    span = max(per_span, key=lambda s: (per_span[s], s[1] - s[0], -s[0]))
    marked = min(size, sum(v["annotators"] for v in votes))  # an upper bound if one annotator nested spans
    kinds = set()
    if len(per_span) > 1:
        kinds.add("boundary")
    if len({v["label"]["title"] if v["label"]["kind"] == "entity" else "" for v in votes}) > 1:
        kinds.add("entity")
    if marked < size:
        kinds.add("detection")
    disagreement = "none" if not kinds else kinds.pop() if len(kinds) == 1 else "mixed"
    return {"size": size, "marked_by": marked, "disagreement": disagreement, "votes": votes}, {"start": span[0], "end": span[1]}


def reddit_el(root: Path) -> dict:
    raw = root / "raw"
    posts = {}
    with (raw / "posts.tsv").open(encoding="utf-8", newline="") as handle:
        for rid, subreddit, title in csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            posts[rid] = {"subreddit": subreddit, "title": title}
    comments = _comments(raw / "comments.tsv")
    texts = {("post", rid): p["title"] for rid, p in posts.items()} | {("comment", rid): c["body"] for rid, c in comments.items()}
    by_doc: dict[tuple[str, str], list[dict]] = {}
    mismatched = Counter()
    for kind in ("post", "comment"):
        for tier, annotators in TIERS.items():
            with (raw / f"{tier}_{kind}_annotations.tsv").open(encoding="utf-8", newline="") as handle:
                for rid, _subreddit, surface, title, start, end, _token in csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
                    start, end, text = int(start), int(end), texts.get((kind, rid))
                    if text is None or text[start:end] != surface:
                        mismatched[f"{kind}:{tier}"] += 1
                        continue
                    by_doc.setdefault((kind, rid), []).append(
                        {"surface": surface, "title": title, "start": start, "end": end, "annotators": annotators})
    documents, mentions, splits = [], [], Counter()
    for (kind, rid), text in sorted(texts.items()):
        thread = rid if kind == "post" else comments[rid]["link"]
        subreddit = posts[rid]["subreddit"] if kind == "post" else comments[rid]["subreddit"]
        doc_id = f"reddit:{kind}:{rid}"
        documents.append({"id": doc_id, "title": posts.get(thread, {}).get("title", "") or f"thread {thread}", "text": text,
                          "features": {"subreddit": subreddit, "kind": kind, "thread": thread}})
        for index, group in enumerate(_clusters(by_doc.get((kind, rid), []))):
            panel, span = _panel(group, 3)
            splits[panel["disagreement"]] += 1
            top = panel["votes"][0]
            majority = top["label"] if top["annotators"] >= 2 else None
            mentions.append({"id": f"{doc_id}:{index}", "document_id": doc_id, **span, "surface": text[span["start"]:span["end"]],
                             "references": {"annotator-majority": majority} if majority else {}, "panel": panel})
    print({"documents": len(documents), "mentions": len(mentions), "annotation_rows_offset_mismatch": dict(mismatched),
           "splits": dict(splits)})
    return {
        "dataset": {
            "id": "reddit-el", "name": "Reddit Entity Linking", "modality": "text", "task": "entity linking in social media text",
            "split": "all", "status": "prototype",
            "status_note": "619 posts and their comments; AI links on the union of the annotators' spans. Three anonymous "
                           "annotators per text: counts per label, not who chose what.",
            "document_source": "Reddit post or comment; one row per mention",
            "license_note": "Reddit Entity Linking (Botzer, Ding and Weninger), Zenodo record 3970806, CC BY 4.0.",
            "source": {"url": "https://zenodo.org/records/3970806", "file": "reddit_el.zip", "sha256": sha256(root / "reddit_el.zip")},
            "references": {"annotator-majority": {"label": "Annotator majority (2 of 3)",
                                          "description": "The label at least 2 of the 3 annotators chose (the dataset's gold + silver tiers)"}},
            "annotator_panel": {"size": 3, "description": "Three anonymous annotators per text; tiers gold (3 of 3), silver (2 of 3), bronze (1 of 3)"},
        },
        "documents": documents, "mentions": mentions}


ADAPTERS = {"msnbc": msnbc, "reddit_el": reddit_el}

if __name__ == "__main__":
    name, root = sys.argv[1], Path(sys.argv[2]).resolve()
    bundle = ADAPTERS[name](root)
    (root / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", root / "bundle.json")
