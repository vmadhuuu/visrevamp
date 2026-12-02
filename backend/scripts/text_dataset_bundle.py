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
- mewsli9_en: Mewsli-9's English WikiNews (Botha et al., EMNLP 2020). Its mentions are the article
  authors' own links to Wikipedia, each with a Wikidata id (the reference "mewsli", evaluation gold).
  The text comes from the pinned 2019-01-01 dump, checked against Mewsli's published md5, cleaned
  here with the standard library (Mewsli's patched WikiExtractor is not run), so it reads the same
  but is not byte-identical; each Mewsli mention is paired with our link of the same anchor and
  target, in order, and an unpaired one is counted and dropped. A label-blind subset of articles.

Run on downloaded data in isolated mode (stdlib only):
    backend/.venv/bin/python -I backend/scripts/text_dataset_bundle.py msnbc <data dir>
    backend/.venv/bin/python -I backend/scripts/text_dataset_bundle.py reddit_el <data dir>
    backend/.venv/bin/python -I backend/scripts/text_dataset_bundle.py mewsli9_en <data dir>
"""

from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import sys
import urllib.parse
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


# ---- Mewsli-9, English: WikiNews articles and their authors' links to Wikipedia --------------------

MEWSLI_DOCUMENTS = 3000  # a label-blind subset: the articles whose sha256(docid) sorts first
MEWSLI_DUMP = "enwikinews-20190101-pages-articles.xml.bz2"
MEWSLI_DUMP_MD5 = "60f05eeb668a6c5f663c4c193df78811"  # mewsli-9/dump_checksums.txt
MEWSLI_ENDS = re.compile(r"^=+\s*(sources?|external links?|related news|references|see also|related articles?)\s*=+\s*$",
                         re.IGNORECASE | re.MULTILINE)
MEWSLI_DROP_TAGS = re.compile(r"<(ref|gallery|math|timeline|imagemap|source|syntaxhighlight|score|dynamicpagelist|inputbox)\b[^>]*?"
                              r"(?:/>|>.*?</\1\s*>)", re.IGNORECASE | re.DOTALL)
MEWSLI_TOKEN = re.compile(r"\[\[([^\[\]]*)\]\]|\[(?:https?:)?//[^\s\]]+(?:\s+([^\]]*))?\]|'{2,}")
MEWSLI_LANG_LINK = re.compile(r"^:?[a-z]{2,3}(?:-[a-z]+)?:")


def _wiki_title(title: str) -> str:
    title = urllib.parse.unquote(title).replace("_", " ").strip()
    return title[:1].upper() + title[1:]


def _drop_bracketed(text: str, opener: str, closer: str, keep) -> str:
    """Remove every opener..closer block (nested) that `keep` rejects; the scan respects nesting."""
    out, i = [], 0
    while True:
        j = text.find(opener, i)
        if j < 0:
            out.append(text[i:])
            return "".join(out)
        depth, k = 0, j
        while k < len(text):
            if text.startswith(opener, k):
                depth, k = depth + 1, k + len(opener)
            elif text.startswith(closer, k):
                depth, k = depth - 1, k + len(closer)
                if depth == 0:
                    break
            else:
                k += 1
        block = text[j:k]
        out.append(text[i:j] + (block if keep(block) else ""))
        i = k


def _template(match: re.Match) -> str:
    """{{w|Target|anchor}} becomes a Wikipedia link; {{date|...}} its date; every other template is dropped."""
    parts = [p.strip() for p in match.group(1).split("|")]
    name = parts[0].lower().replace("_", " ")
    positional = [p for p in parts[1:] if not re.match(r"^[a-z_ ]+=", p)]
    if name == "w" and positional:
        return f"[[w:{positional[0]}|{positional[1] if len(positional) > 1 else positional[0]}]]"
    if name == "date" and positional:
        return positional[0]
    return ""


def _date(wikitext: str) -> str:
    found = re.search(r"\{\{\s*(?:date\s*\|\s*([^}|]+)|byline\s*\|[^}]*?date\s*=\s*([^}|]+))", wikitext, re.IGNORECASE)
    return (found.group(1) or found.group(2)).strip() if found else ""


def wikinews_text(wikitext: str) -> tuple[str, list[dict]]:
    """Plain article text and its links [{start, end, target}] from WikiNews wikitext (stdlib only).

    Our own cleaner, not Mewsli's patched WikiExtractor: the text reads the same but is not byte-identical."""
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.DOTALL)
    text = MEWSLI_DROP_TAGS.sub("", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?[a-zA-Z][^>]*>", "", text)
    end = MEWSLI_ENDS.search(text)
    text = text[:end.start()] if end else text
    for _ in range(8):  # templates, innermost first
        text, n = re.subn(r"\{\{([^{}]*)\}\}", _template, text)
        if not n:
            break
    text = re.sub(r"\{\{|\}\}", "", text)
    text = _drop_bracketed(text, "{|", "|}", lambda block: False)  # tables
    text = _drop_bracketed(text, "[[", "]]", lambda block: not re.match(
        r"\[\[\s*(file|image|media|category)\s*:", block, re.IGNORECASE)
        and not MEWSLI_LANG_LINK.match(block[2:].lstrip()) or block[2:].lstrip().lower().startswith(("w:", ":w:")))
    text = re.sub(r"__[A-Z]+__", "", text)
    lines = []
    for line in text.replace("\r", "").split("\n"):
        line = re.sub(r"^=+\s*(.*?)\s*=+\s*$", r"\1", line)
        line = re.sub(r"^[*#:;]+\s*", "", line)
        line = re.sub(r"[ \t\u00a0]+", " ", line).strip()
        lines.append("" if re.fullmatch(r"-{4,}|\|\}|\]\]", line) else line)  # rules, stray table or link ends
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    out, links, at = [], [], 0
    size = 0

    def emit(piece: str) -> None:
        nonlocal size
        piece = html.unescape(piece).replace(" ", " ")
        out.append(piece)
        size += len(piece)

    for token in MEWSLI_TOKEN.finditer(text):
        emit(text[at:token.start()])
        at = token.end()
        if token.group(0).startswith("'"):
            continue
        if token.group(0).startswith("[["):
            target, _, anchor = token.group(1).partition("|")
            target = target.strip().lstrip(":")
            anchor = anchor.strip() or re.sub(r"^(?:w|wikipedia)\s*:\s*", "", target, flags=re.IGNORECASE)
            anchor = re.sub(r"'{2,}", "", anchor)
            start = size
            emit(anchor)
            wiki = re.match(r"^(?:w|wikipedia)\s*:\s*(.+)$", target, re.IGNORECASE)
            if wiki and size > start:
                links.append({"start": start, "end": size, "target": _wiki_title(wiki.group(1).split("#", 1)[0])})
        else:
            emit(token.group(2) or "")
    emit(text[at:])
    return "".join(out), links


def mewsli9_en(root: Path, docids: set[str] | None = None) -> dict:
    """The label-blind hashed subset by default; `docids` (Mewsli doc ids such as "en-106602") instead extracts exactly
    those articles from the same pinned dump with the same cleaner and alignment (a predeclared population)."""
    import bz2
    import xml.etree.ElementTree as ET

    csv.field_size_limit(10**9)
    dump = root / "download" / MEWSLI_DUMP
    if hashlib.md5(dump.read_bytes()).hexdigest() != MEWSLI_DUMP_MD5:
        raise SystemExit(f"{dump.name} does not match Mewsli-9's published checksum")
    with (root / "dataset" / "en" / "docs.tsv").open(encoding="utf-8", newline="") as handle:
        docs = {row["curid"]: row for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)}
    if docids is None:
        chosen = set(sorted(docs, key=lambda c: hashlib.sha256(docs[c]["docid"].encode()).hexdigest())[:MEWSLI_DOCUMENTS])
    else:
        chosen = {c for c, row in docs.items() if row["docid"] in docids}
        if len(chosen) != len(docids):
            raise SystemExit(f"doc ids not in Mewsli-9 English: {sorted(docids - {docs[c]['docid'] for c in chosen})}")
    by_doc: dict[str, list[dict]] = {}
    with (root / "dataset" / "en" / "mentions.tsv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            by_doc.setdefault(row["docid"], []).append(row)
    ns = "{http://www.mediawiki.org/xml/export-0.10/}"
    documents, mentions, counts = [], [], Counter()
    for _event, page in ET.iterparse(bz2.open(dump), events=("end",)):
        if page.tag != ns + "page":
            continue
        curid = page.findtext(ns + "id")
        if curid in chosen:
            revision = page.find(ns + "revision")
            doc = docs[curid]
            if revision.findtext(ns + "id") != doc["revid"]:
                counts["revision_mismatch"] += 1
            else:
                wikitext = revision.findtext(ns + "text") or ""
                text, links = wikinews_text(wikitext)
                doc_id = f"mewsli:{doc['docid']}"
                date = _date(wikitext)
                year = re.search(r"\b(19|20)\d\d\b", date)
                documents.append({"id": doc_id, "title": doc["title"], "text": text,
                                  "features": {"year": year.group(0)} if year else {}})
                # Mewsli's mentions are the authors' links: pair each with ours by (anchor, target), in order.
                ours: dict[tuple[str, str], list[dict]] = {}
                for link in links:
                    ours.setdefault((text[link["start"]:link["end"]], link["target"].lower()), []).append(link)
                spans = []
                for row in sorted(by_doc.get(doc["docid"], []), key=lambda r: int(r["position"])):
                    target = _wiki_title(row["url"].rsplit("/wiki/", 1)[-1].split("#", 1)[0])
                    found = ours.get((html.unescape(row["mention"]), target.lower()))
                    if not found:
                        counts["mentions_unaligned"] += 1
                        continue
                    link = found.pop(0)
                    spans.append((link["start"], link["end"], target, row["qid"]))
                for index, (start, end, target, qid) in enumerate(sorted(spans)):
                    mentions.append({"id": f"{doc_id}:{index}", "document_id": doc_id, "start": start, "end": end,
                                     "surface": text[start:end],
                                     "references": {"mewsli": {"kind": "entity", "title": target, "qid": qid}}, "panel": None})
                counts["mentions_aligned"] += len(spans)
        page.clear()
    documents.sort(key=lambda d: d["id"])
    mentions.sort(key=lambda m: m["id"])
    print({"documents": len(documents), "mentions": len(mentions), **counts})
    return {
        "dataset": {
            "id": "mewsli9-en", "name": "Mewsli-9 · English WikiNews", "modality": "text",
            "task": "entity linking in news text", "split": "subset", "status": "prototype",
            "status_note": f"{len(documents)} of Mewsli-9's 12,679 English WikiNews articles ("
                           + ("a label-blind subset by hashed article id" if docids is None else "an explicit, predeclared article list")
                           + "); AI links on the authors' own link spans. Article text re-extracted from the "
                           "pinned 2019-01-01 dump by this repository's cleaner (reads the same, not byte-identical).",
            "document_source": "WikiNews article; one row per linked mention",
            "license_note": "Mewsli-9 (Botha, Shan and Gillick, EMNLP 2020; Google Research): mention index from "
                            "storage.googleapis.com/gresearch/mewsli. Article text: English WikiNews 2019-01-01 dump "
                            "(archive.org), CC BY 2.5 (articles before 25 September 2005 are public domain); attribute "
                            "WikiNews and link the article.",
            "source": {"url": "https://github.com/google-research/google-research/tree/master/dense_representations_for_entity_retrieval/mel",
                       "file": f"mewsli-9.zip + {MEWSLI_DUMP}", "sha256": sha256(root / "download" / "mewsli-9.zip")},
            "references": {"mewsli": {"label": "Mewsli-9 links",
                                      "description": "The WikiNews authors' own links to Wikipedia, resolved to Wikidata by Mewsli-9"}},
            "annotator_panel": None,
        },
        "documents": documents, "mentions": mentions}


ADAPTERS = {"msnbc": msnbc, "reddit_el": reddit_el, "mewsli9_en": mewsli9_en}

if __name__ == "__main__":
    # optional, mewsli9_en only: --docids FILE (one Mewsli doc id per line) --out DIR (default: the data dir)
    args = sys.argv[1:]
    name, root = args[0], Path(args[1]).resolve()
    out = Path(args[args.index("--out") + 1]).resolve() if "--out" in args else root
    if "--docids" in args:
        wanted = {line.strip() for line in Path(args[args.index("--docids") + 1]).read_text().splitlines() if line.strip()}
        bundle = ADAPTERS[name](root, docids=wanted)
    else:
        bundle = ADAPTERS[name](root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "bundle.json").write_text(json.dumps(bundle, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", out / "bundle.json")
