"""Phase 46: assemble per-population tensors shared by both backbones."""
import json, pickle
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).parent


def load_all():
    cache = pickle.loads((HERE / "phase42_cache.pkl").read_bytes())
    feats = pickle.loads((HERE / "phase46_nodefeat.pkl").read_bytes())
    split = {r["mention"]: r["split"]
             for r in json.loads((HERE / "selector_dataset.json").read_text())}
    return cache, feats, split


def build(mention, cache, feats):
    """Graph tensors for one population. Node features are adaptation A3."""
    entry, nf = cache[mention], feats[mention]
    n = len(entry["ids"])
    x = np.hstack([nf["semantic"], nf["aux"]]).astype(np.float32)
    indptr, indices, data = entry["indptr"], entry["indices"], entry["data"]
    rows = np.repeat(np.arange(n), np.diff(indptr))
    edge_index = torch.from_numpy(np.vstack([rows, indices]).astype(np.int64))
    edge_weight = torch.from_numpy(data.astype(np.float32))
    dense = np.zeros((n, n), dtype=np.float32)
    dense[rows, indices] = data
    degree = torch.from_numpy(dense.sum(1) / max(n - 1, 1))
    return {"mention": mention, "n": n, "x": torch.from_numpy(x),
            "edge_index": edge_index, "edge_weight": edge_weight, "degree": degree,
            "dense": torch.from_numpy(dense),
            "positives": list(entry["positives"]), "negatives": list(entry["negatives"]),
            "after_ok": torch.from_numpy(entry["after_ok"].astype(np.float32))}


def standardiser(graphs):
    stacked = torch.cat([g["x"] for g in graphs], dim=0)
    mean, std = stacked.mean(0), stacked.std(0).clamp(min=1e-6)
    return mean, std


def apply_standardiser(graphs, mean, std):
    for g in graphs:
        g["x"] = (g["x"] - mean) / std
    return graphs


def eigen(graph):
    """Symmetric normalised adjacency eigendecomposition for the HeroFilter patcher."""
    dense = graph["dense"]
    degree = dense.sum(1).clamp(min=1e-8).pow(-0.5)
    normalised = degree.unsqueeze(1) * dense * degree.unsqueeze(0)
    values, vectors = torch.linalg.eigh(normalised)
    return values, vectors
