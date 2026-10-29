"""Corpus-order machine verification followed by human review of surfaced conflicts."""

import numpy as np
import pandas as pd


def corpus_order(frame: pd.DataFrame) -> np.ndarray:
    return np.argsort(frame["target_id"].to_numpy(), kind="stable")
