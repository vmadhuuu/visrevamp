"""Context-aware initial links from ReFinED (Ayoola et al., NAACL 2022) for our exact mention spans.

Runs in its own environment (.venv-refined; ReFinED pins its own torch/transformers), so it
imports nothing from this package. It reads only label-free inputs (corpus mentions and raw
document text) and writes data/cache/refined/<ds>.parquet:
    mention_id, qid, title, score, top_k (list of [qid, title, score])

Model: 'aida_model' (fine-tuned on AIDA train; we evaluate on testa/testb) for every dataset.
The general 'wikipedia_model_with_numbers' would suit the ZELDA web/Wikipedia text better, but
needs another ~4.2 GB that the disk did not have; the AIDA model covers the same 6.2M-entity
Wikipedia set. Entity set: 'wikipedia'.

Run: .venv-refined/bin/python -I src/refined_links.py aida cweb wnedwiki
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "corpus"
OUT = ROOT / "data" / "cache" / "refined"
ZELDA = ROOT / "data" / "raw" / "zelda" / "x" / "zelda" / "test_data" / "jsonl"
ZELDA_SETS = {"cweb": "test_cweb", "wnedwiki": "test_wned-wiki"}
AIDA_DOCS = ROOT.parent / "general_entity_link_repair" / "data" / "corpus" / "aida"
MODELS = {"aida": "aida_model", "cweb": "aida_model", "wnedwiki": "aida_model"}


def documents(ds: str) -> dict[str, tuple[str, list[tuple[str, int, int]]]]:
    """doc_id -> (text, [(mention_id, start, end)]) for the dev and test mentions."""
    m = pd.read_parquet(CORPUS / ds / "mentions.parquet")
    m = m[m.split.isin(["dev", "test"])]
    if ds == "aida":
        occ = pd.read_parquet(AIDA_DOCS / "occurrences.parquet").set_index("occ_id")
        texts = pd.read_parquet(AIDA_DOCS / "docs.parquet").set_index("doc_id").text
        m = m.assign(start=occ.start.reindex(m.mention_id).to_numpy(), end=occ.end.reindex(m.mention_id).to_numpy(),
                     raw_doc=occ.doc_id.reindex(m.mention_id).to_numpy())
    else:  # ZELDA builder stores character offsets in row/col and the ZELDA document id in doc_id
        texts = {}
        with (ZELDA / f"{ZELDA_SETS[ds]}.jsonl").open() as handle:
            for line in handle:
                d = json.loads(line)
                texts[d["id"]] = d["text"]
        m = m.assign(start=m.row, end=m.col, raw_doc=m.doc_id)
    out = {}
    for doc, g in m.groupby("raw_doc"):
        out[doc] = (texts[doc], [(r.mention_id, int(r.start), int(r.end)) for r in g.itertuples()])
    return out


def link(ds: str) -> pd.DataFrame:
    from refined.data_types.base_types import Span
    from refined.inference.processor import Refined

    model = Refined.from_pretrained(model_name=MODELS[ds], entity_set="wikipedia", data_dir=str(OUT / "model_data"))
    rows, started = [], time.monotonic()
    docs = documents(ds)
    for n, (doc, (text, spans)) in enumerate(sorted(docs.items())):
        given = [Span(text=text[s:e], start=s, ln=e - s) for _, s, e in spans]
        by_pos = {(s, e - s): mid for mid, s, e in spans}
        for span in model.process_text(text, spans=given):
            mid = by_pos.get((span.start, span.ln))
            if mid is None:
                continue
            ent = span.predicted_entity
            top = [[e.wikidata_entity_id, e.wikipedia_entity_title, float(p)] for e, p in (span.top_k_predicted_entities or [])]
            rows.append({"mention_id": mid, "qid": getattr(ent, "wikidata_entity_id", None),
                         "title": getattr(ent, "wikipedia_entity_title", None),
                         "score": float(span.entity_linking_model_confidence_score or 0.0), "top_k": json.dumps(top)})
        if n % 100 == 0:
            print(ds, f"{n}/{len(docs)} docs", f"{time.monotonic() - started:.0f}s", flush=True)
    frame = pd.DataFrame(rows)
    expected = sum(len(s) for _, s in docs.values())
    print(ds, "linked", len(frame), "of", expected, "mentions", flush=True)
    return frame


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:]:
        link(name).to_parquet(OUT / f"{name}.parquet", index=False)
