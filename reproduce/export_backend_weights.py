#!/usr/bin/env python
"""Copy the frozen HarmonyGNN checkpoint and input standardiser into the live backend.

The backend runs the checkpoint in PyTorch with the same module classes
(backend/app/boundary_graph/harmony_model.py), so nothing is converted: harmony.pt and
standardiser.pt are copied byte for byte, checked to load strictly into the model, and recorded
in a manifest with their SHA-256 so the backend refuses any other file. Nothing is retrained or
modified.

Run from reproduce/:  ./.venv/bin/python export_backend_weights.py
Then verify:          ./.venv/bin/python check_backend_parity.py
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import torch

from harmony_gnn import HarmonyGNN

HERE = Path(__file__).resolve().parent
FILES = ("harmony.pt", "standardiser.pt")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(artifacts: Path, out: Path):
    state = torch.load(artifacts / "harmony.pt", map_location="cpu", weights_only=True)
    in_dim, channels = (int(size) for size in reversed(state["teacher.linear.weight"].shape))
    HarmonyGNN(in_dim, channels=channels).load_state_dict(state)  # strict: keys and shapes
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(artifacts / name, out / name)
        if sha256(out / name) != sha256(artifacts / name):
            raise SystemExit(f"copy of {name} differs from the source")
    manifest = {
        "model": "HarmonyGNN checkpoint (the backend runs the teacher encoder, inference only)",
        "reference": "reproduce/harmony_gnn.py; arXiv:2504.11699",
        "framework": "PyTorch",
        "checked_with_torch": torch.__version__,
        "in_dim": in_dim,
        "channels": channels,
        "heads": 4,
        "semantic_dimension": 384,
        "tau": 0.9,
        "sha256": {name: sha256(artifacts / name) for name in FILES},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    stale = out / "teacher.npz"  # the retired NumPy export
    if stale.exists():
        stale.unlink()
    print(f"copied {', '.join(FILES)} to {out} and wrote manifest.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifacts", type=Path, default=HERE / "artifacts")
    parser.add_argument("--out", type=Path,
                        default=HERE.parent / "backend/app/boundary_graph/harmony")
    args = parser.parse_args()
    main(args.artifacts.resolve(), args.out.resolve())
