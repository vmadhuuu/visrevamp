#!/usr/bin/env python
"""Check the live backend's HarmonyGNN + R1 against the evaluation's reference path.

For every one of the 923 evaluation populations, runs the frozen reference exactly as
step3_evaluate.py does (embed -> prototype_support -> harmony_mask) and the backend path on the
same cached inputs: its PyTorch model and prototype scoring
(backend/app/boundary_graph/harmony_model.py, loading the backend's own copy of the checkpoint)
and its R1 decision rule (harmony_core.py). It compares the embeddings, the signed scores and the
Change decisions, and re-scores the corpus from the backend's decisions. The backend is
live-ready only if its checkpoint is byte-identical, every decision matches and the corpus net
equals the recorded result.

Run from reproduce/:  ./.venv/bin/python check_backend_parity.py
"""
import argparse
import hashlib
import importlib.util
import sys
from pathlib import Path

import numpy as np
import torch

from data import build, load_cache
from harmony_gnn import HarmonyGNN
from visrevamp_repair import harmony_mask, load_adjacency, prototype_support

HERE = Path(__file__).resolve().parent
RECORDED_NET, RECORDED_REPAIRS = 2969, 3185


def load_backend_module(backend: Path, name: str):
    """Load one app-import-free backend module by path (no database or service layer)."""
    path = backend / f"app/boundary_graph/{name}.py"
    spec = importlib.util.spec_from_file_location(f"backend_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(args):
    live = load_backend_module(args.backend, "harmony_model")
    core = load_backend_module(args.backend, "harmony_core")
    checkpoint = live.load_checkpoint(args.backend / "app/boundary_graph/harmony")
    for name in live.CHECKPOINT_FILES:
        digest = hashlib.sha256((args.artifacts / name).read_bytes()).hexdigest()
        if checkpoint.sha256[name] != digest:
            raise SystemExit(f"backend {name} is not the evaluated checkpoint")
    cache = load_cache(args.cache)
    mentions = sorted(cache)
    stats = torch.load(args.artifacts / "standardiser.pt")
    probe = build(mentions[0], cache)
    model = HarmonyGNN(probe["x"].shape[1], channels=128)
    model.load_state_dict(torch.load(args.artifacts / "harmony.pt"))
    model.eval()

    mismatched, worst_embedding, worst_signed = [], 0.0, 0.0
    helped = hurt = repairs = 0
    for mention in mentions:
        entry = cache[mention]
        adjacency = load_adjacency(entry)
        pos, neg = list(entry["positives"]), list(entry["negatives"])
        graph = build(mention, cache)
        graph["x"] = (graph["x"] - stats["mean"]) / stats["std"]
        with torch.no_grad():
            reference = model.embed(graph["x"], graph["edge_index"], graph["edge_weight"], graph["degree"])
        reference_signed = prototype_support(reference, pos, neg)
        reference_mask = harmony_mask(entry, adjacency, reference_signed, args.tau)

        x = np.hstack([entry["semantic"], entry["aux"]]).astype(np.float32)
        embedding = live.embed(checkpoint, x, adjacency)
        signed = live.prototype_scores(embedding, pos, neg)
        decision = core.decide(adjacency, signed, pos, neg, tau=args.tau)

        worst_embedding = max(worst_embedding, float((embedding - reference).abs().max()))
        worst_signed = max(worst_signed, float(np.abs(signed - reference_signed).max()))
        if not np.array_equal(decision.include, reference_mask):
            mismatched.append((mention, int((decision.include != reference_mask).sum())))
        changed = decision.include & ~entry["already"]
        repairs += int(changed.sum())
        helped += int((changed & entry["after_ok"] & ~entry["before_ok"]).sum())
        hurt += int((changed & entry["before_ok"] & ~entry["after_ok"]).sum())

    print(f"backend framework               PyTorch {live.TORCH_VERSION}; checkpoint "
          f"{checkpoint.sha256['harmony.pt'][:12]} (byte-identical to {args.artifacts.name}/)")
    print(f"populations compared            {len(mentions)}")
    print(f"max |embedding - reference|      {worst_embedding:.2e}")
    print(f"max |signed score - reference|   {worst_signed:.2e}")
    print(f"populations with any Change mismatch  {len(mismatched)}")
    for mention, count in mismatched[:10]:
        print(f"    {mention!r}: {count} cells")
    print(f"backend corpus: repairs {repairs}  helped {helped}  hurt {hurt}  net {helped - hurt}")
    ok = not mismatched and helped - hurt == RECORDED_NET and repairs == RECORDED_REPAIRS
    print("PARITY: EXACT" if ok else "PARITY: DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", type=Path, default=HERE.parent / "backend")
    parser.add_argument("--cache", type=Path, default=HERE / "artifacts/cache.pkl")
    parser.add_argument("--artifacts", type=Path, default=HERE / "artifacts")
    parser.add_argument("--tau", type=float, default=0.9)
    raise SystemExit(main(parser.parse_args()))
