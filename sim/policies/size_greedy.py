"""Leverage-only comparator that ranks targets purely by normalized-mention population size."""

import numpy as np
import pandas as pd


def size_greedy_order(frame: pd.DataFrame) -> np.ndarray:
    # Rank mention populations, not every member of the largest population repeatedly.
    representatives = (
        frame.assign(_index=np.arange(len(frame)))
        .groupby("normalized_value", sort=False)
        .agg(_index=("_index", "min"), size=("target_id", "size"), target_id=("target_id", "min"))
        .sort_values(["size", "target_id"], ascending=[False, True])
    )
    return representatives["_index"].to_numpy(dtype=int)
