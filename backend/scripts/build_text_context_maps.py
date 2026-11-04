"""Build View 1's label-blind context map for each planner dataset (see app/reference_planner/context_map.py).

A table dataset's map reuses the table corpus map's precomputed MiniLM vectors (table_corpus).

Corpus mentions come from the generic text bundle (scripts/text_dataset_bundle.py) when one exists,
from the AIDA experiment corpus for AIDA, and always include every review-item mention in the
fixtures. Only text is read. Writes data/processed/context-maps/<dataset>.json (coordinates and ids
only) with timing, determinism and neighbourhood-preservation figures for the run.

Usage: .venv/bin/python scripts/build_text_context_maps.py [dataset ...] [--threads 6]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from app.boundary_graph.representation import LocalMiniLMEncoder
from app.core.config import get_settings
from app.reference_planner.cases import load_case, load_datasets
from app.reference_planner.context_map import (
    CONTEXT_MAP_DIR,
    CONTEXT_MAP_VERSION,
    embedding_text,
    project,
    write_map,
)

ROOT = Path(__file__).resolve().parents[2]
WINDOW = 240
AIDA_CORPUS = ROOT / "experiments/annotation_repair_feasibility/data/corpus/aida_rf/mentions.parquet"


def bundle_mentions(dataset_id: str) -> list[dict]:
    for path in sorted((ROOT / "backend/data/external").glob("*/bundle.json")):
        bundle = json.loads(path.read_text())
        if bundle["dataset"]["id"] != dataset_id:
            continue
        texts = {document["id"]: document["text"] for document in bundle["documents"]}
        return [{"id": m["id"], "document_id": m["document_id"], "surface": m["surface"],
                 "left": texts[m["document_id"]][max(0, m["start"] - WINDOW): m["start"]],
                 "right": texts[m["document_id"]][m["end"]: m["end"] + WINDOW]} for m in bundle["mentions"]]
    return []


def aida_mentions(split: str) -> list[dict]:
    import pyarrow.parquet as pq

    if not AIDA_CORPUS.is_file():
        return []
    rows = pq.read_table(AIDA_CORPUS, columns=["mention_id", "doc_id", "split", "mention", "left_context", "right_context"]).to_pylist()
    return [{"id": r["mention_id"], "document_id": r["doc_id"], "surface": r["mention"], "left": r["left_context"] or "",
             "right": r["right_context"] or ""} for r in rows if r["split"] == split]


def corpus(manifest: dict) -> tuple[list[dict], set[str], str]:
    mentions = bundle_mentions(manifest["id"]) or (aida_mentions(manifest["split"]) if manifest["id"].startswith("aida") else [])
    source = "bundle" if mentions and manifest["id"] != "aida-conll-yago" else ("aida corpus" if mentions else "review items only")
    known = {m["id"] for m in mentions}
    review: set[str] = set()
    for case_id in manifest["cases"]:
        for o in load_case(case_id).occurrences:
            review.add(o.id)
            if o.id not in known:  # e.g. AIDA train mentions: their own fixture window
                known.add(o.id)
                mentions.append({"id": o.id, "document_id": o.document_id, "surface": o.surface,
                                 "left": o.context.get("left", ""), "right": o.context.get("right", "")})
    return sorted(mentions, key=lambda m: m["id"]), review, source


MAMMOTAB = ROOT / "backend/data/mammotab25/benchmark/semtab-2025-round-1"


def table_corpus(manifest: dict) -> tuple[list[dict], np.ndarray, dict[str, str]]:
    """A table dataset's map corpus: every cell of the tables holding review cells, with the
    precomputed label-blind MiniLM vectors of the table corpus map (cell value, row and anonymised
    schema; global_semantic_map.minilm_context_text), so no model runs. Returns the cells, their
    vectors and target id -> review occurrence id."""
    import pyarrow.parquet as pq

    alias = {o.predictions[0].provenance["target_id"]: o.id
             for case_id in manifest["cases"] for o in load_case(case_id).occurrences}
    tables = sorted({o.cell.table_id for case_id in manifest["cases"] for o in load_case(case_id).occurrences})
    rows = pq.read_table(MAMMOTAB / "targets.parquet", columns=["target_id", "table_id", "raw_value", "row_context"],
                         filters=[("table_id", "in", tables)]).to_pylist()
    archive = np.load(MAMMOTAB / "map-minilm-embeddings.npz")
    index = {str(t): i for i, t in enumerate(archive["target_ids"])}
    rows = sorted((r for r in rows if r["target_id"] in index), key=lambda r: r["target_id"])
    mentions = [{"id": r["target_id"], "document_id": r["table_id"], "surface": str(r["raw_value"] or ""), "left": "",
                 "right": str(r["row_context"] or "")} for r in rows]
    return mentions, archive["vectors"][[index[r["target_id"]] for r in rows]].astype(np.float32), alias


def knn_overlap(a: np.ndarray, b: np.ndarray, k: int = 10, sample: int = 2000) -> float:
    """Mean share of each point's k nearest 2D neighbours that two layouts have in common."""
    from sklearn.neighbors import NearestNeighbors

    index = np.random.default_rng(0).choice(len(a), min(sample, len(a)), replace=False)
    na = NearestNeighbors(n_neighbors=k + 1).fit(a).kneighbors(a[index], return_distance=False)[:, 1:]
    nb = NearestNeighbors(n_neighbors=k + 1).fit(b).kneighbors(b[index], return_distance=False)[:, 1:]
    return float(np.mean([len(set(x) & set(y)) / k for x, y in zip(na, nb, strict=True)]))


def build(manifest: dict, encoder: LocalMiniLMEncoder) -> dict:
    alias: dict[str, str] = {}
    started = time.time()
    if manifest.get("modality") == "table":
        mentions, vectors, alias = table_corpus(manifest)
        review, source = set(alias), "cells of the review tables (precomputed table-map vectors)"
    else:
        mentions, review, source = corpus(manifest)
    texts = [embedding_text(m["surface"], m["left"], m["right"]) for m in mentions]
    cache_path = CONTEXT_MAP_DIR / f"{manifest['id']}-minilm.npz"
    digest = hashlib.sha256(("\n\x00".join(texts) + encoder.version).encode()).hexdigest()
    if not alias and cache_path.is_file() and str(np.load(cache_path)["digest"]) == digest:
        vectors = np.load(cache_path)["vectors"]
    elif not alias:  # a table corpus brings its precomputed vectors
        vectors = encoder.encode(texts).astype(np.float32)
        CONTEXT_MAP_DIR.mkdir(parents=True, exist_ok=True)
        np.savez(cache_path, digest=np.array(digest), vectors=vectors)
    encode_seconds = time.time() - started
    started = time.time()
    first = project(mentions, vectors)
    project_seconds = time.time() - started
    again = project(mentions, vectors)  # same inputs, same seed: must be identical
    layout = np.column_stack([first["xs"], first["ys"]])
    from sklearn.manifold import trustworthiness

    sample = np.random.default_rng(1).choice(len(mentions), min(3000, len(mentions)), replace=False)
    evaluation = {
        "encode_seconds": round(encode_seconds, 1), "project_seconds": round(project_seconds, 1),
        "rerun_max_abs_diff": float(np.max(np.abs(layout - np.column_stack([again["xs"], again["ys"]])))),
        # Shuffled input order: how much of each mention's 2D neighbourhood survives.
        "shuffled_knn10_overlap": None,
        "trustworthiness_k10": round(float(trustworthiness(vectors[sample], layout[sample], n_neighbors=10, metric="cosine")), 3),
    }
    order = np.random.default_rng(2).permutation(len(mentions))
    shuffled = project([mentions[i] for i in order], vectors[order])
    restored = np.empty_like(layout)
    restored[order] = np.column_stack([shuffled["xs"], shuffled["ys"]])
    evaluation["shuffled_knn10_overlap"] = round(knn_overlap(layout, restored), 3)
    ids = first["ids"]
    in_review = [i for i, mention_id in enumerate(ids) if mention_id in review]
    return {
        "dataset_id": manifest["id"], "version": CONTEXT_MAP_VERSION, "encoder_version": encoder.version,
        "projection_version": first["projection_version"],
        "embedded_text": "cell value + its row and anonymised schema (label-blind)" if alias else "mention + its sentence (label-blind)",
        "corpus_source": source, "corpus_count": len(ids), "review_count": len(in_review), "evaluation": evaluation,
        "corpus": {"xs": [round(float(v), 4) for v in first["xs"]], "ys": [round(float(v), 4) for v in first["ys"]]},
        "review": {"ids": [alias.get(ids[i], ids[i]) for i in in_review], "xs": [round(float(first["xs"][i]), 5) for i in in_review],
                   "ys": [round(float(first["ys"][i]), 5) for i in in_review]},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("datasets", nargs="*")
    parser.add_argument("--threads", type=int, default=6)
    args = parser.parse_args()
    encoder = LocalMiniLMEncoder(get_settings().boundary_encoder_dir.resolve(), batch_size=64, threads=args.threads)
    for manifest in load_datasets():
        if args.datasets and manifest["id"] not in args.datasets:
            continue
        payload = build(manifest, encoder)
        path = write_map(manifest["id"], payload)
        print(manifest["id"], payload["corpus_source"], payload["corpus_count"], "mentions,", payload["review_count"], "in review ->", path,
              json.dumps(payload["evaluation"]), flush=True)


if __name__ == "__main__":
    main()
