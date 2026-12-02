"""Label-blind context maps for text datasets (View 1's hexmap).

Every mention of a dataset's corpus is embedded from its text alone (the mention and the sentence
around it) with the local MiniLM encoder the boundary graph and the table map already use, then
projected to 2D with the same UMAP pipeline as the table corpus map
(`global_semantic_map.build_global_projection`). Gold labels, references, AI predictions,
disagreement and repair outcomes are never read: they are drawn ON the map, never used to place it.

The map is built offline (`scripts/build_text_context_maps.py`) and cached as JSON under
`data/processed/context-maps/`; the API only reads that file, so rendering never runs a model.
The cache holds coordinates and mention ids, never text.
"""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

CONTEXT_MAP_VERSION = "text-context-minilm-umap-v1"
CONTEXT_MAP_DIR = Path("data/processed/context-maps")
_SENTENCE_END = re.compile(r"[.!?](?=[\s\"'”’)\]]|$)|\n")


def context_sentence(left: str, surface: str, right: str, limit: int = 220) -> str:
    """The sentence holding the mention, cut from its context window; bounded either side."""
    before = left[-limit:]
    ends = [match.end() for match in _SENTENCE_END.finditer(before)]
    if ends:
        before = before[ends[-1]:]
    after = right[:limit]
    stop = _SENTENCE_END.search(after)
    if stop:
        after = after[: stop.end()]
    return " ".join(f"{before}{surface}{after}".split())


def embedding_text(surface: str, left: str, right: str) -> str:
    """What MiniLM embeds for one mention: its text, then its sentence (as for table cells)."""
    return f"Mention: {surface}\nContext: {context_sentence(left, surface, right)}"


def project(mentions: list[dict[str, Any]], vectors: np.ndarray) -> dict[str, Any]:
    """UMAP over unit MiniLM vectors via the table map's projection; returns positions in [0, 1]."""
    from app.real_data.global_semantic_map import PROJECTION_VERSION, build_global_projection

    rows = [{"target_id": m["id"], "table_id": m["document_id"], "raw_value": m["surface"],
             "row_context": context_sentence(m["left"], m["surface"], m["right"])} for m in mentions]
    projection = build_global_projection(rows, cluster_count=1, semantic_vectors=vectors)
    return {"ids": list(projection.target_ids), "xs": projection.xs, "ys": projection.ys,
            "projection_version": PROJECTION_VERSION}


def write_map(dataset_id: str, payload: dict[str, Any], root: Path = CONTEXT_MAP_DIR) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{dataset_id}.json"
    path.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
    load_context_map.cache_clear()
    return path


@cache
def load_context_map(dataset_id: str, root: Path = CONTEXT_MAP_DIR) -> dict[str, Any] | None:
    path = root / f"{dataset_id}.json"
    if not re.fullmatch(r"[a-z0-9-]+", dataset_id) or not path.is_file():
        return None
    return json.loads(path.read_text())


# ---- the map's text corpus (shared with scripts/build_text_context_maps.py) ----------------------------

ROOT = Path(__file__).resolve().parents[3]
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
    """A text dataset's map corpus, sorted by mention id (the order of its cached vectors): the generic bundle, the
    AIDA experiment corpus for AIDA, and every review-item mention of the fixtures. Text only."""
    from .cases import load_case

    mentions = bundle_mentions(manifest["id"]) or (aida_mentions(manifest["split"]) if manifest["id"].startswith("aida") else [])
    source = "bundle" if mentions and not manifest["id"].startswith("aida") else ("aida corpus" if mentions else "review items only")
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
