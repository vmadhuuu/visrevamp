from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from scipy import sparse


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    atomic_write(
        path,
        lambda output: output.write(json.dumps(value, sort_keys=True, allow_nan=False).encode()),
    )


def atomic_write(path: Path, writer: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=".boundary-")
    try:
        with os.fdopen(descriptor, "wb") as output:
            writer(output)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def save_matrix(path: Path, matrix: sparse.csr_matrix) -> None:
    atomic_write(path, lambda output: sparse.save_npz(output, matrix))


def save_array(path: Path, array: np.ndarray) -> None:
    atomic_write(path, lambda output: np.save(output, array, allow_pickle=False))
