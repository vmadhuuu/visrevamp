"""Encode every MAmmoTab25 target's context once with the local MiniLM model (View 2 preview).

Writes `<benchmark root>/map-minilm-embeddings.npz` with the target ids, the encoder version and
one L2-normalized 384-d vector per target. Label-blind: reads only target text and row context.
Usage: .venv/bin/python scripts/build_map_embeddings.py [--threads 6]
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from app.boundary_graph.representation import LocalMiniLMEncoder
from app.core.config import get_settings
from app.real_data.global_semantic_map import minilm_context_text

ROOT = Path("data/mammotab25/benchmark/semtab-2025-round-1")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()
    rows = pq.read_table(
        ROOT / "targets.parquet",
        columns=["target_id", "raw_value", "normalized_header", "row_context", "schema_context"],
    ).to_pylist()
    texts = [minilm_context_text(row) for row in rows]
    encoder = LocalMiniLMEncoder(
        get_settings().boundary_encoder_dir.resolve(), batch_size=args.batch_size, threads=args.threads
    )
    started, chunks = time.time(), []
    for start in range(0, len(texts), 2048):
        chunks.append(encoder.encode(texts[start : start + 2048]))
        done = min(start + 2048, len(texts))
        print(f"{done}/{len(texts)} encoded, {time.time() - started:.0f}s", flush=True)
    np.savez(
        ROOT / "map-minilm-embeddings.npz",
        target_ids=np.array([str(row["target_id"]) for row in rows]),
        encoder_version=np.array(encoder.version),
        vectors=np.vstack(chunks).astype(np.float32),
    )


if __name__ == "__main__":
    main()
