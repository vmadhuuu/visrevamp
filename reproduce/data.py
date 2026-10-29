"""Per-population tensor assembly shared by training and evaluation."""
import json
import pickle
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent


def load_cache(path=None):
    path = path or HERE / "artifacts/cache.pkl"
    return pickle.loads(Path(path).read_bytes())


def load_split(path=None):
    path = path or HERE / "split.json"
    return json.loads(Path(path).read_text())["split"]


def build(mention, cache):
    """Graph tensors for one population. Node features are adaptation A2."""
    entry = cache[mention]
    n = len(entry["ids"])
    x = np.hstack([entry["semantic"], entry["aux"]]).astype(np.float32)
    rows = np.repeat(np.arange(n), np.diff(entry["indptr"]))
    dense = np.zeros((n, n), dtype=np.float32)
    dense[rows, entry["indices"]] = entry["data"]
    return {
        "mention": mention, "n": n, "x": torch.from_numpy(x),
        "edge_index": torch.from_numpy(np.vstack([rows, entry["indices"]]).astype(np.int64)),
        "edge_weight": torch.from_numpy(entry["data"].astype(np.float32)),
        "degree": torch.from_numpy(dense.sum(1) / max(n - 1, 1)),
        "positives": list(entry["positives"]), "negatives": list(entry["negatives"]),
    }


def standardiser(graphs):
    stacked = torch.cat([g["x"] for g in graphs], dim=0)
    return stacked.mean(0), stacked.std(0).clamp(min=1e-6)


def apply_standardiser(graphs, mean, std):
    for g in graphs:
        g["x"] = (g["x"] - mean) / std
    return graphs
