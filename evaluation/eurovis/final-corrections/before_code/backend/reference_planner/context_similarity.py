"""Contextual similarity between one case's occurrences: View 4's review suggestions (decision 297) and View 2's
"Usages" clustergram (decision 300).

The cosine similarity of the label-blind MiniLM vectors the context maps were built from: the cached text vectors
(`data/processed/context-maps/<dataset>-minilm.npz`, mention + its sentence) and MAmmoTab's table-map vectors (cell
value, row and anonymised schema). No model runs: the vectors are read, and a text dataset's are used only when the
cache's digest matches the map's corpus and encoder exactly (a stale cache is refused, never guessed at). Gold
labels, references, predictions and outcomes are never read. A dataset without verified vectors gets `basis: None`
and the reason; the caller then uses an explicitly labelled fallback or offers no contrast.
"""

from __future__ import annotations

import hashlib
import re
from functools import cache
from typing import Any

import numpy as np
from scipy.cluster.hierarchy import fcluster, leaves_list, linkage, optimal_leaf_ordering
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
from sklearn.metrics import silhouette_score

from .cases import dataset_manifest, load_case
from .context_map import (
    CONTEXT_MAP_DIR,
    ROOT,
    context_sentence,
    corpus,
    embedding_text,
    load_context_map,
)

NEIGHBOURS = 8  # per occurrence, within its case
MAMMOTAB_VECTORS = ROOT / "backend/data/mammotab25/benchmark/semtab-2025-round-1/map-minilm-embeddings.npz"


@cache
def _text_vectors(dataset_id: str) -> tuple[dict[str, int], np.ndarray, str] | str:
    """Mention id -> row of the cached vectors, the vectors and the encoder; or why there are none."""
    path = CONTEXT_MAP_DIR / f"{dataset_id}-minilm.npz"
    built = load_context_map(dataset_id)
    if not path.is_file() or not built:
        return "no cached MiniLM vectors for this dataset"
    manifest = next((m for m in _manifests() if m["id"] == dataset_id), None)
    if manifest is None:
        return "no dataset manifest"
    mentions, _, _ = corpus(manifest)
    texts = [embedding_text(m["surface"], m["left"], m["right"]) for m in mentions]
    archive = np.load(path)
    digest = hashlib.sha256(("\n\x00".join(texts) + built["encoder_version"]).encode()).hexdigest()
    if str(archive["digest"]) != digest:
        return "the cached vectors no longer match this dataset's corpus (rebuild the context map)"
    vectors = archive["vectors"].astype(np.float32)
    if len(vectors) != len(mentions):
        return "the cached vectors do not match the corpus size"
    return {m["id"]: i for i, m in enumerate(mentions)}, vectors, built["encoder_version"]


@cache
def _table_vectors() -> tuple[dict[str, int], np.ndarray] | str:
    if not MAMMOTAB_VECTORS.is_file():
        return "no table-map vectors"
    archive = np.load(MAMMOTAB_VECTORS)
    return {str(t): i for i, t in enumerate(archive["target_ids"])}, archive["vectors"].astype(np.float32)


def _manifests() -> list[dict]:
    from .cases import load_datasets

    return load_datasets()


def _case_vectors(case_id: str) -> tuple[list[str], np.ndarray, str] | str:
    """The case's occurrence ids (sorted) with their unit MiniLM vectors and the encoder, or why there are none."""
    manifest = dataset_manifest(case_id)
    if manifest is None:
        return "no dataset manifest"
    case = load_case(case_id)
    rows: dict[str, np.ndarray] = {}
    encoder = ""
    if manifest.get("modality") == "table":
        found = _table_vectors() if manifest["id"] == "mammotab" else "no table-map vectors for this dataset"
        if isinstance(found, str):
            return found
        index, vectors = found
        for o in case.occurrences:
            target = (o.predictions[0].provenance or {}).get("target_id") if o.predictions else None
            if target is not None and str(target) in index:
                rows[o.id] = vectors[index[str(target)]]
        encoder = "table corpus map (MiniLM)"
    else:
        found_text = _text_vectors(manifest["id"])
        if isinstance(found_text, str):
            return found_text
        index, vectors, encoder = found_text
        rows = {o.id: vectors[index[o.id]] for o in case.occurrences if o.id in index}
    ids = sorted(rows)
    if len(ids) < 2:
        return "fewer than two occurrences have vectors"
    matrix = np.stack([rows[i] for i in ids])
    return ids, matrix / np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-12), encoder


def neighbours(case_id: str, k: int = NEIGHBOURS) -> dict[str, Any]:
    """Each occurrence's k most similar occurrences in its case (cosine of unit MiniLM vectors; ties by id), or
    `basis: None` with the reason. Deterministic for the same case and caches."""
    found = _case_vectors(case_id)
    if isinstance(found, str):
        return {"basis": None, "reason": found}
    ids, matrix, encoder = found
    similarity = matrix @ matrix.T
    result: dict[str, list[list[Any]]] = {}
    for i, oid in enumerate(ids):
        order = sorted((j for j in range(len(ids)) if j != i), key=lambda j: (-round(float(similarity[i, j]), 6), ids[j]))[:k]
        result[oid] = [[ids[j], round(float(similarity[i, j]), 4)] for j in order]
    return {"basis": "minilm", "encoder": encoder, "k": k, "neighbours": result,
            "missing": sorted(o.id for o in load_case(case_id).occurrences if o.id not in set(ids))}


# ── Usages (decision 300) ────────────────────────────────────────────────────────────────────────
MAX_WORDS = 60
_TOKEN = re.compile(r"[a-z][a-z'-]{2,}")
# Conversational filler that names no context (Reddit especially), beyond scikit-learn's English stop words.
_FILLER = frozenset("just like really actually lot lots thing things stuff way make makes got get gets going yeah yes okay "
                    "pretty basically literally probably maybe sure kind sort".split())


def usages(case_id: str) -> dict[str, Any]:
    """View 2's "Usages" clustergram: this case's mentions in the leaf order of a Ward tree over their cached
    label-blind MiniLM vectors (optimal leaf ordering, so similar contexts sit side by side), the tree itself (each merge
    as [left, right, height]; a leaf is its position in that order, an inner node is n + its merge index), the cut of
    that tree with the best cosine silhouette (2..8 groups; every group is a contiguous run of the order), and the
    context words around the mentions (from each mention's own sentence; never the mention's words, stop words or
    filler), each with the mentions it occurs around: at least two, or one when fewer than eight words reach two; and the
    cosine similarity between every pair of mentions, in that order (View 2's semantic axis).
    Reads only text and vectors: never references, predictions, plans or outcomes (the caller draws the current
    annotation on top). Deterministic; no model runs."""
    found = _case_vectors(case_id)
    if isinstance(found, str):
        return {"basis": None, "reason": found}
    ids, matrix, encoder = found
    n = len(ids)
    if n < 3:
        return {"basis": None, "reason": "fewer than three mentions have vectors"}
    tree = optimal_leaf_ordering(linkage(matrix, method="ward"), matrix)
    leaves = [int(i) for i in leaves_list(tree)]
    order = [ids[i] for i in leaves]
    position = {leaf: p for p, leaf in enumerate(leaves)}
    merges = [[position.get(int(a), int(a)), position.get(int(b), int(b)), round(float(h), 4)]
              for a, b, h, _ in tree]
    groups = [0] * n
    if n >= 4:
        best = (-2.0, None)
        for k in range(2, min(8, n - 1) + 1):
            labels = fcluster(tree, k, criterion="maxclust")
            if len(set(labels)) < 2:
                continue
            score = float(silhouette_score(matrix, labels, metric="cosine"))
            if score > best[0] + 1e-9:
                best = (score, labels)
        if best[1] is not None:
            seen: dict[int, int] = {}
            groups = [seen.setdefault(int(best[1][leaf]), len(seen)) for leaf in leaves]

    case = load_case(case_id)
    by_id = {o.id: o for o in case.occurrences}
    surface = {w for o in case.occurrences for w in _TOKEN.findall(o.surface.lower())}
    around: dict[str, set[str]] = {}
    for oid in ids:
        o = by_id[oid]
        sentence = context_sentence(o.context.get("left", ""), o.surface, o.context.get("right", "")).lower()
        for word in _TOKEN.findall(sentence):
            if word not in ENGLISH_STOP_WORDS and word not in _FILLER and word not in surface and "'" not in word:
                around.setdefault(word, set()).add(oid)
    support = 2 if sum(len(m) >= 2 for m in around.values()) >= 8 else 1
    words = sorted((w for w, m in around.items() if len(m) >= support), key=lambda w: (-len(around[w]), w))[:MAX_WORDS]
    ordered = matrix[leaves]
    return {"basis": "minilm", "encoder": encoder, "order": order, "tree": merges, "groups": groups,
            "similarity": np.round(np.clip(ordered @ ordered.T, -1, 1), 3).tolist(),
            "words": [{"word": w, "members": sorted(around[w])} for w in words],
            "missing": sorted(o.id for o in case.occurrences if o.id not in set(ids))}
