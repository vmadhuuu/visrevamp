"""Uniform random inspection order followed by cell-only repair."""

import numpy as np


def random_order(size: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).permutation(size)
