"""Frozen initial (imperfect) entity links. Agent-side: never reads gold.

  rel     AIDA: REL (Radboud Entity Linker, public API https://rel.cs.ru.nl/api, default
          wiki-2019 models) in entity-disambiguation mode on the dataset's mention spans.
          Wikipedia titles are mapped to QIDs through live enwiki pageprops (redirects followed).
  lookup  Tables (and AIDA as a secondary corpus): context-free reconciliation, the top
          Wikidata wbsearchentities hit for the cell text, NIL when there is no hit.

Output: data/corpus/<ds>/initial_links_<linker>.parquet (occ_id, initial_qid, linker, raw).
Usage: python -I src/initial_links.py {rel|lookup} <ds> <occ_ids_file|all-heldout|all-dev>
"""

from __future__ import annotations

import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, CORPUS, USER_AGENT, Wikidata, assert_no_gold_path, stable_hash  # noqa: E402

REL_URL = "https://rel.cs.ru.nl/api"


def _rel_document(client: httpx.Client, text: str, spans: list[list[int]]) -> list:
    key = stable_hash([REL_URL, text, spans], 24)
    path = CACHE / "rel" / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(5):
        try:
            response = client.post(REL_URL, json={"text": text, "spans": spans}, timeout=180)
            response.raise_for_status()
            data = response.json()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data))
            return data
        except (httpx.HTTPError, json.JSONDecodeError):
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("REL request failed")


def titles_to_qids(wd: Wikidata, titles: list[str]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    titles = sorted(set(titles))
    for start in range(0, len(titles), 50):
        batch = titles[start:start + 50]
        data = wd._get({"action": "query", "titles": "|".join(t.replace("_", " ") for t in batch), "redirects": 1, "prop": "pageprops", "ppprop": "wikibase_item"},
                       url="https://en.wikipedia.org/w/api.php")
        query = data.get("query") or {}
        alias = {n["from"]: n["to"] for n in query.get("normalized", [])}
        redirects = {r["from"]: r["to"] for r in query.get("redirects", [])}
        resolved = {p.get("title"): (p.get("pageprops") or {}).get("wikibase_item") for p in query.get("pages", {}).values()}
        for title in batch:
            name = alias.get(title.replace("_", " "), title.replace("_", " "))
            out[title] = resolved.get(redirects.get(name, name))
    return out


def rel_links(occ: pd.DataFrame) -> pd.DataFrame:
    docs_path = CORPUS / "aida" / "docs.parquet"
    assert_no_gold_path(docs_path)
    docs = pd.read_parquet(docs_path).set_index("doc_id")
    from concurrent.futures import ThreadPoolExecutor

    client = httpx.Client(headers={"User-Agent": USER_AGENT})
    # REL links every given span of a document in one request; all spans of a sampled document are
    # sent so its context is identical to a full-corpus run.
    all_occ_path = CORPUS / "aida" / "occurrences.parquet"
    all_occ = pd.read_parquet(all_occ_path, columns=["occ_id", "doc_id", "start", "end"])
    doc_spans = {d: g for d, g in all_occ[all_occ.doc_id.isin(set(occ.doc_id))].groupby("doc_id")}

    def link_doc(doc_id: str) -> dict:
        g = doc_spans[doc_id]
        spans = [[int(s), int(e - s)] for s, e in zip(g.start, g.end, strict=True)]
        result = _rel_document(client, docs.loc[doc_id, "text"], spans)
        print("REL", doc_id, flush=True)
        return {(r[0], r[1]): r for r in result}

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(doc_spans, pool.map(link_doc, list(doc_spans)), strict=True))
    rows = []
    for o in occ.itertuples():
        hit = results[o.doc_id].get((int(o.start), int(o.end - o.start)))
        rows.append({"occ_id": o.occ_id, "rel_title": hit[3] if hit else None, "rel_ed_score": hit[4] if hit else None})
    frame = pd.DataFrame(rows)
    wd = Wikidata()
    mapping = titles_to_qids(wd, [t for t in frame.rel_title.dropna() if t != "NIL"])
    frame["initial_qid"] = [mapping.get(t) if t and t != "NIL" else None for t in frame.rel_title]
    frame["mapping_failed"] = [bool(t and t != "NIL" and mapping.get(t) is None) for t in frame.rel_title]
    frame["linker"] = "rel-api-wiki2019-ed"
    frame["raw"] = frame.rel_title
    return frame


def lookup_links(occ: pd.DataFrame) -> pd.DataFrame:
    wd = Wikidata()
    cache: dict[str, dict | None] = {}
    rows = []
    for o in occ.itertuples():
        text = o.mention.strip()
        if text not in cache:
            hits = wd.label_search(text, 1) if text else []
            cache[text] = hits[0] if hits else None
        hit = cache[text]
        rows.append({"occ_id": o.occ_id, "initial_qid": hit["id"] if hit else None, "linker": "wikidata-wbsearchentities-top1",
                     "raw": json.dumps(hit, ensure_ascii=False) if hit else None})
    return pd.DataFrame(rows)


def main(linker: str, dataset: str, selector: str) -> None:
    occ_path = CORPUS / dataset / "occurrences.parquet"
    assert_no_gold_path(occ_path)
    occ = pd.read_parquet(occ_path)
    if selector.startswith("all-"):
        occ = occ[occ.split == selector.removeprefix("all-")]
    else:
        assert_no_gold_path(selector)
        wanted = set(Path(selector).read_text().split())
        occ = occ[occ.occ_id.isin(wanted)]
    out_path = CORPUS / dataset / f"initial_links_{linker}.parquet"
    frame = rel_links(occ) if linker == "rel" else lookup_links(occ)
    frame["created_at"] = datetime.now(UTC).isoformat()
    if out_path.exists():  # frozen: keep existing rows unchanged, only add new occurrences
        existing = pd.read_parquet(out_path)
        frame = pd.concat([existing, frame[~frame.occ_id.isin(existing.occ_id)]], ignore_index=True)
    frame.to_parquet(out_path, index=False)
    print(linker, dataset, len(frame), "linked:", int(frame.initial_qid.notna().sum()))


if __name__ == "__main__":
    main(*sys.argv[1:4])
