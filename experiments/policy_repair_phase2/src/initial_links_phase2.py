"""Frozen REL initial links for the Phase 2 evaluation occurrences (written to this directory so
Phase 1 artifacts are not modified). Reuses Phase 1's REL client, cache and title->QID mapping, but
tolerates per-document failures: failed documents are listed in <out>.failed_docs.json and retried
on the next invocation (Phase 1's helper aborted the whole batch on one failure).

Usage: python -I src/initial_links_phase2.py <occ_ids_file> <out.parquet>
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd

P1 = Path(__file__).resolve().parents[2] / "general_entity_link_repair"
sys.path.insert(0, str(P1 / "src"))
from common import CORPUS, USER_AGENT, Wikidata  # noqa: E402
from initial_links import _rel_document, titles_to_qids  # noqa: E402


def main(ids_file: str, out: str) -> None:
    occ = pd.read_parquet(CORPUS / "aida" / "occurrences.parquet")
    docs = pd.read_parquet(CORPUS / "aida" / "docs.parquet").set_index("doc_id")
    wanted = set(Path(ids_file).read_text().split())
    sel = occ[occ.occ_id.isin(wanted)]
    doc_spans = {d: g for d, g in occ[occ.doc_id.isin(set(sel.doc_id))].groupby("doc_id")}
    client = httpx.Client(headers={"User-Agent": USER_AGENT})

    def link_doc(doc_id: str):
        g = doc_spans[doc_id]
        spans = [[int(s), int(e - s)] for s, e in zip(g.start, g.end, strict=True)]
        try:
            result = _rel_document(client, docs.loc[doc_id, "text"], spans)
        except RuntimeError:
            print("REL FAILED", doc_id, flush=True)
            return doc_id, None
        print("REL", doc_id, flush=True)
        return doc_id, {(r[0], r[1]): r for r in result}

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(link_doc, sorted(doc_spans)))
    failed = sorted(d for d, r in results.items() if r is None)
    rows = []
    for o in sel.itertuples():
        if results[o.doc_id] is None:
            continue
        hit = results[o.doc_id].get((int(o.start), int(o.end - o.start)))
        rows.append({"occ_id": o.occ_id, "rel_title": hit[3] if hit else None, "rel_ed_score": hit[4] if hit else None})
    frame = pd.DataFrame(rows)
    mapping = titles_to_qids(Wikidata(), [t for t in frame.rel_title.dropna() if t != "NIL"]) if len(frame) else {}
    frame["initial_qid"] = [mapping.get(t) if t and t != "NIL" else None for t in frame.rel_title]
    frame["mapping_failed"] = [bool(t and t != "NIL" and mapping.get(t) is None) for t in frame.rel_title]
    frame["linker"] = "rel-api-wiki2019-ed"
    frame["created_at"] = datetime.now(UTC).isoformat()
    out_path = Path(out)
    if out_path.exists():
        existing = pd.read_parquet(out_path)
        frame = pd.concat([existing, frame[~frame.occ_id.isin(existing.occ_id)]], ignore_index=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(out_path, index=False)
    Path(str(out_path) + ".failed_docs.json").write_text(json.dumps(failed))
    print("linked", len(frame), "with qid", int(frame.initial_qid.notna().sum()), "failed docs", len(failed))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
