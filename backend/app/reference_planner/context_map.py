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
